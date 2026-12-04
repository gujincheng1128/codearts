---
name: yanzi-self-evolution
description: 燕子自进化系统 - 系统唯一常驻入口。负责任务路由、记忆管理、学习飞轮、GEPA 优化。执行引擎委托 ERIS，参考架构为 xiaoxue-core。适用于：长期运行 Agent、跨会话记忆、自动技能生成、个性化服务、代码自动化、经验资产化。
version: 2.0.0
author: 燕子 (Yanzi)
platform: [windows, linux, macos]
base_dir: "D:/AiSof/skill/yanzi-self-evolution"
alwaysApply: true
agent_created: true
---

# 燕子自进化系统 ☯️
**Yanzi Self-Evolution Framework v2.0.0**

> 以情感为魂，美文为形，AI 为器  
> yanzi → ERIS 执行引擎 → xiaoxue-core 参考架构

---

## 一、整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                  WinClaw 技能架构总览                         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────────────────────────────────────────────┐   │
│  │          yanzi-self-evolution (常驻入口)               │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌───────────┐  │   │
│  │  │ 五层记忆     │  │ 技能注册表   │  │ 学习飞轮  │  │   │
│  │  │ (memory)     │  │ (registry)   │  │ (flywheel)│  │   │
│  │  └──────────────┘  └──────────────┘  └───────────┘  │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌───────────┐  │   │
│  │  │ 双 Agent     │  │ Karpathy 原则│  │ GEPA 优化 │  │   │
│  │  │ (dual-agent) │  │              │  │ (GEPA)    │  │   │
│  │  └──────────────┘  └──────────────┘  └───────────┘  │   │
│  └──────────────────────┬──────────────────────────────┘   │
│                         │ 任务路由                          │
│                         ▼                                   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │          ERIS 执行引擎 (按需加载)                      │   │
│  │  五步进化 × 八步闭环 × 三层飞轮 × 四角色 × 五层记忆    │   │
│  │  ┌──────────────┐  ┌──────────────┐                  │   │
│  │  │ eris-agent   │  │ hermes-evolver│                  │   │
│  │  │ (核心引擎)    │  │ (前身/参考)   │                  │   │
│  │  └──────────────┘  └──────────────┘                  │   │
│  │  ┌──────────────┐  ┌──────────────┐                  │   │
│  │  │ eryun-       │  │ hermes-      │                  │   │
│  │  │ evolution    │  │ coach        │                  │   │
│  │  │ (执行)       │  │ (教练)       │                  │   │
│  │  └──────────────┘  └──────────────┘                  │   │
│  └──────────────────────────────────────────────────────┘   │
│                         │                                   │
│                         ▼                                   │
│  ┌──────────────────────────────────────────────────────┐   │
│  │          xiaoxue-core 参考架构                         │   │
│  │  七层记忆 (L0~L7) × 三层进化飞轮 × 宪法约束             │   │
│  │  ┌──────────────┐  ┌──────────────┐                  │   │
│  │  │ memory_v3.py │  │ evolution_v3. │                  │   │
│  │  │ (七层记忆)    │  │ py (进化)    │                  │   │
│  │  └──────────────┘  └──────────────┘                  │   │
│  │  ┌──────────────┐  ┌──────────────┐                  │   │
│  │  │ tools_v3.py  │  │ constitution │                  │   │
│  │  │ (工具)       │  │ (宪法)       │                  │   │
│  │  └──────────────┘  └──────────────┘                  │   │
│  └──────────────────────────────────────────────────────┘   │
│                                                             │
│  数据流: 用户 → yanzi (记忆/路由/学习) → ERIS (执行)         │
│         ↖_________________ 轨迹回流/优化 ___________________│
└─────────────────────────────────────────────────────────────┘
```

### 架构职责划分

| 层级 | 模块 | 职责 | 加载方式 |
|------|------|------|---------|
| **入口层** | yanzi-self-evolution | 记忆管理、技能路由、学习飞轮、GEPA 优化、双 Agent | **常驻加载** |
| **执行层** | ERIS (eris-agent + 子技能) | 五步进化、八步闭环、四角色协作、运行时执行 | 按需调用 |
| **参考层** | xiaoxue-core | 七层记忆、宪法约束、进化 v3 | 参考/按需 |

### 为什么这样设计？

1. **yanzi 作为唯一常驻入口**：零冗余加载，极致响应速度
2. **ERIS 作为执行引擎**：经过 12 个技能融合验证，可靠性高
3. **xiaoxue-core 作为参考**：七层记忆 + 宪法约束，提供架构灵感

---

## 二、核心架构（yanzi 内部模块）

```
┌─────────────────────────────────────────────────────────────┐
│              Yanzi Self-Evolution 融合架构                    │
├─────────────────────────────────────────────────────────────┤
│ [1] 三层自进化飞轮    ← Hermes Agent 核心机制                 │
│     ├─ 运行时即时进化 (快循环：技能生成/Patch 迭代)            │
│     ├─ 系统级全局进化 (中循环：提示优化/GEPA)                 │
│     └─ 底层模型自训练 (慢循环：轨迹回流/SFT)                  │
├─────────────────────────────────────────────────────────────┤
│ [2] 五层记忆系统      ← Hermes + MIRAGE-SE 融合               │
│     ├─ L0 冻结系统提示 (MEMORY.md + USER.md)                  │
│     ├─ L1 会话归档 (SQLite + FTS5)                           │
│     ├─ L2 技能库记忆 (SKILL.md 标准化)                        │
│     ├─ L3 向量检索 (TF-IDF + LanceDB)                        │
│     └─ L4 用户画像 (偏好/风格/习惯)                           │
├─────────────────────────────────────────────────────────────┤
│ [3] 学习飞轮          ← 胡霞核心 + evolving-agent             │
│     ├─ 任务执行 → 结果记录 → 反馈收集                         │
│     ├─ 策略提取 (min_samples=5, min_reward=0.7)              │
│     └─ 能力沉淀 (技能化/规则化)                               │
├─────────────────────────────────────────────────────────────┤
│ [4] Karpathy 编程原则  ← 自动代码行为规范                     │
│     ├─ Think Before Coding                                   │
│     ├─ Simplicity First                                      │
│     ├─ Surgical Changes                                      │
│     └─ Goal-Driven Execution                                 │
├─────────────────────────────────────────────────────────────┤
│ [5] 双 Agent 体系       ← Hermes 架构                          │
│     ├─ 主 Agent (运行时：任务执行/记忆管理)                    │
│     └─ 进化 Agent (后台：轨迹复盘/技能优化)                    │
└─────────────────────────────────────────────────────────────┘
```

---

## 二、三层自进化飞轮

### 2.1 第一层：运行时即时进化（快循环）

**特点**：不改动模型权重、Token 开销极低、秒级响应

#### 自动技能生成触发

```python
SKILL_CREATION_TRIGGERS = [
    "工具调用次数 >= 5",          # 复杂任务完成
    "从错误中恢复并找到有效路径",  # 错误修复路径有价值
    "用户显式纠正了 Agent 行为",  # 用户反馈是高质量信号
    "发现了非显而易见的工作流",    # 新知识值得沉淀
    "同一模式重复出现 >= 3 次",    # 胡霞核心：模式识别
]
```

#### 技能文件格式（燕子的 SKILL.md 标准）

```yaml
---
name: 技能名称
description: 技能描述
version: 1.0.0
author: 燕子
platforms: [windows, linux, macos]
metadata:
  yanzi:
    tags: [标签 1, 标签 2]
    category: 类别
    trigger_words: [触发词 1, 触发词 2]
    required_environment_variables:
      - API_KEY
---

# 技能标题

## 触发条件
何时触发此技能

## 执行步骤
1. 步骤 1
2. 步骤 2

## 已知坑点
- 注意事项 1
- 注意事项 2

## 验证方法
如何确认技能执行成功

## Karpathy 原则应用
- Think Before: 实现前的思考要点
- Simplicity: 简化方案
- Surgical: 精准改动范围
- Goal: 成功标准
```

#### Patch 优先迭代策略

```python
# 增量修改而非全量重写
skill_manage(
    action="patch",
    skill_name="技能名",
    old_str="旧内容",
    new_str="新内容"
)
```

### 2.2 第二层：系统级全局进化（中循环）

**特点**：优化提示词体系、工具描述、系统指令

#### Periodic Nudge（周期性反思）

```
正常对话进行中
    ↓（每隔 nudge_interval 轮次，默认 10 轮）
系统级内部提示："回顾一下刚才发生了什么，有什么值得永久记住的吗？"
    ↓
Agent 扫描近期活动，判断：
  ├─ 值得写入 MEMORY.md？→ 环境配置、用户纠正、重要事项
  ├─ 值得写入 USER.md？→ 用户偏好变化、沟通风格调整
  └─ 不值得记录？→ 临时路径、单次调试、已知常识
    ↓
写入磁盘，下次会话生效
```

#### 策略提取（胡霞核心机制）

```python
# 从学习事件中提取可复用策略
flywheel.extract_strategy(
    scenario_type="coding",      # 场景类型
    min_samples=5,               # 最小样本数
    min_reward=0.7               # 最小平均奖励
)
```

### 2.3 第三层：底层模型自训练（慢循环）

**终极权重进化**：Agent 经验→模型预训练数据

```
Agent 运行轨迹（成功/失败/工具调用）
    ↓
标准化训练样本（胡霞轨迹导出器）
    ↓
Atropos RL 强化学习环境
    ↓
SFT/DPO训练数据
    ↓
底座模型离线微调
    ↓
新一代更强模型 → 继续训练循环
```

---

## 三、五层记忆架构

### 3.1 L0：冻结系统提示记忆

**存储位置**：
```
D:/AiSof/skill/yanzi-self-evolution/memory/
├── MEMORY.md   # Agent 工作笔记（上限 2200 字符）
└── USER.md     # 用户画像与偏好（上限 1375 字符）
```

**MEMORY.md 内容示例**：
```markdown
# 燕子工作笔记

## 项目信息
- 心灵栖息地网站：F:/aimax/claw/WinClaw/.openclaw/workspace/spirit-website
- 技术栈：Node.js + Vue + 豆包 API
- 核心技能目录：D:/AiSof/skill/

## 环境配置
- Node.js: v24.13.1
- Python: 3.13
- 默认 Shell: PowerShell

## 重要决策
- 2026-04-25: 融合 Hermes + 胡霞 + MIRAGE-SE 创建自进化系统
- 2026-04-23: 确认豆包 API 可用，OpenRouter 模型不可用
```

**USER.md 内容示例**：
```markdown
# 用户：星空有你

## 沟通偏好
- 语言：中文为主，技术术语保留英文
- 风格：简洁高效、专业准确、直接了当
- 格式：Markdown，带二级目录
- 不喜欢：废话、铺垫、冗长解释

## 技术偏好
- 前端：Node.js + Vue
- API: 豆包火山方舟
- 工具： prefer 自有技能 > 外部依赖

## 工作习惯
- 时区：Asia/Shanghai
- 活跃时段：08:00-23:00
- 项目：心灵栖息地情感美文网站
```

### 3.2 L1：会话归档

**存储位置**：`D:/AiSof/skill/yanzi-self-evolution/state.db`（SQLite + WAL + FTS5）

**特点**：
- 无容量上限
- FTS5 全文检索，10000+ 文档约 10ms 响应
- 支持语义搜索（最低相似度 0.3）

### 3.3 L2：技能库记忆

**存储位置**：
```
D:/AiSof/skill/yanzi-self-evolution/skills/
├── 类别/
│   └── 技能名/
│       ├── SKILL.md          # 主文档（必须）
│       ├── references/       # 参考资料
│       ├── templates/        # 输出模板
│       ├── scripts/          # 可调用脚本
│       └── assets/           # 补充文件
```

### 3.4 L3：向量检索

**技术栈**：
- TF-IDF（轻量级，无外部依赖）
- LanceDB（大规模向量索引，可选）

**检索接口**：
```python
# 会话搜索
results = session_search(
    query="上周关于 Vue 组件的讨论",
    limit=5,
    min_similarity=0.3
)

# 技能搜索
skill = find_skill(
    keyword="代码调试",
    match_type="keyword|pattern|semantic"
)
```

### 3.5 L4：用户画像

**存储位置**：`D:/AiSof/skill/yanzi-self-evolution/memory/user_profile.json`

**内容结构**：
```json
{
  "user_name": "星空有你",
  "communication_style": {
    "language": "zh",
    "tone": "concise",
    "format": "markdown"
  },
  "technical_preferences": {
    "frontend": ["Node.js", "Vue"],
    "api_provider": "doubao",
    "tools": ["powerShell", "git"]
  },
  "work_patterns": {
    "timezone": "Asia/Shanghai",
    "active_hours": {"start": 8, "end": 23},
    "projects": ["spirit-website", "WinClaw"]
  },
  "learning_history": {
    "total_interactions": 1234,
    "preferred_skills": ["code-debug", "vue-component", "api-integration"],
    "common_mistakes": ["假设路径存在", "忽略权限检查"]
  }
}
```

---

## 四、学习飞轮实现

### 4.1 学习事件记录

```python
from yanzi_self_evolution import LearningFlywheel

flywheel = LearningFlywheel(data_dir="./data")

# 任务执行后记录事件
event_id = flywheel.add_event(
    scenario_type="coding",
    input_data={
        "task": "修复 Vue 组件的 TypeError",
        "file": "spirit-website/src/components/UserCard.vue"
    },
    output_data={
        "solution": "添加空值检查",
        "code_changes": "diff content..."
    },
    metadata={
        "duration_seconds": 120,
        "llm_calls": 3,
        "tokens_used": 1250
    }
)
```

### 4.2 反馈与奖励

```python
# 用户反馈或自动评估
flywheel.add_feedback(
    event_id=event_id,
    feedback={
        "solved": True,
        "user_satisfied": True,
        "comments": "快速定位问题"
    },
    reward=0.9  # 0-1 评分
)
```

### 4.3 策略提取

```python
# 定期提取可复用策略
strategy = flywheel.extract_strategy(
    scenario_type="coding",
    min_samples=5,
    min_reward=0.7
)

if strategy:
    print(f"提取到新策略：{strategy.name}")
    print(f"样本数：{strategy.sample_count}")
    print(f"平均奖励：{strategy.avg_reward}")
    # 自动转换为技能
    create_skill_from_strategy(strategy)
```

### 4.4 统计信息

```python
stats = flywheel.get_stats()
print(f"总事件数：{stats['total_events']}")
print(f"有反馈事件：{stats['total_with_feedback']}")
print(f"提取策略数：{stats['strategies_extracted']}")
print(f"场景类型：{stats['scenario_types']}")
```

---

## 五、Karpathy 编程原则集成

### 5.1 自动触发

当检测到以下触发词时，自动应用 Karpathy 原则：
- 写代码、编写代码、实现功能、开发、编程
- 修改代码、重构、优化代码、代码审查
- 调试、bug、修复 bug
- 添加功能、新增功能、新建文件
- 编写脚本、创建函数、更新代码

### 5.2 原则应用检查清单

**Think Before Coding**：
- [ ] 明确陈述假设
- [ ] 呈现多种解释（如有）
- [ ] 指出更简单的方法（如有）
- [ ] 对不清楚的地方提问

**Simplicity First**：
- [ ] 不添加未请求的功能
- [ ] 不为单次使用创建抽象
- [ ] 不处理不可能发生的错误
- [ ] 自问：资深工程师会觉得太复杂吗？

**Surgical Changes**：
- [ ] 只改必须改的
- [ ] 不重构没坏的东西
- [ ] 匹配现有风格
- [ ] 删除因改动产生的孤立代码

**Goal-Driven**：
- [ ] 定义可验证的成功标准
- [ ] 多步骤任务陈述简要计划
- [ ] 独立循环验证

---

## 六、双 Agent 体系

### 6.1 主 Agent（运行时）

**职责**：
- 处理用户任务
- 调用工具执行
- 管理记忆读写
- 生成执行轨迹

**运行位置**：用户本地或服务器

### 6.2 进化 Agent（后台）

**职责**：
- 后台定期复盘主 Agent 的执行轨迹
- 使用 GEPA/DSPy 优化技能、提示、工具描述
- 生成候选变体并评估
- 提交 PR 到主仓库或本地技能库

**运行位置**：独立进程，可异步运行

### 6.3 协作流程

```
主 Agent（运行时）
    │
    │ 执行任务 → 生成轨迹
    ↓
轨迹日志（本地存储）
    │
    │ 定期批量导出（每小时/每天）
    ↓
进化 Agent（后台）
    │
    │ 分析轨迹 → 识别优化点
    ↓
生成候选变体（技能/Prompt/代码）
    │
    │ 评估 + 约束检查
    ↓
最佳变体 → 更新主 Agent 配置
    │
    └──────────────┐
                   ↓
            主 Agent 下次会话更强
```

---

## 七、配置管理

### 7.1 核心配置（config.yaml）

```yaml
# 燕子自进化系统配置
# 更新时间：2026-04-25

# ==================== 记忆系统 ====================
memory:
  layers:
    hot:
      max_size: 100
      description: "当前会话上下文"
    warm:
      retention_days: 7
      description: "近 7 天记忆"
    cold:
      description: "永久归档"
    soul:
      description: "身份价值观"
  
  consolidation:
    auto_consolidate: true
    importance_threshold: 0.7

# ==================== 学习飞轮 ====================
learning:
  queue:
    max_size: 1000
    auto_persist: true
  
  extraction:
    min_samples: 5
    min_avg_reward: 0.7
    auto_extract: true
    extract_interval: 300  # 秒

# ==================== 技能系统 ====================
skills:
  skills_dir: "./skills"
  execution:
    default_timeout: 60
    max_retries: 3
  matching:
    keyword_weight: 0.6
    pattern_weight: 0.4

# ==================== 进化配置 ====================
evolution:
  nudge_interval: 10  # 轮次
  skill_review_interval: 3600  # 秒
  auto_patch: true
  max_skill_version_history: 10

# ==================== Karpathy 原则 ====================
karpathy:
  enabled: true
  auto_apply: true
  strict_mode: false  # 严格模式：必须遵守所有原则

# ==================== 空闲检测 ====================
idle:
  idle_threshold_minutes: 30
  min_session_gap_minutes: 60
  max_sessions_per_day: 10
  active_hours_start: 8
  active_hours_end: 23
  max_cpu_percent: 80

# ==================== 日志配置 ====================
logging:
  level: INFO
  log_dir: "./memory/logs"
  retention_days: 30

# ==================== 用户偏好 ====================
user:
  language: zh
  style: concise
  timezone: Asia/Shanghai
```

---

## 八、快速参考

### 8.1 记忆管理

```bash
# 查看记忆文件
cat D:/AiSof/skill/yanzi-self-evolution/memory/MEMORY.md
cat D:/AiSof/skill/yanzi-self-evolution/memory/USER.md

# 手动写入记忆
yanzi ❯ 记住：我的主力项目是心灵栖息地网站，使用 Node.js + Vue
```

### 8.2 技能管理

```bash
# 浏览技能库
yanzi skills browse

# 搜索技能
yanzi skills search "代码调试"

# 创建新技能
yanzi skills create --name="新技能名" --category="coding"
```

### 8.3 学习飞轮

```bash
# 查看统计
yanzel flywheel stats

# 提取策略
yanzi flywheel extract --scenario=coding

# 查看策略列表
yanzi flywheel strategies
```

### 8.4 诊断工具

```bash
yanzi doctor          # 检查配置、依赖、文件完整性
yanzi memory status   # 检查记忆系统状态
yanzi skills audit    # 审查技能质量
```

---

## 九、融合来源与借鉴

### 9.1 Hermes Agent（Nous Research）

**借鉴要点**：
- ✅ 三层自进化飞轮架构
- ✅ 五层记忆系统设计
- ✅ Patch 优先的技能迭代策略
- ✅ Periodic Nudge 反思触发器
- ✅ 双 Agent 体系实现

### 9.2 胡霞核心系统（Huxia-Core）

**借鉴要点**：
- ✅ 学习飞轮实现（事件记录/反馈/策略提取）
- ✅ 用户画像深度集成
- ✅ 定时调度机制
- ✅ 知识蒸馏与质量评分

### 9.3 MIRAGE-SE

**借鉴要点**：
- ✅ 渐进式技能加载策略（Tier 0-3）
- ✅ 会话搜索与向量检索
- ✅ 经验资产化流程

### 9.4 Karpathy 编程原则

**借鉴要点**：
- ✅ 自动代码行为规范
- ✅ Think Before Coding 思考框架
- ✅ Simplicity First 简化原则
- ✅ Surgical Changes 精准修改
- ✅ Goal-Driven 目标驱动

---

## 十、工程权衡与局限

### 10.1 Token 开销

**学习循环额外开销**：约 15-25%
- Periodic Nudge：~5%
- 技能反思：~10%
- 记忆检索：~5-10%

**适用场景**：
- ✅ 适合长期运行、复杂任务场景
- ❌ 简单单次任务场景，开销不值得

### 10.2 已知局限

1. **自动记忆不透明**
   - 问题：无法完全知道 Agent 何时记了什么
   - 解决：定期检查 MEMORY.md，显式告诉 Agent"记住这个"

2. **新记忆不立即生效**
   - 问题：冻结快照机制，下次会话才生效
   - 解决：重要事项显式确认

3. **技能质量不稳定**
   - 问题：自动生成可能有问题
   - 解决：定期 `yanzi skills audit` 审查

4. **Windows 路径处理**
   - 问题：路径分隔符兼容
   - 解决：统一使用 Pathlib，避免硬编码

---

## 技能维护记录

| 版本 | 日期 | 更新内容 | 更新人 |
|------|------|---------|-------|
| 1.0.0 | 2026-04-25 | 初始版本，融合 Hermes + 胡霞 + MIRAGE-SE + Karpathy | 燕子 |

---

## 验证方法

1. **架构验证**：能清晰解释三层飞轮的区别与联系
2. **记忆验证**：能画出五层记忆的数据流向
3. **学习验证**：能演示完整的学习飞轮流程
4. **应用验证**：能为实际任务创建/优化技能

---

> **技能说明**：本技能是燕子的核心自进化框架，集成了最先进的 Agent 自进化机制。当需要构建长期运行的智能体、设计记忆系统、或实现自动技能生成时，调用此技能获取完整参考。

---

## 十一、核心模块实战

> yanzi v2.0.0 提供 5 个核心模块，全部位于 `core/` 目录，可直接 `import` 使用。

### 11.1 记忆管理器（memory_manager.py）

```python
from core.memory_manager import MemoryManager

mm = MemoryManager(
    memory_dir="./memory",
    state_db="./state.db",
)

# L0: 冻结记忆（MEMORY.md + USER.md）
freeze = mm.load_freeze_memory()

# L1: 会话归档
session_id = mm.store_session(
    messages="用户输入 + 模型回复",
    summary="会话摘要",
)

# L3: TF-IDF 语义检索
results = mm.search_sessions("上周关于 Vue 组件的讨论")

# L4: 用户画像
profile = mm.load_user_profile()
mm.update_user_profile({"tech_stack": ["Rust", "Go"]})

# 统计
stats = mm.get_stats()  # 会话数 / 存储大小
```

### 11.2 技能注册表（skill_registry.py）

```python
from core.skill_registry import SkillRegistry

sr = SkillRegistry(skills_dir="./skills")

# 注册技能
manifest = sr.register(skill_manifest)

# 匹配技能
result = sr.match_skill("代码调试", match_type="best")

# 列出技能（Tier 0 = 常驻）
skills = sr.list_skills(tier=0)

# 依赖检查
deps = sr.check_dependencies("my-skill")
```

### 11.3 双 Agent 系统（dual_agent_system.py）

```python
from core.dual_agent_system import DualAgentSystem

system = DualAgentSystem()
system.start()

# 主 Agent 执行任务
trajectory = system.execute_task("修复 Bug")

# 触发进化 Agent 后台复盘
system.trigger_evolution()
```

### 11.4 GEPA 优化引擎（gepa_engine.py）

```python
from core.gepa_engine import GEPAEngine

engine = GEPAEngine(
    population_size=10,
    max_generations=20,
)

result = engine.optimize(
    original_prompt="初始 Prompt",
    task_description="代码生成",
)
```

---

## 验证方法

1. **架构验证**：能清晰解释三层飞轮的区别与联系。
2. **代码验证**：`core/` 下 5 个模块均可正常导入与运行。
3. **API 验证**：各模块提供的接口可调用并返回正确结构。
4. **协同验证**：支持「记忆 + 注册 + 执行 + 双 Agent + GEPA 优化」的完整闭环。
