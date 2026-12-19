# unified-pool：筛选器 + 节点池一体

## 小白三步上手

1. **装 Python 3.10+**：Windows 到 [python.org](https://www.python.org/downloads/) 下载安装（勾选 *Add python.exe to PATH*）；Linux 一般自带，没有就 `sudo apt install python3`。
2. **一键运行**：Windows 进 `windows/` 文件夹双击 `run.bat`；Linux 进 `linux/` 文件夹运行 `./run.sh`。不用改代码。
3. **看结果**：打开同文件夹下的 `output/`——`mihomo.yaml` 导进 Mihomo/Clash，`index.html` 双击看状态页，`proxyip.txt` 是筛出的 ProxyIP。

想改参数（每国节点数、并发等）编辑 `config.json` 的数字即可。

## 这是什么

一个仓库完成「抓取 → 实测 → 筛选 → 发布」：

| 层 | 做什么 |
|---|---|
| 抓取 | VPN Gate 官方中继表（解析 OpenVPN 配置，只留 TCP）+ ProxyIP 公开候选（解析 `ProxyIP.US.CMLiussss.net`、`proxyip.leilaomi.cc.cd` 的 DNS 记录，单来源失败自动跳过） |
| 实测 | 并发 TCP 连通与延迟测量 |
| 筛选 | ip-api 批量查 ASN / hosting / proxy 标志估计住宅属性；综合评分 = 住宅 40 + 延迟 30 + 源分数 20 + 会话 10（美国 +5）；每国限量导出 |
| 发布 | `mihomo.yaml`（OpenVPN 落地组 🏠 住宅落地）、`proxyip.txt`、`stats.json`、`index.html` 状态页 |

## 目录结构

```
unified/
├── pool.py            # 核心代码（唯一源文件，纯标准库）
├── config.json        # 配置（改数字即可）
├── windows/           # Windows 版：pool.py 副本 + run.bat + 使用说明.txt
├── linux/             # Linux 版：pool.py 副本 + run.sh + 使用说明.txt
└── .github/workflows/pool.yml   # 每 3 小时自动刷新，发布到 gh-pages/unified/
```

`windows/` 与 `linux/` 里的 `pool.py` 是根目录核心代码的副本，方便整文件夹拷贝使用；
改代码时请改根目录 `pool.py` 后同步覆盖两份副本（保持三份一致）。

## 两平台运行方法

- **Windows**：装 Python 3.10+（勾 PATH）→ 双击 `windows/run.bat` → 看 `windows/output/`。
- **Linux**：`cd linux && ./run.sh`（首次如无权限 `chmod +x run.sh`）→ 看 `linux/output/`。
- 也可直接在根目录 `python pool.py` / `python3 pool.py`，输出到 `output/`。
- 环境变量可覆盖配置，如 `MAX_PER_COUNTRY=10 python3 pool.py`（Windows 用 `set MAX_PER_COUNTRY=10` 后再运行）。

## GitHub Actions 自动刷新

`.github/workflows/pool.yml` 每 3 小时（UTC 的 41 分）运行一次，也可手动触发；
产物发布到 `gh-pages` 分支的 `unified/` 子目录（`keep_files: true`），
不会覆盖同分支下 SSTP 池与 ovpn 池的文件。前置条件：仓库 Pages 来源为 `gh-pages` 分支。
发布后状态页地址形如 `https://<用户>.github.io/<仓库>/unified/`。

## 限制（先说清）

- **住宅是估计**：依据 ASN 归属与 hosting/proxy 标志判断，不保证原生、纯净或低风险。
- **节点易失效**：VPN Gate 是志愿者中继，随时下线；用之前刷新一遍，池子每 3 小时自动更新。
- **ProxyIP 只对 Cloudflare 托管目标生效**：目标站不在 CF 后面时不会走 ProxyIP 出口；公开候选多为机房段，住宅估计仅供参考。
- **VPN Gate 日志政策**：官方保留连接日志数月，不要用于银行、重要账号等敏感场景。
- **客户端要求**：OpenVPN 落地需要新版 Mihomo 核心（支持 openvpn 出站），仅 TCP / IPv4；Shadowrocket/FlClash 不支持此落地方式。
- 抓取或实测全部失败时程序退出码为 2 且不覆盖旧产物，避免把好池子刷成空的。
