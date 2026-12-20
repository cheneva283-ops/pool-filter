#!/usr/bin/env python3
"""SSTP 节点池筛选器（原创实现，纯标准库，Windows/Linux 均可运行）。

流程：公开候选源 -> 解析/去重/排序 -> 本地 checker 实测 ->
成功节点二次复测（两次都成功才保留，延迟取平均）->
ip-api 批量复核出口 IP 住宅属性 -> 导出节点池。
候选端口取 OpenVPN 配置里的 TCP remote 端口（SoftEther 同机监听，
SSTP 常同端口或 443），再加 443 作为备选，全部由 checker 实测过滤，
测不过的不会导出。
"""
import base64
import concurrent.futures as cf
import csv
import io
import ipaddress
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SOURCES = [
    "https://www.vpngate.net/api/iphone/",
    "https://cdn.jsdelivr.net/gh/GeorgeXie2333/vpngate-list-mirror@latest/data/vpngate.csv",
    "https://fastly.jsdelivr.net/gh/GeorgeXie2333/vpngate-list-mirror@latest/data/vpngate.csv",
]
CHECKER = os.environ.get("CHECKER", "http://127.0.0.1:8787/check?sstp=vpn:vpn@")
TIMEOUT = int(os.environ.get("CHECK_TIMEOUT", "15"))
WORKERS = int(os.environ.get("CONCURRENCY", "20"))
LATENCY_CAP = int(os.environ.get("LATENCY_CAP_MS", "4000"))
US_LATENCY_CAP = int(os.environ.get("US_LATENCY_CAP_MS", "6000"))
PER_COUNTRY = int(os.environ.get("MAX_PER_COUNTRY", "20"))
OUT = Path(os.environ.get("OUT_DIR", "public"))
# 二次复测 / ip-api 住宅复核默认开启，设为 0 可关（排障用）
RETEST = os.environ.get("RETEST", "1") != "0"
IP_API_RECHECK = os.environ.get("IP_API_RECHECK", "1") != "0"
IP_API_BATCH = ("http://ip-api.com/batch"
                "?fields=status,query,as,org,isp,hosting,proxy,countryCode,city")

ENTRIES = [
    "www.shopify.com:443", "cdn.664667.xyz:443", "www.visa.com.sg:443",
    "cf.877774.xyz:443", "cdns.doon.eu.org:443", "openai.com:443",
    "www.nexusmods.com:443", "cf.090227.xyz:443", "cloudflare.182682.xyz:443",
    "icook.tw:8443", "ip.sb:8443", "mfa.gov.ua:443", "saas.sin.fan:8443",
    "store.ubi.com:443", "cf.0sm.com:443",
]
COUNTRY_CN = {"JP": "日本", "KR": "韩国", "US": "美国", "TW": "台湾", "HK": "香港",
              "TH": "泰国", "VN": "越南", "RU": "俄罗斯", "CA": "加拿大",
              "GB": "英国", "IT": "意大利", "MX": "墨西哥", "RO": "罗马尼亚",
              "HR": "克罗地亚", "SA": "沙特", "NO": "挪威", "ID": "印尼"}
DC_HINTS = re.compile(r"amazon|google|microsoft|azure|ovh|hetzner|digitalocean|"
                      r"linode|vultr|oracle|alibaba|tencent|cloud|hosting|"
                      r"datacenter|data center", re.I)
REMOTE_RE = re.compile(r"^remote\s+(\S+)\s+(\d+)", re.M)


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "sstp-pool/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def post_json(url, payload, timeout=30):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"User-Agent": "sstp-pool/1.0",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def num(v, cast=float):
    try:
        return cast(str(v).strip())
    except (ValueError, AttributeError):
        return None


def parse_csv(text):
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("*")]
    if len(lines) < 2:
        return []
    header = lines[0].lstrip("#").split(",")
    out = []
    for rec in csv.DictReader(io.StringIO("\n".join(lines[1:])), fieldnames=header):
        host = (rec.get("HostName") or "").strip()
        if not host:
            continue
        fqdn = host if "." in host else f"{host}.opengw.net"
        ports = []
        b64 = (rec.get("OpenVPN_ConfigData_Base64") or "").strip()
        if b64:
            try:
                cfg = base64.b64decode(b64).decode("utf-8", "replace")
                m = REMOTE_RE.search(cfg)
                if m and "proto tcp" in cfg:
                    ports.append(int(m.group(2)))
            except Exception:
                pass
        if 443 not in ports:
            ports.append(443)
        for port in ports:
            out.append({
                "host": fqdn, "port": port,
                "country": (rec.get("CountryShort") or "??").strip().upper(),
                "score": num(rec.get("Score")) or 0,
                "ping": num(rec.get("Ping")),
                "sessions": num(rec.get("NumVpnSessions"), int),
            })
    return out


def collect():
    seen, out = set(), []
    for url in SOURCES:
        try:
            cands = parse_csv(fetch(url))
            print(f"source ok: {url} -> {len(cands)}")
        except Exception as e:
            print(f"[warn] source failed {url}: {e}", file=sys.stderr)
            continue
        for c in cands:
            key = (c["host"], c["port"])
            if key not in seen:
                seen.add(key)
                out.append(c)
    out.sort(key=lambda c: (-c["score"],
                            c["sessions"] if c["sessions"] is not None else 10**9,
                            c["ping"] if c["ping"] is not None else 10**9))
    return out


def check_one(c):
    url = CHECKER + urllib.parse.quote(f"{c['host']}:{c['port']}", safe=":.")
    try:
        data = json.loads(fetch(url, timeout=TIMEOUT + 5))
    except Exception as e:
        return {**c, "ok": False, "error": str(e)[:120]}
    if not (data.get("success") or data.get("ok")):
        return {**c, "ok": False, "error": str(data.get("error", ""))[:120]}
    # checker 出口信息在嵌套 exit 对象里（ip/org/is_datacenter 等），
    # 旧版/其他 checker 可能平铺在顶层；两者兼容，嵌套优先。
    exit_info = data.get("exit") if isinstance(data.get("exit"), dict) else {}

    def pick(*keys):
        for src in (exit_info, data):
            for k in keys:
                if src.get(k) not in (None, ""):
                    return src[k]
        return None

    org = str(pick("org", "isp", "as", "asn_org") or "")
    is_dc = bool(pick("is_datacenter", "hosting", "is_hosting")) \
        or bool(DC_HINTS.search(org))
    return {**c, "ok": True,
            "exit_ip": pick("ip", "exit_ip", "query"),
            "exit_country": str(pick("country_code", "countryCode", "country")
                                or c["country"]).upper(),
            "city": pick("city"), "org": org,
            "asn": pick("asn", "as"),
            "latency_ms": num(data.get("responseTime") or data.get("latency_ms")
                              or data.get("latency")
                              or exit_info.get("responseTime")),
            "residential": not is_dc,
            "residential_source": "checker", "checks": 1}


def retest(results):
    """成功节点二次复测：两次都成功才保留，延迟取两次平均。

    返回 (合并后结果列表, 复测失败数)。关闭复测时原样返回。
    """
    first_ok = [r for r in results if r["ok"]]
    if not RETEST or not first_ok:
        return results, 0
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        second = list(ex.map(check_one, first_ok))
    merged, failed = [], 0
    for a, b in zip(first_ok, second):
        if not b["ok"]:
            failed += 1
            merged.append({**a, "ok": False, "checks": 2,
                           "error": f"retest_failed: {b.get('error', '')}"[:120]})
            continue
        lats = [x for x in (a.get("latency_ms"), b.get("latency_ms"))
                if x is not None]
        merged.append({**a, **{k: b.get(k) for k in
                                ("exit_ip", "exit_country", "city", "org", "asn")
                                if b.get(k)},
                       "ok": True, "checks": 2,
                       "latency_ms": round(sum(lats) / len(lats)) if lats else None,
                       "latency_ms_first": a.get("latency_ms"),
                       "latency_ms_second": b.get("latency_ms"),
                       # 任一次判机房即按机房，宁严勿松
                       "residential": bool(a["residential"] and b["residential"])})
    print(f"retest: {len(first_ok)} -> {len(first_ok) - failed} "
          f"(failed {failed})")
    return merged, failed


def ip_api_lookup(ips):
    """ip-api 批量查询（每批 100），失败降级为空 dict，不编造数据。"""
    info = {}
    uniq = sorted(set(ips))
    for i in range(0, len(uniq), 100):
        chunk = uniq[i:i + 100]
        try:
            rows = post_json(IP_API_BATCH, [{"query": ip} for ip in chunk])
        except Exception as e:
            print(f"[warn] ip-api lookup failed, keep checker verdict: {e}",
                  file=sys.stderr)
            break
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("status") == "success" \
                    and row.get("query"):
                info[row["query"]] = row
    return info


def ip_api_recheck(live):
    """用 ip-api 复核出口 IP 住宅属性，就地更新 live 中每个节点。

    hosting/proxy 为真或运营商命中机房关键词 -> 降级为机房；
    复核干净 -> 住宅。无 exit_ip / 查询失败 -> 保留 checker 原判断，
    并在 residential_source 标注来源。返回统计 dict。
    """
    stats = {"ip_api_checked": 0, "ip_api_downgraded": 0,
             "ip_api_no_exit_ip": 0}
    if not IP_API_RECHECK:
        return stats
    ips = []
    for r in live:
        ip = str(r.get("exit_ip") or "").strip()
        try:
            valid = ipaddress.ip_address(ip).is_global
        except ValueError:
            valid = False
        if valid:
            ips.append(ip)
        else:
            stats["ip_api_no_exit_ip"] += 1
            r["residential_source"] = "checker-no-exit-ip"
    info = ip_api_lookup(ips) if ips else {}
    for r in live:
        ip = str(r.get("exit_ip") or "").strip()
        row = info.get(ip)
        if not row:
            if r.get("residential_source") == "checker":
                r["residential_source"] = "checker-ip-api-unavailable"
            continue
        stats["ip_api_checked"] += 1
        org = " ".join(str(row.get(k, "")) for k in ("as", "org", "isp")).strip()
        r["ip_api_hosting"] = bool(row.get("hosting"))
        r["ip_api_proxy"] = bool(row.get("proxy"))
        r["ip_api_org"] = org
        is_dc = r["ip_api_hosting"] or r["ip_api_proxy"] \
            or bool(DC_HINTS.search(org))
        if is_dc and r["residential"]:
            stats["ip_api_downgraded"] += 1
        r["residential"] = not is_dc
        r["residential_source"] = "ip-api"
        if org and not r.get("org"):
            r["org"] = org
        if row.get("city") and not r.get("city"):
            r["city"] = row["city"]
    print(f"ip-api recheck: {stats}")
    return stats


def export(results):
    live = [r for r in results if r["ok"]]
    # 同一 host 只留延迟最低的一个端口
    best = {}
    for r in live:
        cur = best.get(r["host"])
        if cur is None or (r["latency_ms"] or 10**9) < (cur["latency_ms"] or 10**9):
            best[r["host"]] = r
    live = sorted(best.values(),
                  key=lambda r: (not r["residential"], r["latency_ms"] or 10**9))
    per_country, chosen = Counter(), []
    for r in live:
        cap = US_LATENCY_CAP if r["country"] == "US" else LATENCY_CAP
        if r["latency_ms"] is not None and r["latency_ms"] > cap:
            continue
        if per_country[r["country"]] >= PER_COUNTRY:
            continue
        per_country[r["country"]] += 1
        chosen.append(r)
    if not chosen and live:
        chosen = live[:10]
    counters, lines = defaultdict(int), []
    for i, r in enumerate(chosen):
        counters[r["country"]] += 1
        name = COUNTRY_CN.get(r["country"], r["country"])
        kind = "住宅" if r["residential"] else "机房"
        for j in range(3 if r["residential"] else 1):
            entry = ENTRIES[(i * 3 + j) % len(ENTRIES)]
            lines.append(f"{entry}#{name}-{kind}-{counters[r['country']]:02d}-线{j+1}"
                         f"$sstp://vpn:vpn@{r['host']}:{r['port']}")
    return live, chosen, lines


def main():
    started = time.time()
    cands = collect()
    print(f"candidates: {len(cands)}")
    if not cands:
        print("[fail] no candidates", file=sys.stderr)
        return 2
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        results = list(ex.map(check_one, cands))
    first_success = sum(1 for r in results if r["ok"])
    print(f"first check success: {first_success}")
    results, retest_failed = retest(results)
    ip_stats = ip_api_recheck([r for r in results if r["ok"]])
    live, chosen, lines = export(results)
    if not live:
        print("[fail] zero live nodes; keeping previous publish", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "nodes.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    stats = {"checked": len(cands), "first_success": first_success,
             "retest_failed": retest_failed, "success": len(live),
             "residential_est": sum(1 for r in live if r["residential"]),
             "datacenter_est": sum(1 for r in live if not r["residential"]),
             "countries": len({r["country"] for r in live}),
             "exported_nodes": len(lines), **ip_stats,
             "duration_s": round(time.time() - started, 1)}
    payload = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
               "stats": stats,
               "nodes": [{k: r.get(k) for k in ("host", "port", "country", "exit_ip",
                                                "city", "org", "asn", "latency_ms",
                                                "residential", "residential_source",
                                                "checks", "score")} for r in chosen]}
    (OUT / "data.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
    us = sum(1 for r in live if r["country"] == "US" and r["residential"])
    print(f"done: {stats} US_residential={us}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
