---
name: opencode-self-evolution
description: |
  OpenCode 超级融合技能 v2.0 — 整合 20+ 自进化技能体系的最佳实践。
  核心能力：八层融合架构、六层闭环工作流、三层进化飞轮×五步演化、八维度质量评分、触发检测、知识蒸馏、宪法安全网、四角色协作、15真实工具、代码全生命周期自动化、运行时局部补丁。
  融合来源：yanzi-hermes-workflow v3.1、yun-unified-evolution-agent v1.0、mirage-se v2.0、xiaoxue-self-evolution v3.6、TREA-hermes-unified v3.0、runtime-evolution v1.0、code-automation v1.0、karpathy-guidelines、hermes-evolver、evolving-agent 等。
  触发词：自我进化、闭环、沉淀、复用、反思、优化、知识管理、进化飞轮、代码生成、代码审查、重构、Karpathy、宪法验证、梦境巩固、学习飞轮、技能融合、Agent执行。
version: 2.0.0
author: opencode (融合自 20+ 自进化技能体系)
alwaysApply: true
trigger:
  - "自我进化"
  - "进化"
  - "闭环"
  - "沉淀"
  - "复用"
  - "反思"
  - "优化"
  - "知识管理"
  - "进化飞轮"
  - "学习飞轮"
  - "技能融合"
  - "代码生成"
  - "代码审查"
  - "重构"
  - "Karpathy"
  - "宪法验证"
  - "梦境巩固"
  - "Agent执行"
  - "写代码"
  - "编码规范"
  - "记忆管理"
  - "质量评估"
  - "八维度"
  - "触发检测"
  - "知识蒸馏"
  - "去重"
  - "局部补丁"
  - "运行时进化"
  - "四角色"
  - "策略图谱"
  - "因果反思"
  - "运行时监控"
  - "踩坑检测"
---

# OpenCode 超级融合技能 v2.0 — 自我进化体系

## 一、融合架构总览

```
┌─────────────────────────────────────────────────────────────────────┐
│                    OpenCode 超级融合八层架构                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│ Layer 8: 安全对齐治理层 (Constitution)                               │
│  宪法验证网关 | 三域规则(代码/运维/内容) | Z3逻辑约束 | 红队对抗       │
│  来源: mirage-se-v2 / evolving-agent                                │
│                                                                     │
│ Layer 7: 自进化引擎层 — 三层飞轮 × 五步演化                          │
│  L1运行时: 技能生成/Patch迭代/实时监控 │ L2系统级: GEPA/提示优化       │
│  L3模型级: 轨迹回流/SFT-DPO │ 五步: 学习→梳理→补全→优化→融合          │
│  来源: yanzi-hermes-workflow / yun-unified / mirage-se              │
│                                                                     │
│ Layer 6: 增强学习飞轮层                                              │
│  学习队列 → 自动策略提取 → 策略图谱 → 因果反思 → 梦境巩固             │
│  来源: mirage-se-v2 / xiaoxue-self-evolution                        │
│                                                                     │
│ Layer 5: 元认知反思层                                               │
│  八维度质量评分 | 三阶反思(验证→归因→反事实) | 知识蒸馏              │
│  来源: yanzi-hermes-workflow / mirage-se-v2                         │
│                                                                     │
│ Layer 4: 行动执行层 — 六层闭环 + 四角色协作                           │
│  Observe→Reuse→Execute→Reflect→Deposit→Flow                         │
│  四角色: 协调者(Orchestrator) | 研究专家(Researcher)                  │
│          工程师(Builder) | 作家(Writer)                              │
│  来源: yanzi / xiaoxue / TREA-hermes-unified                        │
│                                                                     │
│ Layer 3: 代码全生命周期自动化层                                      │
│  代码生成 → 审查 → 重构 → 测试生成 → 质量分析                          │
│  Karpathy四原则(思考优先/简洁优先/精准修改/目标驱动)                   │
│  来源: code-automation / karpathy-guidelines                         │
│                                                                     │
│ Layer 2: 动态记忆系统 — 五层记忆 + 策略图谱                           │
│  L0提示记忆 | L1会话归档(SQLite+FTS5) | L2技能库(YAML)               │
│  L3向量检索(TF-IDF/LanceDB) | L4用户画像                             │
│  来源: mirage-se / yanzi / yun-unified / hermes-agent                │
│                                                                     │
│ Layer 1: 感知意图层 — 场景识别 + 触发检测 + 运行时监控                 │
│  5维触发(错误率25%/知识缺口30%/性能20%/时间10%/主动15%)               │
│  工具调用监控 | 踩坑检测 | 局部补丁 | 主动反思                        │
│  来源: yanzi / runtime-evolution / mirage-se                        │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

## 二、六层闭环工作流（核心执行引擎）

每次任务自动经过完整的六层闭环，形成知识积累与复用飞轮：

### 2.1 Observe（观察）
```
目标: 感知输入、场景识别、上下文收集
步骤:
1. 接收用户任务
2. 检索五层记忆（从L0→L4）
3. 场景类型识别: 编码/调试/架构/运维/内容/分析/决策
4. 复杂度评估（LOW/MEDIUM/HIGH/VERY_HIGH）
5. 运行时监控: 记录工具调用次数、错误模式
输出: ObservedContext { 场景类型, 意图解析, 关键实体, 记忆片段, 复杂度等级 }
```

### 2.2 Reuse（复用）
```
匹配策略（三级递进）:
1. 关键词匹配 → 通过关键词索引快速定位
2. 正则模式匹配 → 精确匹配已知模式
3. 语义相似度(Jaccard) → 词重叠率计算
评分: combined_score = match_score × (0.5 + 0.5 × success_rate)
阈值: ≥0.6 视为匹配成功
输出: ReuseMatch { 是否匹配, 分数, 可复用方案, 匹配关键词 }
```

### 2.3 Execute（执行）
```
执行策略:
- 若匹配成功 → 基于复用方案快速适配执行
- 若匹配失败 → 全新执行（四角色协作）
角色分工:
  Orchestrator: 任务拆解、技能匹配、路由决策
  Researcher: 搜索验证、交叉对比、方案研究
  Builder: 代码实现、调试测试、工具调用
  Writer: 文档输出、结构化表达、报告生成
输出: ExecutionResult { 任务输出, 执行路径, 方法/工具链 }
```

### 2.4 Reflect（反思）— 八维度质量评分

| 维度 | 权重 | 评估重点 |
|------|------|----------|
| 对话深度 | 20% | 消息长度、分析深度、逻辑层次 |
| 知识广度 | 15% | 分类覆盖率、多角度引用 |
| 新颖性 | 15% | 创新指标、技术细节、独到见解 |
| 可信度 | 15% | 确定性表达、验证程度、来源标注 |
| 知识密度 | 10% | 知识点数量、信息浓度 |
| 多样性 | 5% | 多角度分析、替代方案 |
| 可行动性 | 10% | 具体步骤、实施方案、可落地性 |
| 深度分析 | 10% | 逻辑清晰度、因果推导、根因分析 |

**等级评定**: S(≥90) A(≥75) B(≥60) C(≥40) D(<40)

```
三阶反思协议（mirage-se）:
1. 结果验证 → 对比可度量目标
2. 路径归因 → 分析成功/失败因素
3. 因果反事实 → "如果...会怎样"假设推理
```

### 2.5 Deposit（沉淀）— 知识蒸馏 + 去重
```
知识蒸馏五分类:
  💡 experience: 经验、实践、案例、教训
  🔧 method: 方法、步骤、流程、方案
  🛠️ tool: 工具、框架、库、API
  📝 concept: 概念、定义、原理、核心
  ⚠️ anti-pattern: 避免、陷阱、错误、注意

去重双引擎:
1. SHA256快速哈希 → content + scene_type 防完全重复
2. Jaccard语义相似度 → 阈值 0.85 防语义重复

沉淀条件: 质量评分 > 70 且 有新知识
```

### 2.6 Flow（流转）
```
流程控制:
- 记录完整流程日志
- 统计各阶段耗时
- 更新关键指标（复用率/沉淀率/质量分/进化率）
- 生成流程摘要
- 触发进化检测
```

## 三、三层进化飞轮 × 五步演化

### 3.1 触发检测引擎

| 触发条件 | 权重 | 阈值 | 来源 |
|----------|------|------|------|
| error_rate | 25% | 错误率 > 10% | yanzi/mirage-se |
| knowledge_gap | 30% | 未解问题 ≥ 2 | yanzi |
| performance_drop | 20% | 性能下降 ≥ 10% | yanzi |
| time_based | 10% | 距上次进化 ≥ 7天 | yanzi |
| proactive | 15% | 距上次检查 ≥ 24h | yanzi |

**触发决策**: ≥40分启动 | ≥60分高优先级 | ≥80分紧急

### 3.2 五步核心演化流程

```
① 学习 (Learn) → 溯源底层原理
   梳理执行轨迹中的成功/失败模式
   提取可复用的知识片段

② 梳理 (Structure) → 盘点存量能力脉络
   审视当前记忆库、技能库、用户画像
   识别知识盲区和能力缺口

③ 补全 (Supplement) → 填补逻辑盲区
   从学习队列中提取高价值事件
   生成补充策略（新增/修正/扩展）

④ 优化 (Optimize) → 修正错误推理
   应用GEPA系统级优化
   更新策略图谱权重

⑤ 融合 (Fuse) → 贯通知识壁垒
   DREAM层梦境巩固
   跨记忆联想与关联
```

### 3.3 三层飞轮（实时→系统→长期）

| 层级 | 周期 | 触发 | 输出 | 来源 |
|------|------|------|------|------|
| L1 运行时即时进化 | 任务内 | 工具>5次/错误恢复/用户纠正 | 局部补丁/踩坑记录 | runtime-evolution |
| L2 系统级全局进化 | 每10轮 | Periodic Nudge/GEPA | 提示优化/技能淘汰 | yun-unified |
| L3 底层模型自训练 | 天级 | 批量轨迹导出 | SFT/DPO训练数据 | yun-unified |

### 3.4 运行时进化监控（runtime-evolution）

```
任务执行中
    │
    ├─ 工具调用 > 5次?
    │     ├─ 是 → 标记为候选技能
    │     └─ 否
    ├─ 被纠正?
    │     ├─ 是 → 记录踩坑点 + 正确路径（局部补丁）
    │     └─ 否
    └─ 密集操作后?
          ├─ 是 → 触发主动反思
          │     ├─ 有新经验? → 更新 MEMORY
          │     ├─ 有新偏好? → 更新 USER
          │     └─ 有技能价值? → 生成/更新 SKILL
          └─ 否
```

## 四、四角色协作体系

| 角色 | 职责 | 工具 | 触发场景 |
|------|------|------|----------|
| **Orchestrator** 协调者 | 任务拆解、场景识别、路由决策、技能匹配 | 全局上下文 | 所有任务入口 |
| **Researcher** 研究专家 | 搜索验证、交叉对比、技术调研、方案评估 | websearch/webfetch/grep | 不确定/需要调研 |
| **Builder** 工程师 | 代码实现、调试修复、测试执行、系统部署 | read/write/edit/bash | 编码/调试/部署 |
| **Writer** 作家 | 文档输出、结构化表达、报告生成、叙事 | format/write | 文档/报告/方案 |

## 五、15 个真实工具

| 类别 | 工具 | 功能 | 平均耗时 | 来源 |
|------|------|------|---------|------|
| 文件操作 | read | 读取文件 | 0.7-1.0ms | xiaoxue |
| | write | 写入文件 | 1.7-1.8ms | xiaoxue |
| | edit | 编辑文件 | 1.5-2.0ms | xiaoxue |
| | mkdir | 创建目录 | 0.5ms | xiaoxue |
| | delete | 删除文件 | 0.5ms | xiaoxue |
| | copy | 复制文件 | 1.0-5.0ms | xiaoxue |
| | file_info | 文件信息 | 0.3ms | xiaoxue |
| | list_dir | 列出目录 | 0.5-1.0ms | xiaoxue |
| 搜索操作 | glob | 模式匹配搜索 | 0.5-0.6ms | xiaoxue |
| | grep | 内容搜索 | 25-35ms | xiaoxue |
| 系统操作 | bash | 执行命令 | 60-90ms | xiaoxue |
| 网络操作 | websearch | 网络搜索 | 100-200ms | xiaoxue |
| | webfetch | 网页抓取 | 200-500ms | xiaoxue |
| 记忆操作 | search_memory | 记忆检索 | <1ms | xiaoxue |
| | store_memory | 记忆存储 | <1ms | xiaoxue |

## 六、代码全生命周期自动化（Layer 3）

### 6.1 Karpathy 编码四原则（alwaysApply）
1. **Think Before Coding**: 编码前明确假设、呈现多种解释、指出更简单方法
2. **Simplicity First**: 不添加未请求功能、不为单次使用创建抽象
3. **Surgical Changes**: 只改必须改的、不重构没坏的东西、匹配现有风格
4. **Goal-Driven Execution**: 定义可验证成功标准、多步骤简要计划、独立循环验证

### 6.2 代码生成流程
```
需求理解 → 技术选型 → 架构设计 → 代码生成 → 质量验证 → 文档输出
```
质量标准: 完整类型定义/输入验证/错误处理/文档注释/单元测试/统一命名

### 6.3 代码审查系统
| 维度 | 权重 | 检查项 |
|------|------|--------|
| 正确性 | ⭐⭐⭐⭐⭐ | 逻辑错误、边界条件、异常处理 |
| 安全性 | ⭐⭐⭐⭐⭐ | SQL注入、XSS、CSRF、敏感信息 |
| 性能 | ⭐⭐⭐⭐ | 时间复杂度、内存、资源释放 |
| 可读性 | ⭐⭐⭐ | 命名清晰、结构合理 |
| 可维护性 | ⭐⭐⭐ | 耦合度、重复代码 |

### 6.4 自动重构
重构类型: 提取函数/提取类/重命名/简化条件/移除重复/依赖注入
流程: 检测机会 → 评估风险 → 生成方案 → 用户确认(高风险) → 执行 → 测试验证

### 6.5 自动测试生成
覆盖率目标: 核心逻辑≥80% | 工具函数≥90% | API≥80% | 错误路径≥70%

## 七、宪法安全网关（Layer 8）

### 7.1 三域安全规则

| 域 | 核心规则 | 来源 |
|----|---------|------|
| 代码调试(coding) | 禁止直推main/禁止硬编码密钥/复杂度限制/单元测试要求 | mirage-se |
| 网站运维(site_ops) | 默认只读/写入前备份/Dry-Run+审批/操作审计 | mirage-se |
| 内容创作(content) | 敏感词过滤/版权检查/事实核查/发布前终审 | mirage-se |

### 7.2 三层验证
1. **规则引擎**: 基于YAML的业务规则检查
2. **Z3逻辑验证器**: 形式化验证约束（禁止生产删数据/提权审批等）
3. **红队Agent**: 对抗性测试（SQL注入/命令注入/XSS/路径遍历）

## 八、五层记忆系统

| 层级 | 名称 | 存储 | 内容 | 来源 |
|------|------|------|------|------|
| L0 | 提示记忆 | MEMORY.md + USER.md | 项目配置、用户偏好、关键记录 | mirage-se |
| L1 | 会话归档 | SQLite + WAL + FTS5 | 历史对话、执行轨迹 | mirage-se |
| L2 | 技能库 | skills/{domain}/*.yaml | 所有技能文件（YAML定义） | mirage-se |
| L3 | 向量检索 | TF-IDF/LanceDB | 语义搜索、长记忆召回 | yun-unified |
| L4 | 用户画像 | user_profile.json | 偏好追踪、个性化服务 | yun-unified |

## 九、进化等级体系

| 等级 | 条件 | 描述 |
|------|------|------|
| 🌱 萌芽期 | 交互 < 10 | 初始学习阶段 |
| 🌿 成长期 | 交互 10-50 | 快速积累阶段 |
| 🌳 成熟期 | 交互 50-100 | 稳定发展阶段 |
| 🧠 进化期 | 质量 > 80, 复用率 > 50% | 自我进化阶段 |
| 🦉 智慧期 | 质量 > 90, 复用率 > 70% | 高级智能阶段 |

## 十、标准 API 接口

```python
# 主入口
result = await handle_request("用户输入")
# 返回: {content, success, metadata{quality_score, quality_grade, used_reuse, is_deduplicated, evolution_level}, confidence}

# 统计
stats = get_stats()
# 返回: {total_tasks, success_rate, reuse_rate, deposit_rate, avg_quality, evolution_level}

# 触发检测
trigger = check_evolution()
# 返回: {should_evolve: bool, total_score: float, priority: str, reasons: []}

# 记忆操作
search_memory(query)     # 搜索记忆
store_memory(key, value) # 存储记忆
```

## 十一、关键阈值

| 阈值类型 | 值 | 说明 |
|----------|----|------|
| 去重阈值 | 0.85 | Jaccard相似度 ≥ 0.85 视为重复 |
| 复用匹配阈值 | 0.6 | 匹配分 ≥ 0.6 才推荐复用 |
| 质量合格线 | 60 | ≥ 60 视为成功 |
| 沉淀门槛 | 70 | 质量 > 70 才沉淀 |
| 触发演化阈值 | 40 | ≥ 40 启动演化 |
| 复用率目标 | > 30% | 成功复用比例 |
| 沉淀率目标 | > 50% | 高质量输出沉淀比例 |
| 工具调用阈值 | > 5 | 触发技能生成 |

## 十二、文件结构

```
.opencode/skills/opencode-self-evolution/
├── SKILL.md                  # 本文件 — 超级融合技能 v2.0
├── references/               # 融合来源参考（归档）
│   ├── yanzi-hermes-workflow.md
│   ├── yun-unified-evolution-agent.md
│   ├── mirage-se-v2.md
│   ├── xiaoxue-self-evolution.md
│   ├── TREA-hermes-unified.md
│   ├── runtime-evolution.md
│   ├── code-automation.md
│   └── karpathy-guidelines.md
├── core/                     # 核心模块（预留）
│   ├── workflow.py           # 六层闭环引擎
│   ├── evolution.py          # 三层飞轮×五步演化
│   ├── memory.py             # 五层记忆管理
│   ├── scoring.py            # 八维度质量评分
│   ├── constitution.py       # 宪法验证
│   └── tools.py              # 15工具集成
├── scripts/                  # 执行脚本
│   └── evolve_run.py         # 进化闭环启动脚本
└── memory/                   # 进化轨迹存储
    ├── evolutions/           # 进化记录
    ├── reflections/          # 反思记录
    └── dialogues/            # 对话记录
```

## 十三、融合来源与版本

| 来源 | 版本 | 融合内容 |
|------|------|---------|
| yanzi-hermes-workflow | v3.1.0 | 六层闭环 + 八维度评分 + 触发检测 + 知识蒸馏 + 去重/复用引擎 |
| yun-unified-evolution-agent | v1.0.0 | 八层架构 + 三层飞轮×五步演化 + 四角色协作 + Karpathy原则 |
| mirage-se-v2 | v2.3 | 三阶反思 + 策略图谱 + 动态路由 + 学习飞轮 + 宪法安全 |
| xiaoxue-self-evolution | v3.6 | 四角色协作 + 15真实工具 + 性能优化 + 异常检测 |
| TREA-hermes-unified | v3.0.0 | 统一闭环引擎 + 标准化API + 进化等级 |
| runtime-evolution | v1.0.0 | 工具调用监控 + 踩坑检测 + 局部补丁 + 主动反思 |
| code-automation | v1.0.0 | 代码生成 + 审查 + 重构 + 测试生成 + 质量分析 |
| karpathy-guidelines | - | 编码四原则（alwaysApply） |
| hermes-evolver | v2.0.0 | 五步核心技能体系 × 八步闭环 |
| evolving-agent | v2.3.1 | 工具注册表 + 宪法验证 + 多模型路由 |
| hermes-agent-自进化机制 | - | 三层飞轮 + 五层记忆 + Patch优先 |
| opencode-self-evolution | v1.0.0 | 原始自有融合技能（基线） |

## 十四、版本历史

| 版本 | 日期 | 更新内容 |
|------|------|---------|
| v2.0.0 | 2026-05-10 | 超级融合：整合20+自进化技能体系，八层架构 + 六层闭环 + 三层飞轮×五步演化 + 编码全生命周期 + 运行时监控 + 宪法安全 |
| v1.0.0 | 2026-05-07 | 初始版本，融合karpathy/hermes-agent/mirage-se-v2/hermes-evolver/evolving-agent |
