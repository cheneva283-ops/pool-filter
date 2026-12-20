# pool-filter：筛选器 + 节点池一体

[中文](README.md) | [English](README.en.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Русский](README.ru.md)

> [!WARNING]
> 请谨慎使用。本工具筛选的是免费志愿者节点，稳定性与纯净度都不保证，不能完全替代付费机场或自建线路；重要账号请勿依赖本池，节点随时可能失效，用之前先刷新一遍。

📡 Telegram 监测群：https://t.me/pool_filter_watch —— 每轮刷新自动播报（成功/住宅/机房/美国节点数等），进群即可实时看池子状态。

🌐 状态页：https://cheneva283-ops.github.io/pool-filter/ —— 网页查看当前池子状态、国家分布与住宅节点列表。

## 小白三步上手

1. **直接用现成池子**：把订阅地址 `https://cheneva283-ops.github.io/pool-filter/nodes.txt` 加进代理工具的订阅聚合，刷新后优先选「住宅」节点。
2. **看状态**：打开状态页 https://cheneva283-ops.github.io/pool-filter/ ，确认池子新鲜、美国住宅是否在线。
3. **想自己跑筛选器**：到 [Releases](https://github.com/cheneva283-ops/pool-filter/releases) 下载对应平台 zip（Windows/Linux 文件夹只在 Release zip 里，仓库根目录没有），解压后 Windows 双击 `run.bat`、Linux 运行 `./run.sh`；需先装 Python 3.10+（Windows 勾选 *Add python.exe to PATH*）。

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

注意：`windows/` 与 `linux/` 文件夹不在仓库里，只在 Release 的 zip 包内（内含 `pool.py` 副本、启动脚本与使用说明）。

## 两平台运行方法

- **Windows**：下载 Release 的 Windows zip 解压 → 装 Python 3.10+（勾 PATH）→ 双击 `run.bat` → 看 `output/`。
- **Linux**：下载 Release 的 Linux zip 解压 → `./run.sh`（首次如无权限 `chmod +x run.sh`）→ 看 `output/`。
- 也可克隆仓库后在根目录直接 `python pool.py` / `python3 pool.py`，输出到 `output/`。
- 环境变量可覆盖配置，如 `MAX_PER_COUNTRY=10 python3 pool.py`（Windows 用 `set MAX_PER_COUNTRY=10` 后再运行）。

## GitHub Actions 自动刷新

`.github/workflows/sstp-pool.yml` 定时运行 SSTP 主池筛选：cron 为 UTC `17 */3 * * *`、`47 */3 * * *`、`7 1/3 * * *` 三个错峰槽位（北京时间每 3 小时左右一轮），也可手动触发；池子不足 2 小时新时定时轮会自动跳过，避免重复刷。注意：GitHub Actions 的 schedule 是官方明示的 best-effort，高负载时会延迟（实测可迟到 1–3 小时）甚至直接丢弃该轮，不保证准时、也不保证每一轮都落地；对刷新及时性有要求时，建议自托管运行或用外部定时器触发 workflow。

产物发布到 `gh-pages` 分支根目录（`keep_files: true`）：`nodes.txt`（订阅）、`data.json`（数据）、`index.html`（状态页）。前置条件：仓库 Pages 来源为 `gh-pages` 分支。Fork 自建时把 `<用户>` 换成自己的用户名即可：`https://<用户>.github.io/pool-filter/nodes.txt`。

可选 Telegram 播报：在仓库 Settings → Secrets 存入 `TG_BOT_TOKEN` 与 `TG_CHAT_ID`（自己存，不要发给任何人），每轮刷新后自动播报到群。

## 限制（先说清）

- **住宅是估计**：依据 ASN 归属与 hosting/proxy 标志判断，不保证原生、纯净或低风险。
- **节点易失效**：VPN Gate 是志愿者中继，随时下线；用之前刷新一遍。GitHub 定时刷新不保证准时（见上），池子可能比预想的更旧，美国节点尤其稀少、可能为 0。
- **ProxyIP 只对 Cloudflare 托管目标生效**：目标站不在 CF 后面时不会走 ProxyIP 出口；公开候选多为机房段，住宅估计仅供参考。
- **VPN Gate 日志政策**：官方保留连接日志数月，不要用于银行、重要账号等敏感场景。
- **客户端要求**：OpenVPN 落地需要新版 Mihomo 核心（支持 openvpn 出站），仅 TCP / IPv4；Shadowrocket/FlClash 不支持此落地方式。
- 抓取或实测全部失败时程序退出码为 2 且不覆盖旧产物，避免把好池子刷成空的。
