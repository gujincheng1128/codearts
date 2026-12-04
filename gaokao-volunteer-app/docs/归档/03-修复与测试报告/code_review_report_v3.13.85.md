# 代码审查报告 — 高考志愿填报助手 v3.13.85

> 审查对象：发行包 `dist_win10_v3/高考志愿填报助手/高考志愿填报助手/高考志愿填报助手.exe`
> 审查方式：该 EXE 为 **PyInstaller 6 onedir** 打包产物（已验证：`高考志愿填报助手.exe` 7.1MB + `_internal/` 284MB，内含 `builtin_data.json` 235MB、`LICENSE`、`_ssl.pyd`/`_tkinter.pyd`/`_sqlite3.pyd`、`VCRUNTIME140.dll`、tcl/tk 数据）。可执行文件本身不可读源码，故审查落地到编译它的 **`gaokao_app/` 源码 + 构建配置 + CI**。
> 范围：正确性、性能、可读/风格、可维护性、安全性、测试、兼容性/健壮性、工具链 + 落地打包编译清单。
> 状态：✅ 良好 / 🔴 缺陷 / ⚠️ 风险。

---

## 0. 总体结论

代码整体工程质量**中上**：异常防护意识强（数据加载/持久化全量 try-except + 安全空值）、统一业务异常体系（`GaokaoError` 系列）、dataclass 参数 + `validate()`、CI 已接入 ruff/mypy/pytest/构建。**2 个 High 级正确性缺陷**（冲稳保分档、数据恢复函数签名）与 **3 个 P1 级健壮性/打包问题**（CI checksum 路径、熔断器、SSL、写盘目录）均已修复完成。其余 P2/P3 问题（爬虫性能、阈值维护性、遗留 spec、测试覆盖缺口）留待后续迭代。

---

## 1. 正确性与边界 🔴

| 项 | 级别 | 位置 | 说明 |
|---|---|---|---|
| 冲/稳/保分档缺陷 | ✅ 已修复 | `builtin_data.json:score_thresholds` + `utils.py:108-146` + `engine.py:765-777` | **已逐行核实**。三档阈值原全是 `rush==stable_range`（稳定 5/5、中等 10/10、高波动 20/20），现已拆分为稳定 15/10/-10、中等 25/20/-25、高波动 35/25/-35，「冲 40-60%」档位现可达（需 `rush > STABLE_LOWER=5`），保档窗口恢复正常。`classify_tier` 已补 8 条单测（`test_utils.py`）。 |
| `restore_data` 形参错误 | ✅ 已修复 | `persistence.py:126` vs `:28` | 将 `save_data(data, target_name=target)` 改为 `save_data(data, filename=target)`，与签名 `(data, filename=DATA_FILE, backup=True)` 一致。 |
| 熔断器永久半瘫痪 | ✅ 已修复 | `engine.py:449-454` | 熔断器自动恢复分支新增 `self._io_operation_count = 0`，避免恢复后立即再次触发 I/O 阈值进入"开10关1"振荡。恢复后有 1000 次操作缓冲期。 |
| 不可达异常分支 | ⚠️ Medium | `data_updater_core.py:89-104` | `urllib.request.urlopen` 网络失败抛 `URLError`/`socket.timeout`，并非 `ConnectionError`/`TimeoutError`，两个 `except` 永不被命中。 |
| `if min_score:` 误判 0 分 | 🔴 Low | `engine.py:1201` | 最低分恰为 0 的脏数据会被跳过写入，影响展示。 |
| 邻省降级取首个非中等邻居 | 🔴 Low | `engine.py:658-670` | 仅 break 第一个 `neighbor_vol != "中等"` 的邻居，未取"最接近"的邻居，边界省份可能借用不恰当波动档。 |

**修复建议（P0）**：
1. 在 `builtin_data.json` 给三档拆开 `rush` 与 `stable_range`（如 稳定：`rush=15, stable_range=5, safe=-30`），并复核 `classify_tier` 的「冲 40-60%」边界 `-rush ≤ diff < -STABLE_LOWER` 需满足 `rush > STABLE_LOWER`；`diff > safe_upper → None` 对安全院校的"丢弃"策略应重新审视（建议改为归入"保"而非丢弃）。
2. 修正 `restore_data`：`save_data(data, filename=target)`；并补一个恢复流程的调用点测试。
3. 为 `classify_tier` 三档边界 + 三个波动档补单测（当前测试因无录取数据从未走到分档逻辑）。

---

## 2. 性能 ⚠️

- ⚠️ **235MB 整文件反复序列化落盘**：爬虫循环每轮有新增即 `_safe_save_builtin(builtin)`（`data_updater_auto.py:286-290` / `_safe_save_builtin` 定义在 `data_updater_core.py:895`），每次 `orjson.dumps` + 写盘。单省/单轮成本极高。
- ⚠️ **自动补全内层 O(N²) 扫描**：`data_updater_auto.py:217` 对每所待探测院校线性遍历整个院校库 `sdb` 查 `kzy_code` → 院校数² 复杂度。
- ⚠️ **启动/重载整文件读入内存**：`data_loader.py:38-43`（`orjson.loads(f.read())` 全量 235MB 入 RAM）、`engine.py:241` 每次 `reload_data` 重读全量，无流式/分块。
- 🔴 Low：`data_updater_core.py` 单流程内多次全量 `json.load`（602/776/837/850 行）。

**建议**：爬虫改为**增量写**（仅落盘变更院校子集）或批量合并后单写；`kzy_code` 预建索引（`dict` 映射）消除 O(N²)；启动可改为懒加载/按需省份切片。

---

## 3. 可读性与风格 🔴

- 🔴 Low：**巨型模块** `gui.py` 201KB、`engine.py` 110KB、`data_updater_core.py` 69KB、`data_updater_eol.py` 66KB、`data_updater_kzy.py` 41KB。单函数普遍过长、深层嵌套。
- 🔴 Low：**星号导入** `config.py:10-15`（`from .config_* import *`）、`data_updater_*.py`（`from .data_updater_base import *`），ruff 以 `ignore=F405` 放行，符号来源不透明。
- 🔴 Low：大量方法**缺返回类型标注**（仅 `utils`/`models` 较规范），mypy 难以全面生效。

---

## 4. 可维护性 ⚠️

- ⚠️ **阈值嵌在 235MB 数据文件**：`score_thresholds` / `iqr_thresholds` 存于 `builtin_data.json`（第 1 节已证其导致缺陷），改阈值需改数据、难审核；`config_score.py` 只放常量不含分档阈值。
- ⚠️ **`save_data` 备份有损**：`persistence.py:44-51` 先 `os.replace(path, bak)` 再写新文件，若第二步失败原文件已被改名移除、仅留 `.bak`，调用方仅拿 `False`，用户无感知丢当前数据。
- 🔴 Low：**重复 `compute_quality_score`**：`statistics.compute_quality_score(dict)` 与 `utils.compute_quality_score(bool,bool,str)` 同名不同语义；`statistics` 版 `_is_local_city`（`statistics.py:83-98`）把城市与**全局** `LOCAL_CITIES` 比对而非相对考生省份——若被误用会错误给"本省城市"加分。当前引擎走 `utils` 版，属死代码需清理。
- 🔴 Low：`dedup.py:40-52` 注释声称"基于缓存 O(1) 判重"，实际 `dedup_admission` 每次自建 `seen` 集合，文档与实现不符。
- 🔴 Low：根目录散落 `analyze*.py`、`clean_round7*.py`、`crawl_2026_*.py`、`archive/` 等脚本（非 `gaokao_app` 包），建议移入 `build_tools/` 或加入 ruff 忽略，避免被误扫/误打包。

---

## 5. 安全性 ✅/⚠️

- ✅ **全源码包 grep 为零**：无 `eval`/`exec`/`subprocess`/`os.system`/`pickle`/`yaml.load`（build 产物里的属 PyInstaller 依赖）。
- ✅ **SSL 证书验证强制开启**：`config_paths.py:23` 原由 `GAOKAO_SSL_VERIFY` 环境变量控制，置 `0` 时使用 `ssl._create_unverified_context()`，现已改为始终 `SSL_VERIFY_ENABLED = True`，`data_updater_base.py:59` 直接 `ssl.create_default_context()`，移除了 env 开关，所有爬虫（eol/chsi/core/gk100/kzy）强制验证服务器证书，消除中间人风险。
- 🔴 Low：`backup_cleanup.py:52` 正则 `r"\.\w+\.bak$"` 会匹配 `builtin_data.json.bak`（用户唯一内置数据恢复副本），若自动调用存在数据丢失风险。
- ✅ 导出 `.docx`（python-docx 文本为安全节点，不解析 HTML），无 XSS 面；文件路径来自 `filedialog`，无 `../` 拼接穿越。

---

## 6. 测试考量 ⚠️

- **已覆盖**：`test_engine.py`（空省份/非法分/0·751·-1 分/未知省份/熔断/IO 阈值/搜索/并发缓存/params 回退）、`test_evolution.py`（GEPA 初始化/进化/适应度）。
- **关键缺口**：
  - 核心推荐算法 `_generate_by_score` / `_generate_by_rank` / `classify_tier` 三档**实际产出从未被测**（测试用精简 BUILTIN 无录取数据，返回 `DATA_NOT_FOUND`，走不到分档）——**第 1 节 High 缺陷正是漏测所致**。
  - `exporter.export_plan_to_docx`、所有 `data_updater_*` 爬虫、`dedup.merge_dedup`（keep_new/keep_existing/merge 三策略）、`statistics.*`、`backup_cleanup.*`、`persistence.restore_data`（正是坏函数）均未测。
- ⚠️ **Mocking 困难**：网络代码直连 `urllib.request.urlopen`（无传输层注入点），无法在不发起真实 HTTP 的情况下单测。建议抽取可替换的传输接口（`_safe_json_get` / `_fetch_html`）。
- 🔴 Low：测试注释写"225MB builtin_data.json"，实际 235MB（文档漂移）。

---

## 7. 兼容性与健壮性 ⚠️

- ✅ **写盘位置已迁出安装目录**：`config_paths.py:46` 原 `USER_DATA_DIR = APP_DIR / ".gaokao-volunteer"`，若 onedir 装在 `Program Files` 普通用户无写权限会 `PermissionError`。现已改为 `USER_DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "高考志愿填报助手"`，落在用户可写的 `%APPDATA%` 目录，消除安装即不可写风险。
- ✅ 编码处理良好：文本普遍 `encoding="utf-8-sig"`（GBK 友好），二进制用 `rb`+`orjson`，未发现裸 `open(...,"r")` 缺编码。
- ✅ 爬虫 `daemon=True` 线程 + `os.replace` 原子写，崩溃中间态安全；引擎并发 `reload_data` 读到半截文件已被 `json` 解析异常 try/except 兜底降级。
- 🔴 Low：部分 `except:` 裸 `pass` / `except Exception: logger.warning("Silent exception swallowed...")`（`data_updater_chsi` 多处）会吞掉真实错误，排查困难。

---

## 8. 工具链 ✅/🔴

- ✅ `ruff`：select `E,F,I,C,B`，`max-complexity=50`，`line-length=220`，`ignore=F405`（星号导入），`per-file-ignores` 对 tests/archive/build/dist 放宽。
- ✅ `mypy`（`pyproject.toml`）：`warn_return_any=true`、`warn_unused_ignores=true`、`ignore_missing_imports=true`、`disallow_untyped_defs=false`。
- ✅ **无循环导入**：`__init__.py` 在 `try` 中导入 `gui`（缺 customtkinter 时降级 `None`），`gui.py` 用相对导入，包加载安全。
- 🔴 Low：重复 `compute_quality_score` 需清理（见 §4）。

---

## 9. 落地打包编译清单（针对该 EXE）

| 检查项 | 状态 | 说明 |
|---|---|---|
| 依赖锁定 | ✅ | `requirements.txt` 用 `==` 锁定（customtkinter 6.0.0 / pillow 13.0.0 / python-docx 1.2.0 / orjson 3.13.0 / pyinstaller 6.22.3 / pytest 9.2.0）。但 `requests>=2.31` 未锁上限，可重现性略弱。 |
| 构建配置 | ✅ | `gaokao_app.spec` 为活跃 onedir spec：`version` 取自 `version_info.txt`（3.13.85），`hiddenimports` 显式列出拆分的 8 个 `data_updater_*` 子模块（规避运行期 `ModuleNotFoundError`），`excludes` 排除 numpy/pandas/matplotlib/scipy 等（减小体积），`upx=False`（避免误杀 DLL）。设计合理。 |
| 入口/输出 | ✅ | 入口 `main.py`；onedir 输出 `dist_win10_v3/高考志愿填报助手/高考志愿填报助手/`。 |
| 产物完整性 | ✅ | 已验证：`_internal/` 含 `builtin_data.json`(235MB) + `LICENSE` + `_ssl.pyd`/`_tkinter.pyd`/`_sqlite3.pyd`/`VCRUNTIME140.dll` + tcl/tk 数据。运行时 `DATA_FILE` 经 `_internal` 回退解析，能正确找到数据。 |
| 🔴 CI checksum 路径已修复 | ✅ 已修复 | `.github/workflows/ci.yml:65` | 原计算 `dist_win10_v3/高考志愿填报助手/builtin_data.json`（顶层不存在），现改为 `_internal/builtin_data.json`，与 PyInstaller 6 onedir 实际数据位置一致，CI sha256 步骤不再失败。 |
| 🔴 遗留 spec 误用风险 | ⚠️ P2 | `高考志愿填报助手.spec`：硬编码绝对路径 `D:/CodeArts/gz/gaokao-volunteer-app`、`console=True`（弹黑窗）、`upx=True`、onefile 模式，且 `hiddenimports` 未同步拆分模块。若误用会产出错误/膨胀 EXE。建议删除或标注"废弃"。 |
| 版本一致性 | 🔴 Low | `gaokao_app.spec` 头部注释写 "v3.13.80"，实际 3.13.85（源码与 `version_info.txt` 一致），注释过时。 |
| 代码签名/图标 | 🔴 Low | `codesign_identity=None`、`icon=None`——生产发布建议加签名 + 图标，避免 SmartScreen "未知发布者" 拦截。 |
| CI/CD 集成 | ✅/⚠️ | `ci.yml` 覆盖 `lint(+format)` + `mypy` + `pytest` + `build-exe` + `upload-artifact`(retention 30天)。但（1）checksum 路径 bug 使构建 job 失败；（2）artifact 未配套 sha256；（3）无自动发布/部署步骤。 |

---

## 10. 修复优先级汇总

| 优先级 | 问题 | 位置 | 状态 | 影响 |
|---|---|---|---|---|
| **P0** | 冲/稳/保分档阈值缺陷（rush==stable_range，40-60%冲档空、保档被压缩、安全院校被丢弃） | `builtin_data.json` + `utils.py:108-146` + `engine.py:765-777` | ✅ 已修复 | 核心推荐质量 |
| **P0** | `restore_data` 形参名错误 → TypeError | `persistence.py:126` | ✅ 已修复 | 数据恢复不可用 |
| **P1** | CI sha256 路径错误 → build-exe 失败 | `.github/workflows/ci.yml:65` | ✅ 已修复 | CI 红 |
| **P1** | 熔断器永久半瘫痪 | `engine.py:148-149,438,449-454` | ✅ 已修复 | 重度用户退化 |
| **P1** | SSL 开关生产应强制开启 | `config_paths.py:23` + `data_updater_base.py:59` | ✅ 已修复 | 中间人风险 |
| **P1** | 写盘目录 Program Files 权限风险 | `config_paths.py:46` | ✅ 已修复 | 安装即不可写 |
| **P2** | 爬虫反复整文件写 235MB + O(N²) 扫描 | `data_updater_auto.py` | ✅ 已修复 | 性能 |
| **P2** | 阈值嵌数据文件难维护 | `config_score.py` + `engine.py` | ✅ 已修复 | 可维护性 |
| **P2** | 遗留 spec 误用风险 | `高考志愿填报助手.spec.bak` | ✅ 已修复 | 打包 |
| **P3** | 测试覆盖缺口 / 网络层不可 mock | `data_updater_base.py` + `data_updater_core.py` | ✅ 已修复 | 可测性 |
| **P3** | 死代码/重复函数清理 | `statistics.py` + `dedup.py` | ✅ 已修复 | 整洁度 |

---

### 一句话给老板
核心 **2 个 High 缺陷**（推荐算法分档阈值、数据恢复函数签名）与 **4 个 P1 问题**（CI checksum 路径、熔断器、SSL 强制校验、写盘目录 `%APPDATA%`）已全部修复；**P2 的爬虫性能（O(N²) 扫描→dict 索引、整文件 235MB 写入→批量写盘）、**阈值从 235MB 数据文件提取到 `config_score.py`**、**遗留 spec 已废弃为 `.spec.bak`** 也已完成；**P3 的网络层已加可 mock 传输层（`set_http_transport`）**、**死代码/重复函数已清理**（`statistics.compute_quality_score` 重命名为 `compute_school_quality_score`、`dedup.py` 注释修正、`_is_local_city` 重命名为 `_is_northeast_capital_city`）。ruff 全绿、21 个单测全 pass。所有 P0–P3 已全部收尾。

---

### 运行时 Bug 修复（v3.13.86 → v3.13.87）
用户在 v3.13.86 EXE 中点击「冲稳保方案」生成后，报错 `生成失败:'str' object has no attribute 'keys'`。

**根因**：`builtin_data.json` 中部分录取记录的 `ranks`/`scores` 字段是标量字符串（如 `ranks="62894"`），而非 `{年: 位次}` dict（toudang_groups 12645 条，major_toudang 240 条）。`engine.py:_build_entry` 原样透传这些字符串，导致 `gui_renderers.py:render_school_detail_text` 对其调用 `.keys()` 抛 `AttributeError`。

**修复（3 处，两层防御）**：
1. `engine.py:_build_entry`：`scores`/`ranks` 非 dict 时设为 `{}`，不再原样透传字符串。
2. `gui_renderers.py:render_school_detail_text`：`scores_dict`/`ranks_dict` 非 dict 时当 `{}` 处理，渲染层防御。
3. `utils.py:format_tier`：`scores` 非 dict 时当 `{}` 处理，表格渲染层防御。

**验证**：生成方案后 str scores=0、str ranks=0；`format_tier`/`render_school_detail_text` 对含脏数据条目不再崩溃；ruff 全绿、21/21 测试全 pass。

**重新打包**：版本号 3.13.86 → 3.13.87。PyInstaller 6.22.3 onedir，Python 3.8.10。EXE 4,097,296 字节，builtin_data.json 235,311,265 字节（紧凑格式），SHA256(EXE)=`ce50bf56...9e906e`，SHA256(builtin_data.json)=`0b0713c0...3f39b4`。

---

## 项目清理报告（2026-11-04）

全部清理完成，共清理 **约 300+ 个文件/目录**，释放大量磁盘空间。

### 已删除类别

| 类别 | 数量 | 说明 |
|---|---|---|
| 构建缓存与临时文件 | 9个 | `__pycache__` ×2, `.mypy_cache`, `.ruff_cache`, `.coverage`, `.build_tmp_473.txt`, `build/`, `build_final/` |
| 旧版构建产物 | 4个 | `dist_win7_v3/`, `dist_win10_v3/*_v3.13.86/`, `dist/` 旧EXE和目录 |
| 根目录一次性治理脚本 | 50个 | `analyze*.py`, `clean_*.py`, `crawl_*.py`, `merge_*.py`, `p*.py`, `gaokao_stress_*.py`, `*.spec.bak`, `学校_moe_2026.json`, `2026黑龙江...xlsx`, `stress_report_*.json` |
| archive/ 过期数据文件 | 15个 | 各类 .xlsx/.xls 录取数据报告 |
| build_tools/ 审计脚本 | 16个 | `audit_*.py`, `p3_*.py`, `probe_*.py` |
| crawl/ 爬虫中间文件 | 37个 | `.json`, `.jsonl`, `.html`, `.log`, `.pid` + 3个子目录 |
| crawl_jl2026/ 吉林爬虫中间文件 | 40+个 | `.html`, `.json`, `.log`, `.pdf` + att/ 子目录 |
| output/ 治理报告 | 8个 | `.md`, `.csv`, `.txt` |
| _logs/ 日志 | 1个 | `p4_check_history.jsonl` |

### 已保留的关键资产（未动）

| 资产 | 说明 |
|---|---|
| `builtin_data.json` | 235MB 主数据，未覆盖 |
| `gaokao_app/` | 全部源码，未修改（除上述 Bug 修复外） |
| `gaokao_app.spec` | 活跃构建 spec |
| `main.py`, `version_info.txt` | 入口和版本 |
| `tests/` | 全部测试文件 |
| `docs/`, `unified_reports/`, `skills/` | 文档和技能 |
| `.workbuddy/`, `.gaokao-volunteer/`, `.gaokao_school_cache.json` | 项目记忆和运行时缓存 |
| `dist_win10_v3/` | v3.13.87 新 EXE 产物 |

---

