---
name: opencode-evolution-core
description: |
  融合 20+ 自进化技能体系的精华，去重、重构、优化后的统一引擎。
  核心能力：六层闭环工作流、三层进化飞轮、五层记忆架构、八维度质量评分、
  触发检测引擎、知识蒸馏去重、宪法安全网关、四角色协作、15工具集成、
  Karpathy 编码原则。
  融合来源：yanzi-hermes-workflow, yun-unified-evolution-agent, mirage-se-v2,
  xiaoxue-self-evolution, TREA-hermes-unified, yun-hermes-workflow,
  hermes-agent-自进化机制, runtime-evolution, karpathy-guidelines,
  evolving-agent, hermes-evolver, code-review-checklist, llm-api-tester,
  opencode-self-evolution。
  触发词：自我进化、闭环、沉淀、复用、反思、优化、知识管理、进化飞轮、
  代码生成、代码审查、重构、Karpathy、宪法验证、质量评估、八维度、
  触发检测、知识蒸馏、去重、四角色、策略图谱、因果反思。
version: 3.0.0
author: opencode (融合自 20+ 自进化技能体系)
alwaysApply: true
---
# OpenCode Evolution Core v3.0 — 统一自进化引擎

融合 20+ 自进化技能体系，去冗余、修 bug、规范化后的纯净核心。

## 一、架构全景

```
┌─────────────────────────────────────────────────────────────────────┐
│                   OpenCode Evolution Core 统一架构                    │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│ Layer 8: 安全对齐治理层                                             │
│   宪法验证网关 | 三域规则 | 操作审计                                  │
│                                                                     │
│ Layer 7: 自进化引擎层 — 三层飞轮 × 五步演化                          │
│   L1运行时: 技能生成/Patch迭代 │ L2系统级: GEPA/提示优化              │
│   L3模型级: 轨迹回流                                              │
│                                                                     │
│ Layer 6: 学习飞轮层 — 事件队列 → 策略提取 → 策略图谱                  │
│                                                                     │
│ Layer 5: 元认知反思层 — 八维度质量评分 + 三阶反思                     │
│                                                                     │
│ Layer 4: 行动执行层 — 六层闭环 + 四角色协作                           │
│   Observe → Reuse → Execute → Reflect → Deposit → Flow              │
│   Orchestrator | Researcher | Builder | Writer                       │
│                                                                     │
│ Layer 3: 代码全生命周期层 — Karpathy原则 + 代码审查                    │
│                                                                     │
│ Layer 2: 动态记忆系统 — L0~L4 五层记忆                               │
│                                                                     │
│ Layer 1: 感知意图层 — 场景识别 + 触发检测                             │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

## 二、六层闭环工作流

| 阶段 | 功能 | 输出 |
|------|------|------|
| Observe | 场景识别、意图解析、关键词提取 | ObservedContext |
| Reuse | 关键词/正则/语义三级匹配，成功率加权 | ReuseMatch |
| Execute | 复用优先，否则全新执行 | ExecutionResult |
| Reflect | 八维度评分(0-100)，等级S/A/B/C/D | QualityResult |
| Deposit | SHA256+Jaccard去重，五分类蒸馏 | DepositResult |
| Flow | 日志记录、指标统计、进化触发检查 | FlowSummary |

## 三、八维度质量评分

| 维度 | 权重 | 评估方法 |
|------|------|----------|
| 对话深度 | 20% | 长度、深度关键词、结构化 |
| 知识广度 | 15% | 领域关键词覆盖 |
| 新颖性 | 15% | 创新关键词 |
| 可信度 | 15% | 确定性表达(+) vs 不确定性(-) |
| 知识密度 | 10% | 段落/要点/句号计数 |
| 多样性 | 5% | 多来源、多方案对比 |
| 可行动性 | 10% | 步骤关键词、编号列表 |
| 深度分析 | 10% | 分析/对比/推导关键词 |

等级: S(≥90) A(≥75) B(≥60) C(≥40) D(<40)

## 四、三层进化飞轮

| 层级 | 周期 | 触发条件 | 输出 |
|------|------|----------|------|
| L1 运行时 | 任务内 | 工具>5次/错误恢复/用户纠正 | 技能/Patch |
| L2 系统级 | 每10轮 | Periodic Nudge | 提示优化 |
| L3 模型级 | 天级 | 批量轨迹导出 | 训练数据 |

## 五、五层记忆系统

| 层级 | 名称 | 存储 |
|------|------|------|
| L0 | 提示记忆 | MEMORY.md(2200字符) + USER.md(1375字符) |
| L1 | 会话归档 | SQLite + FTS5 |
| L2 | 技能库 | skills/{domain}/*.yaml |
| L3 | 向量检索 | TF-IDF/LanceDB |
| L4 | 用户画像 | user_profile.json |

## 六、触发检测引擎

| 条件 | 权重 | 阈值 |
|------|------|------|
| error_rate | 25% | 错误率 > 10% |
| knowledge_gap | 30% | 未解问题 ≥ 2 |
| performance_drop | 20% | 性能下降 ≥ 10% |
| time_based | 10% | 距上次进化 ≥ 7天 |
| proactive | 15% | 距上次检查 ≥ 24h |

决策: ≥40启动 | ≥60高优先级 | ≥80紧急

## 七、四角色协作

| 角色 | 职责 |
|------|------|
| Orchestrator | 任务拆解、场景识别、路由决策 |
| Researcher | 搜索验证、交叉对比、技术调研 |
| Builder | 代码实现、调试修复、测试验证 |
| Writer | 文档输出、结构化表达、报告生成 |

## 八、Karpathy 编码原则

1. **Think Before Coding** — 明确假设，呈现多种解释
2. **Simplicity First** — 不添加未请求功能，不为单次使用创建抽象
3. **Surgical Changes** — 只改必须改的，不重构没坏的东西
4. **Goal-Driven Execution** — 定义可验证成功标准

## 九、API 接口

```python
from core.engine import EvolutionEngine

engine = EvolutionEngine(base_path="./data")

# 六层闭环
result = engine.run("帮我分析系统架构")

# 检查演化
trigger = engine.check_evolution()

# 获取统计
stats = engine.get_stats()
```

## 十、融合来源与变更

| 来源 | 版本 | 融合内容 |
|------|------|---------|
| yanzi-hermes-workflow | v3.1 | 六层闭环 + 八维度评分 + 触发检测 |
| yun-unified-evolution-agent | v1.0 | 八层架构 + 三层飞轮 + 四角色 |
| mirage-se-v2 | v2.3 | 三阶反思 + 宪法安全 |
| xiaoxue-self-evolution | v3.6 | 15工具 + 性能优化 |
| yun-hermes-workflow | v3.0 | HermesV3 引擎实现 |
| karpathy-guidelines | - | 编码四原则 |
| code-review-checklist | v3.0 | 五阶段审查流程 |

## 修复的 Bug

1. **trigger_engine.py:225** — Python 注释语法错误（中文未加 `#`）
2. **knowledge_distiller.py:174** — `text_lower` 对中文关键词无效
3. **deduplication.py:88-89,141-142** — 哈希索引重复插入
4. **websearch** — 模拟实现替换为真实请求框架
5. **各模块全局实例模式** — 统一为显式初始化
