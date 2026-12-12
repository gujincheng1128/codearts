---
name: CodeArts-self-evolution
description: 三层闭环统一技能引擎。以技能功能分类融合为核心，用同一引擎承载整套技能体系：能力层(学习→梳理→补全→优化→融合)、调度层(加载→比对→融合→执行→释放)、发布层(打包→规范化→测试→部署→归档)。多技能复合任务自动走一条流水线产出单一执行方案、结束即释放，并强制统一契约/互斥熔断降级/资源配额/全链路日志。触发词：多技能、技能融合、融合执行、自动融合、三层闭环、统一引擎、核心技能体系、能力体系、技能梳理、版本交付、技能打包发布。
version: 2.4.0
---

# 三层闭环统一技能引擎 yun-skill-fusion-engine v2.4.0

> 元技能：**一个引擎，三层闭环**。技能按功能分类融合，全程共用同一引擎与同一套契约。
> 核心信念：多技能需求 ≠ 逐个跑再拼结果；能力持续沉淀、任务单一方案、发布全程留痕。

## v2.4.0 本次更新（跨库搜料补全：融合退化 + 执行无证据）

> 在 `G:\AiSof\skill` 全盘检索可移植实现，逐条实测复现后补全 5 个缺口。127 测试全绿（106 旧 + 21 新，无一项旧测试被改动）。

| 级别 | 缺口 | 修复 |
|---|---|---|
| 🔴 严重 | **FUSE 退化成排队**：comparer 专门产出的 `redundancy_groups` 从未被 fuser 读取，同族技能仍各占一步，只跳过能力全重复者 | `fuser.py` 以族群为融合单元（能力取并集，ranked 最前者作代表），步骤数=融合单元数；`absorbed`/`skipped`/`clusters` 留痕可审计；`fuse.group_merge=false` 可回退旧行为 |
| 🔴 严重 | **EXECUTE 无条件成功**：runner 只要返回字符串就记 `ok=True` 并写入 `done`，超时降级与 traceback 同样被记为已完成，续跑因此**永久跳过失败步骤** | `classify_output` 按形状（Traceback 头 / 行首 XxxError / TIMEOUT 前缀）判 ok-empty-timeout-error-failed；仅验证通过的步骤落检查点，失败步骤必重跑 |
| 🟠 中 | 没有证据门控：EXECUTE 返回即 `done`，「跑完」与「做完」不可区分 | 新增 `core/gate.py` 四态判定（verified/partial/unverified/failed，退出码 0/2/3/1）；`gate.evidence` 支持按步声明必备标记；`gate.strict` 默认关闭，历史行为不变 |
| 🟠 中 | 相似度只有词面+字符 n-gram：共同一条**稀有**能力与共同一条**人人都有的**通用能力同分 | 第三路正交信号 BM25 式 IDF 加权稀疏重合（`sparse_similarity`）+ 全库语料 IDF（`corpus_idf`）；`semantic.weight_sparse` 默认 0 → 旧分数逐位不变 |
| 🟡 轻 | 步级无重试无退避，瞬时失败直接落账 | `retry` / `backoff_delay` 工具函数 + `retry.{attempts,base,cap,on}` 配置；attempts=1 时 runner 调用次数与旧版完全一致 |

实测（本机 `G:\AiSof\skill` 五份技能）：COMPARE 检出 1 个冗余族群 → FUSE 产出 **3 步**（v2.3.1 为 5 步），两份 evo-core 副本显式记入 `absorbed`；发布层开启 `delivery.require_gate` 后，未验证运行在 DEPLOY 前即被拦下并回滚。

## v2.3.1 历史更新（全盘再扫描：6 个新缺口查漏补缺）

> 通读 16 模块 2649 行 + 实测复现，修复 6 个前两轮未覆盖的缺口。106 测试全绿、mypy 0 错误。

| 级别 | 缺口 | 修复 |
|---|---|---|
| 🔴 严重 | 发布失败回滚删除**部署前已存在**的目标目录（数据丢失） | `release.py` 快照 `target_existed_before`，仅回滚本次新建目标；预存在数据永不删除 |
| 🔴 严重 | Config 数值字段 NaN/Inf 穿透 `float(v)<0` 正向校验 | 统一 `_finite_number` 守卫，NaN/Inf/bool/非数值一律 `ConfigError` |
| 🔴 严重 | NaN 污染 timeout（不超时）/ 相似度（verdict 错判） | Config 校验 + 消费侧（utils/quota/comparer）双重防御 |
| 🟠 中 | `int(nan)`/`int('abc')` 漏原生 `ValueError` | `_finite_number` 统一异常类型 |
| 🟠 中 | 同名技能 → 自比对 + ranked 塌缩（2→1） | `load_paths`/`compare` 双层按 name 去重 |
| 🟡 轻 | `StateStore.locked` 锁字节初始化在 try 前，失败泄漏 fd | fstat/write 移入 try/finally |

新增 `tests/test_v231_gaps.py`（18 项）逐缺口锁定；修复回滚语义时同步更新旧测试的过时假设（空部署无物可回滚）。

## v2.3.0 历史更新（三阶段治理：重构 → 加固 → 测试清零）

> 逐模块走完「代码重构与结构优化 → 健壮性与边界加固 → 全面测试与缺陷清零」全流程。88 测试全绿、mypy 0 错误。

**一、代码重构与结构优化**
- 统一数值守卫 `utils.finite_float`，消除 quota/contract/loader/config 散落的裸 `float()` 转换（拒绝 NaN/Inf，单一真相源）。
- `ResourceLedger._restore` 与 `_sync_from` 合并为单一镜像重建路径；`CircuitBreaker` 抽出 `_refresh()` 合并 state/before_call 的重复 reload+age 逻辑。
- 明确 `releaser.py`（调度层 RELEASE 阶段：释放句柄）与 `release.py`（发布层：版本交付）的职责边界（仅 docstring，不改 import）。
- CLI `prog` 修正为 `longer-skill-fusion-engine`（旧名遗留）；entry.py 精简 trace 读取分支。

**二、健壮性与边界加固（4 个实测复现缺陷）**
- 🔴 NaN/Inf 配额穿透：`acquire(cpu=nan)` 曾成功并把 usage 污染成 nan → 新增无条件 `_validate_amounts`，非有限/非法/负值全部拒绝（禁用配额时也校验）。
- 🔴 损坏 JSON 崩溃：`read_json`、`StateStore.load`、`entry.py trace` 遇截断/乱码文件曾抛异常 → 全部容错降级并计数跳过行。
- 🟠 畸形输入崩溃：`load_paths([123])` 曾 `AttributeError` → 非字符串元素跳过；`should_auto_trigger` 同步加固。
- 🟠 损坏状态恢复：quota/circuit 从文件恢复时非有限值（nan usage / nan opened_at）中性化为 0，不再永久污染账本或卡死熔断。

**三、全面测试与缺陷清零**
- 新增 `tests/test_v23_hardening.py`（22 项）：有限值守卫、配额非法值参数化、损坏状态/JSON 容错、非字符串路径、frontmatter NaN、CLI trace 容错、结构回归。
- 交付验收：pytest **88/88**、mypy **0 错误**、py_compile 全通过、全链路 smoke（畸形输入+互斥降级+NaN 降级+零残留）通过。

## v2.2.1 历史更新（缺陷修复 + 边界增强）

> 基于 2582 行核心代码走查 + 实测复现，修复 4 项缺陷、增强 2 项设计边界。66 测试全绿。

| 级别 | 问题 | 修复 |
|---|---|---|
| 🔴 严重 | 全链路日志重复埋点（16 事件被写成 42 行） | `Tracer.flush_jsonl` 按 `(run_id, seq)` 去重追加，重复 flush 幂等 |
| 🔴 严重 | 契约互斥/资源声明在自动流程空转 | SKILL.md frontmatter 新增 `excludes:` / `resources:`，loader 解析后注入契约 |
| 🟠 中等 | 跨进程配额/熔断 best-effort（fail-open + 后写覆盖） | `StateStore` 换 OS 原生文件锁 + 锁内读-改-写，超时 fail-closed；两 worker 实测互斥 |
| 🟠 中等 | 断点续跑不校验 plan_digest（换计划误跳过） | `executor` 加载时比对 digest，不一致清空 done 重新执行 |
| 🟡 增强 | 硬超时后 worker 线程无法停 | 新增 `CancellationToken` / `run_cancellable` 协作取消接口（注入 runner 在安全点 check） |
| 🟡 增强 | compare O(n²) 无优化 | 逐技能预计算 token/n-gram 缓存（严格等价，数值逐位一致，降低常数因子） |

新增 14 项回归测试 `tests/test_v221_fixes.py`：trace 幂等、frontmatter 解析、互斥自动拦截、原子状态、原子配额、锁超时 fail-closed、digest 续跑/重置、协作取消、预计算等价性。

## v2.2 历史更新（能力基线固化）

> 用本批 **111 行 → 76 唯一 → 61 个真实技能** 实测驱动三层，把能力层底座填实并归档。

- 能力层产出 `references/capability-baseline.md`：五类功能分类地图（自进化内核 23 / 视频链 19 / 工具编排 12 / 编码质量 3 / 高考 3）+ 真源标注 + 五步能力产出。
- 调度层产出 `references/unified-plan.md`：1326 对比对、2 个冗余组、50 步单一方案、执行完成后零残留释放。
- 来源清单 `references/fusion-manifest.md`：61 技能逐项分类与路径，只读扫描不改源。
- 实测：LOAD 52 / FUSE 50 步 / EXECUTE done / RELEASE residue=0 / 熔断未触发 / 16 条 trace 埋点。

## v2.1 硬核增强（历史）

| 旧短板 | v2.1 处理 | 配置/接口 |
|---|---|---|
| 语义融合仅词面 Jaccard | 词面 Jaccard + 字符 2/3-gram Dice + 别名扩展的混合相似度 | `semantic.*`、`ComparePair.lexical/semantic` |
| 超时只是软告警 | 每步调用侧硬超时（`TimeoutGuard.run_limited`），可选 BLOCKED | `guard.timeout_strict` |
| 配额/熔断仅进程内存 | 原子 JSON 状态 + 文件锁，跨 worker 共享 | `runtime.state_file` |
| 四约束主要接在 `fuse()` | 全量接线到 `Pipeline.run` 五阶段，每步 trace 埋点 | `engine.pipeline` 注入 |
| 契约校验弱 | 严格类型/空值校验 + 互斥降级剔除低优先级技能 | `contract.strict`、`ContractCheck.invalid/degraded` |
| 多 worker 不可见 | `Tracer` 默认 run_id + JSONL 追加，状态落盘 | `trace.jsonl` / `runtime_state.json` |

## 三层闭环体系

```
能力层 CAPABILITY  学习 → 梳理 → 补全 → 优化 → 融合        （长期底座，产出标准元数据/能力基线/最佳实践）
调度层 DISPATCH    加载 → 比对 → 融合 → 执行 → 释放        （复合任务实时运行，单一方案，结束即释放）
发布层 RELEASE     打包 → 规范化 → 测试 → 部署 → 归档        （版本交付，快照留痕，失败可回滚）
```

- **能力层**（`capability.py`）：把技能集派生为 `CapabilityProfile`——长期迭代的统一底座，是调度层的能力来源。
- **调度层**（`loader/comparer/fuser/executor/releaser/pipeline.py`）：≥2 技能自动触发（阈值可配），只产出**一份** `FusionPlan` 并执行；`RELEASE` 在 `finally` 必执行、零残留。
- **发布层**（`release.py`）：版本交付流水线，测试/部署全注入式（核心绝不 shell out）；部署失败自动回滚快照。
- 三层共用同一 `Engine` 实例（同一 Config / Tracer / Ledger / Circuit / Contracts）。

## 四大强制约束（跨层生效）

| # | 约束 | 模块 | 实现 |
|---|------|------|------|
| 1 | 统一技能契约规范 | `contract.py` | 入参 inputs / 出参 outputs / 标签 tags / 资源声明 resources / 互斥清单 excludes；校验 + 对称互斥拦截 |
| 2 | 互斥拦截 + 超时熔断 + 降级回退 | `quota.py` | `CircuitBreaker`(N 连败 OPEN→冷却→HALF_OPEN)、`TimeoutGuard`、`fallback` 开关（默认 degrade_to=local） |
| 3 | 资源配额管控 | `quota.py` | `ResourceLedger` 显存(MB)/CPU(核)/进程/句柄 上限，acquire/release 幂等，超限拒绝 |
| 4 | 全链路日志埋点 | `trace.py` | `Tracer` 逐层逐阶段可观测事件（run_id/层/阶段/结果/耗时/脱敏），可导出 JSONL，问题可追溯 |

> 所有约束在 `engine.py` 统一接线，而非散落在各模块；默认安全（互斥/配额/熔断启用，fallback 可控）。

## 快速开始（CLI）

```bash
python scripts/entry.py layers                 # 列出三层 + 调度五阶段
python scripts/entry.py doctor                 # 三层健康 + 四约束状态
python scripts/entry.py auto <p1> <p2> --task "多技能任务"   # 自动触发调度层
python scripts/entry.py fuse <p1> <p2> --task "统一方案"      # 强制完整五阶段
python scripts/entry.py profile <p1> <p2> <p3>               # 能力层五步
python scripts/entry.py release <src-dir> --target <install-dir>  # 发布层五阶段
python scripts/entry.py system <p1> <p2> --source <src-dir>      # 三层次序全跑
python scripts/entry.py trace                  # 导出全链路埋点
python scripts/selfcheck.py --doctor --preflight               # 门禁：三层模块 + 四约束声明
```

## Python API

```python
from core import Engine, Config, Layer

e = Engine("./workspace", Config())

# 能力层：长期底座
profile = e.profile(["G:/a/skill-x", "G:/a/skill-y"])

# 调度层：单一执行方案（含契约/互斥/配额/熔断/全链路追踪）
result = e.fuse("统一两份审查清单", ["G:/a/skill-x", "G:/a/skill-y"],
                runner=lambda detail: "...", resources={"gpu_memory": 512})
print(result.state.value, result.released, len(result.plan.steps))

# 发布层：版本交付（测试/部署可注入，失败回滚）
release = e.release("G:/a/skill-x", test_runner=lambda s: True)

# 系统总览（一个引擎，三层）
report = e.system_report()
print(report.layers, report.trace_events, report.circuit_open)
```

## 数据契约

- `SkillContract`：inputs / outputs / tags / resources / excludes / version —— 系统内每个技能的统一契约。
- `RunResult` / `CapabilityProfile` / `ReleaseResult` / `SystemReport`：三层出参，均可 `to_dict()` 落 JSON。
- `TraceEvent`：全链路事件（seq / layer / stage / ok / detail / ts / run_id）。

## 设计边界

- **只读加载**：LOAD 仅解析 SKILL.md，不执行技能代码、不 shell out。
- **单一方案**：FUSE 输出一个 plan，executor 只跑这一份，杜绝结果拼凑。
- **必释放**：调度层 RELEASE 在 `finally`，异常也释放，回执可审计。
- **安全默认**：互斥/配额/熔断启用；熔断 OPEN 时经 `fallback` 降级；发布部署失败自动回滚。
- 能力比对为「词面 Jaccard + 字符 n-gram Dice + 别名」混合分（v2.1），v2.4 起可叠加第三路 BM25 式 IDF 加权稀疏分；仍是词法语义，不调用外部向量库/LLM，零密钥零联网。
- 硬超时是调用侧 future 超时：调用方不会被拖过预算，但 Python 线程无法强杀；v2.2.1 提供 `CancellationToken` + `run_cancellable`，注入 runner 在安全点 `token.check()` 可真正停止长任务（协作式，非强杀）。
- 跨 worker 状态为原子 JSON + **OS 原生文件锁**（Windows `msvcrt` / POSIX `fcntl`）：锁文件常驻不删除，读-改-写全程持锁，超时 fail-closed 抛 `StateError`；配额/熔断跨 worker 真互斥（v2.2.1 修复）。
- 比对仍为 O(n²) 算法，但逐技能 token/n-gram 预计算缓存消除了常数因子中的重复工作，数值与原 `hybrid_similarity` 逐位一致；超大规模（>千级）仍建议分批喂入。
- 数值边界（v2.3）：所有资源量经 `finite_float` 校验，NaN/Inf/负值/非法字符串一律拒绝（即使配额关闭）；损坏的 JSON 状态文件与畸形路径输入均容错降级，不崩溃、不污染账本。
- `contract.strict` 默认关闭以兼容旧技能；开启后未声明 inputs/outputs/tags/resources/excludes 的技能会被降级剔除或拦截。
- **v2.4 仍存的边界**（跨库检索确认无可移植实现，需自研）：
  - 比对剪枝只对「完全不相交」的技能对生效（Jaccard=0 是精确下界）；带阈值的精确前缀过滤（prefix filtering）尚无成熟纯标准库实现，>千级技能仍需分批喂入。
  - 门控判定依据是 runner 返回的文本形状，无法验证「文本为真」——需要外部证据时，用 `gate.evidence` 声明必备标记，或让 runner 自己返回可校验产物（哈希/路径/差异）。
  - 融合单元的粒度等于 comparer 的族群粒度：族群由 `overlap_redundant` 阈值决定，阈值过松会把互补技能并进同一步；调低 `overlap_redundant` 或 `weight_sparse` 观察分组变化。
