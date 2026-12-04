---
name: hermes-agent-自进化机制
description: 完整掌握 Nous Research Hermes Agent 的三层自进化飞轮、五层记忆架构、双 Agent 体系及学习闭环机制
version: 1.0.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [ai-agent, self-evolution, 技术架构，Hermes, Nous Research]
    category: knowledge
    required_environment_variables: []
    created_by: 艳子
    created_date: 2026-04-21
    source: 深度技术研究与分析
---

# Hermes Agent 自进化机制技能库

> 艳子的自进化智能体知识技能  
> 基于 Nous Research 官方文档、GitHub 源码及深度技术文章分析  
> 生成时间：2026-04-21

---

## 技能概述

本技能提供对 **Hermes Agent**（Nous Research 开源的自进化 AI 智能体）完整技术架构的深度理解，包括：

- 三层自进化飞轮（运行时/系统级/模型级）
- 五层原生记忆架构
- 双 Agent 体系实现
- 成功驱动学习闭环
- 与传统 LLM/Agent 的本质差异

**适用场景**：
- 理解自进化智能体的设计哲学与工程实现
- 为自己的 Agent 项目借鉴记忆/技能/进化机制
- 技术选型时对比不同 Agent 框架的能力
- 研究 AI 自主成长与持续学习的前沿方案

---

## 一、核心定位速查

### 1.1 什么是 Hermes Agent

- **定位**：原生闭环自进化智能体，2026 年 2 月发布
- **核心理念**：执行即学习、成功即沉淀、用得越久越强
- **GitHub Star**：105k+ | **Fork**：15.1k+
- **内置技能**：118 个（96 核心 + 22 可选）
- **支持模型**：200+（OpenRouter、Nous Portal 等）
- **协议**：MIT 开源

### 1.2 与传统 Agent 的本质区别

| 维度 | 普通 LLM | 普通 Agent | Hermes Agent |
|------|---------|-----------|-------------|
| 进化本质 | 静态权重 | 简单记忆 | 技能 + 提示 + 模型全进化 |
| 学习触发 | 无 | 仅失败纠错 | 所有任务完成即学习 |
| 经验复用 | 无 | 流程固定 | 自动封装技能、补丁迭代 |
| 记忆机制 | 会话清空 | 简易短时 | 五层分层持久记忆 |
| 模型反哺 | 无 | 无 | 轨迹回流微调底座模型 |

---

## 二、三层自进化飞轮（核心机制）

### 2.1 第一层：运行时即时进化（快循环）

**特点**：不改动模型权重、不微调、仅优化 Agent 策略与技能，Token 开销极低

#### 自动技能生成

**触发条件**（满足任一即可）：
```python
SKILL_CREATION_TRIGGERS = [
    "工具调用次数 >= 5",          # 复杂任务完成
    "从错误中恢复并找到有效路径",  # 错误修复路径有价值
    "用户显式纠正了 Agent 行为",  # 用户反馈是高质量信号
    "发现了非显而易见的工作流",    # 新知识值得沉淀
]
```

**技能文件格式**（SKILL.md）：
```yaml
---
name: 技能名称
description: 技能描述
version: 1.0.0
platforms: [linux, macos]
metadata:
  hermes:
    tags: [标签 1, 标签 2]
    category: 类别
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
```

#### 技能补丁式迭代（Patch 优先）

```python
# patch 模式：只传入旧字符串和替换内容
skill_manage(
    action="patch",
    skill_name="技能名",
    old_str="旧内容",
    new_str="新内容"
)

# 而非全量重写，保障稳定性 + 节省 Token
```

#### 跨会话持久记忆检索

- 基于 SQLite + FTS5 全文检索 + 语义向量
- 检索机制：FTS5 快速筛选 → LLM 压缩摘要 → 注入上下文
- 10000+ 文档量级下约 10ms 响应

### 2.2 第二层：系统级全局进化（中循环）

**特点**：不修改模型参数，优化提示词体系、工具描述、系统指令

#### 提示反向传播（KEPA/GEPA）

```
Read current skill/prompt/tool → Generate eval dataset
                                        ↓
                                   GEPA Optimizer ← Execution traces
                                        ↓
                                   Candidate variants → Evaluate
                                        ↓
                                   约束检查（测试/大小/基准）
                                        ↓
                                   Best variant → PR 提交
```

- **GEPA**（Genetic-Pareto Prompt Evolution）：遗传算法 + Pareto 优化
- 读取执行轨迹理解**为什么失败**，提出针对性改进
- 成本：~$2-10/次优化，无需 GPU 训练

#### DSPy 自动提示优化

- 后台定期批量复盘全量任务轨迹
- 变异优化系统 Prompt、工具调用描述、思维链模板
- 全局筛选优质技能、合并冗余技能、淘汰低效技能

### 2.3 第三层：底层模型自训练进化（慢循环）

**终极权重进化**：Agent 经验→模型预训练数据

```
Agent 运行轨迹（成功/失败/工具调用）
    ↓
标准化训练样本
    ↓
Atropos RL 强化学习环境
    ↓
SFT/DPO训练数据
    ↓
底座模型离线微调
    ↓
新一代更强模型 → 继续训练循环
```

**关键区别**：
- 传统 Agent：经验只存本地、不反哺模型
- Hermes：**Agent 成长 = 模型成长**

---

## 三、五层记忆架构（存储底座）

### 3.1 L1：冻结系统提示记忆

**存储位置**：
```
~/.hermes/memories/
├── MEMORY.md   # Agent 工作笔记，上限 2200 字符 ≈ 800 tokens
└── USER.md     # 用户画像与偏好，上限 1375 字符 ≈ 500 tokens
```

**MEMORY.md 内容示例**：
```markdown
项目位于 ~/code/myapi，使用 Rust + Axum + SQLx
此机器运行 Ubuntu 22.04，已安装 Docker（用户在 docker 组，无需 sudo）
代码风格：Tab 缩进，120 字符行宽，Google docstrings
已于 2026-01-15 将数据库从 MySQL 迁移到 PostgreSQL
```

**USER.md 内容示例**：
```markdown
回复语言：中文为主，技术术语保留英文
报告格式：Markdown，带二级目录
偏好工具：pip 用 uv 替代，npm 用 pnpm 替代
沟通风格：直接给结论，不要铺垫
```

**关键设计**：
- **前缀缓存稳定性**：冻结快照注入 system prompt，固定内容 + 固定格式 = 缓存命中率高
- **强制信息筛选**：容量限制迫使筛选"值得占用空间"的信息
- **注意**：新记忆立即持久化，但下次会话才生效（冻结快照机制）

### 3.2 L2：会话归档

**存储位置**：`~/.hermes/state.db`（SQLite + WAL + FTS5）

**特点**：
- 无容量上限
- FTS5 全文检索，10000+ 文档约 10ms 响应

### 3.3 L3：技能库记忆

**存储位置**：
```
~/.hermes/skills/
├── 类别/
│   └── 技能名/
│       ├── SKILL.md          # 主文档（必须）
│       ├── references/       # 参考资料
│       ├── templates/        # 输出模板
│       ├── scripts/          # 可调用脚本
│       └── assets/           # 补充文件
└── .hub/                     # Skills Hub 状态管理
```

**出厂内置**：118 个技能（96 核心 + 22 可选），覆盖 22 个类别

### 3.4 四级渐进式加载策略

```
Tier 0（默认加载）：技能名称 + 简介索引 → 约 3000 tokens
Tier 1（按需加载）：单个技能完整 SKILL.md → 仅当任务匹配时加载
Tier 2（深度加载）：references/templates/等附属文件 → 仅当需要详细资料时
Tier 3（脚本执行）：scripts/可执行脚本 → 直接调用，不占用 context token
```

### 3.5 L4：外部记忆提供商扩展

**8 个外部提供商插件**：

| 提供商 | 核心能力 | 适合场景 |
|--------|---------|---------|
| **Hindsight** | 知识图谱 + 跨记忆反思，LongMemEval 91.4% | 长期复杂知识积累 |
| **Honcho** | 辩证式用户建模 | 深度个性化 |
| **Mem0** | 语义搜索 + 自动事实提取 | 快速部署 |
| **Supermemory** | 跨设备同步 | 多机器使用 |
| **RetainDB** | 结构化知识存储 | 企业场景 |
| **ByteRover** | 向量检索 | 大规模文档库 |

**配置方式**：
```bash
hermes memory setup   # 交互式选择并配置
hermes memory status  # 查看当前激活状态
```

---

## 四、完整学习循环工作流

### 4.1 Periodic Nudge（周期性反思触发器）

```
正常对话进行中
    ↓（每隔 nudge_interval 轮次）
系统级内部提示："回顾一下刚才发生了什么，有什么值得永久记住的吗？"
    ↓
Agent 扫描近期活动，判断：
  ├─ 值得写入 MEMORY.md？→ 环境配置、用户纠正、重要事项、工作约定
  ├─ 值得写入 USER.md？→ 用户偏好变化、沟通风格调整、工具倾向
  └─ 不值得记录？→ 临时路径、单次调试、已知常识
    ↓
写入磁盘，下次会话生效
```

**v0.8.0 更新**：
- 从阻塞式改为后台异步执行
- 每轮对话结束后静默运行
- 只有发现重要内容时才打断用户

### 4.2 学习循环状态机

```
用户发起任务
    ↓
加载系统上下文（MEMORY.md + USER.md + 技能索引 Tier0）
    ↓
执行任务循环
    ├─ 需要技能时 → Tier1/2加载完整SKILL
    ├─ 需要历史时 → session_search（FTS5 + LLM 摘要）
    └─ 工具调用 + 推理
    ↓
任务完成检查（≥5 次工具调用？发现新路径？用户纠正？）
    ├─ 是 → 自动创建/更新 SKILL.md (patch)
    └─ 否 → 跳过
    ↓
Periodic Nudge（MEMORY.md/USER.md 更新）
    ↓
下次会话更强
```

---

## 五、双 Agent 体系实现

### 5.1 主 Agent（运行时 Agent）

**职责**：
- 处理用户任务
- 调用工具执行
- 管理记忆读写
- 生成执行轨迹

**运行位置**：用户本地或服务器

### 5.2 进化 Agent（Self-Evolution Agent）

**职责**：
- 后台定期复盘主 Agent 的执行轨迹
- 使用 GEPA/DSPy 优化技能、提示、工具描述
- 生成候选变体并评估
- 提交 PR 到主仓库或本地技能库

**运行位置**：独立进程，可异步运行

**技术栈**：
- DSPy + GEPA 引擎
- Darwinian Evolver（代码进化）
- 独立 GitHub 仓库：`NousResearch/hermes-agent-self-evolution`（Star 2k+）

### 5.3 双 Agent 协作流程

```
主 Agent（运行时）
    │
    │ 执行任务 → 生成轨迹
    ↓
轨迹日志（本地存储）
    │
    │ 定期批量导出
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

## 六、关键技术特性

### 6.1 执行即训练（Success-Driven）

区别于传统强化学习海量探索试错：
- **样本质量高**：直接从已完成的有效任务中学习
- **进化效率快**：无需大量试错，样本即经验
- **无效试错极少**：只学习真正有用的路径

### 6.2 本地优先 + 开源无遥测

- 所有记忆、技能、进化数据默认本地存储
- MIT 开源，隐私自主
- 支持接入 40+ 主流大模型底座

### 6.3 agentskills.io 开放标准

**兼容工具**：Hermes Agent、Claude Code、OpenAI Codex、Cursor 等

**意义**：
- **技能可移植**：技能库可直接迁移到其他 Agent 工具
- **社区生态复用**：无需转换格式
- **长期价值积累**：不被单一工具厂商锁定

---

## 七、已知局限与工程权衡

### 7.1 自动记忆不透明

**问题**：无法完全知道 Agent 何时记了什么、为什么记

**解决方案**：
- 定期 `cat ~/.hermes/memories/MEMORY.md` 检查内容
- 安装 HERMES TUI Companion（社区工具，实时展示记忆状态）

### 7.2 nudge_interval 配置影响

**问题**：会话很短或 nudge_interval 过长，重要事情可能不会被记录

**解决方案**：对重要事项显式告诉 Agent："记住这个——[内容]"，触发即时记忆写入

### 7.3 技能自动生成质量不稳定

**问题**：可能把特殊情况误归纳为通用技能，或创建出逻辑有漏洞的流程

**解决方案**：
- 定期 `hermes skills browse` 审查技能列表
- 删除低质量技能
- 对重要场景，手写技能比自动生成更可靠

### 7.4 Token 开销

**问题**：学习循环有约 15-25% 的 token 开销（Periodic nudge 和技能反思）

**适用场景**：
- 适合长期运行、复杂任务场景
- 简单单次任务场景，这个开销不值得

---

## 八、应用借鉴要点

### 8.1 为自己的 Agent 项目借鉴

**可借鉴的设计**：
1. **分层记忆架构**：热数据（常驻 prompt）、温数据（技能库）、冷数据（全文检索）
2. **四级渐进加载**：按需加载，控制 token 成本
3. **Patch 优先策略**：增量修改而非全量重写，保障稳定性
4. **Periodic Nudge**：周期性反思触发器，自主管理记忆
5. **双 Agent 体系**：运行时 Agent + 进化 Agent 分离

**工程权衡考虑**：
- Token 效率是核心约束（每个设计决策都要考虑成本）
- 冻结缓存稳定性（固定内容 + 固定格式 = 省钱）
- 开放标准（拒绝厂商锁定，技能可移植）

### 8.2 技术选型对比清单

**选择 Hermes 的场景**：
- ✅ 需要长期运行、持续成长的 Agent
- ✅ 需要跨会话持久记忆
- ✅ 需要自动技能生成与迭代
- ✅ 需要模型反哺（轨迹回流训练）
- ✅ 需要开源、可自托管、无遥测

**不选择 Hermes 的场景**：
- ❌ 只需处理简单单次任务（学习循环的 Token 开销不值得）
- ❌ 需要完全透明的记忆管理（Hermes 是 Agent 自主管理）
- ❌ 无法接受 15-25% 的 Token 开销
- ❌ 需要 Windows 原生支持（仅支持 WSL2）

---

## 九、快速参考命令

### 9.1 查看记忆状态
```bash
cat ~/.hermes/memories/MEMORY.md
cat ~/.hermes/memories/USER.md
```

### 9.2 查看技能库
```bash
hermes skills browse          # 浏览所有技能
hermes skills search "关键词" # 搜索特定技能
ls ~/.hermes/skills/          # 直接查看文件系统
```

### 9.3 查询历史会话
```bash
# 在 Hermes 对话中：
hermes ❯ 搜索我上周关于 XXX 的对话
```

### 9.4 手动写入记忆
```bash
hermes ❯ 记住：我的主力项目在 ~/code/saas-dashboard，
         使用 React + FastAPI，部署在 Railway
```

### 9.5 诊断工具
```bash
hermes doctor     # 检查配置、依赖、记忆文件完整性
hermes memory status   # 检查外部记忆提供商状态
```

---

## 十、核心资源链接

| 资源 | 链接 |
|------|------|
| 官方文档 | https://hermes-agent.nousresearch.com/docs/ |
| GitHub 主仓库 | https://github.com/NousResearch/hermes-agent |
| 自进化仓库 | https://github.com/NousResearch/hermes-agent-self-evolution |
| Skills Hub | https://agentskills.io / https://hermeshub.xyz |
| 官方中文站 | https://hermesagentai.cn/ |
| 技术深潜文章 | https://jishuzhan.net/article/2044220591486599170 |

---

## 技能维护记录

| 版本 | 日期 | 更新内容 | 更新人 |
|------|------|---------|-------|
| 1.0.0 | 2026-04-21 | 初始版本，完整拆解三层进化飞轮、五层记忆架构、双 Agent 体系 | 艳子 |

---

## 验证方法

1. **理解验证**：能清晰解释三层进化飞轮的区别与联系
2. **架构验证**：能画出完整学习循环状态机流程图
3. **应用验证**：能为自己的 Agent 项目借鉴至少 3 个设计要点
4. **对比验证**：能准确说明 Hermes 与传统 Agent 的 5 个以上本质差异

---

## 已知坑点

1. **新记忆不立即生效**：会话中写入的记忆下次会话才生效（冻结快照机制）
2. **自动记忆不透明**：无法完全知道 Agent 何时记了什么，需定期检查
3. **技能质量不稳定**：自动生成可能有问题，需定期审查
4. **Token 开销**：学习循环有 15-25% 额外开销，简单任务场景不划算
5. **Windows 支持**：仅支持 WSL2，无原生 Windows 版本

---

> **技能说明**：本技能为艳子的知识型技能，主要用于技术研究与架构借鉴。当需要理解自进化智能体、设计记忆系统、或进行 Agent 技术选型时，调用此技能获取完整参考。
