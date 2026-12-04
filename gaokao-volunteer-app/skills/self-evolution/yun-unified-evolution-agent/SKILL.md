# Unified-Evolution-Agent 融合框架
## 统一自进化 Agent 框架 v1.0.0

> 融合 Hermes + MIRAGE-SE + 胡霞 + 小雪 + 燕子 最佳实践
> 创建时间：2026-05-07 17:30

---

## 一、框架定位

### 1.1 设计目标

构建一个**超级自进化Agent框架**，融合8个优秀自进化技能的最佳实践：

| 来源 | 融合内容 |
|------|---------|
| **hermes-agent** | 三层飞轮架构 + 五层记忆 + Patch优先 |
| **hermes-evolver** | 五步核心技能体系 × 八步闭环 |
| **evolving-agent** | 工具注册表 + 宪法验证 + 多模型路由 |
| **mirage-se-v2** | 八层架构 + 三阶反思 + 因果推理 |
| **xiaoxue-self-evolution** | 四角色协作 + 15真实工具 + 性能优化 |
| **yanzi-self-evolution** | Karpathy编程原则 + 完整配置 |
| **self-improving-agent** | 轻量日志 + Hook集成 |

### 1.2 核心创新

- **三层飞轮 + 五步进化**：hermes-agent 三层 × hermes-evolver 五步
- **八层架构**：感知→记忆→推理→执行→反思→飞轮→进化→治理
- **四角色协作**：Orchestrator + Researcher + Builder + Writer
- **Karpathy原则**：自动代码行为规范
- **宪法验证**：三域安全规则网关

---

## 二、架构设计

### 2.1 八层融合架构

```
┌─────────────────────────────────────────────────────────────────┐
│           Unified-Evolution-Agent 八层融合架构                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│ Layer 8: 安全对齐治理层 ──▶ 宪法验证 + 合规过滤                  │
│          来源: mirage-se-v2 + evolving-agent                     │
│                                                                  │
│ Layer 7: 自进化引擎层 ──▶ 五步核心技能 + 三层飞轮                 │
│          来源: hermes-evolver + hermes-agent                     │
│                                                                  │
│ Layer 6: 自学习飞轮层 ──▶ 学习队列 + 策略蒸馏 + 轨迹压缩          │
│          来源: evolving-agent + mirage-se-v2                     │
│                                                                  │
│ Layer 5: 元认知反思层 ──▶ 三阶反思 + 因果反事实                  │
│          来源: mirage-se-v2                                      │
│                                                                  │
│ Layer 4: 行动执行层 ──▶ 四角色协作 + 15真实工具                  │
│          来源: xiaoxue-self-evolution + evolving-agent           │
│                                                                  │
│ Layer 3: 神经符号推理层 ──▶ 符号约束 + 神经生成                  │
│          来源: mirage-se-v2                                      │
│                                                                  │
│ Layer 2: 动态记忆层 ──▶ 五层记忆 + 策略图谱                      │
│          来源: hermes-agent + mirage-se-v2 + yanzi               │
│                                                                  │
│ Layer 1: 感知意图层 ──▶ 场景识别 + 意图分类 + Karpathy检查        │
│          来源: yanzi-self-evolution                              │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 三层飞轮 × 五步进化

```
┌─────────────────────────────────────────────────────────────┐
│                    三层自进化飞轮                             │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌────────────────────────────────────────────────────┐    │
│  │ 第一层：运行时即时进化（快循环）                      │    │
│  │ 来源: hermes-agent                                   │    │
│  │                                                      │    │
│  │ ① 学习 ──→ 溯源底层原理（hermes-evolver 五步①）      │    │
│  │ ② 梳理 ──→ 盘点存量脉络（hermes-evolver 五步②）      │    │
│  │                                                      │    │
│  │ 触发条件: 工具调用≥5次 / 错误恢复 / 用户纠正         │    │
│  │ 输出: 自动技能生成 + Patch迭代                       │    │
│  └────────────────────────────────────────────────────┘    │
│                          ↓                                   │
│  ┌────────────────────────────────────────────────────┐    │
│  │ 第二层：系统级全局进化（中循环）                      │    │
│  │ 来源: hermes-agent + hermes-evolver                  │    │
│  │                                                      │    │
│  │ ③ 补全 ──→ 填补逻辑盲区（hermes-evolver 五步③）      │    │
│  │ ④ 优化 ──→ 修正错误推理（hermes-evolver 五步④）      │    │
│  │                                                      │    │
│  │ 触发条件: Periodic Nudge（每10轮）+ GEPA提示优化      │    │
│  │ 输出: 提示词优化 + DSPy变体筛选                      │    │
│  └────────────────────────────────────────────────────┘    │
│                          ↓                                   │
│  ┌────────────────────────────────────────────────────┐    │
│  │ 第三层：底层模型自训练（慢循环）                      │    │
│  │ 来源: hermes-agent                                   │    │
│  │                                                      │    │
│  │ ⑤ 融合 ──→ 贯通归一打破壁垒（hermes-evolver 五步⑤）  │    │
│  │                                                      │    │
│  │ 触发条件: 定期批量导出轨迹                           │    │
│  │ 输出: SFT/DPO训练数据 → 底座模型微调                 │    │
│  └────────────────────────────────────────────────────┘    │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 2.3 五层记忆架构

```
┌─────────────────────────────────────────────────────────────┐
│                    五层记忆系统                               │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│ L0: 冻结系统提示记忆                                         │
│     来源: hermes-agent                                       │
│     存储: MEMORY.md (2200字符) + USER.md (1375字符)          │
│     特点: 前缀缓存稳定 + 强制信息筛选                        │
│                                                              │
│ L1: 会话归档                                                 │
│     来源: hermes-agent + mirage-se-v2                        │
│     存储: SQLite + WAL + FTS5                                │
│     特点: 无容量上限 + 10ms检索                              │
│                                                              │
│ L2: 技能库记忆                                               │
│     来源: hermes-agent + yanzi                               │
│     存储: skills/{domain}/*.yaml                             │
│     特点: 四级渐进加载（Tier 0-3）                           │
│                                                              │
│ L3: 向量检索                                                 │
│     来源: evolving-agent + yanzi                             │
│     存储: TF-IDF + LanceDB                                   │
│     特点: 语义搜索 + 长记忆召回                              │
│                                                              │
│ L4: 用户画像                                                 │
│     来源: evolving-agent + yanzi                             │
│     存储: user_profile.json                                  │
│     特点: 偏好追踪 + 个性化服务                              │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## 三、核心模块设计

### 3.1 四角色协作体系

来源：xiaoxue-self-evolution

```
┌─────────────────────────────────────────────────────────────┐
│                    四角色协作体系                             │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│ ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│ │ Orchestrator │  │  Researcher  │  │   Builder    │     │
│ │   协调者     │  │   研究专家   │  │    工程师    │     │
│ │              │  │              │  │              │     │
│ │ 任务拆解     │  │ 搜索验证     │  │ 实现调试     │     │
│ │ 路由决策     │  │ 交叉对比     │  │ 测试部署     │     │
│ └──────────────┘  └──────────────┘  └──────────────┘     │
│                                                              │
│                    ┌──────────────┐                        │
│                    │   Writer     │                        │
│                    │    作家      │                        │
│                    │              │                        │
│                    │ 叙事表达     │                        │
│                    │ 结构化输出   │                        │
│                    └──────────────┘                        │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 3.2 Karpathy 编程原则

来源：yanzi-self-evolution

**自动触发条件**：
- 写代码、编写代码、实现功能、开发、编程
- 修改代码、重构、优化代码、代码审查
- 调试、bug、修复bug

**四原则**：

| 原则 | 检查项 |
|------|--------|
| **Think Before Coding** | 明确陈述假设、呈现多种解释、指出更简单方法、对不清楚地方提问 |
| **Simplicity First** | 不添加未请求功能、不为单次使用创建抽象、不处理不可能错误 |
| **Surgical Changes** | 只改必须改的、不重构没坏的东西、匹配现有风格 |
| **Goal-Driven Execution** | 定义可验证成功标准、多步骤陈述简要计划、独立循环验证 |

### 3.3 宪法验证网关

来源：mirage-se-v2 + evolving-agent

```
┌─────────────────────────────────────────────────────────────┐
│                    宪法验证网关                               │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│ 代码调试域 (coding):                                         │
│   - no_direct_push_main: 禁止直推main分支                    │
│   - require_tests: 修改需附带测试                            │
│   - complexity_threshold: 复杂度>阈值转人工                  │
│                                                              │
│ 网站运维域 (site_ops):                                       │
│   - readonly_default: 默认只读                               │
│   - backup_before_write: 写入前必须备份                      │
│   - dry_run_approval: 写操作需Dry-Run+审批                   │
│   - audit_trail: 操作审计                                    │
│                                                              │
│ 内容创作域 (content):                                        │
│   - fact_verification: 事实强校验                            │
│   - no_copyright_violation: 禁止侵权                         │
│   - pre_publish_review: 发布前终审                           │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## 四、15个真实工具

来源：xiaoxue-self-evolution + evolving-agent

### 4.1 文件操作工具

| 工具 | 功能 | 平均耗时 |
|------|------|---------|
| `read` | 读取文件 | 0.7-1.0ms |
| `write` | 写入文件 | 1.7-1.8ms |
| `edit` | 编辑文件 | 1.5-2.0ms |
| `mkdir` | 创建目录 | 0.5ms |
| `delete` | 删除文件/目录 | 0.5ms |
| `copy` | 复制文件 | 1.0-5.0ms |
| `file_info` | 文件信息 | 0.3ms |
| `list_dir` | 列出目录 | 0.5-1.0ms |

### 4.2 搜索操作工具

| 工具 | 功能 | 平均耗时 |
|------|------|---------|
| `glob` | 模式匹配搜索 | 0.5-0.6ms |
| `grep` | 内容搜索 | 25-35ms |

### 4.3 系统操作工具

| 工具 | 功能 | 平均耗时 |
|------|------|---------|
| `bash` | 执行Shell命令 | 60-90ms |

### 4.4 网络操作工具

| 工具 | 功能 | 平均耗时 |
|------|------|---------|
| `websearch` | 网络搜索 | 100-200ms |
| `webfetch` | 网页抓取 | 200-500ms |

### 4.5 记忆操作工具

| 工具 | 功能 | 平均耗时 |
|------|------|---------|
| `search_memory` | 记忆检索 | <1ms |
| `store_memory` | 记忆存储 | <1ms |

---

## 五、性能优化

来源：xiaoxue-self-evolution

### 5.1 缓存机制

- **缓存加速**: 2486x（命中时 0.0ms）
- **连接池**: 4.7ms/10次操作
- **批量插入**: 1.07x

### 5.2 异常检测

| 异常类型 | 检测规则 |
|---------|---------|
| 超时异常 | 平均耗时>8s |
| 失败异常 | 连续失败≥3次 |
| 高频调用 | >30次/分钟 |
| 性能退化 | 耗时增长>50% |

---

## 六、配置管理

### 6.1 核心配置 (config.yaml)

```yaml
# Unified-Evolution-Agent 统一配置
# 更新时间：2026-05-07

# ==================== 记忆系统 ====================
memory:
  layers:
    L0:
      max_size_memory: 2200  # 字符
      max_size_user: 1375
    L1:
      retention_days: 30
      fts_enabled: true
    L2:
      skills_dir: "./skills"
      loading_strategy: "progressive"  # Tier 0-3
    L3:
      vector_engine: "lancedb"  # tfidf | lancedb
      embedding_model: "all-MiniLM-L6-v2"
    L4:
      profile_file: "user_profile.json"

# ==================== 三层飞轮 ====================
evolution:
  layer1_runtime:
    triggers:
      tool_calls: 5
      error_recovery: true
      user_correction: true
    auto_skill: true
    patch_priority: true
  
  layer2_system:
    nudge_interval: 10  # 轮次
    gepa_enabled: true
    dspy_optimization: true
  
  layer3_model:
    trajectory_export: "daily"
    training_pipeline: "sft_dpo"

# ==================== 五步进化 ====================
five_step:
  1_learning:
    enabled: true
    description: "溯源底层原理"
  2_structuring:
    enabled: true
    description: "盘点存量脉络"
  3_supplementation:
    enabled: true
    description: "填补逻辑盲区"
  4_optimization:
    enabled: true
    description: "修正错误推理"
  5_fusion:
    enabled: true
    description: "贯通归一打破壁垒"

# ==================== 四角色协作 ====================
roles:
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

# ==================== Karpathy原则 ====================
karpathy:
  enabled: true
  auto_apply: true
  strict_mode: false

# ==================== 宪法验证 ====================
constitution:
  domains:
    coding:
      no_direct_push_main: true
      require_tests: true
    site_ops:
      readonly_default: true
      backup_before_write: true
    content:
      fact_verification: true
      no_copyright_violation: true

# ==================== 性能优化 ====================
performance:
  cache_enabled: true
  cache_ttl: 3600  # 秒
  connection_pool_size: 10
  batch_insert_size: 100

# ==================== 日志配置 ====================
logging:
  level: INFO
  log_dir: "./logs"
  retention_days: 30
```

---

## 七、使用方式

### 7.1 基础初始化

```python
from unified_evolution_agent import UnifiedEvolutionAgent

# 完整功能版本
agent = UnifiedEvolutionAgent(
    base_path="./data",
    enable_learning=True,      # 启用学习飞轮
    enable_evolution=True,     # 启用三层飞轮
    enable_karpathy=True,      # 启用Karpathy原则
    enable_constitution=True   # 启用宪法验证
)
```

### 7.2 任务执行

```python
# 代码调试（自动触发Karpathy原则）
result = agent.execute(
    query="修复Python代码中的TypeError错误",
    domain="coding"
)

# 网站运维（自动触发宪法验证）
result = agent.execute(
    query="检查服务器健康状态",
    domain="site_ops"
)

# 内容创作（四角色协作）
result = agent.execute(
    query="写一篇关于AI自进化的文章",
    domain="content"
)
```

### 7.3 进化统计

```python
stats = agent.get_evolution_stats()
print(f"总执行次数: {stats['total_executions']}")
print(f"成功率: {stats['success_rate']}")
print(f"技能数量: {stats['skills_count']}")
print(f"五步进化次数: {stats['five_step_cycles']}")
print(f"三层飞轮触发: {stats['evolution_triggers']}")
```

---

## 八、文件结构

```
unified-evolution-agent/
├── SKILL.md                    # 本文件
├── README.md                   # 详细文档
├── config.yaml                 # 统一配置
├── core/
│   ├── __init__.py
│   ├── agent_core.py           # 八层架构核心
│   ├── three_layer_flywheel.py # 三层飞轮
│   ├── five_step_evolution.py  # 五步进化
│   ├── memory_lake.py          # 五层记忆
│   ├── constitution_validator.py # 宪法验证
│   ├── karpathy_checker.py     # Karpathy检查器
│   └── skill_manager.py        # 技能管理器
├── roles/
│   ├── orchestrator.py         # 协调者
│   ├── researcher.py           # 研究专家
│   ├── builder.py              # 工程师
│   └── writer.py               # 作家
├── tools/
│   ├── file_tools.py           # 文件工具（8个）
│   ├── search_tools.py         # 搜索工具（2个）
│   ├── system_tools.py         # 系统工具（1个）
│   ├── network_tools.py        # 网络工具（2个）
│   └── memory_tools.py         # 记忆工具（2个）
├── skills/
│   ├── coding/
│   ├── site_ops/
│   └── content/
└── memory/
    ├── MEMORY.md               # L0 提示记忆
    ├── USER.md                 # L0 用户画像
    ├── sessions.db             # L1 会话归档
    ├── user_profile.json       # L4 用户画像
    └── vectors/                # L3 向量存储
```

---

## 九、触发词

使用本技能的触发词：

**架构相关**
- "统一自进化"、"融合Agent"、"超级进化"
- "三层飞轮"、"五步进化"、"八层架构"

**能力相关**
- "四角色协作"、"Karpathy原则"、"宪法验证"
- "自动技能生成"、"Patch迭代"

**场景相关**
- "代码调试自动化"、"网站运维自动化"
- "内容创作自动化"、"智能问答"

---

## 十、融合来源

| 来源 | 版本 | 融合内容 |
|------|------|---------|
| hermes-agent | - | 三层飞轮 + 五层记忆 + Patch优先 + 双Agent |
| hermes-evolver | v2.0.0 | 五步核心技能体系 × 八步闭环 |
| evolving-agent | v2.3.1 | 工具注册表 + 宪法验证 + 多模型路由 |
| mirage-se-v2 | v2.3-winclaw | 八层架构 + 三阶反思 + 因果推理 |
| xiaoxue-self-evolution | v3.6 | 四角色协作 + 15工具 + 性能优化 |
| yanzi-self-evolution | v1.0.0 | Karpathy原则 + 完整配置 |
| self-improving-agent | - | 轻量日志 + Hook集成 |

---

## 十一、版本历史

| 版本 | 日期 | 更新内容 |
|------|------|---------|
| v1.0.0 | 2026-05-07 | 初始版本，融合8个技能最佳实践 |

---

> **Unified-Evolution-Agent** — 让AI真正学会自我学习、自我进化、自我超越
