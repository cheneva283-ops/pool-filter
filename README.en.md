# pool-filter: Screener + Node Pool in One

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> Use with caution. This tool screens free volunteer nodes; stability and purity are not guaranteed, and it cannot fully replace a paid proxy service or a self-hosted line. Do not rely on this pool for important accounts — nodes may die at any time, so refresh before use.

📡 Telegram monitoring group: https://t.me/pool_filter_watch — a broadcast after every refresh (success / residential / datacenter / US node counts, etc.); join to watch the pool status in real time.

🌐 Status page: https://cheneva283-ops.github.io/pool-filter/ — view current pool status, country distribution, and the residential node list in your browser.

## Quick start: pick one of two ways

> [!IMPORTANT]
> Note: `nodes.txt` is raw node lines, not a subscription you can add straight into a proxy client. It first has to go through your own subscription aggregation/conversion (e.g. an edgetunnel custom subscription) to become a client subscription. Adding `nodes.txt` directly to Shadowrocket or similar clients does nothing.

### Option 1: Self-host (recommended, auto-refreshing)

1. **Fork this repository** to your own GitHub account.
2. **Enable Actions**: in your fork, open the Actions tab, enable the workflow, and manually Run `SSTP Pool` once (the first run creates the `gh-pages` branch).
3. **Enable Pages**: Settings → Pages, set the source to the root of the `gh-pages` branch. Your status page is then `https://<user>.github.io/pool-filter/`, and the raw node lines are `nodes.txt` in the same directory — feed that into your own aggregation/conversion tool to generate a subscription, add that to your client, and prefer nodes marked residential. It then refreshes roughly every 3 hours (GitHub scheduling may be delayed, see below).

### Option 2: Download the Release zip and run locally

Windows users: download `pool-filter-windows.zip` from [Releases](https://github.com/cheneva283-ops/pool-filter/releases), unzip it and double-click `pool-filter.exe` — **no Python or runtime needed**. The exe is 64-bit for Windows 10/11 64-bit; Windows 7 and 32-bit systems are not supported. Linux has a UI build: download `pool-filter-linux-ui.tar.gz`, extract and run `./pool-filter` (64-bit x86_64, graphical desktop required, Ubuntu 22.04+ or similar; `chmod +x pool-filter` if needed). The Linux terminal build remains available: download `node-pool-linux.zip`, install Python 3.10+, run `./run.sh`, check `output/`.

To tweak parameters (nodes per country, concurrency, etc.), just edit the numbers in `config.json`.

## What is this

One repository does it all: fetch → test → screen → publish:

| Part | What it does |
|---|---|
| SSTP main pool `sstp/sstp_pool.py` | Fetches VPN Gate candidates, real-dials them via the checker (connectivity/latency/exit), second-pass retest + ip-api residential recheck, exports `nodes.txt` / `data.json` |
| All-in-one screener `pool.py` | VPN Gate OpenVPN (TCP) + public ProxyIP candidates, TCP testing + ip-api residential estimate, exports `mihomo.yaml`, `proxyip.txt`, `stats.json`, local `index.html` |
| OpenVPN pool `ovpn/ovpn_pool.py` | OpenVPN residential pool screener code (included in the repo; the scheduled workflow does not currently run it) |
| Telegram broadcast `sstp/tg_notify.py` | Sends a detailed log to the monitoring group after each refresh (requires your own Secrets, see below) |

## Directory structure

```
pool-filter/
├── pool.py            # all-in-one screener core (pure standard library, Windows/Linux)
├── config.json        # config (just edit the numbers)
├── LICENSE            # MIT
├── README.md / README.en.md / README.ja.md / README.ko.md / README.ru.md
├── sstp/
│   ├── sstp_pool.py   # SSTP main pool screener (runs on schedule)
│   ├── tg_notify.py   # Telegram broadcast
│   └── README.md
├── ovpn/
│   └── ovpn_pool.py   # OpenVPN residential pool screener code
└── .github/workflows/sstp-pool.yml   # scheduled refresh, publishes to gh-pages root
```

Note: the 27.1.2 Windows zip contains only `pool-filter.exe` (single-file build, no runtime needed); `exe/` in the repo holds its source and packaging config.

## Running on both platforms

- **Windows (exe, recommended)**: download and unzip `pool-filter-windows.zip` from Releases → double-click `pool-filter.exe`; no Python/runtime needed. Windows 10/11 64-bit; Windows 7 and 32-bit are not supported.
- **Linux UI**: download `pool-filter-linux-ui.tar.gz` → extract → `./pool-filter` (x86_64 graphical desktop).
- **Linux terminal**: download `node-pool-linux.zip` → Python 3.10+ → `./run.sh` → `output/`.
- Or clone the repository and run `python pool.py` / `python3 pool.py` in the root; output goes to `output/`.
- Environment variables override config, e.g. `MAX_PER_COUNTRY=10 python3 pool.py` (on Windows, `set MAX_PER_COUNTRY=10` first, then run).

## GitHub Actions auto-refresh

`.github/workflows/sstp-pool.yml` runs the SSTP main pool screener on a schedule: three staggered UTC crons `17 */3 * * *`, `47 */3 * * *`, and `7 1/3 * * *` (roughly one round every 3 hours), and can also be triggered manually; scheduled rounds skip automatically if the pool is less than 2 hours old, avoiding redundant runs. Note: GitHub Actions schedule is officially best-effort — under high load it may be delayed (observed 1–3 hours late) or dropped entirely; neither punctuality nor every run landing is guaranteed. If refresh timeliness matters, self-host it or trigger the workflow with an external timer.

Artifacts are published to the root of the `gh-pages` branch (`keep_files: true`): `nodes.txt` (raw node lines for aggregation/conversion, not a client subscription), `data.json` (data), `index.html` (status page). Prerequisite: the repository's Pages source is the `gh-pages` branch. For your own fork, replace `<user>` with your username: `https://<user>.github.io/pool-filter/nodes.txt` — feed it into your own aggregation/conversion tool to generate a subscription; do not add it directly to a client.

Optional Telegram broadcast: store `TG_BOT_TOKEN` and `TG_CHAT_ID` in repository Settings → Secrets yourself (never send them to anyone), and each refresh will be broadcast to your group automatically.

## Limitations (up front)

- **Residential is an estimate**: judged by ASN ownership and hosting/proxy flags; native, clean, or low-risk status is not guaranteed.
- **Nodes die easily**: VPN Gate relays are volunteers and can go offline anytime; refresh before use. GitHub scheduled refresh is not guaranteed on time (see above), so the pool may be older than expected, and US nodes are especially scarce and may be zero.
- **ProxyIP only works for Cloudflare-hosted targets**: if the target site is not behind CF, traffic will not exit via ProxyIP; public candidates are mostly datacenter ranges, so the residential estimate is for reference only.
- **VPN Gate logging policy**: they officially keep connection logs for months; do not use this for banking, important accounts, or other sensitive scenarios.
- **Client requirements**: OpenVPN landing needs a recent Mihomo core (with openvpn outbound support), TCP / IPv4 only; Shadowrocket/FlClash do not support this landing method.
- If fetching or testing fails entirely, the program exits with code 2 and does not overwrite old artifacts, so a good pool is never flushed into an empty one.

> [!IMPORTANT]
> This is an open-source program with no virus or backdoor. If antivirus or SmartScreen warns, it is a normal false positive for an unsigned new program; ignore it and choose Run anyway. Verify the SHA256 or build from source if unsure.
