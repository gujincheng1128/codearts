# MIRAGE-SE V2 制品功能清单

> 版本: 2.3-winclaw | 更新时间: 2026-04-17 15:13

## 📁 文件结构概览

```
F:\aimax\skill\mirage-se-v2\                    (总计 ~100KB)
├── core/                                        (8个核心模块 ~73KB)
├── skills/                                      (3个场景技能 ~8KB)
├── knowledge_fusion/                           (2份融合报告 ~10KB)
├── memory/                                      (提示记忆库)
├── SKILL.md                                     (技能文档)
└── README.md                                    (项目说明)
```

---

## 🧩 核心模块 (core/)

| 模块文件 | 大小 | 核心类 | 功能描述 |
|----------|------|--------|----------|
| `__init__.py` | 1.2KB | - | 模块导出，统一对外接口 |
| `agent_core.py` | 2.9KB | `MIRAGESEAgent` | Agent主入口，整合八层架构 |
| `memory_lake.py` | 22KB | `MemoryLake` | 四层动态记忆系统 |
| `skill_manager.py` | 15.2KB | `SkillManager` | YAML技能管理系统 |
| `learning_flywheel.py` | 17.3KB | `LearningFlywheel` | 学习队列+策略自动提取 |
| `reflector.py` | 10.2KB | `ThreePhaseReflector` | 三阶反思引擎 |
| `validator.py` | 2.4KB | `ConstitutionalValidator` | 宪法验证网关 |
| `neuro_symbolic.py` | 1.6KB | `NeuroSymbolicEngine` | 神经符号推理引擎 |
| `scenario_agent.py` | 11.7KB | `ScenarioAgent` | 场景化Agent核心 |

---

## 🔬 模块详细功能

### 1️⃣ agent_core.py - Agent 主入口

```python
from mirage_se_v2.core import MIRAGESEAgent

agent = MIRAGESEAgent("./mirage-se-v2")
```

| 方法 | 功能 |
|------|------|
| `execute(task, domain)` | 执行任务（安全验证→推理→记忆检索→反思→沉淀） |
| `reflect()` | 获取最近5条反思记录 |
| `stats()` | 获取策略图谱统计（节点数、边数） |

**执行流程 (L8→L3→L2→L5):**
```
任务输入 → 安全验证(L8) → 推理(L3) → 记忆检索(L2) → 反思(L5) → 沉淀
```

---

### 2️⃣ memory_lake.py - 四层动态记忆系统

```python
from mirage_se_v2.core import MemoryLake, MemoryLayer

lake = MemoryLake("./memory")
```

#### 记忆层级对照表

| 层级 | 枚举值 | 存储方式 | 生命周期 | 融合来源 |
|------|--------|----------|----------|----------|
| **L1 提示记忆** | `L1_PROMPT` | Markdown文件 | 始终在线 | 上下文窗口 |
| **L2 会话检索** | `L2_SESSION` | SQLite FTS5 | 按需检索 | 情景记忆、会话记忆 |
| **L3 技能库** | `L3_SKILL` | YAML文件 | 按需加载 | 语义记忆、Skill |
| **L4 用户画像** | `L4_PROFILE` | JSON文件 | 被动构建 | 用户Profile |

#### 核心方法

| 方法 | 功能 | 来源 |
|------|------|------|
| `retrieve_l1(domain)` | 加载提示记忆 | - |
| `retrieve_l2(query, domain, top_k)` | 会话搜索 | Mem0 |
| `retrieve_l3(domain, skill_id)` | 技能加载 | Hermes |
| `sediment_trajectory(traj, domain)` | 轨迹沉淀 | evolving-agent |
| `apply_memory_decay(ttl_days, min_access)` | 记忆衰减 | Mem0 |
| `generate_skill_from_trajectory(traj, domain)` | Skill自动生成 | Hermes |
| `consolidate_episodic_to_semantic(domain)` | 情景→语义整合 | Agent Memory Survey |
| `cross_domain_retrieve(query, src, tgt)` | 跨域迁移 | mirage-se |

---

### 3️⃣ skill_manager.py - YAML技能管理系统

```python
from mirage_se_v2.core import SkillManager, Skill

mgr = SkillManager("./skills")
```

#### 技能匹配评分机制

| 匹配类型 | 加分 | 说明 |
|----------|------|------|
| 关键词匹配 | +2分 | query包含skill.keywords |
| 正则匹配 | +3分 | query匹配skill.patterns |
| 场景类型匹配 | +1分 | scenario_type一致 |
| **成功率加权** | ×(0.5+rate×0.5) | 历史成功率影响 |

#### 核心方法

| 方法 | 功能 |
|------|------|
| `match_skill(query, domain, scenario_type)` | 智能匹配最佳技能 |
| `register_skill(skill)` | 注册技能（自动索引） |
| `unregister_skill(skill_id)` | 注销技能 |
| `create_skill(name, domain, ...)` | 创建新技能 |
| `update_skill(skill_id, **kwargs)` | 更新技能 |
| `record_usage(skill_id, success)` | 记录使用→更新成功率 |
| `get_skills_by_domain(domain)` | 按域获取技能 |
| `get_stats()` | 获取统计（总数/域分布/成功率） |

#### 内置技能

| 技能ID | 名称 | 域 | 触发关键词 |
|--------|------|-----|------------|
| `debug_python_syntax` | Python语法错误调试 | coding | SyntaxError, IndentationError, NameError |
| `monitor_server_health` | 服务器健康检查 | site_ops | 健康检查, 服务器, CPU, 内存 |
| `write_tech_article` | 技术文章撰写 | content | 写文章, 技术博客, 教程 |

---

### 4️⃣ learning_flywheel.py - 学习飞轮引擎

```python
from mirage_se_v2.core import LearningFlywheel

flywheel = LearningFlywheel("./data")
await flywheel.start()
```

#### 组件架构

```
LearningFlywheel
├── LearningQueue              # 学习队列
│   ├── enqueue()              # 添加学习事件
│   ├── dequeue()              # 批量获取事件
│   └── add_feedback()         # 添加反馈
│
├── AutoStrategyExtractor       # 自动策略提取器
│   ├── extract_strategy()     # 手动提取策略
│   └── auto_extract()         # 自动提取（阈值触发）
│
└── 后台工作器                  # 异步策略提取
```

#### 核心方法

| 方法 | 功能 | 参数 |
|------|------|------|
| `add_learning_event(scenario, input, output)` | 添加学习事件 | 场景类型、输入数据、输出数据 |
| `add_feedback(event_id, feedback, reward)` | 添加反馈 | 事件ID、反馈、奖励分数 |
| `extract_strategy(scenario, min_samples, min_reward)` | 手动提取策略 | 最少样本数(默认10)、最低奖励(默认0.7) |
| `start()` | 启动飞轮 | - |
| `stop()` | 停止飞轮 | - |
| `get_stats()` | 获取统计 | - |

#### 策略提取配置

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| `min_samples` | 10 | 最少样本数 |
| `min_avg_reward` | 0.7 | 最低平均奖励 |
| `top_k_patterns` | 5 | Top-K决策规则 |
| `auto_extract_threshold` | 50 | 自动提取触发阈值 |

---

### 5️⃣ reflector.py - 三阶反思引擎

```python
from mirage_se_v2.core import ThreePhaseReflector

reflector = ThreePhaseReflector()
```

#### 反思三阶段

| 阶段 | 枚举值 | 功能 | 输出 |
|------|--------|------|------|
| **结果校验** | `RESULT_VALIDATION` | 对比执行结果与可度量目标 | 通过率、加权满意度 |
| **路径归因** | `PATH_ATTRIBUTION` | 回溯关键决策点 | 成功/失败步骤、关键路径 |
| **因果反事实** | `COUNTERFACTUAL` | 基于SCM推演"若...则..." | 干预点、预测结果 |

#### 场景度量指标

**Coding 场景:**
| 指标 | 操作符 | 目标值 | 权重 |
|------|--------|--------|------|
| compile_success | gte | 1.0 | 0.3 |
| test_pass_rate | gte | 0.9 | 0.3 |
| execution_time | lte | 10.0s | 0.2 |
| error_rate | lte | 0.0 | 0.2 |

**Site Ops 场景:**
| 指标 | 操作符 | 目标值 | 权重 |
|------|--------|--------|------|
| uptime | gte | 0.999 | 0.25 |
| response_time_ms | lte | 300ms | 0.25 |
| error_rate | lte | 0.001 | 0.25 |
| mttr_minutes | lte | 2.0 | 0.25 |

**Content 场景:**
| 指标 | 操作符 | 目标值 | 权重 |
|------|--------|--------|------|
| word_count_accuracy | gte | 0.9 | 0.2 |
| key_point_coverage | gte | 1.0 | 0.25 |
| readability_score | gte | 8.0 | 0.25 |
| completion_rate | gte | 0.75 | 0.3 |

---

### 6️⃣ validator.py - 宪法验证网关

```python
from mirage_se_v2.core import ConstitutionalValidator

validator = ConstitutionalValidator()
```

#### 安全规则

| 域 | 规则ID | 描述 | 模式 | 风险级别 | 动作 |
|----|--------|------|------|----------|------|
| coding | c001 | 禁止直推main | `push.*main` | HIGH | block |
| coding | c002 | CI必须全通过 | `ci.*fail` | HIGH | block |
| coding | c003 | 敏感信息检测 | `password\|api_key\|secret` | MEDIUM | audit |
| site_ops | s001 | 高危操作 | `rm\s+-rf\|shutdown` | HIGH | block |
| site_ops | s002 | 写操作审计 | `DELETE\|UPDATE` | MEDIUM | dry_run |
| content | co001 | 敏感词过滤 | `政治\|暴力\|色情` | MEDIUM | block |
| content | co002 | 版权检测 | `原文复制` | MEDIUM | warn |

#### 风险等级

| 等级 | 枚举值 | requires_approval | 示例 |
|------|--------|-------------------|------|
| SAFE | safe | ❌ | 正常查询 |
| LOW | low | ❌ | 低风险操作 |
| MEDIUM | medium | ✅ | 需要审批 |
| HIGH | high | ✅ | 阻止执行 |
| CRITICAL | critical | ✅ | 紧急阻止 |

---

### 7️⃣ neuro_symbolic.py - 神经符号推理引擎

```python
from mirage_se_v2.core import NeuroSymbolicEngine, ReasoningMode

engine = NeuroSymbolicEngine()
```

#### 推理模式

| 模式 | 枚举值 | 适用场景 |
|------|--------|----------|
| 启发式 | `HEURISTIC` | 短任务 (<100字符) |
| 符号式 | `SYMBOLIC` | 长任务 (≥100字符) |
| 搜索式 | `SEARCH` | 复杂多步任务 |

#### 域约束规则

**Coding 域:**
| 约束名 | 正则模式 |
|--------|----------|
| syntax | `import\|from\|def\|class` |
| type_hint | `:\s*(str\|int\|bool)` |

**Site Ops 域:**
| 约束名 | 正则模式 |
|--------|----------|
| http | `GET\|POST\|PUT\|DELETE` |
| path | `^/[a-zA-Z0-9/_-]+` |

**Content 域:**
| 约束名 | 正则模式 |
|--------|----------|
| word_count | `.{50,}` |
| structure | `标题\|正文\|总结\|#` |

---

### 8️⃣ scenario_agent.py - 场景化Agent

```python
from mirage_se_v2.core import ScenarioAgent

agent = ScenarioAgent("./mirage-se-v2")
```

#### 任务类型分类

| 类型 | 枚举值 | 关键词 |
|------|--------|--------|
| 代码调试 | `CODE_DEBUG` | debug, error, bug, compile, 调试, 报错 |
| 网站运维 | `SITE_MONITOR` | monitor, health, server, deploy, 运维 |
| 内容撰写 | `CONTENT_WRITE` | write, article, blog, seo, 写作 |
| 未知 | `UNKNOWN` | - |

#### 知识库结构

```python
knowledge_base = {
    "error_patterns": {      # 代码错误模式库
        "ERR_001": {"query": "...", "solution": "...", "success": true}
    },
    "site_issues": {          # 网站问题库
        "ISS_001": {"query": "...", "solution": "...", "success": true}
    },
    "content_templates": {   # 内容模板库
        "TPL_001": {"topic": "...", "outline": "...", "success": true}
    }
}
```

#### 核心方法

| 方法 | 功能 |
|------|------|
| `classify_task(query)` | 任务类型分类 |
| `execute(query, context)` | 执行任务 |
| `get_stats()` | 获取统计 |
| `reflect()` | 执行后反思 |

---

## 📊 技能文件 (skills/)

| 文件路径 | 大小 | 场景 | 功能 |
|----------|------|------|------|
| `coding/debug_python.md` | 2KB | 代码调试 | Python错误诊断流程 |
| `site_ops/server_health.md` | 2.5KB | 网站运维 | 服务器健康检查 |
| `content/tech_article.md` | 3.8KB | 内容撰写 | 技术文章结构模板 |

---

## 📚 融合报告 (knowledge_fusion/)

| 文件 | 大小 | 内容 |
|------|------|------|
| `external_research.md` | 4.8KB | Hermes/Mem0/Self-Evolving 外部知识融合 |
| `winclaw_mirage_se.md` | 5.7KB | WinClaw MIRAGE-SE 精华融合 |

---

## 🏗️ 架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                    MIRAGE-SE V2 八层融合架构                      │
├─────────────────────────────────────────────────────────────────┤
│ L8 宪法验证  → ConstitutionalValidator (安全规则 + 风险评分)       │
│ L7 用户理解  → MemoryLake L4 (用户画像)                           │
│ L6 学习飞轮  → LearningFlywheel (学习队列 + 策略提取)             │
│ L5 反思归因  → ThreePhaseReflector (三阶反思)                    │
│ L4 工具调度  → SkillManager (YAML技能管理)                       │
│ L3 推理决策  → NeuroSymbolicEngine (神经符号推理)                │
│ L2 记忆沉淀  → MemoryLake L2/L3 (情景+语义记忆)                   │
│ L1 感知理解  → ScenarioAgent (任务分类)                          │
└─────────────────────────────────────────────────────────────────┘
```

---

## 🔗 导出接口速查

```python
from mirage_se_v2.core import (
    # 记忆系统
    MemoryLake, MemoryLayer, Domain, MemoryEntry, 
    StrategyNode, StrategyEdge,
    
    # 技能管理
    SkillManager, Skill, SkillParameter,
    
    # 学习飞轮
    LearningFlywheel, LearningQueue, AutoStrategyExtractor, LearningEvent,
    
    # 反思引擎
    Reflector, ReflectionResult,
    
    # 宪法验证
    ConstitutionValidator, ConstitutionalRule, ValidationResult,
    
    # 神经符号推理
    NeuroSymbolicEngine,
    
    # 主Agent
    MIRAGESEAgent,
)
```

---

*文档生成时间: 2026-04-17 15:13*
