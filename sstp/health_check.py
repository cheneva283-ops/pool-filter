#!/usr/bin/env python3
"""pool-filter 池子健康报警：每小时检查线上 data.json 是否还新鲜。

判定（任一命中即发 Telegram 报警）：
- 拉取 data.json 失败（网络错误、HTTP 非 200、JSON 损坏）；
- generated_at 缺失或无法解析；
- 池龄超过阈值（默认 4 小时，可用 HEALTH_MAX_AGE_H 覆盖）。

健康时只打印一行日志，不发消息，避免刷屏。
TG_BOT_TOKEN / TG_CHAT_ID 任一缺失时跳过报警（exit 0），
没配 Secrets 的 fork 不会让 workflow 变红；报警发送失败同样 exit 0。
本地调试：HEALTH_DRY_RUN=1 只打印报警内容不发送；
DATA_URL 可覆盖检查地址（fork 自建时指向自己的 Pages）。
纯标准库，Python 3.10+。
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DEFAULT_URL = "https://cheneva283-ops.github.io/pool-filter/data.json"
CST = timezone(timedelta(hours=8), name="CST")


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
        return dt.astimezone(timezone.utc)
    return None


def fetch_payload(url):
    # 加时间戳绕过 Pages/CDN 缓存，拿到的是不是最新一轮要算准
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(
        f"{url}{sep}t={int(time.time())}",
        headers={"User-Agent": "pool-filter-health-check",
                 "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def check(url, max_age_h):
    """返回 (是否健康, 报警文本或健康日志)。"""
    now = datetime.now(timezone.utc)
    now_cst = now.astimezone(CST).strftime("%Y-%m-%d %H:%M:%S CST")
    try:
        payload = fetch_payload(url)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return False, "\n".join([
            "🚨 pool-filter 池子健康报警",
            "━━━━━━━━━━━━━━━━━━",
            "❌ 拉取 data.json 失败，池子状态未知",
            f"🔗 {url}",
            f"🧾 错误：{e}",
            f"🕐 检查时间：{now_cst}",
            "ℹ️ 可能是 GitHub Pages 故障或筛选 workflow 长时间未发布，请检查 Actions 运行记录。",
        ])
    gen = parse_generated_at(payload.get("generated_at", ""))
    if gen is None:
        return False, "\n".join([
            "🚨 pool-filter 池子健康报警",
            "━━━━━━━━━━━━━━━━━━",
            "❌ data.json 缺少可解析的 generated_at",
            f"🔗 {url}",
            f"🧾 generated_at：{payload.get('generated_at')!r}",
            f"🕐 检查时间：{now_cst}",
        ])
    age_h = (now - gen).total_seconds() / 3600
    gen_cst = gen.astimezone(CST).strftime("%Y-%m-%d %H:%M:%S CST")
    if age_h > max_age_h:
        stats = payload.get("stats") or {}
        return False, "\n".join([
            "🚨 pool-filter 池子健康报警",
            "━━━━━━━━━━━━━━━━━━",
            f"⚠️ 池子已 {age_h:.1f} 小时未刷新（阈值 {max_age_h:g} 小时）",
            f"🕐 上次刷新：{gen_cst}",
            f"🕐 检查时间：{now_cst}",
            f"📦 上轮可用：{stats.get('success', '未知')} 个"
            f"（住宅 {stats.get('residential_est', '未知')} / "
            f"机房 {stats.get('datacenter_est', '未知')}）",
            "ℹ️ 定时筛选可能被 GitHub 延迟/丢弃，或 workflow 出错，请检查 Actions 运行记录；节点失效会越来越多。",
        ])
    return True, (f"health_check: 池子健康，池龄 {age_h:.2f}h"
                  f"（上次刷新 {gen_cst}，阈值 {max_age_h:g}h），不报警")


def send_telegram(token, chat_id, text):
    body = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        print(f"health_check: Telegram 报警发送失败：{e}")
        return False
    if result.get("ok"):
        print("health_check: Telegram 报警发送成功")
        return True
    print(f"health_check: Telegram 返回失败：{result.get('description', result)}")
    return False


def main():
    url = (os.environ.get("DATA_URL") or DEFAULT_URL).strip()
    try:
        max_age_h = float(os.environ.get("HEALTH_MAX_AGE_H") or 4)
    except ValueError:
        max_age_h = 4.0
    healthy, message = check(url, max_age_h)
    if healthy:
        print(message)
        return 0
    if os.environ.get("HEALTH_DRY_RUN") == "1":
        print(message)
        return 0
    token = (os.environ.get("TG_BOT_TOKEN") or "").strip()
    chat_id = (os.environ.get("TG_CHAT_ID") or "").strip()
    if not token or not chat_id:
        missing = [name for name, val in
                   (("TG_BOT_TOKEN", token), ("TG_CHAT_ID", chat_id)) if not val]
        print(f"health_check: 未配置 {' / '.join(missing)}，跳过报警。报警内容：")
        print(message)
        return 0
    send_telegram(token, chat_id, message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
