# proxy-pool-studio-py

[monosans/proxy-pool-studio](https://github.com/monosans/proxy-pool-studio)（build 4126）抓取/验证逻辑的 **Python 移植版**，不依赖 Rust，全部功能保留为可复用模块结构。附带 tkinter 可视化 GUI，并提供 **Win10 / Win7 可独立运行的 EXE**。

## 功能

- 从任意数量的来源抓取 HTTP/SOCKS4/SOCKS5 代理：原始文本、HTML、JSON 均可，无需清洗，只要 host 和 port 在一起（支持 `scheme://user:pass@host:port` 与 CIDR `/16`–`/32` 展开为每个主机）。
- 每个代理必须**完整**拉取一次 `check_url` 才算存活——连接后卡住的代理会被丢弃；结果跨来源去重。
- **匿名等级验证**：每个可用代理被分为 超级匿名 (elite) / 匿名 (anonymous) / 透明 (transparent)。透明 = 出口即本机真实 IP（或响应体回显本机 IP）；匿名 = 响应体可见 Via/X-Forwarded-For 等代理痕迹；超级匿名 = 无任何代理痕迹。SOCKS 代理不改写 HTTP 头，恒为超级匿名。运行前直连抓取一次本机公网 IP 作为透明判定基准；`checking.anonymity_check_url` 可指定响应头回显地址以精确区分匿名/超级匿名。
- **SQLite 代理池**（`pool.py`）：验证结果（协议、凭据、等级、响应时间、出口 IP、国家/城市/ASN）全部入池；GUI「快速导入」可一次导入 **40 万+** 条（实测 400,000 条约 9 秒，主键去重）。
- **导入/导出**：GUI 支持从任意文本文件快速导入（scheme 覆盖默认协议、保留凭据）；按 全部可用/超级匿名/匿名/透明 导出活代理（txt 或 json，按响应时间升序）。
- 每个可用代理附带响应时间；`check_url` 返回出口 IP 时，可离线查询 MaxMind ASN 与城市级地理位置（无逐代理 API 调用）。
- 输出 JSON（含 `anonymity` 字段与元数据）+ 即取即用的纯文本列表；原子化提交，保存失败不破坏上一轮结果。
- **数据保留**：每次重启软件都恢复上一次关闭时的全部数据——代理池（SQLite）本就落盘，GUI 的配置文件路径、默认协议、导出等级选择、导入后自动验证开关、上次运行结果与统计（发现/已验证/存活/保存）、最近 300 行日志均保存在 `session_state.json`（EXE 同目录，原子写入，损坏自动忽略）。
- **导入后验证**：代理池面板提供「验证未验证」按钮与「导入后自动验证」开关（默认开启）。验证复用同一验证管线（check_url 全量拉取、匿名等级、响应时间、地理富化），存活者回写入池、失败者从池中移除；与「开始」共用 worker 槽位互斥；中途停止则本轮存活入池、剩余未验证保留。
- 可视化 GUI：配置选择、开始/停止、阶段进度条、实时日志与统计、代理池面板（快速导入/导入后自动验证/验证未验证/按等级导出/去重/统计/清除未验证）。
- 纯日志模式：适配 cron 与 Docker。

## EXE 使用

`dist/` 下免安装 onedir 交付物（内置 `config.toml` 模板，运行目录放置 `config.toml` 即被读取）：

| 文件 | 运行环境 |
|---|---|
| `dist\proxy-pool-studio\proxy-pool-studio.exe` | Windows 10/11（Python 3.13 构建） |
| `dist\win7\proxy-pool-studio\proxy-pool-studio.exe` | Windows 7 SP1 及以上（Python 3.8 构建，功能一致） |

双击即开 GUI；命令行传 `--cli` 可切回控制台模式。

## GUI 说明

- 配置文件选择（默认读取运行目录 `config.toml`，可用 `proxy_pool_studio_CONFIG` 指定）。
- 阶段显示：抓取来源中 → 验证代理中 → 保存结果中 → 完成/出错。
- 进度条：抓取阶段按来源数、验证阶段按已验证/总数。
- 统计：来源完成数、发现数、已验证、存活、保存。
- 「停止」不会丢数据：已验证完成的代理仍会保存（stopped 语义，与原版一致）。

## 模块结构（对应原版 Rust 模块）

| 模块 | 对应 | 职责 |
|---|---|---|
| `parsers.py` | `parsers.rs` | 代理正则提取、CIDR 识别、出口 IP 解析（`1.2.3.4` 与 httpbin `{"origin": ...}` 两种形态） |
| `proxy.py` | `proxy.rs` | `Proxy`/`ProxyType` 模型、逐代理验证（HTTP/SOCKS4/SOCKS4a/SOCKS5h、总超时+连接超时、64 KiB 出口 IP 上限） |
| `config.py` | `raw_config.rs` + `config.rs` | TOML 加载、严格校验（未知字段报错、超时必须为正、check_url 仅 http/https）、fd 上限裁剪并发数 |
| `http_client.py` | `http.rs` | 抓取客户端 + 重试中间件（408/429/5xx 重试 2 次、Retry-After/backoff 抖动） |
| `scraper.py` | `scraper.rs` | 并行抓取来源、scheme 覆盖分组、CIDR 展开、跨来源去重、单源上限丢弃、大小限制 |
| `checker.py` | `checker.rs` | 工作池并发验证、check_url 的 IPv4 预解析放线程池（仅 SOCKS4 需要）、30 秒进度日志 |
| `ipdb.py` | `ipdb.rs` | MaxMind ASN/城市库下载（ETag 缓存、304 秒回、坏响应不覆盖旧库、60 秒无数据放弃、逐块卡死看门狗） |
| `output.py` | `output.rs` | 按速度/自然序排序、JSON（英文地名过滤）、txt 分协议列表、.tmp 暂存 + .old 回滚的原子提交 |
| `state.py` | —（GUI 用） | 线程安全的运行状态快照（阶段/来源/发现/验证/保存计数） |
| `gui.py` | —（对应 TUI 职责） | tkinter 可视化界面，工作线程跑 asyncio，GUI 线程轮询状态与日志队列 |
| `main.py` | `main.rs` | 主流程编排（IP 库与抓取并行、保存放线程池）、信号处理、日志 |

## 已知差异

- TUI 以 tkinter GUI 替代；无终端时为纯日志模式。
- 验证 HTTP 代理时 aiohttp 不支持 DNS 预绑定（原版 `resolve_to_addrs`），SOCKS4 的 IPv4 预解析语义已保留（本地解析失败即回退 socks4a 远端解析）。
- 系统代理：抓取走 `HTTPS_PROXY` 等环境变量（`trust_env=True`），与原版 reqwest 行为一致。

## 开发

```powershell
# Python 3.11+（Win10 目标）或 3.8（Win7 目标）
pip install aiohttp aiohttp-socks maxminddb pytest
pip install tomli   # 仅 3.8 需要

# 全量测试（3.13 与 3.8 均为 59 通过）
python -m pytest tests

# CLI
python -m proxy_pool_studio

# GUI
python -m proxy_pool_studio --gui

# 打包 EXE（GUI 默认入口，--cli 切控制台）
# Win10 版：powershell -File build-win10.ps1   （Python 3.13，输出 dist\proxy-pool-studio\）
# Win7 版：powershell -File build-win7.ps1    （Python 3.8，输出 dist\win7\proxy-pool-studio\）
# 脚本内置：用户数据备份恢复、构建失败 3 次重试、冷启动冒烟
python -m PyInstaller --noconfirm --onefile --windowed ^
  --name proxy-pool-studio-gui-win10 --paths . ^
  --add-data "config.toml;." proxy_pool_studio/launch.py
# Win7 版用 Python 3.8 + aiohttp<3.11 + pyinstaller 6.20 执行同样命令
```

## 测试报告（v0.6.0 · 2026-11-19）

- Python 3.13.12 + Python 3.8.10：**91/91 通过**（解析器全场景、重试中间件、验证成功/失败/卡死、排序、输出文件、summary 文案、配置校验、**配置回退与自动生成（全新目录/EXE 目录/_MEIPASS）**、匿名等级分类、代理池导入/导出/去重/40 万条性能、会话持久化、GUI 会话 roundtrip/横幅保持/last_run 保护、池未验证代理验证管线、EXE 启动）。
- v0.6.0 修复：EXE 在无 config.toml 的全新目录点击「开始/验证未验证」弹出 "failed to read file: config.toml" —— 现在自动从 EXE 目录或内置资源回退加载，并把可编辑的 config.toml 释放到 EXE 旁；开发模式自动生成内置默认配置；配置相关错误信息全部中文化。
- EXE 验证：win10 EXE 在全新空目录启动 → config.toml 自动释放到 EXE 旁 ✓；win10/win7 GUI 启动正常。
- 数据保留功能验证：真实 GUI 实例两轮会话测试（`tests/manual_persist_check.py`）。
- 性能基准：400,000 条导入 ≈ 9 秒；200,000 行去重移除 100,000 条 ≈ 5 秒。

## 许可

MIT（与原版一致）。
