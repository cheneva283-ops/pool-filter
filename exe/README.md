# pool-filter 桌面端（Windows exe）

双击 `pool-filter.exe` 即可看节点池状态，不用装 Python。

## 功能

- 顶部状态：池子新鲜/偏旧/过期、池龄、刷新时间（北京时间）、覆盖国家、导出行数
- 四个计数卡：筛选成功 / 住宅 IP / 机房 IP / 美国住宅
- 节点列表：国家、城市、运营商、住宅/机房、延迟、出口 IP（住宅绿色、机房灰色）
- 国家筛选、只看住宅、关键词搜索（城市/运营商/出口 IP）
- 双击节点或点「复制选中节点」复制 `sstp://` 节点行
- 快捷打开状态页、Telegram 监测群、GitHub 仓库

数据来自线上 `data.json`，点「刷新数据」重新拉取。Fork 自建的用户可用
环境变量 `POOL_DATA_URL` 指向自己的 GitHub Pages 数据地址。

> 请谨慎使用。节点为免费志愿者节点，稳定性与纯净度都不保证，
> 不能完全替代付费机场或自建线路；重要账号请勿依赖本池。

## 获取 exe

- GitHub 仓库 Actions 页运行 **Build Windows Exe** workflow，
  在运行结果底部下载 `pool-filter-windows` artifact，解压即得 exe。
- 或本地打包：装 Python 3.10+ 后双击 `build.bat`，
  产物在 `dist\pool-filter.exe`。

## 开发

```bash
python app.py              # 直接运行 GUI（Windows/Linux 均可）
python app.py --selftest  # 无界面自测：拉线上数据校验解析/筛选
```

纯标准库（tkinter），无第三方依赖；打包用 PyInstaller（`pool-filter.spec`，
单文件、无控制台窗口）。
