#!/usr/bin/env python3
"""pool-filter 桌面端（原创实现，纯标准库 tkinter）。

双击 exe 即可看池子状态：拉取线上 data.json，展示刷新时间/池龄、
住宅/机房/美国住宅计数、节点列表，支持国家筛选、只看住宅、关键词
搜索、复制节点行。数据地址可用环境变量 POOL_DATA_URL 覆盖（Fork 自建
时指向自己的 GitHub Pages）。
"""
import json
import os
import queue
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone

DATA_URL = os.environ.get(
    "POOL_DATA_URL", "https://cheneva283-ops.github.io/pool-filter/data.json")
STATUS_URL = "https://cheneva283-ops.github.io/pool-filter/"
TG_URL = "https://t.me/pool_filter_watch"
REPO_URL = "https://github.com/cheneva283-ops/pool-filter"

COUNTRY_CN = {"JP": "日本", "KR": "韩国", "US": "美国", "TW": "台湾", "HK": "香港",
              "TH": "泰国", "VN": "越南", "RU": "俄罗斯", "CA": "加拿大",
              "GB": "英国", "IT": "意大利", "MX": "墨西哥", "RO": "罗马尼亚",
              "HR": "克罗地亚", "SA": "沙特", "NO": "挪威", "ID": "印尼"}

# 深色配色（与状态页一致）
BG = "#0b1220"
CARD = "#111c30"
CARD2 = "#16233c"
BORDER = "#223354"
TEXT = "#e6edf7"
MUTED = "#8fa3bf"
ACCENT = "#38bdf8"
GREEN = "#34d399"
AMBER = "#fbbf24"
RED = "#f87171"
PURPLE = "#a78bfa"


def resource_path(name):
    """资源文件路径：PyInstaller 单文件运行时在 sys._MEIPASS，源码运行时在脚本旁。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def fetch_data(url=DATA_URL, timeout=20):
    """拉取 data.json（带时间戳防缓存），返回 dict。"""
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(
        f"{url}{sep}t={int(time.time())}",
        headers={"User-Agent": "pool-filter-exe/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def parse_generated_at(s):
    """'2026-12-20 09:23:16 UTC' -> aware datetime（解析失败返回 None）。"""
    try:
        return datetime.strptime(s.strip(), "%Y-%m-%d %H:%M:%S UTC").replace(
            tzinfo=timezone.utc)
    except (ValueError, AttributeError):
        return None


def pool_age_text(gen, now=None):
    if gen is None:
        return "未知"
    now = now or datetime.now(timezone.utc)
    secs = max(0, int((now - gen).total_seconds()))
    if secs < 3600:
        return f"{secs // 60} 分钟前"
    if secs < 86400:
        return f"{secs // 3600} 小时 {(secs % 3600) // 60} 分钟前"
    return f"{secs // 86400} 天前"


def freshness(gen, now=None):
    """返回 (文案, 颜色)：<2h 新鲜 / 2-4h 偏旧 / >4h 过期。"""
    if gen is None:
        return "状态未知", MUTED
    now = now or datetime.now(timezone.utc)
    hours = (now - gen).total_seconds() / 3600
    if hours < 2:
        return "池子新鲜", GREEN
    if hours < 4:
        return "池子偏旧", AMBER
    return "池子过期", RED


def clean_org(node):
    """运营商显示名：优先 ASN name，避免 org 字段重复拼接。"""
    asn = node.get("asn") or {}
    if isinstance(asn, dict) and asn.get("name"):
        prefix = f"{asn.get('asn', '')} ".strip()
        return f"{prefix} {asn['name']}".strip()
    org = (node.get("org") or "").strip()
    # org 有时是同一名字重复三遍，取第一段
    parts = org.split()
    if len(parts) >= 6:
        third = len(parts) // 3
        if parts[:third] == parts[third:2 * third] == parts[2 * third:3 * third]:
            return " ".join(parts[:third])
    return org or "—"


def node_line(node):
    """可复制的 SSTP 节点行。"""
    return f"sstp://vpn:vpn@{node.get('host', '')}:{node.get('port', '')}"


def filter_nodes(nodes, country="全部", residential_only=False, keyword=""):
    kw = keyword.strip().lower()
    out = []
    for n in nodes:
        if country != "全部" and n.get("country") != country:
            continue
        if residential_only and not n.get("residential"):
            continue
        if kw:
            hay = " ".join(str(n.get(k, "")) for k in
                           ("host", "city", "org", "exit_ip", "country")).lower()
            if kw not in hay:
                continue
        out.append(n)
    return sorted(out, key=lambda n: (not n.get("residential"),
                                      n.get("latency_ms") or 10 ** 9))


def summarize(data):
    stats = data.get("stats") or {}
    nodes = data.get("nodes") or []
    return {
        "generated_at": data.get("generated_at", ""),
        "success": stats.get("success", len(nodes)),
        "residential": stats.get("residential_est",
                                 sum(1 for n in nodes if n.get("residential"))),
        "datacenter": stats.get("datacenter_est",
                                sum(1 for n in nodes if not n.get("residential"))),
        "us_residential": sum(1 for n in nodes
                              if n.get("country") == "US" and n.get("residential")),
        "countries": stats.get("countries",
                               len({n.get("country") for n in nodes})),
        "exported": stats.get("exported_nodes", len(nodes)),
    }


class App:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.root = root
        self.data = None
        self.nodes = []
        self._queue = queue.Queue()
        root.title("pool-filter · 节点池状态")
        self._set_icon()
        root.geometry("980x680")
        root.minsize(820, 560)
        root.configure(bg=BG)
        self._style()
        self._build()
        self.root.after(100, self._poll_queue)
        self.refresh()

    def _set_icon(self):
        """窗口图标：Windows 用 logo.ico，跨平台再用 logo.png 兜底；缺失不报错。"""
        ico = resource_path("logo.ico")
        if os.path.exists(ico):
            try:
                self.root.iconbitmap(ico)
                return
            except Exception:
                pass  # 非 Windows 平台 iconbitmap 不认 .ico，走 png 兜底
        png = resource_path("logo.png")
        if os.path.exists(png):
            try:
                self._icon_image = self.tk.PhotoImage(file=png)
                self.root.iconphoto(True, self._icon_image)
            except Exception:
                pass

    def _poll_queue(self):
        try:
            while True:
                data, exc = self._queue.get_nowait()
                self._on_data(data, exc)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    # ---------- 样式 ----------
    def _style(self):
        ttk = self.ttk
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("TFrame", background=BG)
        s.configure("Card.TFrame", background=CARD, relief="flat")
        s.configure("TLabel", background=BG, foreground=TEXT,
                    font=("Microsoft YaHei UI", 10))
        s.configure("Card.TLabel", background=CARD, foreground=TEXT)
        s.configure("Muted.TLabel", background=BG, foreground=MUTED,
                    font=("Microsoft YaHei UI", 9))
        s.configure("CardMuted.TLabel", background=CARD, foreground=MUTED,
                    font=("Microsoft YaHei UI", 9))
        s.configure("Title.TLabel", background=BG, foreground=TEXT,
                    font=("Microsoft YaHei UI", 20, "bold"))
        s.configure("Sub.TLabel", background=BG, foreground=MUTED,
                    font=("Microsoft YaHei UI", 10))
        s.configure("KpiNum.TLabel", background=CARD,
                    font=("Microsoft YaHei UI", 26, "bold"))
        s.configure("TButton", background=CARD2, foreground=TEXT,
                    bordercolor=BORDER, focusthickness=0, padding=(12, 6),
                    font=("Microsoft YaHei UI", 10))
        s.map("TButton", background=[("active", "#1d2f4f")],
              foreground=[("active", TEXT)])
        s.configure("Accent.TButton", background="#0e4a66", foreground="#e0f2fe")
        s.map("Accent.TButton", background=[("active", "#155e82")])
        s.configure("TCombobox", fieldbackground=CARD2, background=CARD2,
                    foreground=TEXT, arrowcolor=MUTED, bordercolor=BORDER,
                    padding=(6, 4))
        s.map("TCombobox", fieldbackground=[("readonly", CARD2)],
              foreground=[("readonly", TEXT)])
        s.configure("TEntry", fieldbackground=CARD2, foreground=TEXT,
                    bordercolor=BORDER, insertcolor=TEXT, padding=(6, 4))
        s.configure("TCheckbutton", background=BG, foreground=TEXT,
                    font=("Microsoft YaHei UI", 10))
        s.map("TCheckbutton", background=[("active", BG)])
        s.configure("Treeview", background=CARD, fieldbackground=CARD,
                    foreground=TEXT, bordercolor=BORDER, rowheight=28,
                    font=("Microsoft YaHei UI", 10))
        s.configure("Treeview.Heading", background=CARD2, foreground=MUTED,
                    bordercolor=BORDER, font=("Microsoft YaHei UI", 10, "bold"),
                    padding=(8, 6))
        s.map("Treeview", background=[("selected", "#1d3a5f")],
              foreground=[("selected", TEXT)])
        s.configure("Vertical.TScrollbar", background=CARD2,
                    troughcolor=BG, bordercolor=BG, arrowcolor=MUTED)

    # ---------- 界面 ----------
    def _build(self):
        tk, ttk = self.tk, self.ttk
        pad = {"padx": 16}
        head = ttk.Frame(self.root)
        head.pack(fill="x", pady=(16, 4), **pad)
        ttk.Label(head, text="pool-filter", style="Title.TLabel").pack(side="left")
        ttk.Label(head, text="  免费住宅节点池 · 实时状态",
                  style="Sub.TLabel").pack(side="left", pady=(8, 0))
        self.refresh_btn = ttk.Button(head, text="刷新数据", style="Accent.TButton",
                                      command=self.refresh)
        self.refresh_btn.pack(side="right")

        self.status_var = tk.StringVar(value="正在拉取数据…")
        self.status_lbl = ttk.Label(self.root, textvariable=self.status_var,
                                    style="Muted.TLabel")
        self.status_lbl.pack(fill="x", pady=(2, 10), **pad)

        kpis = ttk.Frame(self.root)
        kpis.pack(fill="x", **pad)
        self.kpi_vars = {}
        for i, (key, label, color) in enumerate([
                ("success", "筛选成功", ACCENT), ("residential", "住宅 IP", GREEN),
                ("datacenter", "机房 IP", AMBER), ("us", "美国住宅", PURPLE)]):
            card = ttk.Frame(kpis, style="Card.TFrame", padding=(14, 10))
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            kpis.columnconfigure(i, weight=1)
            ttk.Label(card, text=label, style="CardMuted.TLabel").pack(anchor="w")
            var = tk.StringVar(value="—")
            self.kpi_vars[key] = var
            lbl = ttk.Label(card, textvariable=var, style="KpiNum.TLabel")
            lbl.configure(foreground=color)
            lbl.pack(anchor="w")

        bar = ttk.Frame(self.root)
        bar.pack(fill="x", pady=(14, 8), **pad)
        ttk.Label(bar, text="国家", style="Muted.TLabel").pack(side="left")
        self.country_var = tk.StringVar(value="全部")
        self.country_box = ttk.Combobox(bar, textvariable=self.country_var,
                                        state="readonly", width=12,
                                        values=["全部"])
        self.country_box.pack(side="left", padx=(6, 14))
        self.country_box.bind("<<ComboboxSelected>>", lambda e: self.render())
        self.res_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="只看住宅", variable=self.res_var,
                        command=self.render).pack(side="left")
        ttk.Label(bar, text="搜索", style="Muted.TLabel").pack(side="left",
                                                               padx=(14, 6))
        self.kw_var = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.kw_var, width=22)
        entry.pack(side="left")
        entry.bind("<KeyRelease>", lambda e: self.render())
        self.count_var = tk.StringVar(value="")
        ttk.Label(bar, textvariable=self.count_var,
                  style="Muted.TLabel").pack(side="right")

        wrap = ttk.Frame(self.root)
        wrap.pack(fill="both", expand=True, **pad)
        cols = ("country", "city", "org", "kind", "latency", "exit")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings",
                                 selectmode="browse")
        for col, title, width in [("country", "国家", 90), ("city", "城市", 130),
                                  ("org", "运营商", 330), ("kind", "类型", 80),
                                  ("latency", "延迟", 90), ("exit", "出口 IP", 140)]:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, anchor="w")
        self.tree.tag_configure("res", foreground=GREEN)
        self.tree.tag_configure("dc", foreground=MUTED)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.copy_selected())

        foot = ttk.Frame(self.root)
        foot.pack(fill="x", pady=(12, 16), **pad)
        ttk.Button(foot, text="复制选中节点", command=self.copy_selected).pack(side="left")
        ttk.Button(foot, text="状态页",
                   command=lambda: webbrowser.open(STATUS_URL)).pack(side="left", padx=8)
        ttk.Button(foot, text="Telegram 监测群",
                   command=lambda: webbrowser.open(TG_URL)).pack(side="left")
        ttk.Button(foot, text="GitHub 仓库",
                   command=lambda: webbrowser.open(REPO_URL)).pack(side="left", padx=8)
        ttk.Label(foot, text="免费志愿者节点，稳定性不保证，重要账号请勿依赖本池。",
                  style="Muted.TLabel").pack(side="right")
        self.toast_var = tk.StringVar(value="")
        ttk.Label(self.root, textvariable=self.toast_var,
                  style="Muted.TLabel").pack(fill="x", pady=(0, 8), **pad)

    # ---------- 数据 ----------
    def refresh(self):
        self.refresh_btn.configure(state="disabled", text="刷新中…")
        self.status_var.set("正在拉取数据…")
        threading.Thread(target=self._fetch_worker, daemon=True).start()

    def _fetch_worker(self):
        try:
            self._queue.put((fetch_data(), None))
        except Exception as exc:  # 网络/解析失败都提示，不崩
            self._queue.put((None, exc))

    def _on_data(self, data, exc):
        self.refresh_btn.configure(state="normal", text="刷新数据")
        if exc is not None:
            self.status_var.set(f"拉取失败：{exc}（检查网络后点刷新）")
            self.status_lbl.configure(foreground=RED)
            return
        self.data = data
        self.nodes = data.get("nodes") or []
        info = summarize(data)
        gen = parse_generated_at(info["generated_at"])
        label, color = freshness(gen)
        cst = (gen + timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S") if gen else "—"
        self.status_var.set(
            f"{label} · {pool_age_text(gen)}刷新 · 北京时间 {cst} · "
            f"覆盖 {info['countries']} 国 · 导出 {info['exported']} 行")
        self.status_lbl.configure(foreground=color)
        self.kpi_vars["success"].set(str(info["success"]))
        self.kpi_vars["residential"].set(str(info["residential"]))
        self.kpi_vars["datacenter"].set(str(info["datacenter"]))
        self.kpi_vars["us"].set(str(info["us_residential"]))
        countries = sorted({n.get("country") for n in self.nodes if n.get("country")})
        self.country_box.configure(values=["全部"] + countries)
        if self.country_var.get() not in ["全部"] + countries:
            self.country_var.set("全部")
        self.render()

    def render(self):
        rows = filter_nodes(self.nodes, self.country_var.get(),
                            self.res_var.get(), self.kw_var.get())
        self.tree.delete(*self.tree.get_children())
        self._rows = rows
        for n in rows:
            code = n.get("country", "")
            res = bool(n.get("residential"))
            lat = n.get("latency_ms")
            self.tree.insert("", "end", values=(
                f"{COUNTRY_CN.get(code, code)} {code}",
                n.get("city") or "—",
                clean_org(n),
                "住宅" if res else "机房",
                f"{lat} ms" if lat else "—",
                n.get("exit_ip") or "—",
            ), tags=("res" if res else "dc",))
        self.count_var.set(f"显示 {len(rows)} / {len(self.nodes)} 个节点")

    def copy_selected(self):
        sel = self.tree.selection()
        if not sel:
            self.toast_var.set("先选中一个节点再复制。")
            return
        idx = self.tree.index(sel[0])
        node = self._rows[idx]
        line = node_line(node)
        self.root.clipboard_clear()
        self.root.clipboard_append(line)
        self.toast_var.set(f"已复制：{line}")


def self_test():
    """无界面自测：拉线上数据并校验解析/筛选/汇总（CI 与本地排障用）。"""
    data = fetch_data()
    info = summarize(data)
    nodes = data.get("nodes") or []
    assert nodes, "nodes 为空"
    gen = parse_generated_at(info["generated_at"])
    assert gen is not None, "generated_at 解析失败"
    res = filter_nodes(nodes, residential_only=True)
    assert all(n.get("residential") for n in res)
    us = filter_nodes(nodes, country="US", residential_only=True)
    assert len(us) == info["us_residential"]
    assert node_line(nodes[0]).startswith("sstp://vpn:vpn@")
    print(f"self-test OK: success={info['success']} residential={info['residential']} "
          f"datacenter={info['datacenter']} us_residential={info['us_residential']} "
          f"age={pool_age_text(gen)}")
    return 0


def main():
    if "--self-test" in sys.argv or "--selftest" in sys.argv:
        return self_test()
    import tkinter as tk
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
