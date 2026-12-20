# SSTP 节点池筛选器

> [!WARNING]
> 请谨慎使用。本工具筛选的是免费志愿者节点，稳定性与纯净度都不保证，不能完全替代付费机场或自建线路；重要账号请勿依赖本池，节点随时可能失效，用之前先刷新一遍。

自己写的 SSTP 住宅节点池：自动抓 VPN Gate 公开候选、实测出口、筛出住宅节点，导出给 edgetunnel 汇聚的 `nodes.txt`。Windows / Linux 都能跑，纯 Python 标准库，不用装任何包。

📡 Telegram 监测群：https://t.me/pool_filter_watch —— 每轮刷新播报（成功/住宅/机房/美国节点数等），进群即可实时看池子状态。

## 小白三步

1. 装 Python 3.10+（Windows 勾选 Add to PATH）
2. 先启动本地 checker（见下），然后运行：`python sstp_pool.py`
3. 结果在 `public/nodes.txt` 和 `public/data.json`

## 它怎么工作

1. **抓候选**：VPN Gate 官方接口 + 两个 jsDelivr 镜像，任一源挂了自动用其他的。端口取 OpenVPN 配置里的 TCP 端口 + 443 备选。
2. **实测 + 二次复测**：并发调用本地 checker 接口，逐个真连 SSTP，拿到出口 IP、国家、ASN、延迟；第一次成功的节点再测一遍，**两次都成功才保留**，延迟取两次平均，减少偶然连通的死节点混入。
3. **住宅复核**：对复测通过节点的出口 IP 用 ip-api.com 批量查询（每批 100 个）`hosting` / `proxy` / 运营商，命中机房标志的降级为机房；没有出口 IP 或查询失败的保留 checker 原判断，并在 `data.json` 的 `residential_source` 字段标注来源（`ip-api` / `checker-no-exit-ip` / `checker-ip-api-unavailable`）。
4. **筛选**：住宅优先、延迟上限 4000ms（美国放宽 6000ms）、每国最多 20 个。
5. **导出**：住宅节点配 3 条入口线、机房 1 条，格式 `入口#国家-住宅-01-线1$sstp://vpn:vpn@host:port`，直接填进 edgetunnel 自定义订阅汇聚。`data.json` 的 stats 含 `first_success`、`retest_failed`、`ip_api_checked`、`ip_api_downgraded`、`ip_api_no_exit_ip`，方便看每轮淘汰情况。

排障时可用环境变量关掉新步骤：`RETEST=0` 关二次复测，`IP_API_RECHECK=0` 关 ip-api 复核。

## 本地 checker

筛选需要一个 checker 服务提供 `GET /check?sstp=vpn:vpn@host:port`，返回 JSON（含 `success`、`responseTime`、`is_datacenter`、`org`、`country_code`）。GitHub Actions 工作流里会自动下载 CheckSocks5 代码并转成本地 Node 服务（见 `.github/workflows/sstp-pool.yml` 注释）。本地跑时用环境变量指定地址：

```bash
CHECKER="http://127.0.0.1:8787/check?sstp=vpn:vpn@" python sstp_pool.py
```

## 自动刷新

工作流 cron 为 `17 */3 * * *`（UTC），即北京时间每 3 小时的 :17 触发一轮并发布到 GitHub Pages；零成功时不覆盖旧池子。注意：GitHub Actions 的 schedule 是官方明示的 best-effort，高负载时会延迟（实测迟到 1–3 小时）甚至直接丢弃该轮，不保证准时、也不保证每一轮都落地。对刷新及时性有要求时，建议自托管运行或用外部定时器触发 workflow，不要只依赖 GitHub schedule。

## 限制（说实话）

- 「住宅」是按 ASN、机房标志和 ip-api `hosting`/`proxy` 标志的估计（已加二次复测 + ip-api 复核，仍只是估计），不保证原生/干净/稳定。ip-api 免费接口有频率限制，查询失败时自动降级为 checker 原判断，不会整轮失败。
- VPN Gate 是志愿者节点，随时下线，池子必须定时刷新；官方保留连接日志数月，不要用来登录重要账号。
- 美国住宅节点很少，每轮 0-4 个浮动，属正常。
- 候选端口是推测的（OpenVPN 端口/443），靠 checker 实测过滤，所以候选数比旧池多、耗时略长。
