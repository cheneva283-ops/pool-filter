#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
unified-pool：筛选器 + 节点池一体（原创实现，Windows / Linux 通用）

一条流水线做完四件事：
  1. 抓取  VPN Gate 官方中继表（OpenVPN 配置）+ ProxyIP 公开候选（DNS）
  2. 实测  TCP 连通与延迟（并发）
  3. 筛选  ip-api 批量查 ASN / hosting / proxy，估计住宅属性，综合评分
  4. 发布  mihomo.yaml（OpenVPN 落地组）/ proxyip.txt / stats.json / index.html

纯 Python 3.10+ 标准库，不调用任何系统命令，不依赖平台专属功能。
配置读同目录 config.json（没有就用默认值），环境变量可覆盖同名字段。
"""
from __future__ import annotations

import base64
import concurrent.futures as futures
import csv
import io
import ipaddress
import json
import os
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

DEFAULTS = {
    "concurrency": 40,          # 并发实测数
    "probe_timeout": 6,         # 单个 TCP 连接超时（秒）
    "max_per_country": 20,      # 每国最多导出
    "max_proxyip": 30,          # ProxyIP 最多导出
    "dialer_proxy": "",         # Mihomo dialer-proxy 组名，空=不写
    "output_dir": "output",     # 输出文件夹（相对本目录）
    "skip_asn_lookup": False,   # 跳过 ip-api 查询
    "proxyip_hosts": [          # ProxyIP 公开候选来源（DNS 解析取 A 记录）
        "ProxyIP.US.CMLiussss.net",
        "proxyip.leilaomi.cc.cd",
    ],
    "proxyip_port": 443,
}

VPNGATE_API = "https://www.vpngate.net/api/iphone/"
IP_API_BATCH = (
    "http://ip-api.com/batch"
    "?fields=status,query,as,org,isp,hosting,proxy,countryCode,city"
)
USER_AGENT = "unified-pool/1.0"

COUNTRY_CN = {
    "JP": "日本", "KR": "韩国", "US": "美国", "TW": "台湾", "HK": "香港",
    "TH": "泰国", "VN": "越南", "RU": "俄罗斯", "CA": "加拿大", "GB": "英国",
    "IT": "意大利", "MX": "墨西哥", "RO": "罗马尼亚", "HR": "克罗地亚",
    "SA": "沙特", "NO": "挪威", "ID": "印尼", "DE": "德国", "FR": "法国",
    "NL": "荷兰", "AU": "澳大利亚", "SG": "新加坡", "IN": "印度",
}
DC_WORDS = re.compile(
    r"amazon|google|microsoft|azure|ovh|hetzner|digitalocean|linode|vultr|"
    r"oracle|alibaba|tencent|cloud|hosting|datacenter|data center|server|"
    r"university",
    re.I,
)
INLINE_TAGS = ("ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2")


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    path = HERE / "config.json"
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(user, dict):
                cfg.update({k: v for k, v in user.items() if k in DEFAULTS})
        except (OSError, ValueError) as exc:
            print(f"[提示] config.json 读取失败，用默认值：{exc}")
    for key in DEFAULTS:  # 环境变量覆盖，如 CONCURRENCY=20
        raw = os.environ.get(key.upper())
        if raw is None:
            continue
        default = DEFAULTS[key]
        try:
            if isinstance(default, bool):
                cfg[key] = raw.strip().lower() in ("1", "true", "yes")
            elif isinstance(default, int):
                cfg[key] = int(raw)
            elif isinstance(default, list):
                cfg[key] = [s.strip() for s in raw.split(",") if s.strip()]
            else:
                cfg[key] = raw
        except ValueError:
            pass
    return cfg


# ---------------------------------------------------------------- 数据模型
@dataclass
class Relay:
    hostname: str
    ip: str
    country: str
    score: float = 0
    ping: float | None = None
    sessions: int | None = None
    conn: dict = field(default_factory=dict)   # OpenVPN 连接字段
    probe_ms: int | None = None
    residential: bool | None = None            # True 住宅估计 / False 机房 / None 未知
    org: str = ""
    city: str | None = None
    quality: float = 0.0                       # 综合评分 0~100
    name: str = ""


@dataclass
class ProxyIP:
    ip: str
    source: str
    port: int = 443
    probe_ms: int | None = None
    residential: bool | None = None
    country: str = "??"
    org: str = ""
    quality: float = 0.0


# ---------------------------------------------------------------- 网络工具
def http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_post_json(url: str, payload, timeout: int = 30):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def tcp_probe(host: str, port: int, timeout: float) -> int | None:
    """TCP 连通实测，通则返回毫秒延迟，不通返回 None。"""
    started = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.monotonic() - started) * 1000)
    except OSError:
        return None


def lookup_asn(ips: list[str], skip: bool) -> dict:
    """ip-api 批量查询（每批 100），失败降级为空，不编造数据。"""
    info: dict = {}
    if skip or not ips:
        return info
    uniq = sorted(set(ips))
    for i in range(0, len(uniq), 100):
        chunk = uniq[i:i + 100]
        try:
            rows = http_post_json(IP_API_BATCH, [{"query": ip} for ip in chunk])
        except Exception as exc:
            print(f"[提示] ASN 查询失败，后续按未知处理：{exc}")
            break
        for row in rows if isinstance(rows, list) else []:
            if row.get("status") == "success" and row.get("query"):
                info[row["query"]] = row
    return info


def classify(org_text: str, asn: dict, hostname: str = "") -> bool | None:
    if asn.get("hosting") or asn.get("proxy"):
        return False
    if hostname.startswith("public-vpn"):
        return False
    if org_text and DC_WORDS.search(org_text):
        return False
    return True if org_text else None


def org_of(asn: dict) -> str:
    return " ".join(str(asn.get(k, "")) for k in ("as", "org", "isp")).strip()


# ---------------------------------------------------------------- 抓取层
def _num(value, cast=float):
    try:
        return cast(str(value).strip())
    except (TypeError, ValueError):
        return None


def parse_vpngate(csv_text: str) -> list[Relay]:
    lines = [ln for ln in csv_text.splitlines()
             if ln.strip() and not ln.startswith("*")]
    if len(lines) < 2:
        return []
    header = [h.strip().lstrip("#") for h in lines[0].split(",")]
    relays = []
    for rec in csv.DictReader(io.StringIO("\n".join(lines[1:])), fieldnames=header):
        def get(*names):
            for name in names:
                for key, val in rec.items():
                    if key and key.lower() == name.lower() and val:
                        return str(val).strip()
            return ""
        cfg_b64 = get("OpenVPN_ConfigData_Base64", "OpenVPN_ConfigData")
        host = get("HostName", "Hostname")
        if not cfg_b64 or not host:
            continue
        conn = parse_openvpn(cfg_b64)
        if conn is None:
            continue
        relays.append(Relay(
            hostname=host,
            ip=get("IP"),
            country=(get("CountryShort", "CountryCode") or "??").upper(),
            score=_num(get("Score")) or 0,
            ping=_num(get("Ping")),
            sessions=_num(get("NumVpnSessions", "NumSessions"), int),
            conn=conn,
        ))
    # 同一入口去重
    seen, uniq = set(), []
    for r in relays:
        key = (r.conn["server"], r.conn["port"])
        if key not in seen:
            seen.add(key)
            uniq.append(r)
    return uniq


def parse_openvpn(b64_text: str) -> dict | None:
    """解码 OpenVPN 配置，只保留 TCP 且证书齐全的。"""
    try:
        text = base64.b64decode(b64_text).decode("utf-8", "replace")
    except Exception:
        return None
    server = port = cipher = auth = None
    proto, key_direction = "tcp", None
    for raw in text.splitlines():
        parts = raw.strip().split()
        if not parts or parts[0].startswith(("#", ";")):
            continue
        key = parts[0].lower()
        if key == "remote" and len(parts) >= 2 and server is None:
            server = parts[1]
            if len(parts) >= 3 and parts[2].isdigit():
                port = int(parts[2])
            if len(parts) >= 4:
                proto = parts[3].lower()
        elif key == "proto" and len(parts) >= 2:
            proto = parts[1].lower()
        elif key in ("cipher", "data-ciphers") and len(parts) >= 2 and cipher is None:
            cipher = parts[1].split(":")[0]
        elif key == "auth" and len(parts) >= 2:
            auth = parts[1]
        elif key == "key-direction" and len(parts) >= 2 and parts[1].isdigit():
            key_direction = int(parts[1])
    if not server or not proto.startswith("tcp"):
        return None
    blocks = {}
    for tag in INLINE_TAGS:
        m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.S | re.I)
        if m:
            blocks[tag.replace("-", "_")] = m.group(1).strip()
    if not all(k in blocks for k in ("ca", "cert", "key")):
        return None
    conn = {
        "server": server, "port": port or 1194, "cipher": cipher,
        "auth": auth, "key_direction": key_direction,
        "ca": blocks["ca"], "cert": blocks["cert"], "key": blocks["key"],
    }
    for name in ("tls_crypt_v2", "tls_crypt", "tls_auth"):  # 三选一
        if name in blocks:
            conn[name] = blocks[name]
            break
    return conn


def resolve_proxyip_hosts(hosts: list[str], port: int) -> list[ProxyIP]:
    """解析 ProxyIP 公开候选域名，取全部 A 记录；单个来源失败不影响其他。"""
    out: list[ProxyIP] = []
    seen = set()
    for host in hosts:
        try:
            infos = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        except OSError as exc:
            print(f"[提示] ProxyIP 来源 {host} 解析失败，跳过：{exc}")
            continue
        for info in infos:
            ip = info[4][0]
            # 跳过私网/保留段（含本地代理 fake-IP 的 198.18.0.0/15），不是真实出口
            if not ipaddress.ip_address(ip).is_global:
                continue
            if ip not in seen:
                seen.add(ip)
                out.append(ProxyIP(ip=ip, source=host, port=port))
    return out


# ---------------------------------------------------------------- 筛选层
def quality_score(residential, probe_ms, score, sessions, country) -> float:
    """综合评分 0~100：住宅 40 + 延迟 30 + 源分数 20 + 会话 10，美国 +5 封顶。"""
    pts = {True: 40.0, None: 15.0, False: 0.0}[residential]
    if probe_ms is not None:
        pts += max(0.0, 30.0 - probe_ms / 100.0)       # 0ms=30，3000ms=0
    pts += min(20.0, (score or 0) / 50000.0)           # VPN Gate 分数缩放
    if sessions is not None:
        pts += max(0.0, 10.0 - sessions * 2.0)
    else:
        pts += 5.0
    if country == "US":
        pts += 5.0
    return round(min(100.0, pts), 1)


def screen_relays(relays: list[Relay], cfg: dict) -> list[Relay]:
    with futures.ThreadPoolExecutor(max_workers=cfg["concurrency"]) as pool:
        delays = list(pool.map(
            lambda r: tcp_probe(r.conn["server"], r.conn["port"],
                                cfg["probe_timeout"]), relays))
    live = []
    for relay, ms in zip(relays, delays):
        if ms is not None:
            relay.probe_ms = ms
            live.append(relay)
    asn = lookup_asn([r.ip for r in live if r.ip], cfg["skip_asn_lookup"])
    for relay in live:
        info = asn.get(relay.ip, {})
        relay.org = org_of(info)
        relay.city = info.get("city")
        relay.residential = classify(relay.org, info, relay.hostname)
        relay.quality = quality_score(relay.residential, relay.probe_ms,
                                      relay.score, relay.sessions, relay.country)
    live.sort(key=lambda r: -r.quality)
    per_country: Counter = Counter()
    chosen = []
    for relay in live:
        if per_country[relay.country] >= cfg["max_per_country"]:
            continue
        per_country[relay.country] += 1
        chosen.append(relay)
    counters: Counter = Counter()
    for relay in chosen:
        counters[relay.country] += 1
        label = COUNTRY_CN.get(relay.country, relay.country)
        kind = {True: "住宅", False: "机房", None: "未知"}[relay.residential]
        relay.name = f"{label}{kind}-{counters[relay.country]:02d}"
    return live, chosen


def screen_proxyips(cands: list[ProxyIP], cfg: dict) -> list[ProxyIP]:
    if not cands:
        return []
    with futures.ThreadPoolExecutor(max_workers=cfg["concurrency"]) as pool:
        delays = list(pool.map(
            lambda p: tcp_probe(p.ip, p.port, cfg["probe_timeout"]), cands))
    live = []
    for cand, ms in zip(cands, delays):
        if ms is not None:
            cand.probe_ms = ms
            live.append(cand)
    asn = lookup_asn([p.ip for p in live], cfg["skip_asn_lookup"])
    for cand in live:
        info = asn.get(cand.ip, {})
        cand.org = org_of(info)
        cand.country = (info.get("countryCode") or "??").upper()
        cand.residential = classify(cand.org, info)
        cand.quality = quality_score(cand.residential, cand.probe_ms,
                                     0, None, cand.country)
    live.sort(key=lambda p: -p.quality)
    return live[:cfg["max_proxyip"]]


# ---------------------------------------------------------------- 发布层
def _y(value) -> str:
    """JSON 字符串是合法 YAML 标量，用它转义最稳。"""
    return json.dumps(str(value), ensure_ascii=False)


def render_mihomo(nodes: list[Relay], dialer: str) -> str:
    lines = [
        "# unified-pool: OpenVPN 住宅估计落地节点（筛选器+节点池一体）",
        f"# 生成时间 {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S UTC}",
        "# 住宅为 ASN/hosting 标志估计，不保证原生/纯净；节点随时可能失效",
        "proxies:",
    ]
    for node in nodes:
        c = node.conn
        lines += [
            f"  - name: {_y(node.name)}",
            "    type: openvpn",
            f"    server: {_y(c['server'])}",
            f"    port: {c['port']}",
            "    proto: tcp",
            "    dev: tun",
        ]
        if c.get("cipher"):
            lines.append(f"    cipher: {_y(c['cipher'])}")
            lines.append(f"    data-ciphers: [{_y(c['cipher'])}]")
        if c.get("auth"):
            lines.append(f"    auth: {_y(c['auth'])}")
        for f in ("ca", "cert", "key", "tls_auth", "tls_crypt", "tls_crypt_v2"):
            if c.get(f):
                lines.append(f"    {f.replace('_', '-')}: {_y(c[f])}")
        if c.get("key_direction") is not None:
            lines.append(f"    key-direction: {c['key_direction']}")
        lines += ["    udp: true", "    ipv6: false", "    handshake-timeout: 30"]
        if dialer:
            lines.append(f"    dialer-proxy: {_y(dialer)}")
    names = ", ".join(_y(n.name) for n in nodes)
    lines += [
        "proxy-groups:",
        "  - name: 🏠 住宅落地",
        "    type: select",
        f"    proxies: [{names}]",
        "",
    ]
    return "\n".join(lines)


def render_proxyip(items: list[ProxyIP]) -> str:
    lines = [
        "# unified-pool 筛出的 ProxyIP（仅对 Cloudflare 托管目标生效）",
        f"# 生成时间 {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S UTC}",
        "# 格式：IP:端口 # 国家 住宅估计 延迟 评分 来源",
    ]
    for p in items:
        kind = {True: "住宅", False: "机房", None: "未知"}[p.residential]
        lines.append(
            f"{p.ip}:{p.port} # {p.country} {kind} {p.probe_ms}ms "
            f"评分{p.quality} {p.source}"
        )
    return "\n".join(lines) + "\n"


def render_index() -> str:
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>节点池状态</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:760px;padding:0 1rem;line-height:1.6}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:.35rem .6rem;text-align:left}
.card{display:inline-block;border:1px solid #ccc;border-radius:.6rem;padding:.6rem 1rem;margin:.3rem}
.card b{font-size:1.4rem;display:block}
</style>
</head>
<body>
<h1>🏠 节点池状态</h1>
<p id="meta">加载中…</p>
<div id="cards"></div>
<h2>OpenVPN 落地节点</h2>
<table id="nodes"><thead><tr><th>名称</th><th>国家</th><th>城市</th><th>属性</th><th>延迟</th><th>评分</th></tr></thead><tbody></tbody></table>
<h2>ProxyIP</h2>
<table id="proxyip"><thead><tr><th>地址</th><th>国家</th><th>属性</th><th>延迟</th><th>评分</th></tr></thead><tbody></tbody></table>
<p>住宅为 ASN/hosting 标志估计，不保证原生纯净；ProxyIP 仅对 Cloudflare 托管目标生效。</p>
<script>
const kind = v => v === true ? "住宅" : v === false ? "机房" : "未知";
fetch("stats.json").then(r => r.json()).then(s => {
  document.getElementById("meta").textContent = "生成时间：" + s.generated_at;
  const cards = [["存活节点", s.live], ["住宅估计", s.residential_est],
    ["美国住宅", s.us_residential_est], ["导出节点", s.exported],
    ["ProxyIP", s.proxyip_exported]];
  document.getElementById("cards").innerHTML =
    cards.map(c => `<span class="card"><b>${c[1]}</b>${c[0]}</span>`).join("");
  document.querySelector("#nodes tbody").innerHTML = s.nodes.map(n =>
    `<tr><td>${n.name}</td><td>${n.country}</td><td>${n.city||"-"}</td>` +
    `<td>${kind(n.residential)}</td><td>${n.probe_ms}ms</td><td>${n.quality}</td></tr>`).join("");
  document.querySelector("#proxyip tbody").innerHTML = s.proxyip.map(p =>
    `<tr><td>${p.ip}:${p.port}</td><td>${p.country}</td><td>${kind(p.residential)}</td>` +
    `<td>${p.probe_ms}ms</td><td>${p.quality}</td></tr>`).join("");
}).catch(e => document.getElementById("meta").textContent = "stats.json 加载失败：" + e);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- 主流程
def main() -> int:
    cfg = load_config()
    started = time.time()
    out_dir = HERE / cfg["output_dir"]

    print("第 1/4 步：抓取 VPN Gate 中继表…")
    relays: list[Relay] = []
    try:
        relays = parse_vpngate(http_get(VPNGATE_API).decode("utf-8", "replace"))
        print(f"  候选 OpenVPN(TCP) 节点：{len(relays)}")
    except Exception as exc:
        print(f"  [提示] VPN Gate 抓取失败：{exc}")

    print("第 2/4 步：解析 ProxyIP 公开候选…")
    proxy_cands = resolve_proxyip_hosts(cfg["proxyip_hosts"], cfg["proxyip_port"])
    print(f"  ProxyIP 候选：{len(proxy_cands)}")

    if not relays and not proxy_cands:
        print("[失败] 两个来源都没有候选，保留旧产物，不覆盖。")
        return 2

    print("第 3/4 步：实测连通 + 住宅估计 + 评分…")
    live, chosen = screen_relays(relays, cfg) if relays else ([], [])
    proxy_live = screen_proxyips(proxy_cands, cfg)
    print(f"  存活 {len(live)}，导出 {len(chosen)}；ProxyIP 存活导出 {len(proxy_live)}")
    if not live and not proxy_live:
        print("[失败] 全部不通，保留旧产物，不覆盖。")
        return 2

    print("第 4/4 步：写出结果…")
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "candidates": len(relays),
        "live": len(live),
        "residential_est": sum(1 for r in live if r.residential is True),
        "datacenter_est": sum(1 for r in live if r.residential is False),
        "unknown_est": sum(1 for r in live if r.residential is None),
        "us_live": sum(1 for r in live if r.country == "US"),
        "us_residential_est": sum(
            1 for r in live if r.country == "US" and r.residential is True),
        "exported": len(chosen),
        "countries": len({r.country for r in live}),
        "proxyip_candidates": len(proxy_cands),
        "proxyip_exported": len(proxy_live),
        "duration_s": round(time.time() - started, 1),
        "nodes": [
            {"name": r.name, "hostname": r.hostname, "ip": r.ip,
             "country": r.country, "city": r.city, "org": r.org,
             "score": r.score, "sessions": r.sessions,
             "probe_ms": r.probe_ms, "residential": r.residential,
             "quality": r.quality}
            for r in chosen
        ],
        "proxyip": [
            {"ip": p.ip, "port": p.port, "country": p.country, "org": p.org,
             "probe_ms": p.probe_ms, "residential": p.residential,
             "quality": p.quality, "source": p.source}
            for p in proxy_live
        ],
    }
    (out_dir / "mihomo.yaml").write_text(
        render_mihomo(chosen, cfg["dialer_proxy"]), encoding="utf-8")
    (out_dir / "proxyip.txt").write_text(render_proxyip(proxy_live), encoding="utf-8")
    (out_dir / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "index.html").write_text(render_index(), encoding="utf-8")

    print()
    print("✅ 完成！结果文件在：", out_dir)
    print("   mihomo.yaml  —— 导进 Mihomo/Clash 的落地节点")
    print("   proxyip.txt  —— 筛出的 ProxyIP 列表")
    print("   index.html   —— 双击打开看状态页")
    print(f"   存活 {len(live)} / 住宅估计 {stats['residential_est']} / "
          f"美国住宅 {stats['us_residential_est']} / ProxyIP {len(proxy_live)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
