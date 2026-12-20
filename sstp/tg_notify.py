#!/usr/bin/env python3
"""pool-filter Telegram 播报：读 public/data.json，生成专业长日志并发送。

用法（GitHub Actions workflow 最后一步）：
    env:
      TG_BOT_TOKEN / TG_CHAT_ID 从仓库 Secrets 注入
    run: python sstp/tg_notify.py

设计原则：
- 纯标准库，Windows / Linux 通用，Python 3.10+。
- TG_BOT_TOKEN / TG_CHAT_ID 任一缺失 → 打印跳过原因，exit 0，
  没配 Secrets 的 fork 也不会让 workflow 变红。
- 发送失败（网络、token 无效、群 ID 错误等）只打印警告，exit 0，
  播报永远不拖垮筛选本身。
- 本地调试：TG_NOTIFY_DRY_RUN=1 python tg_notify.py，只打印消息不发送。
- data.json 路径可用第一个命令行参数或环境变量 DATA_JSON 覆盖，
  默认依次找 public/data.json、data.json。
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

CST = timezone(timedelta(hours=8), name="CST")

COUNTRY_CN = {
    "US": "美国", "JP": "日本", "KR": "韩国", "CA": "加拿大",
    "HK": "香港", "TW": "台湾", "SG": "新加坡", "GB": "英国",
    "DE": "德国", "FR": "法国", "NL": "荷兰", "AU": "澳大利亚",
    "RU": "俄罗斯", "TH": "泰国", "VN": "越南", "ID": "印度尼西亚",
    "MY": "马来西亚", "PH": "菲律宾", "IN": "印度", "BR": "巴西",
    "MX": "墨西哥", "NO": "挪威", "SE": "瑞典", "FI": "芬兰",
    "PL": "波兰", "RO": "罗马尼亚", "HR": "克罗地亚", "IT": "意大利",
    "ES": "西班牙", "CH": "瑞士", "AT": "奥地利", "CZ": "捷克",
    "TR": "土耳其", "UA": "乌克兰", "AR": "阿根廷", "CL": "智利",
    "ZA": "南非", "NZ": "新西兰", "IE": "爱尔兰", "DK": "丹麦",
}


def find_data_json():
    candidates = []
    if len(sys.argv) > 1:
        candidates.append(Path(sys.argv[1]))
    if os.environ.get("DATA_JSON"):
        candidates.append(Path(os.environ["DATA_JSON"]))
    candidates += [Path("public/data.json"), Path("data.json"),
                   Path(__file__).resolve().parent.parent / "public" / "data.json"]
    for p in candidates:
        if p.is_file():
            return p
    return None


def parse_generated_at(raw):
    raw = (raw or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%dT%H:%M:%SZ",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return (dt.astimezone(CST).strftime("%Y-%m-%d %H:%M:%S CST"),
                dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"))
    return raw or "未知", raw or "未知"


def country_label(code):
    name = COUNTRY_CN.get(code)
    return f"{name}({code})" if name else code


def dist_text(nodes):
    counter = Counter((n.get("country") or "??").upper() for n in nodes)
    if not counter:
        return "无"
    return " · ".join(f"{country_label(c)}×{n}" for c, n in counter.most_common())


def build_message(payload):
    stats = payload.get("stats") or {}
    nodes = payload.get("nodes") or []
    checked = stats.get("checked", 0)
    first_success = stats.get("first_success")
    retest_failed = stats.get("retest_failed")
    success = stats.get("success", len(nodes))
    residential = stats.get("residential_est",
                            sum(1 for n in nodes if n.get("residential")))
    datacenter = stats.get("datacenter_est",
                           sum(1 for n in nodes if not n.get("residential")))
    exported = stats.get("exported_nodes", 0)
    duration = stats.get("duration_s")
    rate = f"{success / checked:.1%}" if checked else "—"
    us_nodes = [n for n in nodes if (n.get("country") or "").upper() == "US"]
    us_residential = sum(1 for n in us_nodes if n.get("residential"))
    residential_nodes = [n for n in nodes if n.get("residential")]
    cst_time, utc_time = parse_generated_at(payload.get("generated_at", ""))

    lines = [
        "📡 pool-filter 节点池刷新报告",
        "━━━━━━━━━━━━━━━━━━",
        f"🕐 刷新时间：{cst_time}",
        f"　　（{utc_time}）",
    ]
    if duration is not None:
        lines.append(f"⏱ 本轮耗时：{duration:.0f} 秒")
    lines += ["", "【筛选流程】", f"🔍 候选检测：{checked} 个"]
    if first_success is not None:
        lines.append(f"✅ 首测成功：{first_success} 个")
    if retest_failed is not None:
        lines.append(f"🔁 二次复测淘汰：{retest_failed} 个（不稳节点）")
    lines += [
        f"🎯 最终可用：{success} 个（成功率 {rate}）",
        f"📦 导出订阅行：{exported} 行",
        "",
        "【节点构成】",
        f"🏠 住宅 IP：{residential} 个",
        f"🏢 机房 IP：{datacenter} 个",
        f"🇺🇸 美国节点：{len(us_nodes)} 个（其中住宅 {us_residential} 个）",
        f"🌍 覆盖国家：{stats.get('countries', len({n.get('country') for n in nodes}))} 个",
        "",
        "【ip-api 住宅复核】",
        f"🔎 已复核：{stats.get('ip_api_checked', 0)} 个",
        f"⬇️ 降级为机房：{stats.get('ip_api_downgraded', 0)} 个",
        f"❓ 无出口 IP 未复核：{stats.get('ip_api_no_exit_ip', 0)} 个",
        "",
        "【国家分布 · 全部可用】",
        dist_text(nodes),
        "",
        "【国家分布 · 仅住宅】",
        dist_text(residential_nodes),
    ]
    ranked = sorted(
        (n for n in residential_nodes if n.get("latency_ms") is not None),
        key=lambda n: n["latency_ms"])[:3]
    if ranked:
        lines += ["", "【住宅延迟 TOP3】"]
        for i, n in enumerate(ranked, 1):
            where = country_label((n.get("country") or "??").upper())
            detail = " ".join(x for x in (n.get("city") or "", n.get("org") or "") if x)
            lines.append(f"{i}. {where} {detail} — {n['latency_ms']:.0f}ms".replace("  ", " "))
    lines += ["", "━━━━━━━━━━━━━━━━━━"]
    if us_residential == 0:
        lines.append("⚠️ 本轮无美国住宅节点（美国志愿者稀少，属常态），可先用其他地区住宅或官方优选线。")
    else:
        lines.append(f"🎉 本轮有 {us_residential} 个美国住宅节点，刷新订阅即可使用。")
    lines.append("ℹ️ 免费志愿者节点，稳定性不保证，用前请刷新订阅。")
    return "\n".join(lines)


def send_telegram(token, chat_id, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        print(f"tg_notify: Telegram 发送失败（不影响筛选结果）：{e}")
        return False
    if result.get("ok"):
        print("tg_notify: Telegram 播报发送成功")
        return True
    print(f"tg_notify: Telegram 返回失败：{result.get('description', result)}")
    return False


def main():
    token = (os.environ.get("TG_BOT_TOKEN") or "").strip()
    chat_id = (os.environ.get("TG_CHAT_ID") or "").strip()
    dry_run = os.environ.get("TG_NOTIFY_DRY_RUN") == "1"
    if not dry_run and (not token or not chat_id):
        missing = [name for name, val in
                   (("TG_BOT_TOKEN", token), ("TG_CHAT_ID", chat_id)) if not val]
        print(f"tg_notify: 未配置 {' / '.join(missing)}，跳过播报")
        return 0
    path = find_data_json()
    if path is None:
        print("tg_notify: 找不到 data.json，跳过播报")
        return 0
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"tg_notify: data.json 读取失败（{e}），跳过播报")
        return 0
    message = build_message(payload)
    if dry_run:
        print(message)
        return 0
    send_telegram(token, chat_id, message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
