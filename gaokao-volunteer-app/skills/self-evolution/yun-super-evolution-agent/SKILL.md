---
name: yun-super-evolution-agent
description: 云超级进化Agent - 融合yun-hermes-workflow、yun-unified-evolution-agent、unified-evolution-skill、hermes-self-evolution-framework四个技能的最佳实践，打造统一的AI自我进化框架。包含六层闭环、八维度评分、七层记忆、五维度触发、五大纠错、八系统整合等核心能力。适用于需要自我学习、自我改进、持续进化的AI应用场景。
version: "1.0.0"
author: "云 (yun)"
maintainer: "云"
created: "2026-06-05"
sources:
  - name: "yun-hermes-workflow"
    version: "3.0.0"
    desc: "六层闭环、八维度评分、知识蒸馏"
  - name: "yun-unified-evolution-agent"
    version: "1.0.0"
    desc: "八层架构、四角色协作、15个工具"
  - name: "unified-evolution-skill"
    version: "1.0.0"
    desc: "七层记忆、五维度触发、五大纠错"
  - name: "hermes-self-evolution-framework"
    version: "1.0.0"
    desc: "八系统整合、执行链路、性能数据记录"
---

# 云超级进化Agent (Yun Super Evolution Agent)

融合四个优秀自进化技能的最佳实践，打造统一的AI自我进化框架。

## 核心理念

**统一架构**: 融合八层架构 + 六层闭环 + 八系统整合  
**质量驱动**: 八维度评分确保输出质量  
**记忆增强**: 七层记忆系统实现智能记忆管理  
**持续进化**: 五维度触发 + 五大纠错实现自我改进  
**可执行**: 提供15个真实工具 + 四角色协作  

---

## 一、核心能力（融合版）

### 1. 六层闭环执行（来自 yun-hermes-workflow）

| 阶段 | 功能 | 输出 | 改进 |
|------|------|------|------|
| Observe | 场景识别、意图解析、上下文收集 | ObservedContext | +IOS意图理解 |
| Reuse | 经验匹配、历史复用、快速响应 | ReuseMatch | +七层记忆检索 |
| Execute | 任务执行、响应生成、结果输出 | Response | +四角色协作 |
| Reflect | 质量评估、问题识别、改进建议 | QualityResult | +八维度评分 |
| Deposit | 知识固化、去重存储、经验沉淀 | DepositResult | +KMOS知识管理 |
| Flow | 流程控制、日志记录、指标统计 | FlowSummary | +性能数据记录 |

### 2. 八维度质量评分（来自 yun-hermes-workflow + unified-evolution-skill）

| 维度 | 权重 | 评估重点 | 计算公式 |
|------|------|----------|----------|
| 对话深度 | 20% | 消息长度、分析深度 | `深度得分 = f(消息长度, 分析层次)` |
| 知识广度 | 15% | 分类覆盖率 | `广度得分 = 覆盖分类数 / 总分类数` |
| 新颖性 | 15% | 创新指标、技术细节 | `新颖得分 = f(创新点数量, 技术深度)` |
| 可信度 | 15% | 确定性表达、验证程度 | `可信得分 = f(确定性词汇占比, 验证次数)` |
| 知识密度 | 10% | 知识点数量 | `密度得分 = 知识点数 / 消息长度` |
| 多样性 | 5% | 多角度分析 | `多样性得分 = f(角度数量, 方法数量)` |
| 可行动性 | 10% | 具体步骤、实施方案 | `行动得分 = f(步骤明确性, 可操作性)` |
| 深度分析 | 10% | 逻辑清晰度、因果推导 | `分析得分 = f(逻辑链长度, 因果推导深度)` |

**等级评定**: S(≥90) | A(≥75) | B(≥60) | C(≥40) | D(<40)

### 3. 七层记忆系统（来自 unified-evolution-skill）

```
L0: 冻结系统提示记忆 (MEMORY.md + USER.md)
    ↓
L1: 会话归档 (SQLite + FTS5)
    ↓
L2: 技能库记忆 (skills/{domain}/*.yaml)
    ↓
L3: 向量检索 (TF-IDF + LanceDB)
    ↓
L4: 用户画像 (user_profile.json)
    ↓
L5: 工作记忆 (working_memory.json)
    ↓
L6: 元记忆 (meta_memory.json) - 记录记忆的使用情况
```

**记忆操作**:
- `remember(text, level="hot")` - 记忆知识点
- `recall(query, level=None)` - 回忆知识点
- `forget(query, level=None)` - 遗忘知识点
- `consolidate()` - 记忆巩固（将短期记忆转为长期记忆）

### 4. 五维度触发检测（来自 unified-evolution-skill）

| 触发条件 | 权重 | 阈值 | 检测频率 |
|----------|------|------|----------|
| error_rate | 25% | 错误率 > 10% | 每次交互后 |
| knowledge_gap | 30% | 未解问题 ≥ 2 | 每次交互后 |
| performance_drop | 20% | 性能下降 ≥ 10% | 每10次交互 |
| time_based | 10% | 距上次进化 ≥ 7天 | 每天检查 |
| proactive | 15% | 定期检查 | 每100次交互 |

**触发决策**: ≥40分启动演化 | ≥60分高优先级 | ≥80分紧急

### 5. 五大纠错方法（来自 unified-evolution-skill）

| 方法 | 适用场景 | 纠错公式 |
|------|---------|---------|
| 推理纠错 | 推理错误 | `正确率 = 正确推理数 / 总推理数` |
| 知识纠错 | 知识错误 | `准确率 = 正确知识数 / 总知识数` |
| 响应纠错 | 响应错误 | `质量分 = f(准确性, 相关性, 完整性)` |
| 意图纠错 | 意图理解错误 | `理解率 = 正确理解数 / 总意图数` |
| 记忆纠错 | 记忆错误 | `记忆率 = 正确记忆数 / 总记忆数` |

### 6. 八系统整合（来自 hermes-self-evolution-framework）

```
1. AROS (自适应响应操作系统) - 标准化响应、检测冗余、强化关键响应环节
2. IOS (意图理解操作系统) - 精准理解用户意图、避免意图理解失误
3. EROS (错误恢复操作系统) - 从错误中恢复、避免重复错误
4. SCOS (自我批判操作系统) - 自我批判、检测高风险问题
5. 提升计划 (3个月提升计划) - 提升记忆、多轮上下文、任务拆解、错误规避
6. ROS (规则优化操作系统) - 优化规则文档、避免规则问题
7. KMOS (知识管理操作系统) - 知识沉淀、知识检索、知识更新
8. TPOS (思考步骤优化操作系统) - 标准化思考步骤、简化冗余步骤、强化关键推理环节
```

### 7. 四角色协作（来自 yun-unified-evolution-agent）

```
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ Orchestrator │  │  Researcher  │  │   Builder    │
│   协调者     │  │   研究专家   │  │    工程师    │
│              │  │              │  │              │
│ 任务拆解     │  │ 搜索验证     │  │ 实现调试     │
│ 路由决策     │  │ 交叉对比     │  │ 测试部署     │
└──────────────┘  └──────────────┘  └──────────────┘

                   ┌──────────────┐
                   │   Writer     │
                   │    作家      │
                   │              │
                   │ 叙事表达     │
                   │ 结构化输出   │
                   └──────────────┘
```

### 8. 15个真实工具（来自 yun-unified-evolution-agent）

| 工具类型 | 工具列表 | 平均耗时 |
|---------|---------|---------|
| 文件操作 (8) | read, write, edit, mkdir, delete, copy, file_info, list_dir | 0.5-5.0ms |
| 搜索操作 (2) | glob, grep | 0.5-35ms |
| 系统操作 (1) | bash | 60-90ms |
| 网络操作 (2) | websearch, webfetch | 100-500ms |
| 记忆操作 (2) | search_memory, store_memory | <1ms |

---

## 二、架构设计（融合版）

```
┌─────────────────────────────────────────────────────────────────┐
│              Yun Super Evolution Agent 融合架构                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第一层：感知层（AROS + IOS）                             │    │
│  │ 来源: hermes-self-evolution-framework                   │    │
│  │ 功能: 自适应响应 + 意图理解                              │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第二层：记忆层（七层记忆）                                │    │
│  │ 来源: unified-evolution-skill                           │    │
│  │ 功能: 智能记忆管理 + 快速检索                            │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第三层：推理层（TPOS）                                   │    │
│  │ 来源: hermes-self-evolution-framework                   │    │
│  │ 功能: 标准化思考步骤 + 简化冗余步骤 + 强化关键推理环节    │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第四层：执行层（四角色协作 + 15个工具）                   │    │
│  │ 来源: yun-unified-evolution-agent                       │    │
│  │ 功能: 任务拆解 + 搜索验证 + 实现调试 + 叙事表达          │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第五层：反思层（EROS + SCOS + 八维度评分）                │    │
│  │ 来源: hermes-self-evolution-framework + yun-hermes-workflow │
│  │ 功能: 错误恢复 + 自我批判 + 质量评估                      │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第六层：进化层（五维度触发 + 五大纠错 + 提升计划）        │    │
│  │ 来源: unified-evolution-skill + hermes-self-evolution-framework │
│  │ 功能: 触发检测 + 纠错改进 + 能力提升                      │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第七层：知识层（KMOS + 六层闭环）                        │    │
│  │ 来源: hermes-self-evolution-framework + yun-hermes-workflow │
│  │ 功能: 知识管理 + 知识蒸馏 + 经验沉淀                      │    │
│  └────────────────────────────────────────────────────────┘    │
│                          ↓                                      │
│  ┌────────────────────────────────────────────────────────┐    │
│  │ 第八层：治理层（ROS + 规则优化）                         │    │
│  │ 来源: hermes-self-evolution-framework                   │    │
│  │ 功能: 规则优化 + 合规过滤                                │    │
│  └────────────────────────────────────────────────────────┘    │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 三、执行流程（简化版）

```
用户输入
    ↓
【感知层】AROS + IOS → 自适应响应 + 意图理解
    ↓
【记忆层】七层记忆 → 智能检索 + 上下文收集
    ↓
【推理层】TPOS → 标准化思考 + 简化冗余 + 强化关键
    ↓
【执行层】四角色协作 + 15个工具 → 任务执行
    ↓
【反思层】EROS + SCOS + 八维度评分 → 错误恢复 + 自我批判 + 质量评估
    ↓
【进化层】五维度触发 + 五大纠错 → 触发检测 + 纠错改进
    ↓
【知识层】KMOS + 六层闭环 → 知识管理 + 经验沉淀
    ↓
【治理层】ROS → 规则优化
    ↓
输出结果 + 性能数据记录
```

---

## 四、使用方法

### 4.1 基础使用

```python
from yun_super_evolution_agent import SuperEvolutionAgent

# 创建Agent
agent = SuperEvolutionAgent(
    base_path="./data",
    enable_memory=True,        # 启用七层记忆
    enable_scoring=True,        # 启用八维度评分
    enable_trigger=True,        # 启用五维度触发
    enable_correction=True,     # 启用五大纠错
    enable_roles=True            # 启用四角色协作
)

# 处理请求
result = agent.process("帮我分析这个问题")
print(result["content"])
print(f"质量分: {result['metadata']['quality_score']}")
print(f"等级: {result['metadata']['quality_grade']}")

# 记忆操作
agent.remember("Python性能优化方法", level="hot")
memories = agent.recall("Python")

# 获取统计
stats = agent.get_stats()
print(f"进化等级: {stats['evolution_level']}")
print(f"复用率: {stats['reuse_rate']}")
```

### 4.2 高级使用

```python
# 手动触发进化
report = agent.run_evolution(manual=True)
print(report)

# 更新配置
agent.update_config({
    "scoring_weights": {
        "dialogue_depth": 0.25,  # 提高对话深度权重
        "knowledge_breadth": 0.10
    }
})

# 批量处理
results = agent.batch_process([
    "问题1",
    "问题2",
    "问题3"
])
```

---

## 五、配置管理

### 5.1 核心配置 (config/config.yaml)

```yaml
# Yun Super Evolution Agent 统一配置
# 版本: 1.0.0
# 更新时间: 2026-06-05

# ==================== 六层闭环 ====================
workflow:
  enabled: true
  stages:
    - observe
    - reuse
    - execute
    - reflect
    - deposit
    - flow
  quality_threshold: 70  # 质量>70才沉淀

# ==================== 八维度评分 ====================
scoring:
  enabled: true
  dimensions:
    dialogue_depth:
      weight: 0.20
      threshold: 90  # S级阈值
    knowledge_breadth:
      weight: 0.15
      threshold: 90
    novelty:
      weight: 0.15
      threshold: 90
    credibility:
      weight: 0.15
      threshold: 90
    knowledge_density:
      weight: 0.10
      threshold: 90
    diversity:
      weight: 0.05
      threshold: 90
    actionability:
      weight: 0.10
      threshold: 90
    deep_analysis:
      weight: 0.10
      threshold: 90

# ==================== 七层记忆 ====================
memory:
  enabled: true
  layers:
    L0:
      enabled: true
      files: ["MEMORY.md", "USER.md"]
    L1:
      enabled: true
      db_path: "./data/sessions.db"
      retention_days: 30
    L2:
      enabled: true
      skills_dir: "./skills"
    L3:
      enabled: true
      vector_engine: "tfidf"  # tfidf | lancedb
    L4:
      enabled: true
      profile_file: "./data/user_profile.json"
    L5:
      enabled: true
      working_memory_file: "./data/working_memory.json"
    L6:
      enabled: true
      meta_memory_file: "./data/meta_memory.json"

# ==================== 五维度触发 ====================
trigger:
  enabled: true
  dimensions:
    error_rate:
      weight: 0.25
      threshold: 0.10  # 错误率 > 10%
    knowledge_gap:
      weight: 0.30
      threshold: 2  # 未解问题 ≥ 2
    performance_drop:
      weight: 0.20
      threshold: 0.10  # 性能下降 ≥ 10%
    time_based:
      weight: 0.10
      threshold: 7  # 距上次进化 ≥ 7天
    proactive:
      weight: 0.15
      threshold: 100  # 每100次交互

# ==================== 五大纠错 ====================
correction:
  enabled: true
  methods:
    - reasoning_correction
    - knowledge_correction
    - response_correction
    - intent_correction
    - memory_correction

# ==================== 八系统整合 ====================
systems:
  AROS:
    enabled: true
    description: "自适应响应操作系统"
  IOS:
    enabled: true
    description: "意图理解操作系统"
  EROS:
    enabled: true
    description: "错误恢复操作系统"
  SCOS:
    enabled: true
    description: "自我批判操作系统"
  improvement_plan:
    enabled: true
    description: "3个月提升计划"
  ROS:
    enabled: true
    description: "规则优化操作系统"
  KMOS:
    enabled: true
    description: "知识管理操作系统"
  TPOS:
    enabled: true
    description: "思考步骤优化操作系统"

# ==================== 四角色协作 ====================
roles:
  enabled: true
  orchestrator:
    enabled: true
    responsibility: "任务拆解、路由决策"
  researcher:
    enabled: true
    responsibility: "搜索、验证、交叉对比"
  builder:
    enabled: true
    responsibility: "实现、调试、测试"
  writer:
    enabled: true
    responsibility: "叙事、表达、结构化"

# ==================== 15个工具 ====================
tools:
  enabled: true
  file_tools:
    - read
    - write
    - edit
    - mkdir
    - delete
    - copy
    - file_info
    - list_dir
  search_tools:
    - glob
    - grep
  system_tools:
    - bash
  network_tools:
    - websearch
    - webfetch
  memory_tools:
    - search_memory
    - store_memory

# ==================== 性能数据记录 ====================
performance:
  enabled: true
  data_file: "./data/performance_data.json"
  version_targets:
    v1.0:
      avg_response_time_ms: 2500
      avg_token_consumption: 500
      reasoning_error_rate: 0.12
      avg_user_satisfaction: 3.9
    v1.1:
      avg_response_time_ms: 2000
      avg_token_consumption: 400
      reasoning_error_rate: 0.10
      avg_user_satisfaction: 4.0
```

---

## 六、文件结构

```
yun-super-evolution-agent/
├── SKILL.md                    # 本文件（技能定义）
├── README.md                   # 使用说明（待创建）
├── config/
│   └── config.yaml             # 统一配置（已创建）
├── core/
│   ├── __init__.py             # 模块导出（待创建）
│   ├── agent_core.py           # 核心Agent类（待创建）
│   ├── workflow.py             # 六层闭环引擎（待创建）
│   ├── scorer.py               # 八维度评分（待创建）
│   ├── memory.py               # 七层记忆系统（待创建）
│   ├── trigger.py              # 五维度触发检测（待创建）
│   ├── corrector.py            # 五大纠错方法（待创建）
│   ├── systems.py              # 八系统整合（待创建）
│   └── roles.py               # 四角色协作（待创建）
├── tests/
│   ├── test_workflow.py        # 闭环测试（待创建）
│   ├── test_scorer.py          # 评分测试（待创建）
│   ├── test_memory.py          # 记忆测试（待创建）
│   ├── test_trigger.py         # 触发测试（待创建）
│   └── test_corrector.py       # 纠错测试（待创建）
└── examples/
    ├── basic_usage.py          # 基础使用示例（待创建）
    └── advanced_usage.py       # 高级使用示例（待创建）
```

---

## 七、触发词

使用本技能的触发词：

**架构相关**
- "超级进化"、"融合框架"、"统一进化"
- "六层闭环"、"八维度评分"、"七层记忆"
- "五维度触发"、"五大纠错"、"八系统整合"

**能力相关**
- "自我学习"、"自我改进"、"持续进化"
- "记忆管理"、"质量评估"、"触发检测"
- "纠错改进"、"知识沉淀"、"经验复用"

**场景相关**
- "AI自我进化"、"Agent能力提升"
- "记忆系统优化"、"质量标准制定"
- "触发机制设计"、"纠错流程建立"

---

## 八、版本历史

| 版本 | 日期 | 更新内容 |
|------|------|---------|
| v1.0.0 | 2026-06-05 | 初始版本，融合四个技能的最佳实践 |

---

## 九、融合来源详解

### 9.1 yun-hermes-workflow (v3.0.0)

**融合内容**:
- ✅ 六层闭环执行（Observe → Reuse → Execute → Reflect → Deposit → Flow）
- ✅ 八维度质量评分（对话深度、知识广度、新颖性等）
- ✅ 触发检测引擎（五维度）
- ✅ 知识蒸馏分类（experience、method、tool、concept、anti-pattern）
- ✅ 去重机制（SHA256 + Jaccard相似度）

**保留原因**: 工作流清晰、评分体系完整、去重机制实用

---

### 9.2 yun-unified-evolution-agent (v1.0.0)

**融合内容**:
- ✅ 八层架构（感知→记忆→推理→执行→反思→飞轮→进化→治理）
- ✅ 四角色协作（Orchestrator、Researcher、Builder、Writer）
- ✅ 15个真实工具（文件8 + 搜索2 + 系统1 + 网络2 + 记忆2）
- ✅ 五层记忆架构（L0-L4，本技能扩展为七层）
- ✅ Karpathy编程原则
- ✅ 宪法验证网关

**保留原因**: 架构完整、角色分工明确、工具实用

---

### 9.3 unified-evolution-skill (v1.0.0)

**融合内容**:
- ✅ 七层记忆系统（L0-L6，比yun-unified-evolution-agent多两层）
- ✅ 五维度触发检测（error_rate、knowledge_gap等）
- ✅ 八维度质量评分（与yun-hermes-workflow类似，保留作为备选）
- ✅ 五大纠错方法（推理、知识、响应、意图、记忆）
- ✅ 六层闭环引擎（与yun-hermes-workflow类似，保留作为备选）

**保留原因**: 记忆系统更完善、纠错方法实用

---

### 9.4 hermes-self-evolution-framework (v1.0.0)

**融合内容**:
- ✅ 八系统整合（AROS、IOS、EROS、SCOS、提升计划、ROS、KMOS、TPOS）
- ✅ 执行链路（8层 + 性能数据记录）
- ✅ 性能数据记录机制
- ✅ 简化规则（对于简单问题，跳过冗余步骤）
- ✅ 强化规则（对于复杂/技术/创造性问题，强化关键推理环节）

**保留原因**: 系统整合完整、执行链路清晰、性能数据记录机制实用

---

## 十、下一步计划

### 10.1 立即行动（今天内）

1. **创建核心模块**:
   - `core/__init__.py` - 模块导出
   - `core/agent_core.py` - 核心Agent类
   - `core/workflow.py` - 六层闭环引擎

2. **创建配置文件**:
   - `config/config.yaml` - 统一配置（已完成）

3. **创建使用说明**:
   - `README.md` - 详细使用说明

### 10.2 短期行动（本周内）

1. **完成核心模块**:
   - `core/scorer.py` - 八维度评分
   - `core/memory.py` - 七层记忆系统
   - `core/trigger.py` - 五维度触发检测
   - `core/corrector.py` - 五大纠错方法

2. **编写测试用例**:
   - `tests/test_workflow.py`
   - `tests/test_scorer.py`
   - `tests/test_memory.py`

3. **编写使用示例**:
   - `examples/basic_usage.py`
   - `examples/advanced_usage.py`

### 10.3 中期行动（本月内）

1. **集成测试**: 测试所有模块的集成效果
2. **性能优化**: 优化关键路径的性能
3. **文档完善**: 完善所有文档

### 10.4 长期行动（本季度内）

1. **实战验证**: 在实际场景中验证效果
2. **迭代改进**: 基于反馈迭代改进
3. **发布推广**: 发布到SkillHub，推广使用

---

## 十一、常见问题

### Q1: 这个技能与四个源技能有什么区别？

**A**: 这个技能是四个源技能的融合版，取各家之长，去各家之短，打造统一的、简化的、可执行的自我进化框架。

### Q2: 如何选择使用哪个技能？

**A**: 
- 如果只需要工作流引擎 → 使用 `yun-hermes-workflow`
- 如果需要完整框架 + 工具 → 使用 `yun-unified-evolution-agent`
- 如果只需要核心模块 → 使用 `unified-evolution-skill`
- 如果需要执行链路 + 系统整合 → 使用 `hermes-self-evolution-framework`
- 如果需要统一解决方案 → 使用 `yun-super-evolution-agent`（本技能）

### Q3: 这个技能的性能如何？

**A**: 由于融合了多个技能，性能可能不如单个技能。但通过简化架构、优化关键路径，可以达到可接受的性能水平。

### Q4: 如何贡献代码？

**A**: 欢迎提交PR到 `D:\AiSof\skill\yun-super-evolution-agent\`，或联系作者（云）。

---

**技能结束**  
**最后更新时间**: 2026-06-05 17:53  
**下次更新时间**: 2026-06-12（计划发布v1.1.0）

---

> **Yun Super Evolution Agent** — 让AI真正学会自我学习、自我进化、自我超越
