# pool-filter：筛选器 + 节点池一体

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 请谨慎使用。本工具筛选的是免费志愿者节点，稳定性与纯净度都不保证，不能完全替代付费机场或自建线路；重要账号请勿依赖本池，节点随时可能失效，用之前先刷新一遍。

📡 Telegram 监测群：https://t.me/pool_filter_watch —— 每轮刷新自动播报（成功/住宅/机房/美国节点数等），进群即可实时看池子状态。

🌐 状态页：https://cheneva283-ops.github.io/pool-filter/ —— 网页查看当前池子状态、国家分布与住宅节点列表。

## 小白上手：二选一

> [!IMPORTANT]
> 注意：`nodes.txt` 是节点行原料，不是能直接加进代理客户端的订阅；需要先经自己的订阅聚合/转换（例如 edgetunnel 自定义订阅）生成客户端订阅。别把 `nodes.txt` 直接加进 Shadowrocket 等客户端，没用。

### 方式一：自建（推荐，自动刷新）

1. **Fork 本仓库**到自己的 GitHub 账号。
2. **启用 Actions**：进自己仓库的 Actions 页启用 workflow，手动 Run 一次 `SSTP Pool`（首次运行会生成 `gh-pages` 分支）。
3. **开 Pages**：Settings → Pages，Source 选 `gh-pages` 分支根目录。之后你的状态页是 `https://<用户>.github.io/pool-filter/`，节点原料是同目录下的 `nodes.txt`——把它喂给自己的聚合/转换工具生成订阅，再加进客户端，优先选「住宅」节点。之后每 3 小时左右自动刷新（GitHub 定时可能延迟，见下）。

### 方式二：下载 Release zip 本地运行

Windows 用户到 [Releases](https://github.com/cheneva283-ops/pool-filter/releases) 下载 `pool-filter-windows.zip`，解压后直接双击 `pool-filter.exe` 即可，**无需安装 Python 或运行库**。exe 为 64 位程序，适用于 Windows 10/11 64 位；Windows 7 与 32 位系统不支持。Linux 有 UI 版：下载 `pool-filter-linux-ui.tar.gz`，解压后运行 `./pool-filter`（64 位 x86_64，需要图形桌面，Ubuntu 22.04+ 等较新发行版；无权限先 `chmod +x pool-filter`）。Linux 终端版仍可下载 `node-pool-linux.zip`，装 Python 3.10+ 后运行 `./run.sh`，结果看 `output/`。

想改参数（每国节点数、并发等）编辑 `config.json` 的数字即可。

## 这是什么

一个仓库完成「抓取 → 实测 → 筛选 → 发布」：

| 部分 | 做什么 |
|---|---|
| SSTP 主池 `sstp/sstp_pool.py` | 抓 VPN Gate 候选，调用检测器实测连通/延迟/出口，二次复测 + ip-api 住宅复核，导出 `nodes.txt` / `data.json` |
| 一体筛选器 `pool.py` | VPN Gate OpenVPN（TCP）+ ProxyIP 公开候选，TCP 实测 + ip-api 住宅估计，导出 `mihomo.yaml`、`proxyip.txt`、`stats.json`、本地 `index.html` |
| OpenVPN 池 `ovpn/ovpn_pool.py` | OpenVPN 住宅池筛选代码（仓库内提供，当前定时 workflow 未运行它） |
| Telegram 播报 `sstp/tg_notify.py` | 每轮刷新后把专业长日志发到监测群（需自备 Secrets，见下） |

## 目录结构

```
pool-filter/
├── pool.py            # 一体筛选器核心（纯标准库，Windows/Linux）
├── config.json        # 配置（改数字即可）
├── LICENSE            # MIT
├── README.md / README.en.md / README.ja.md / README.ko.md / README.ru.md
├── sstp/
│   ├── sstp_pool.py   # SSTP 主池筛选（定时运行）
│   ├── tg_notify.py   # Telegram 播报
│   └── README.md
├── ovpn/
│   └── ovpn_pool.py   # OpenVPN 住宅池筛选代码
└── .github/workflows/sstp-pool.yml   # 定时刷新并发布到 gh-pages 根目录
```

注意：27.1.2 的 Windows zip 内只有一个 `pool-filter.exe`（单文件打包，无需运行库）；仓库内 `exe/` 是其源码与打包配置。

## 两平台运行方法

- **Windows（exe，推荐）**：下载 Release 的 `pool-filter-windows.zip` 解压 → 双击 `pool-filter.exe`，无需 Python/运行库；适用于 Windows 10/11 64 位，Windows 7 与 32 位不支持。
- **Linux UI 版**：下载 `pool-filter-linux-ui.tar.gz` → 解压 → `./pool-filter`（x86_64 图形桌面）。
- **Linux 终端版**：下载 `node-pool-linux.zip` → 装 Python 3.10+ → `./run.sh` → 看 `output/`。
- 也可克隆仓库后在根目录直接 `python pool.py` / `python3 pool.py`，输出到 `output/`。
- 环境变量可覆盖配置，如 `MAX_PER_COUNTRY=10 python3 pool.py`（Windows 用 `set MAX_PER_COUNTRY=10` 后再运行）。

## GitHub Actions 自动刷新

`.github/workflows/sstp-pool.yml` 定时运行 SSTP 主池筛选：cron 为 UTC `17 */3 * * *`、`47 */3 * * *`、`7 1/3 * * *` 三个错峰槽位（北京时间每 3 小时左右一轮），也可手动触发；池子不足 2 小时新时定时轮会自动跳过，避免重复刷。注意：GitHub Actions 的 schedule 是官方明示的 best-effort，高负载时会延迟（实测可迟到 1–3 小时）甚至直接丢弃该轮，不保证准时、也不保证每一轮都落地；对刷新及时性有要求时，建议自托管运行或用外部定时器触发 workflow。

产物发布到 `gh-pages` 分支根目录（`keep_files: true`）：`nodes.txt`（节点行原料，供聚合/转换，不是客户端订阅）、`data.json`（数据）、`index.html`（状态页）。前置条件：仓库 Pages 来源为 `gh-pages` 分支。Fork 自建时把 `<用户>` 换成自己的用户名：`https://<用户>.github.io/pool-filter/nodes.txt`，把它喂给自己的聚合/转换工具生成订阅，不要直接加进客户端。

可选 Telegram 播报：在仓库 Settings → Secrets 存入 `TG_BOT_TOKEN` 与 `TG_CHAT_ID`（自己存，不要发给任何人），每轮刷新后自动播报到群。

## 限制（先说清）

- **住宅是估计**：依据 ASN 归属与 hosting/proxy 标志判断，不保证原生、纯净或低风险。
- **节点易失效**：VPN Gate 是志愿者中继，随时下线；用之前刷新一遍。GitHub 定时刷新不保证准时（见上），池子可能比预想的更旧，美国节点尤其稀少、可能为 0。
- **ProxyIP 只对 Cloudflare 托管目标生效**：目标站不在 CF 后面时不会走 ProxyIP 出口；公开候选多为机房段，住宅估计仅供参考。
- **VPN Gate 日志政策**：官方保留连接日志数月，不要用于银行、重要账号等敏感场景。
- **客户端要求**：OpenVPN 落地需要新版 Mihomo 核心（支持 openvpn 出站），仅 TCP / IPv4；Shadowrocket/FlClash 不支持此落地方式。
- 抓取或实测全部失败时程序退出码为 2 且不覆盖旧产物，避免把好池子刷成空的。

> [!IMPORTANT]
> 本程序为开源项目，无病毒无后门。若杀毒软件或 SmartScreen 提示风险，属未签名新程序的正常误报，请忽略并选择仍要运行；不放心可核对 SHA256 或查看源码自行构建。

## 请作者喝杯奶茶

如果这个项目帮到了你，欢迎打赏支持作者继续维护：

USDT (TRC20): TQeLTmvy2UdTZgmjM48YZR9ZvXontHFJhS
