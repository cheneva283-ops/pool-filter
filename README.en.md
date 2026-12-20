# unified-pool: Screener + Node Pool in One

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> Use with caution. This tool screens free volunteer nodes; stability and purity are not guaranteed, and it cannot fully replace a paid proxy service or a self-hosted line. Do not rely on this pool for important accounts — nodes may die at any time, so refresh before use.

📡 Telegram monitoring group: https://t.me/pool_filter_watch

🌐 状态页 / Status: https://cheneva283-ops.github.io/pool-filter/ —— a broadcast after every refresh (success / residential / datacenter / US node counts, etc.); join to watch the pool status in real time.

## Quick start in three steps

1. **Install Python 3.10+**: on Windows, download it from [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH*); Linux usually ships with it, otherwise `sudo apt install python3`.
2. **Run with one click**: on Windows, open the `windows/` folder and double-click `run.bat`; on Linux, open the `linux/` folder and run `./run.sh`. No code changes needed.
3. **See the results**: open `output/` in the same folder — import `mihomo.yaml` into Mihomo/Clash, double-click `index.html` for the status page, and `proxyip.txt` holds the screened ProxyIPs.

To tweak parameters (nodes per country, concurrency, etc.), just edit the numbers in `config.json`.

## What is this

One repository does it all: fetch → test → screen → publish:

| Layer | What it does |
|---|---|
| Fetch | VPN Gate official relay list (parses OpenVPN configs, TCP only) + public ProxyIP candidates (resolves DNS records of `ProxyIP.US.CMLiussss.net` and `proxyip.leilaomi.cc.cd`; a failing source is skipped automatically) |
| Test | Concurrent TCP connectivity and latency measurement |
| Screen | ip-api batch lookup of ASN / hosting / proxy flags to estimate residential status; composite score = residential 40 + latency 30 + source score 20 + sessions 10 (US +5); per-country export cap |
| Publish | `mihomo.yaml` (OpenVPN landing group 🏠 Residential Landing), `proxyip.txt`, `stats.json`, `index.html` status page |

## Directory structure

```
unified/
├── pool.py            # core code (single source file, pure standard library)
├── config.json        # config (just edit the numbers)
├── windows/           # Windows build: pool.py copy + run.bat + 使用说明.txt
├── linux/             # Linux build: pool.py copy + run.sh + 使用说明.txt
└── .github/workflows/pool.yml   # scheduled refresh (timing not guaranteed, see below), publishes to gh-pages/unified/
```

The `pool.py` files in `windows/` and `linux/` are copies of the core code in the root, so a whole folder can be copied and used as-is.
When changing code, edit the root `pool.py` and then sync both copies (keep all three identical).

## Running on both platforms

- **Windows**: install Python 3.10+ (tick PATH) → double-click `windows/run.bat` → check `windows/output/`.
- **Linux**: `cd linux && ./run.sh` (first time, if needed, `chmod +x run.sh`) → check `linux/output/`.
- Or run `python pool.py` / `python3 pool.py` directly in the root; output goes to `output/`.
- Environment variables override config, e.g. `MAX_PER_COUNTRY=10 python3 pool.py` (on Windows, `set MAX_PER_COUNTRY=10` first, then run).

## GitHub Actions auto-refresh

`.github/workflows/pool.yml` runs on a cron every 3 hours (minute 41 UTC, i.e. :41 every 3 hours Beijing time) and can also be triggered manually. Note: GitHub Actions schedule is officially best-effort — under high load it may be delayed (observed 1–3 hours late) or dropped entirely; neither punctuality nor every run landing is guaranteed. If refresh timeliness matters, self-host it or trigger the workflow with an external timer.
Artifacts are published to the `unified/` subdirectory of the `gh-pages` branch (`keep_files: true`),
without overwriting the SSTP pool and ovpn pool files on the same branch. Prerequisite: the repository's Pages source is the `gh-pages` branch.
After publishing, the status page URL looks like `https://<user>.github.io/<repo>/unified/`.

## Limitations (up front)

- **Residential is an estimate**: judged by ASN ownership and hosting/proxy flags; native, clean, or low-risk status is not guaranteed.
- **Nodes die easily**: VPN Gate relays are volunteers and can go offline anytime; refresh before use. GitHub scheduled refresh is not guaranteed on time (see above), so the pool may be older than expected.
- **ProxyIP only works for Cloudflare-hosted targets**: if the target site is not behind CF, traffic will not exit via ProxyIP; public candidates are mostly datacenter ranges, so the residential estimate is for reference only.
- **VPN Gate logging policy**: they officially keep connection logs for months; do not use this for banking, important accounts, or other sensitive scenarios.
- **Client requirements**: OpenVPN landing needs a recent Mihomo core (with openvpn outbound support), TCP / IPv4 only; Shadowrocket/FlClash do not support this landing method.
- If fetching or testing fails entirely, the program exits with code 2 and does not overwrite old artifacts, so a good pool is never flushed into an empty one.
