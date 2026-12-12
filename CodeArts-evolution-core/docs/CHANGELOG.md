# Changelog

## [v1.1.0] - 2026-12-05

跨库搜料补全（料源自 `G:\AiSof\skill` 的 huxia-core / m3 / opencode-evolution-core / llm-api-tester + NIM 探测记忆卡），保持纯标准库。

### Fixed

- **COLD 检索恒空（静默失败）**：`search_cold` 建 `cold_fts` 却从不写入，空表的 `MATCH` 不抛 `OperationalError`，其下的 LIKE 降级因此永不触发 —— 凡带 FTS5 的机器（即全部）COLD 召回都是 `[]`。改为晋升即写影子表（`_index_row`）、提供 `reindex_cold()` 重建、并在 `retrieval_health()` 里让行数与索引数不一致可见。
- **中文查不中**：FTS5 `unicode61` 将连续汉字视为单个 token，单字查询无法命中。索引改为存 `tokenize()` 词袋（汉字逐字 + 英文小写词），查询侧 `_fts_query()` 全量加引号并把 `"` 翻倍，注入式串（`a" OR b) OR (key`、`") OR 1=1 --`）返回空而不报错。
- **假命中**：`search_cold` 增加词元一致度门槛（≥2 个共有词元，单词查询降为 1），`search_hybrid` 增加 `memory.min_vector_score` 余弦下限 —— 余弦 top-k 总会返回「最好的 limit 条」，无下限等于胡问也有答案。
- **索引落后时的漏召**：扫描降级原先只在 FTS 完全无命中时触发；外部直写 `cold.sqlite3` 的行在有其他命中时仍被漏掉。改为 FTS 与有界扫描并集（`_index_behind` 判定），扫描上限 `memory.cold_scan_limit`。
- `llm.chat` 中失效的 `except urllib.error.HTTPError` 分支：HTTP 错误已在 `_request` 内折成状态码返回，该分支永不命中；删除后按 `classify_error` 归类，仅 `rate_limited/unavailable` 参与退避重试。

### Added

- `core/retriever.py`：无依赖哈希嵌入（字/词一元 + 二元，md5 分桶带符号位，L2 归一使点积即余弦）与 `VectorIndex`（JSON 落盘、维度不符即视为空、损坏即视为空、`rebuild`）。
- `Memory.search_hybrid()`：词面 0.5 / 向量 0.3 / TF-IDF 0.2 三路融合，向量独有命中回表补正文。
- `core/tools.py`：`schema_from_callable()`（`inspect.signature` + `get_type_hints` 推导 OpenAI `tools[]`，跳过 self/*args、有默认值不进 required）、`ToolRegistry`（注册/装饰器、危险位过滤、参数校验）、`run_loop()`（工具环路，轮次与单次输出长度双上限）。工具报错一律是 `ToolResult(success=False)`，不外抛。
- `LLMClient.probe_capabilities()`：chat/streaming/tools/vision/context 五项分测 + `CapabilityReport`；429 归 `rate_limited` 并重测（限流≠不会）；工具探针 `max_tokens≥2048`（reasoning 吃预算）、`finish_reason=length` 记为预算耗尽；视觉探针用 `png_data_url()` 本地生成纯色 PNG；上下文用有界倍增探测并记 `rejected_at_N_tokens`；结果按 `llm.probe_cache_ttl_seconds` 落盘。
- `utils.classify_error/filler_tokens/finite_float`；`LLMClient._request` 统一传输层并支持 `llm.bypass_proxy` 直连、`llm.min_gap_seconds` 限流。
- `Engine.recall/index_memory/register_tool/tool_specs/agent/capabilities/retrieval_health`；`doctor()` 新增 `retrieval`、`tools`、`llm.capabilities` 三段（默认只读，不产生出站请求）。
- 配置键：`memory.{cold_scan_limit,vector_enabled,vector_dim,weight_lexical,weight_vector,weight_tfidf,min_vector_score}`、`llm.{max_tokens,bypass_proxy,min_gap_seconds,probe_capabilities,probe_cache_ttl_seconds,context_probe_max_tokens,context_probe_steps}`、`tools.{allow_dangerous,max_rounds,output_char_limit}`，并加 `_validate` 有限性/范围/枚举校验；`probe_capabilities` 写成逗号串时自动归一化为列表（兼容无 PyYAML 的降级解析器）。
- `tests/test_v110_augment.py` 65 项：COLD 非空、词袋单字命中、`stats` 索引覆盖、外部直写经扫描找回、`reindex_cold` 收敛、注入安全、混合排序、关闭向量后仍可用、嵌入归一/词序感知/空输入、向量库落盘与维度不符/损坏、`classify_error` 九例、PNG 结构可解压、`finite_float` 兜底、schema 推导与不可解析标注、危险工具过滤、`execute` 七种失败皆成数据、工具环路成功/轮次上限/输出截断、无 key 不发请求、能力缓存读写与过期/损坏、facade 健康检测、配置校验拒绝。
- `scripts/selfcheck.py`：`v110_augment_markers`（8 个锚点，缺任一点即视为复发出错）+ preflight 的 7 个配置键与 v1.1.0 测试文件存在性检查。

### Changed

- `core/__init__.py` 版本号 1.0.1 → 1.1.0，去掉遗留的 `longer-evo-core` 命名，导出 `CapabilityReport/VectorIndex/ToolRegistry/schema_from_callable`。
- `Engine.agent()` 的 `max_rounds` 默认改由 `tools.max_rounds` 决定，不再各处硬编码。
- 文档 `SKILL.md` 增补 v1.1.0 更新表与两条新边界（无进程沙箱在 `G:\AiSof\skill` 全库无移植源；哈希嵌入不是真模型向量）。

## [v1.0.1]

- 发布前自检 SOP 10 项全绿：补齐审计发现的 4 处缺口
- 修 mypy 真实错误：selfcheck.py report["checks"] object 迭代 attr-defined
- 【#7 日志】新增 core/logger.py：OK/INFO/WARN/FAIL 四级，stderr 隔离不污染 JSON，出站自动脱敏
- 【#8 开关】config.safety 新增 credits_confirmed(默认false)/allow_live_llm/preflight_required；llm.chat 未确认拒绝，probe 免 credits 但服从总闸
- 【#9 监控】selfcheck 新增 --doctor/--preflight；entry.py 新增 preflight 子命令；engine.doctor 暴露 safety 字段
- 【#5 测试】新增 tests/test_sop_hardening.py：日志分级/脱敏、三档安全门、preflight、doctor 共 8 项
- engine 装配可注入 logger；preflight 失败给 fixes 不静默降级

## [v1.0.0]

- 初始版本：融合 30+ 技能的自有自进化内核
- 17 个核心模块，严格单向依赖
- 补齐 v6 六大空白：打包/记忆巩固/异常恢复/知识状态机/异步分级/结构化完成判定
- 三条铁律、四态完成、双证据门禁、断点续跑、selfcheck 防复发
- 纯标准库（YAML/LLM 可选增强），shell=False，无裸 except，无硬编码路径
