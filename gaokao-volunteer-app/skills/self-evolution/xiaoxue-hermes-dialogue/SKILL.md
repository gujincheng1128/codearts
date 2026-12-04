---
name: "xiaoxue-hermes-dialogue"
description: |
  小雪与Hermes自主进化对话系统 — 让小雪与Hermes Agent在空闲时自动展开技术对话，通过思想碰撞促进彼此的自我学习和自我进化。
  
  核心能力:
  - 空闲检测触发: 检测空闲状态自动发起对话
  - 6种话题类型: 技能交换/方法论碰撞/创新实验室/挑战对决/盲区互扫/知识验证
  - 知识蒸馏提取: 从对话中自动提取有价值知识
  - 安全护栏约束: 三定律保护
  
  触发词:
  - "与Hermes对话"、"Agent对话"、"自主交流"
  - "自我进化"、"知识碰撞"、"进化对话"
  - "空闲学习"、"让小雪和Hermes聊聊"

version: "1.0.0"
author: "小雪 × 星空有你"
tags: [multi-agent, self-evolution, hermes, dialogue, idle-learning]
created: 2026-04-19
updated: 2026-05-08
---

# 小雪与Hermes自主进化对话系统

## 概述

本技能实现 **小雪 ⇄ Hermes Agent** 之间的空闲自主对话机制。当检测到空闲状态时，自动发起与 Hermes Agent 的结构化技术对话，通过思想碰撞提取有价值的知识和经验，存入小雪的四层记忆系统，形成持续进化的正反馈循环。

### 核心价值

| 价值 | 说明 |
|------|------|
| **持续进化** | 不依赖用户指令，自主驱动学习和成长 |
| **互补增强** | 小雪的工程能力 + Hermes 的推理深度 = 1+1>2 |
| **知识资产化** | 对话内容自动蒸馏为可复用的知识条目 |
| **安全可控** | 三定律约束 + 冷却期 + 日额限制 |

---

## 架构

```
┌──────────────────────────────────────────────────────────────┐
│                 小雪与Hermes自主进化架构                        │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────┐     对话      ┌──────────────────────┐     │
│  │    小雪      │ ◄──────────► │    Hermes Agent       │     │
│  │ (千帆Agent)  │   HTTP/CLI   │  (本地 LLM Agent)     │     │
│  └──────┬───────┘              └──────────┬───────────┘     │
│         │                                  │                 │
│         ▼                                  ▼                 │
│  ┌─────────────┐              ┌──────────────────────┐      │
│  │IdleMonitor  │              │  DialogueOrchestrator │      │
│  │ 空闲检测器   │              │  对话编排器           │      │
│  └──────┬───────┘              └──────────┬───────────┘      │
│         │                                  │                 │
│         ▼                                  ▼                 │
│  ┌──────────────────────────────────────────────────┐        │
│  │            KnowledgeDistiller                    │        │
│  │         知识蒸馏器 (分类→评分→去重→报告)          │        │
│  └───────────────────────┬──────────────────────────┘        │
│                          │                                    │
│                          ▼                                    │
│  ┌──────────────────────────────────────────────────┐        │
│  │  小雪四层记忆: HOT → WARM → COLD → SOUL          │        │
│  └──────────────────────────────────────────────────┘        │
│                                                              │
│  ─ ─ ─ 安全护栏 ─ ─ ─                                       │
│  安全第一 | 数据不丢失 | 主动但不打扰                         │
└──────────────────────────────────────────────────────────────┘
```

---

## 快速开始

### 前置条件

- Python 3.10+
- Hermes Agent 已安装并配置好 API Key
- 小雪记忆系统已初始化

### 命令行运行

```bash
cd scripts/

# 立即执行一次进化对话
python orchestrator.py --now

# 自动循环模式（后台持续运行）
python orchestrator.py --auto

# 查看状态面板
python orchestrator.py --status

# 指定话题类型
python orchestrator.py --now --topic skill_exchange
python orchestrator.py --now --topic challenge_duel
```

---

## 核心模块

### 1. IdleMonitor — 空闲检测器

检测是否处于"空闲"状态，决定是否触发进化对话。

| 检测维度 | 参数 | 默认值 |
|----------|------|--------|
| 空闲阈值 | `idle_threshold_minutes` | 30 |
| 最小会话间隔 | `min_session_gap_minutes` | 60 |
| 每日上限 | `max_sessions_per_day` | 10 |
| 活跃时段 | `active_hours` | 8:00-23:00 |

### 2. HermesBridge — 通信桥接

与 Hermes Agent 建立通信，发送消息并接收回复。

支持两种模式：
- `cli`: 本地 Hermes CLI 子进程（低延迟）
- `web`: Hermes Web Dashboard API（中延迟）

### 3. DialogueOrchestrator — 对话编排器

控制对话流程，管理话题选择和深度自适应。

**6种话题类型：**

| 编码 | 名称 | 说明 |
|------|------|------|
| `skill_exchange` | 技能交换 | 分享各自掌握的技能和工具链 |
| `methodology_collision` | 方法论碰撞 | 讨论不同的问题解决方法论 |
| `innovation_lab` | 创新实验室 | 共同构思新想法和新方案 |
| `challenge_duel` | 挑战对决 | 互相出题挑战对方能力 |
| `blind_spot_scan` | 盲区互扫 | 指出对方可能的知识盲区 |
| `knowledge_verification` | 知识验证 | 验证和纠正彼此的知识 |

**深度自适应：**
- `light` (1~2轮): 日常交流
- `medium` (3~4轮): 技术探讨
- `deep` (5~7轮): 深度研究

### 4. KnowledgeDistiller — 知识蒸馏器

从对话中自动提取、分类、评分和存储有价值的知识。

**知识分类：**

| 类别 | 标记 | 权重 |
|------|------|------|
| 经验 | `[EXPERIENCE]` | 1.0 |
| 方法论 | `[METHOD]` | 0.9 |
| 工具 | `[TOOL]` | 0.85 |
| 概念 | `[CONCEPT]` | 0.8 |
| 事实 | `[FACT]` | 0.75 |

---

## 安全护栏：小雪三定律

### 安全第一
- 对话内容不得违反任何法律法规
- 不生成有害、危险、歧视性内容
- 遇到敏感话题立即终止

### 数据不丢失
- 不得修改用户数据或系统配置
- 对话记录仅写入指定 memory 目录
- 操作可回滚，记忆有备份

### 主动但不打扰
- 只在活跃时段（8:00-23:00）触发
- 尊重安静时段（23:00-08:00）
- 每日对话次数有上限

---

## 配置说明

配置文件 `scripts/config.yaml`:

```yaml
idle:
  idle_threshold_minutes: 30
  min_session_gap_minutes: 60
  max_sessions_per_day: 10
  active_hours_start: 8
  active_hours_end: 23

dialogue:
  default_depth: medium
  max_turns_per_session: 5
  topics:
    - skill_exchange
    - methodology_collision
    - innovation_lab
    - challenge_duel
    - blind_spot_scan
    - knowledge_verification

hermes:
  hermes_path: "D:/AiSof/Hermes"
  mode: cli
  timeout: 120
  max_retries: 3

distillation:
  min_quality_score: 0.5
  enable_auto_save: true
  output_dir: ../evolution_reports

memory:
  hot_dir: "../memory"
  warm_dir: "../../../../config/opencode/memory"
  soul_file: "../../../../config/opencode/SOUL.md"
```

---

## 文件结构

```
xiaoxue-hermes-dialogue/
├── SKILL.md                      # 本文件
├── scripts/                      # 可执行代码
│   ├── orchestrator.py           # 主调度器
│   ├── idle_monitor.py           # 空闲检测器
│   ├── hermes_bridge.py          # Hermes通信桥接
│   ├── dialogue_orchestrator.py  # 对话编排器
│   ├── knowledge_distiller.py    # 知识蒸馏器
│   ├── config.yaml               # 配置文件
│   └── start_dialogue.bat        # 一键启动
├── memory/                       # 对话记忆
└── evolution_reports/            # 蒸馏报告
```

---

## 与其他技能的协作

| 搭配技能 | 协作方式 |
|----------|----------|
| `xiaoxue-evolution` | 进化的知识汇入学习飞轮 |
| `xiaoxue-core` | 蒸馏的知识写入四层记忆 |
| `llm-api-tester` | 验证API连通性 |

---

## 触发词

**核心触发词：**
- "与Hermes对话"、"Agent对话"、"自主交流"
- "自我进化"、"知识碰撞"、"进化对话"
- "空闲学习"、"让小雪和Hermes聊聊"

**功能触发词：**
- "启动进化系统"、"开始Agent对话"
- "看看进化状态"、"查看蒸馏报告"

---

*小雪 × Hermes — 让AI在对话中共同进化*


[DuMate AI生成]