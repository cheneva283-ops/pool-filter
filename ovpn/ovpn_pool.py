#!/usr/bin/env python3
"""ovpn-pool: build a Mihomo OpenVPN residential-estimate landing pool.

Original implementation. Data source is the public VPN Gate relay list
(https://www.vpngate.net/api/iphone/). Each relay ships an OpenVPN client
config; we keep TCP relays, probe reachability with a plain TCP connect,
estimate residential vs datacenter from the relay IP's ASN/org, then export
a Mihomo YAML fragment plus a stats file.

Standard library only. Environment knobs:
  CONCURRENCY        parallel probes            (default 40)
  PROBE_TIMEOUT      TCP connect timeout, sec   (default 6)
  MAX_PER_COUNTRY    export cap per country     (default 20)
  DIALER_PROXY       Mihomo dialer-proxy name   (default empty = none)
  OUT_DIR            output directory           (default public/ovpn)
  SKIP_ASN_LOOKUP    "1" to skip ip-api lookup  (default off)
"""
import base64
import concurrent.futures as futures
import csv
import io
import json
import os
import re
import socket
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://www.vpngate.net/api/iphone/"
IP_API_BATCH = "http://ip-api.com/batch?fields=status,query,as,org,isp,hosting,proxy,countryCode,city"
CONCURRENCY = int(os.environ.get("CONCURRENCY", "40"))
PROBE_TIMEOUT = float(os.environ.get("PROBE_TIMEOUT", "6"))
MAX_PER_COUNTRY = int(os.environ.get("MAX_PER_COUNTRY", "20"))
DIALER_PROXY = os.environ.get("DIALER_PROXY", "").strip()
OUT_DIR = Path(os.environ.get("OUT_DIR", "public/ovpn"))
SKIP_ASN = os.environ.get("SKIP_ASN_LOOKUP", "") == "1"

COUNTRY_CN = {
    "JP": "日本", "KR": "韩国", "US": "美国", "TW": "台湾", "HK": "香港",
    "TH": "泰国", "VN": "越南", "RU": "俄罗斯", "CA": "加拿大", "GB": "英国",
    "IT": "意大利", "MX": "墨西哥", "RO": "罗马尼亚", "HR": "克罗地亚",
    "SA": "沙特", "NO": "挪威", "ID": "印尼", "DE": "德国", "FR": "法国",
    "NL": "荷兰", "AU": "澳大利亚", "SG": "新加坡", "IN": "印度",
}
DC_HINTS = re.compile(
    r"amazon|google|microsoft|azure|ovh|hetzner|digitalocean|linode|vultr|"
    r"oracle|alibaba|tencent|cloud|hosting|datacenter|data center|server|"
    r"university|public-vpn",
    re.I,
)
INLINE_TAGS = ("ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2")


def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "ovpn-pool/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_post_json(url, payload, timeout=30):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"User-Agent": "ovpn-pool/1.0", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def to_num(value, cast=float):
    try:
        return cast(str(value).strip())
    except (TypeError, ValueError):
        return None


def parse_relays(csv_text):
    """Parse the VPN Gate CSV. Header names are matched loosely."""
    lines = [ln for ln in csv_text.splitlines() if ln.strip() and not ln.startswith("*")]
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
        relays.append({
            "hostname": host,
            "ip": get("IP"),
            "score": to_num(get("Score")) or 0,
            "ping": to_num(get("Ping")),
            "speed": to_num(get("Speed")),
            "country": (get("CountryShort", "CountryCode") or "??").upper(),
            "country_long": get("CountryLong"),
            "sessions": to_num(get("NumVpnSessions", "NumSessions"), int),
            "operator": get("Operator"),
            "config_b64": cfg_b64,
        })
    return relays


def parse_openvpn_config(b64_text):
    """Decode one relay config; return connection fields or None.

    Only TCP relays are kept (Mihomo's openvpn outbound is TCP oriented in
    this pool). Inline <ca>/<cert>/<key>/<tls-*> blocks are extracted whole.
    """
    try:
        text = base64.b64decode(b64_text, validate=False).decode("utf-8", "replace")
    except Exception:
        return None
    remote_host = remote_port = None
    proto = "tcp"
    cipher = auth = None
    key_direction = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        parts = line.split()
        key = parts[0].lower()
        if key == "remote" and len(parts) >= 2 and remote_host is None:
            remote_host = parts[1]
            if len(parts) >= 3 and parts[2].isdigit():
                remote_port = int(parts[2])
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
    if not remote_host:
        return None
    if not proto.startswith("tcp"):
        return None
    blocks = {}
    for tag in INLINE_TAGS:
        m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.S | re.I)
        if m:
            blocks[tag.replace("-", "_")] = m.group(1).strip()
    if not all(k in blocks for k in ("ca", "cert", "key")):
        return None
    # tls variants are mutually exclusive in Mihomo; prefer the strongest.
    tls = {}
    for name in ("tls_crypt_v2", "tls_crypt", "tls_auth"):
        if name in blocks:
            tls = {name: blocks[name]}
            break
    return {
        "server": remote_host,
        "port": remote_port or 1194,
        "proto": "tcp",
        "cipher": cipher,
        "auth": auth,
        "key_direction": key_direction,
        "ca": blocks["ca"], "cert": blocks["cert"], "key": blocks["key"],
        **tls,
    }


def probe(relay):
    """Plain TCP connect probe; returns (ok, latency_ms)."""
    started = time.monotonic()
    try:
        with socket.create_connection(
            (relay["conn"]["server"], relay["conn"]["port"]), timeout=PROBE_TIMEOUT
        ):
            return True, round((time.monotonic() - started) * 1000)
    except OSError:
        return False, None


def lookup_asn(ips):
    """Batch ip-api lookup. Returns {ip: info}; failures degrade to {}."""
    info = {}
    if SKIP_ASN or not ips:
        return info
    uniq = sorted(set(ips))
    for i in range(0, len(uniq), 100):  # ip-api batch limit
        chunk = uniq[i:i + 100]
        try:
            rows = http_post_json(IP_API_BATCH, [{"query": ip} for ip in chunk])
        except Exception as exc:
            print(f"[warn] asn lookup failed: {exc}", file=sys.stderr)
            break
        for row in rows if isinstance(rows, list) else []:
            if row.get("status") == "success" and row.get("query"):
                info[row["query"]] = row
    return info


def classify(relay, asn_info):
    """Residential estimate: not hosting/proxy flagged and no DC hints."""
    org = " ".join(str(asn_info.get(k, "")) for k in ("as", "org", "isp"))
    if asn_info.get("hosting") or asn_info.get("proxy"):
        return False, org
    if org and DC_HINTS.search(org):
        return False, org
    if relay["hostname"].startswith("public-vpn"):
        return False, org
    return (True if org else None), org  # None = unknown, no ASN data


def rank_key(relay):
    return (
        0 if relay["country"] == "US" else 1,      # US kept first
        -relay["score"],                            # higher score first
        relay["sessions"] if relay["sessions"] is not None else 10 ** 9,
        relay["ping"] if relay["ping"] is not None else 10 ** 9,
    )


def yaml_scalar(value):
    """JSON string syntax is valid YAML flow scalar; reuse it for safety."""
    return json.dumps(str(value), ensure_ascii=False)


def render_yaml(nodes):
    lines = [
        "# ovpn-pool: VPN Gate OpenVPN residential-estimate landing nodes",
        f"# generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S UTC}",
        "proxies:",
    ]
    for node in nodes:
        conn = node["conn"]
        lines.append(f"  - name: {yaml_scalar(node['name'])}")
        lines.append("    type: openvpn")
        lines.append(f"    server: {yaml_scalar(conn['server'])}")
        lines.append(f"    port: {conn['port']}")
        lines.append("    proto: tcp")
        lines.append("    dev: tun")
        if conn.get("cipher"):
            lines.append(f"    cipher: {yaml_scalar(conn['cipher'])}")
            lines.append(f"    data-ciphers: [{yaml_scalar(conn['cipher'])}]")
        if conn.get("auth"):
            lines.append(f"    auth: {yaml_scalar(conn['auth'])}")
        for field in ("ca", "cert", "key", "tls_auth", "tls_crypt", "tls_crypt_v2"):
            if conn.get(field):
                lines.append(f"    {field.replace('_', '-')}: {yaml_scalar(conn[field])}")
        if conn.get("key_direction") is not None:
            lines.append(f"    key-direction: {conn['key_direction']}")
        lines.append("    udp: true")
        lines.append("    ipv6: false")
        lines.append("    handshake-timeout: 30")
        if DIALER_PROXY:
            lines.append(f"    dialer-proxy: {yaml_scalar(DIALER_PROXY)}")
    names = ", ".join(yaml_scalar(n["name"]) for n in nodes)
    lines += [
        "proxy-groups:",
        "  - name: 🏠 住宅落地",
        "    type: select",
        f"    proxies: [{names}]",
        "",
    ]
    return "\n".join(lines)


def main():
    started = time.time()
    try:
        csv_text = http_get(API_URL).decode("utf-8", "replace")
    except Exception as exc:
        print(f"[fail] fetch relay list: {exc}", file=sys.stderr)
        return 2
    relays = parse_relays(csv_text)
    print(f"relays parsed: {len(relays)}")

    candidates = []
    seen = set()
    for relay in relays:
        conn = parse_openvpn_config(relay.pop("config_b64"))
        if conn is None:
            continue
        key = (conn["server"], conn["port"])
        if key in seen:
            continue
        seen.add(key)
        relay["conn"] = conn
        candidates.append(relay)
    print(f"tcp candidates with full config: {len(candidates)}")
    if not candidates:
        print("[fail] no usable TCP candidates; keeping previous publish", file=sys.stderr)
        return 2

    with futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        outcomes = list(pool.map(probe, candidates))
    live = []
    for relay, (ok, latency) in zip(candidates, outcomes):
        if ok:
            relay["probe_ms"] = latency
            live.append(relay)
    print(f"live after tcp probe: {len(live)}")
    if not live:
        print("[fail] zero live relays; keeping previous publish", file=sys.stderr)
        return 2

    asn = lookup_asn([r["ip"] for r in live if r["ip"]])
    for relay in live:
        info = asn.get(relay["ip"], {})
        relay["residential"], relay["org"] = classify(relay, info)
        relay["city"] = info.get("city")

    live.sort(key=rank_key)
    per_country = Counter()
    chosen = []
    for relay in live:
        if per_country[relay["country"]] >= MAX_PER_COUNTRY:
            continue
        per_country[relay["country"]] += 1
        chosen.append(relay)

    counters = Counter()
    for relay in chosen:
        counters[relay["country"]] += 1
        label = COUNTRY_CN.get(relay["country"], relay["country"])
        kind = {True: "住宅", False: "机房", None: "未知"}[relay["residential"]]
        relay["name"] = f"{label}{kind}-{counters[relay['country']]}"

    stats = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "relays_parsed": len(relays),
        "tcp_candidates": len(candidates),
        "live": len(live),
        "residential_est": sum(1 for r in live if r["residential"] is True),
        "datacenter_est": sum(1 for r in live if r["residential"] is False),
        "unknown_est": sum(1 for r in live if r["residential"] is None),
        "us_live": sum(1 for r in live if r["country"] == "US"),
        "us_residential_est": sum(
            1 for r in live if r["country"] == "US" and r["residential"] is True
        ),
        "exported": len(chosen),
        "countries": len({r["country"] for r in live}),
        "duration_s": round(time.time() - started, 1),
        "nodes": [
            {k: r.get(k) for k in ("name", "hostname", "ip", "country", "city",
                                   "org", "score", "sessions", "probe_ms",
                                   "residential")}
            for r in chosen
        ],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "ovpn.yaml").write_text(render_yaml(chosen), encoding="utf-8")
    (OUT_DIR / "ovpn-stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print("done:", {k: v for k, v in stats.items() if k != "nodes"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
