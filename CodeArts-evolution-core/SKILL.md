---
name: CodeArts-evolution-core
description: 龙儿自有的自进化内核。六层闭环+证据门控+四态完成判定+四层记忆(DCP巩固)+真GEPA遗传优化+4通道打包。用于需要"做事可验证、沉淀可回滚、失败可续跑、进化可解释"的复杂长任务。触发词：自进化、闭环、验收门、进化内核、断点续跑、GEPA优化、打包发布、记忆巩固。
version: 1.1.0
---

# 龙儿进化内核 yun-evo-core v1.1.0

> 融合 30+ 技能去重补漏的自有内核。核心信念：**把做过的事写下来之前，先证明做对了。**

## 三条铁律（不可覆盖）

1. **未验收，不沉淀** — 只有 gate 判定 DONE 才允许写入长期记忆；RISK 只进 HOT。
2. **预算内循环** — 轮数 / 工具调用 / 运行时长任一超限即 BLOCKED。
3. **补丁可回滚** — 任何技能修改留版本与证据，`rollback()` 永远可用，历史不可变。

## v1.1.0 本次更新（跨库搜料补全：COLD 检索空转 + 工具环路缺失）

| 缺口 | v1.0.1 实测行为 | v1.1.0 补法 | 来源 |
|------|----------------|-------------|------|
| **COLD 检索恒空**（静默失败） | `search_cold` 建了 `cold_fts` 却从不写入；空表的 MATCH 不报错，下面的 LIKE 降级因此永不触发 → 凡带 FTS5 的机器（=全部）COLD 召回都是 `[]`，且 64 项测试无一调用 `promote`/`search_cold`，所以一直活着 | 晋升即写影子表 + `reindex_cold()` 重建 + 索引落后时并入有界扫描 + 无命中才算无命中 | huxia-core 检索层 + 自有修复 |
| 中文查不中 | FTS5 `unicode61` 把连续汉字当**一个**词，单字查询永远匹配不上 | 索引 `tokenize()` 后的词袋（汉字逐字 + 英文小写词），查询词全量加引号转义防注入 | m3 + 实测 |
| 语义检索为空白 | 只有 Jaccard 字符重合度，分不清「C 盘迁移」和「通用备份策略」 | `retriever.py` 哈希技巧嵌入（字符/词 一元+二元特征，L2 归一）+ JSON 向量库 + `search_hybrid` 三路融合 | huxia-core（去 numpy 版） |
| 有 `tools` 参数但没有工具 | `llm.chat` 能发 `tools` 数组，内核里**没有任何东西能生成它**，也没有 agent 环路 | `tools.py`：从 `inspect`+类型标注推导 OpenAI schema，注册表 + 参数校验 + 环路；工具报错是数据不是崩溃 | opencode-evolution-core |
| 能力探测只会「活着吗」 | `probe()` 发一句 "Reply with exactly: OK"，答不出会不会流式/调工具/看图/上下文多长 | `probe_capabilities()` 五项分测 + 429 重测（限流≠不会）+ `max_tokens≥2048`（reasoning 吃预算）+ 本地生成 PNG 探视觉 + 有界倍增探上下文 + 结果带 TTL 落盘 | NIM 探测记忆卡 + llm-api-tester |
| 坏索引不可见 | 没有任何监控项能看出 COLD 索引空转 | `engine.retrieval_health()` 比对行数与索引数，`doctor()` 输出 `retrieval` 段并给 `fix` | 发布SOP#7 |

实测：`stats` 由 `{'cold': 4, 'cold_indexed': 0}` 变为 `{'cold': 4, 'cold_indexed': 4, 'vectors': 4}`；`search_cold("迁移 Qoder 数据")` 由 `[]` 变为 `k0(0.278)`；注入式查询 `a" OR b) OR (key`、`") OR 1=1 --` 返回 `[]` 不抛异常；`cosine(embed("验收门控"), embed("门控验收"))=0.857` 证明有序列感知；新增 65 项测试，全套 128 通过、mypy 21 文件 0 错。

## 何时使用

- 复杂多步骤任务，需要中途可恢复、结果可验收
- 需要长期记忆 + 定期巩固 + 知识验证状态管理
- 需要可解释的提示词进化（GEPA）与技能库版本管理
- 需要把 Python 项目打包为独立产物（4 通道）
- 需要 LLM 免费端点优先 + 健康探测 + 自动降级

## 快速开始（CLI）

```bash
# 健康报告
python scripts/entry.py doctor

# 验收门（criteria 为 JSON 文件）
python scripts/entry.py verify --criteria criteria.json

# 六层闭环（execute 由宿主注入，CLI 用占位执行器演示）
python scripts/entry.py run --task "重构登录模块" --criteria '[{"type":"text_matches","spec":"OK"}]'

# GEPA 提示词进化
python scripts/entry.py evolve --prompt "你是一个严谨的审查员"

# DCP 梦境巩固 / 宪法风险检查 / 打包
python scripts/entry.py dream
python scripts/entry.py guard --text "rm -rf /"
python scripts/entry.py pack --source app.py --output dist

# v1.1.0：COLD 检索 / 索引重建（升级后跑一次 reindex，旧库的影子表是空的）
python scripts/entry.py recall --query "Qoder 数据迁移 符号链接"
python scripts/entry.py recall --query "备份策略" --lexical   # 只走词面，验证融合增益
python scripts/entry.py reindex

# 源码级防复发自检 / 环境 preflight 门禁
python scripts/entry.py check
python scripts/entry.py preflight
python scripts/selfcheck.py --doctor --preflight   # SOP 健康检查入口
```

## Python API

```python
from core import Engine, Config

engine = Engine("./workspace", Config())
result = engine.run_task(
    task="修复登录 bug",
    criteria=[{"type": "text_matches", "spec": "pass"}],
    execute=lambda task: "tests pass",
)
print(result.state.value, result.exit_code if hasattr(result, "exit_code") else result.score)
```

```python
# v1.1.0：检索 / 工具 / 能力探测
engine = Engine("./workspace", Config())
engine.recall("把 C 盘 Qoder 数据迁移到 G 盘并做符号链接", limit=3)  # 混合检索(词面+向量+TF-IDF)
engine.index_memory()                                                # 升级后重建一次 COLD 索引
engine.retrieval_health()                                            # {"ok":..., "problems":[...]}

engine.register_tool(lambda path, limit: ..., name="list_files", description="列目录")
engine.agent("找出最大日志文件")                                      # 工具环路，轮次受 tools.max_rounds 约束

engine.capabilities()                       # 只读缓存，不发请求（监控安全）
engine.capabilities(refresh=True, provider="nvidia_nim")  # 真探测，会花若干次请求
```

## 模块地图（依赖单向：types ← utils ← config ← 能力层 ← engine）

| 模块 | 职责 | 融合来源 |
|------|------|---------|
| types.py | 数据契约/异常层次/枚举（四态/五级风险/知识五态） | agent-loop + mirage + huxia |
| utils.py | 原子写/脱敏/分词/Jaccard/TF-IDF/复杂度分级 | xiaoxue + yanzi |
| config.py | 默认值+YAML/JSON+校验+点号访问 | TREA |
| memory.py | 四层记忆+RLock+DCP五步巩固+三维衰减+FTS5词袋索引/扫描降级+混合检索 | m3 + eris + huxia |
| retriever.py | 无依赖哈希嵌入（字/词一元+二元、L2 归一）+ JSON 向量库（维度校验、损坏即空） | huxia-core |
| gate.py | 验收门7种条件+四档退出码+双证据 | opencode-self-evolution |
| scorer.py | 八维评分+评审器0.6/0.4融合 | TREA + xiaoxue |
| trigger.py | 五维加权+主信号保底+归一化+冷却+latch+纯只读check | yun + xiaoxue |
| distiller.py | 五分类+双重去重+质量门禁(40)+知识状态机 | xiaoxue + huxia |
| constitution.py | 三域规则+五级风险+命令/路径拦截+审计+guarded_write/rollback | TREA + mirage |
| skills.py | Tier0-3渐进加载+patch/promote/rollback+索引自愈 | yanzi + opencode |
| trajectory.py | JSONL+脱敏+轮转+Alpaca导出 | TREA |
| llm.py | OpenAI兼容+免费端点优先+429/5xx退避+无key不发请求+五能力探测(TTL缓存)+错误归类 | llm-api-tester + NIM |
| tools.py | 由签名推导 tool schema + 注册表(危险位) + 参数校验 + 工具环路(轮次/输出上限) | opencode-evolution-core |
| errors.py | EROS六类错误恢复+指数退避+熔断 | yun |
| evolver.py | 真GEPA遗传(种群/交叉/变异/收敛)+L1-L4飞轮 | yanzi + hermes |
| packaging.py | 4通道打包(bytecode/JIT/Nuitka/PyInstaller) | opencode-evolution-core |
| workflow.py | 六阶段闭环+断点续跑+预算护栏+短任务简化 | shortvideo + agent-loop |
| logger.py | OK/INFO/WARN/FAIL 四级日志+stderr隔离+脱敏 | 发布SOP#7 |
| engine.py | 稳定API装配 + doctor监控 + preflight安全门 | 自有 |

## 与旧方案 v6.0 的差异（增强点）

- 补齐**打包策略**（v6 空白）— packaging.py 4 通道
- 补齐**记忆巩固算法**（v6 仅四字）— DCP REPLAY→FILTER→LINK→COMPRESS→SURFACE
- 补齐**结构化异常恢复**（v6 仅异常层次一行）— EROS 六类 + 熔断
- 补齐**知识验证状态机**（v6 仅技能 patch）— 5 态 + 流转白名单 + verification_score
- 补齐**异步/分级加载**（v6 同步）— Tier0-3 + 双 Agent 可选钩子
- 增强**完成判定**（v6 二值 gate）— 四态 + 双证据 + 四档退出码
- 增强**断点续跑**（v6 无）— pipeline_state.json schema v2 原子落盘
- 增强**防复发**（v6 无）— selfcheck.py 源码级门禁

## 能力边界（明确不做什么）

- `command` 类型验收门是**校验命令**，不是沙箱；危险命令由 constitution 拦截，但不提供进程隔离。**v1.1.0 仍未补**：`G:\AiSof\skill` 全库检索无一处进程隔离/资源沙箱实现，没有可移植的源，只能声明边界（要做需另起：Job Object / 容器 / seccomp 级别）。
- 本地 GPU 为 G610 1G，**不做本地模型训练**；L4 只导出 Alpaca 数据供外部训练。
- 无 key 时不发 LLM 请求；免费端点需联网验活，沙箱代理可能 502（`llm.bypass_proxy` 直连）。
- 语义检索为**本地哈希嵌入**（256 维 hashing trick），不是真模型向量：能区分词序与主题、抗不住同义改写；要更好效果需接外部 embedding provider，`retriever.embed` 是替换点。
- 工具环路靠**模型自觉停止**，`tools.max_rounds` 只是兜底；不做工具间依赖编排（那是融合引擎调度层的事）。
- 能力探测的结论受**当期限流/代理**影响：归类为 `rate_limited` 会重测一次，但不保证二次也不被限。

## 安全开关（SOP #8，默认拒绝）

`config.yaml` 的 `safety:` 块：

| 键 | 默认 | 作用 |
|----|------|------|
| `credits_confirmed` | `false` | 耗积分的 `llm.chat()` 前置门；未置 true 直接拒绝 |
| `allow_live_llm` | `true` | 总闸；false 时 `probe()`/`chat()` 全部拒绝（含健康检查） |
| `preflight_required` | `true` | 配置/环境不满足时 FAIL 并给修复指引，不静默降级 |
| `tools.allow_dangerous` | `false` | 注册为 dangerous 的工具默认不进 `specs()`，`execute()` 也要求 `approved=true` |
| `tools.max_rounds` | `4` | 工具环路轮次上限，防跑飞烧积分 |
| `llm.min_gap_seconds` | `0.0` | 两次出站请求最小间隔；对易限流端点调大可避免「限流被误判为不会」 |
| `llm.bypass_proxy` | `false` | true 时用直连 opener，绕开沙箱代理 502 |
| `llm.probe_cache_ttl_seconds` | `86400` | 能力探测结果有效期，超期重探；设 0 等于禁用缓存 |

健康检查 `probe()` 免 `credits_confirmed`（监控空闲时仍可用），但服从 `allow_live_llm` 总闸；`probe_capabilities()` 同样免 credits、同样服从总闸，`engine.capabilities()` 默认只读缓存因此零成本。

## 验收标准

1. `python scripts/selfcheck.py --doctor --preflight` → failed=0
2. `python -m pytest tests -q` 全绿（含边界/异常/并发/SOP加固/v1.1.0补全）
3. 未验收不沉淀：RISK 只进 HOT，DONE 才进 COLD
4. 危险命令 100% 被拒并留审计
5. 密钥脱敏 100%
6. rollback 永远可用，历史不可变
7. 未确认 credits 时不出站 LLM 请求；preflight 失败给出 fixes
8. **COLD 可检索**：`retrieval_health().ok` 为 true；`cold_indexed < cold` 时 doctor 报 `fts_index_stale` 并给出 `engine.index_memory()`
9. 工具失败返回结构化 `ToolResult(success=False)`，环路不因单个工具异常中断
10. 无 key / 无网络时 `probe_capabilities()` 走 `no_url_or_key` 短路，绝不发请求
