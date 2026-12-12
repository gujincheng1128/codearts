# Changelog

## [v2.4.0] - 2026-12-05

跨库搜料补全：在 `G:\AiSof\skill` 全盘检索可移植实现（quwork-evo-core / huxia-core / reflector），逐条实测复现后修复 5 个缺口。融合层此前只有「算法」没有「判定」，本次补上证据层。

### Fixed
- 🔴 **FUSE 退化为排队**：`comparer.compare` 专门用并查集产出 `redundancy_groups`，但 `fuser.fuse` 从不读取它——只跳过能力**全部**已被占用的技能，同族技能仍各占一步，19 个近似技能产出 18 步。改为以族群为融合单元（能力取并集，`ranked` 最靠前的成员作代表），步骤数 = 融合单元数；`fuse.group_merge=false` 回退旧行为。实测本机 5 份技能：1 个族群 → 3 步（旧版 5 步）。
- 🔴 **EXECUTE 无条件成功 + 检查点反噬**：`execute_plan` 对任何返回值都记 `ok=True` 并写入 `done`，包括 pipeline 自己产生的 `"TIMEOUT: degraded"` 与 runner 抛出的 traceback 文本。后果不止误报——续跑时 `key in done` 会**跳过失败步骤**，检查点把失败固化成"已完成"。新增 `classify_output`（形状判定：Traceback 头 / 行首 XxxError / TIMEOUT 前缀 / FAILED 前缀 / 空），仅验证通过的步骤落检查点，失败步骤必重跑。错误判定刻意不用裸关键词（`error handling` 一类正常输出不得判失败）。
- 🟠 相似度只有两路信号：共同一条**稀有能力**与共同一条**人人声明的通用能力**得分相同。新增 `sparse_similarity`（BM25 式 IDF 加权、按查询 IDF 质量归一、双向对称）与 `corpus_idf`（全库语料 IDF）；`semantic.weight_sparse` 默认 0.0 → 与 v2.3.1 分数逐位一致（新增回归测试直接复算旧公式比对）。
- 🟡 步级无重试预算：新增 `retry` / `backoff_delay`（指数退避，`retry.{attempts,base,cap,on}`），attempts=1 时 runner 调用次数与旧版完全一致；runner 抛出的异常在预算用尽后原样上抛，绝不静默。

### Added
- `core/gate.py`：四态证据门控 verified / partial / unverified / failed，退出码 0 / 2 / 3 / 1（区分"没证据"与"证据证伪"）。`gate.evidence` 可按步声明必备标记；`gate.min_evidence_chars` 挡住"返回一个词也算成功"。
- `RunState.PARTIAL`；`RunResult.gate`、`StepResult.{kind,reason,attempts}`、`ComparePair.sparse`、`FusionPlan.{absorbed,skipped,clusters}`（融合缩量从此可解释，不是静默丢弃）。
- 发布层 `run_release(..., gate=)` + `delivery.require_gate`：未验证运行在 DEPLOY 前拦截并走既有回滚。

### Tests
- 新增 `tests/test_v24_augment.py`（21 项）：族群合并、可回退、技能全覆盖留痕、失败步骤不落检查点、瞬时失败重试计数、异常必上抛、稀疏分正交性、IDF 判别力（Jaccard 盲点对照）、四态门控与严格度开关、默认分数与 v2.3.1 逐位一致、NaN 配置拒绝。
- 既有 106 项**一项未改**仍全绿 → 127/127；`scripts/selfcheck.py --preflight` 26 项 0 失败；mypy 18 模块 0 错误。

## [v2.3.1] - 2026-11-19

全盘再扫描（通读 16 模块 2649 行 + 实测复现），修复 6 个前两轮未覆盖的缺口。

### Fixed
- 🔴 发布层回滚误删用户数据：`created_target = deploy_to.exists() or not ok` 会在部署失败时 rmtree 掉部署前已存在的目标目录。改为快照 `target_existed_before`，仅回滚本次新建目标；预存在数据永不删除。
- 🔴 Config 数值字段 NaN/Inf 穿透：`float(v)<0` 等正向比较对 NaN 恒 False，绕过校验污染 timeout / 相似度权重 / 配额上限。新增统一 `_finite_number` 守卫，NaN/Inf/bool/非数值一律 ConfigError。
- 🟠 非法数值漏原生异常：`int(nan)` / `int('abc')` 抛 ValueError 而非 ConfigError，统一走 `_finite_number`。
- 🟠 同名技能比对污染：compare/fuser 以 name 为唯一键，两个同名 spec 产生自比对且 ranked 从 2 塌缩为 1。loader/compare 双层按 name 去重。
- 🟡 StateStore 锁 fd 泄漏：Windows 下锁字节初始化（fstat/write）位于 try 之前，异常时 fd 不关闭。移入 try/finally。

### Hardened
- 消费侧二次防御：utils.hybrid_similarity / comparer._pair_score / TimeoutGuard 对 duck-typed config 的 NaN 值做有限值兜底，即使绕过 Config 校验也不污染。

### Tests
- 新增 `tests/test_v231_gaps.py`（18 项）逐缺口锁定；修正 `test_release_rollback_on_failed_deploy` 的过时假设（空部署无物可回滚 → 改为创建部分残留后失败）。
- 验收：pytest 106/106、mypy 0 错误、py_compile 全通过、全链路 smoke 通过。

## [v2.3.0]

- **三阶段治理**：逐模块走完「代码重构与结构优化 → 健壮性与边界加固 → 全面测试与缺陷清零」，全程只读扫描定位改动点、每阶段独立验证。
- **重构优化**：新增 `utils.finite_float` 统一数值守卫，替换 quota/contract/loader/config 散落的裸 `float()`；合并 `ResourceLedger._restore`/`_sync_from` 与 `CircuitBreaker._refresh` 重复逻辑；澄清 `releaser.py`（调度层 RELEASE 阶段）与 `release.py`（发布层）职责；CLI `prog` 修正为当前技能名。
- **健壮加固（4 个实测复现缺陷）**：
  - NaN/Inf 配额穿透（`acquire(cpu=nan)` 曾成功、usage 变 nan）→ 无条件 `_validate_amounts` 拒绝非有限/非法/负值，禁用配额亦校验。
  - 损坏 JSON 崩溃（`read_json` / `StateStore.load` / `entry.py trace`）→ 容错降级为默认值 / 跳过损坏行并计数。
  - `load_paths([123])` 的 `AttributeError` → 非字符串元素过滤，`should_auto_trigger` 同步。
  - 损坏状态恢复：quota/circuit 的非有限持久化值中性化，不污染账本、不卡死熔断。
- **测试清零**：新增 `tests/test_v23_hardening.py`（22 项，含参数化非法值、损坏文件、非字符串输入、结构回归）；selfcheck 新增 `v230_hardening_markers` 门禁。
- **验收**：pytest 88/88、mypy 0 错误（17 文件）、py_compile 全通过、全链路 smoke（畸形输入 + 互斥降级 + NaN 降级 + residue=0）通过、selfcheck doctor/preflight 全绿。
- **回滚基线**：`_backups/longer-skill-fusion-engine_v2.2.1_pre_refactor_20261119_093103`（31 文件）。

## [v2.2.1]

- **严重1 日志重复埋点**：`Tracer.flush_jsonl` 从「追加累计事件」改为按 `(run_id, seq)` 去重追加；实测 16 事件连续 4 次 flush = `[16,0,0,0]`，最终 16 行唯一（旧版 42 行）。跨 Engine 共享 run_id 亦幂等。
- **严重2 契约字段空转**：`SkillSpec` 新增 `excludes/resources`，loader 从 SKILL.md frontmatter 解析（行内 + 块列表/映射两种写法），`contract_from_spec` 注入真实声明；互斥拦截与配额预留首次在自动路径生效。旧技能缺省仍为空、保持有效。
- **中等3 跨进程原子性**：`StateStore` 用 OS 原生文件锁（Windows `msvcrt` / POSIX `fcntl`）替换 fail-open 的 O_EXCL 自建锁；锁文件常驻、`update()` 锁内读-改-写、超时 fail-closed 抛 `StateError`。`ResourceLedger.acquire/release` 与 `CircuitBreaker` 状态变更全部进锁内临界区。实测两 worker 争抢 `cpu=1`，B 被正确拒绝。
- **中等4 续跑 digest 校验**：`executor.execute_plan` 加载时比对 `plan_digest`，不一致清空 `done`；换计划但 step.order 相同不再误跳过。
- **增强5a 协作取消**：新增 `CancellationToken` + `run_cancellable` 适配器，注入 runner 在安全点 `token.check()` 实现真协作取消（Python 线程无法强杀的官方边界）。
- **增强5b 比对性能**：`comparer` 逐技能预计算 token / 2-3gram 缓存，消除 O(n²) 循环内的重复 n-gram 工作；`pair_score_equivalent` 测试证明与原 `hybrid_similarity` 数值逐位一致（无损失剪枝）。
- 新增 `tests/test_v221_fixes.py`（14 项）：覆盖以上全部修复点。全套 **66 passed**；selfcheck doctor/preflight 全绿。
- 修复前双位置回滚快照：`_backups/longer-skill-fusion-engine_v2.2.0_pre_fix_<ts>` 与 `G:/AiSof/skill/longer-skill-fusion-engine_v2.2.0_pre_fix_<ts>`（各 39 文件）。

## [v2.2.0]

- **能力基线固化**：用本批 111 行 → 76 唯一 → 61 个真实技能实测驱动三层，能力层底座不再空转
- 新增 `references/capability-baseline.md`：五类功能分类地图（自进化内核 23 / 视频链 19 / 工具编排 12 / 编码质量 3 / 高考 3）+ 真源标注 + 学习/梳理/补全/优化/融合五步产出
- 新增 `references/unified-plan.md`：1326 对比对 → 2 冗余组 → 50 步单一方案，执行 done / 释放 residue=0 / 16 条 trace
- 新增 `references/fusion-manifest.md`：61 技能逐项分类与来源路径（只读扫描，不改源技能）
- 实测覆盖：视频链(shortvideo-studio/Remotion13/jianying/openfilm/doubao) / 自进化内核(longer-evo-core/opencode/TREA/Dumate/yanzi/huxia) / 编码质量(karpathy/code-review/loop) / 高考(gaokao-*) / 工具编排(ai-hub/llm-api-tester/cli-anything)
- 一致性修复：`test_v21_hardening.py` 版本断言改为动态 `__version__` 声明（消除历史硬编码倒退）
- 回滚快照：v2.1.0 全量 39 文件已归档至 `_backups/skill-fusion-engine_v2.1.0_<timestamp>`
- 测试：52 passed；selfcheck doctor/preflight 全绿

## [v2.1.0]

- **语义融合升级**：`utils.hybrid_similarity` 混合词面 Jaccard + 字符 2/3-gram Dice + 可配置别名；`ComparePair` 新增 `lexical/semantic` 可解释分量；关闭开关可回退 v2 行为
- **硬超时**：`TimeoutGuard.run_limited` 用 future 实现调用侧硬超时，`guard.timeout_strict=true` 时每步超时即 BLOCKED
- **跨 worker 状态**：新增 `state_store.py`（原子 JSON + O_EXCL 文件锁），`ResourceLedger` / `CircuitBreaker` 持久化到 `runtime.state_file`
- **契约严格化 + 互斥降级**：`contract.strict` 类型/空值校验，`resolve_mutex` 剔除低优先级冲突技能；`ContractCheck` 新增 `invalid/degraded`
- **四约束全链路接线**：从 `Engine.fuse` 下沉到 `Pipeline.run`，LOAD/COMPARE/FUSE/EXECUTE/RELEASE 每阶段 trace 埋点，配额/熔断/契约不再只覆盖 fuse 阶段
- **可观测性**：能力层五步全部埋点；`Tracer` 默认 run_id；Engine 增加 `doctor.semantic/guard.timeout_strict/contract.strict/runtime_state`
- selfcheck 新增 v2.1 模块与配置门禁；全部测试版本断言改为动态 `__version__`
- 保持 v1/v2 公共 API 向后兼容；测试：新增 `test_v21_hardening.py`

## [v2.0.0]

- **三层闭环体系，共用同一引擎**：能力层(学习→梳理→补全→优化→融合) / 调度层(加载→比对→融合→执行→释放) / 发布层(打包→规范化→测试→部署→归档)
- **强制约束 1 统一技能契约**：`contract.py` — inputs/outputs/tags/resources/excludes 校验 + 对称互斥拦截
- **强制约束 2 互斥+超时熔断+降级回退**：`quota.py` — CircuitBreaker(N连败OPEN→冷却→HALF_OPEN) + TimeoutGuard + fallback 开关
- **强制约束 3 资源配额管控**：`ResourceLedger` 显存/CPU/进程/句柄上限，acquire/release 幂等，超限拒绝
- **强制约束 4 全链路日志埋点**：`trace.py` — 逐层逐阶段可观测事件(脱敏/有界/可导出 JSONL)，问题可追溯
- 发布层 `release.py`：版本交付五阶段，测试/部署全注入式，部署失败自动回滚，快照留痕
- Engine 装配三层并统一接线四约束；新增 run_system/system_report/layers/trace_events
- CLI 新增 layers/release/system/trace；selfcheck 新增三层模块 + 五类约束声明门禁
- 修复：旧测试版本硬编码改动态；发布层 rollback 标志；保持 v1 的 fuse/auto/profile 向后兼容
- 测试：新增 test_v2_layers.py（契约/配额/熔断/降级/追踪/三层/发布/回滚）；全量测试绿

## [v1.0.0]

- 初始版本：多技能自动融合执行元技能
- 五阶段流水线 LOAD→COMPARE→FUSE→EXECUTE→RELEASE（finally 必释放、零残留校验）
- 自动触发：≥2 技能请求自动走统一流程，产出单一 FusionPlan，杜绝逐技能拼凑
- Jaccard 两两比对 + 并查集冗余分组 + 覆盖度排名
- 核心技能体系五步 capability profile：学习/梳理/补全/优化/融合
- 注入式执行器（核心不 shell out）+ 断点续跑 + 重放幂等
- CLI：auto/fuse/profile/stages/doctor；selfcheck 源码门禁 + preflight
- 纯标准库，无裸 except / shell=True / 硬编码路径，类型标注完整
