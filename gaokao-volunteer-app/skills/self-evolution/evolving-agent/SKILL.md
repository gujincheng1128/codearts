---
name: "evolving-agent"
description: "MIRAGE-SE 融合版自我进化 Agent — 集成学习飞轮、LLM客户端、工具注册表、向量检索、用户画像、定时调度、技能进化、子代理并行、MCP协议、RL训练管线的完整AI Agent框架。适用于：代码调试自动化、网站运维自动化、内容创作自动化、智能问答、长记忆检索、自动化任务调度、用户偏好学习。当用户提到'自我进化'、'经验资产化'、'学习飞轮'、'策略提取'、'向量检索'、'长记忆'、'Hermes客户端'、'多模型路由'、'工具注册表'、'数据库工具'、'API调用'、'构建Agent'、'创建智能体'、'用户画像'、'偏好学习'、'个性化'、'定时任务'、'定时调度'、'每天执行'、'自动提醒'、'子代理并行'、'MCP集成'、'RL训练'时使用此技能。"
version: 2.3.1
author: "二云 × 星空有你"
platform: "WorkBuddy"
base_dir: "~/.workbuddy/skills/evolving-agent"
---

# Evolving Agent ☁️
**MIRAGE-SE Fusion Edition — 自我进化 AI Agent 框架 v2.3.1**

> v2.3.1 新增：预置画像自动加载（星空有你等已知用户初始化即注入偏好）
> v2.3 新增：用户画像深度集成到 execute() 主流程，定时调度 schedule_task/list_tasks/cancel_task API

> 融合学习飞轮、LLM多模型路由、工具注册表、向量检索的完整 Agent 系统  
> 面向代码调试、网站运维、内容创作三大核心场景

---

## 一、架构概览

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Evolving Agent 融合架构                            │
├─────────────────────────────────────────────────────────────────────┤
│  [1] 感知与意图解析    ← 多模态输入、三域分类                           │
│  [2] 四层记忆系统      ← 提示记忆 → 会话搜索 → 技能库 → 用户画像          │
│  [3] 学习飞轮          ← 异步策略提取、经验资产化                         │
│  [4] LLM多模型路由     ← 任务复杂度 → 模型选择 → 成本优化                │
│  [5] 工具注册中心      ← 代码工具 / 内容工具 / 数据库工具 / API工具       │
│  [6] 向量检索引擎      ← TF-IDF语义搜索、长记忆召回                      │
│  [7] 宪法约束验证      ← 三域规则、安全边界、操作审计                     │
│  [8] 策略图谱          ← DAG存储、因果归因、策略复用                      │
└─────────────────────────────────────────────────────────────────────┘
```

### 核心特性

| 特性 | 说明 | 适用场景 | 优先级 |
|------|------|----------|--------|
| **学习飞轮** | 自动从执行经验中提取策略，持续进化 | 重复任务优化 | P0 |
| **多模型路由** | 任务复杂度自动选择最优模型 | 成本敏感场景 | P0 |
| **工具注册表** | 统一的代码/数据库/API工具生态 | 自动化执行 | P0 |
| **向量检索** | TF-IDF语义搜索，无外部依赖 | 长记忆召回 | P0 |
| **宪法验证** | 三域规则约束，安全可审计 | 生产环境 | P0 |
| **用户画像** | 追踪用户偏好，个性化服务 | 用户体验优化 | **P0 (新增)** |
| **定时调度** | Cron + 自然语言定时任务 | 自动化运维 | **P0 (新增)** |
| **技能进化** | 使用中自动优化技能权重 | 性能调优 | **P0 (新增)** |
| **子代理并行** | 并行执行多个子任务 | 效率提升 | **P1 (新增)** |
| **轨迹压缩** | 生成RL训练数据 | 模型微调 | **P1 (新增)** |
| **MCP集成** | Model Context Protocol | 能力扩展 | **P1 (新增)** |
| **RL训练管线** | SFT/DPO/PPO训练接口 | 模型进化 | **P2 (预留)** |

---

## 二、快速开始

### 2.1 基础初始化

```python
from evolving_agent.core.agent_core import EvolvingAgent

# 完整功能版本
agent = EvolvingAgent(
    base_path="./data",
    enable_learning=True,      # 启用学习飞轮
    enable_llm=True,           # 启用LLM客户端
    llm_api_key="your-key",    # API密钥
    llm_base_url="https://api.openai.com/v1"
)

# 轻量版本（仅核心功能）
agent = EvolvingAgent(base_path="./data")
```

### 2.2 任务执行

```python
# 技能模式（默认）
result = agent.execute(
    query="修复Python代码中的TypeError错误",
    domain="coding"
)

# LLM模式
result = agent.execute(
    query="帮我写一篇关于AI的文章",
    use_llm=True
)

# 工具模式
result = agent.execute(
    query="查询数据库",
    context={"use_tool": True, "tool_name": "execute_sql", "tool_args": {...}}
)
```

### 2.3 对话接口

```python
# 异步对话
import asyncio
response = asyncio.run(agent.chat(
    message="解释一下什么是向量检索",
    conversation_id="default",
    system_prompt="你是一个技术专家"
))
```

---

## 三、核心模块

### 3.1 LearningFlywheel — 学习飞轮

```python
from evolving_agent.core.learning_flywheel import LearningFlywheel

flywheel = LearningFlywheel(data_dir="./data")

# 添加学习事件
await flywheel.add_event(
    scenario_type="coding",
    input_data={"query": "fix bug", "error": "TypeError"},
    output_data={"success": True, "fix": "added null check"},
    metadata={"duration": 2.5}
)

# 手动触发策略提取
strategy = await flywheel.extract_strategy(
    scenario_type="coding",
    min_samples=10
)

# 获取统计
stats = flywheel.get_stats()
```

### 3.2 HermesClient — LLM客户端

```python
from evolving_agent.core.hermes_client import HermesClient, ConversationManager

client = HermesClient(
    api_key="your-key",
    base_url="https://api.openai.com/v1"
)

# 单次对话
response = client.chat_completion(
    messages=[{"role": "user", "content": "Hello!"}],
    model="gpt-4",
    temperature=0.7
)

# 对话管理
manager = ConversationManager(client)
response = await manager.chat(
    conversation_id="user-123",
    user_message="继续上次的话题",
    system_prompt="你是一个专业助手"
)
```

### 3.3 VectorStore — 向量检索

```python
from evolving_agent.core.vector_store import SimpleVectorStore, VectorRetriever

# 简单向量存储
store = SimpleVectorStore(persist_dir="./vectors")

# 添加向量
store.add(
    id="doc-001",
    text="这是关于Python教程的文档",
    metadata={"type": "tutorial", "lang": "zh"}
)

# 语义搜索
results = store.search("Python学习资料", top_k=5)

# 记忆检索
retriever = VectorRetriever(persist_dir="./vectors")
memories = retriever.search_memory(
    query="最近的代码修复经验",
    memory_type="strategy",
    top_k=3
)
```

### 3.4 ToolRegistry — 工具注册表

```python
from evolving_agent.tools import get_registry

registry = get_registry()

# 列出所有工具
tools = registry.list_all()

# 按类别查询
db_tools = registry.get_by_category("database")
api_tools = registry.get_by_category("api")

# 执行工具
result = registry.execute("execute_sql", query="SELECT * FROM users LIMIT 10")

# 导出Schema（用于Function Calling）
schemas = registry.export_schemas()
```

---

## 四、工具集详解

### 4.1 数据库工具 (db_tools)

| 工具 | 功能 | 适用场景 |
|------|------|----------|
| `execute_sql` | 执行SQL查询 | 数据分析 |
| `query_table` | 带条件查询表 | 数据筛选 |
| `list_tables` | 列出所有表 | 数据库探索 |
| `db_health_check` | 健康检查 | 运维监控 |
| `create_table` | 创建表 | 数据初始化 |
| `insert_data` | 插入数据 | 数据写入 |
| `backup_table` | 备份表 | 数据保护 |

### 4.2 API工具 (api_tools)

| 工具 | 功能 | 适用场景 |
|------|------|----------|
| `http_request` | 通用HTTP请求 | 外部服务调用 |
| `call_api` | REST API调用 | Web服务集成 |
| `parse_webhook` | Webhook解析 | 事件处理 |
| `build_request` | 构建请求配置 | 请求预处理 |
| `validate_response` | 响应验证 | 数据校验 |
| `batch_api_calls` | 批量API调用 | 批量处理 |

---

## 五、三域执行示例

### 5.1 代码调试域

```python
agent = EvolvingAgent(enable_learning=True)

result = agent.execute(
    query="修复 Python 代码中的 SyntaxError",
    domain="coding",
    context={
        "file": "src/auth.py",
        "error_log": "SyntaxError: invalid syntax"
    }
)

print(f"成功: {result.success}")
print(f"使用技能: {result.skill_used}")
print(f"轨迹: {result.trajectory}")
```

### 5.2 网站运维域

```python
result = agent.execute(
    query="检查服务器健康状态",
    domain="site_ops"
)

# 获取运维报告
print(result.output)
```

### 5.3 内容创作域

```python
result = agent.execute(
    query="撰写一篇关于AI Agent的文章",
    domain="content",
    use_llm=True  # 使用LLM生成
)

print(result.output)
```

---

## 六、宪法验证规则

```python
# 代码调试域
- no_direct_push_main: 禁止直接推送到main分支
- require_tests: 修改需附带测试

# 网站运维域  
- readonly_default: 默认只读，写操作需显式授权
- backup_before_write: 写入前必须备份

# 内容创作域
- fact_verification: 所有事实必须经过验证
- no_copyright_violation: 禁止侵犯版权
```

---

## 七、统计与监控

```python
# 获取完整统计
stats = agent.get_evolution_stats()
print(f"总执行次数: {stats['total_executions']}")
print(f"成功率: {stats['success_rate']}")
print(f"技能数量: {stats['skills_count']}")
print(f"工具数量: {stats['tool_count']}")

# 学习飞轮统计
learning = agent.get_learning_stats()
print(f"待处理事件: {learning.get('pending_events', 0)}")
print(f"已提取策略: {learning.get('extracted_strategies', 0)}")

# LLM统计
llm = agent.get_llm_stats()
print(f"总Token消耗: {llm.get('total_tokens', 0)}")
print(f"API调用次数: {llm.get('api_calls', 0)}")
```

---

## 八、触发词参考

使用本技能的触发词：

**架构相关**
- "自我进化架构"、"经验资产化"
- "学习飞轮"、"策略提取"
- "MIRAGE-SE"、"融合版"

**能力相关**
- "构建Agent"、"创建智能体"
- "多模型路由"、"Hermes客户端"
- "向量检索"、"长记忆召回"

**工具相关**
- "数据库工具"、"API调用"
- "工具注册表"、"Function Calling"

**场景相关**
- "代码调试自动化"、"网站运维自动化"
- "内容创作自动化"、"智能问答"

---

## 九、文件结构

```
evolving-agent/
├── SKILL.md                    # 本文件
├── README.md                   # 详细文档
├── core/
│   ├── __init__.py
│   ├── agent_core.py           # 融合版Agent核心
│   ├── hermes_client.py         # LLM客户端
│   ├── learning_flywheel.py     # 学习飞轮
│   ├── vector_store.py          # 向量检索
│   ├── memory_lake.py           # 记忆湖
│   ├── strategy_graph.py        # 策略图谱
│   └── validator.py             # 宪法验证
├── tools/
│   ├── __init__.py
│   ├── code_tools.py            # 代码工具
│   ├── content_tools.py         # 内容工具
│   ├── health_tools.py          # 健康工具
│   ├── db_tools.py              # 数据库工具
│   └── api_tools.py             # API工具
└── docs/
    └── ARCHITECTURE.md          # 完整架构文档
```

---

## 十、与现有技能协作

| 搭配技能 | 协作方式 |
|---------|---------|
| `mirage-se` | 共享MIRAGE-SE架构设计，evolving-agent是实现版本 |
| `memory-core` | 记忆湖可复用memory-core的五层架构 |
| `personify-memory` | 情感记忆增强反思深度 |
| `self-improvement` | 错误反思同步到学习日志 |

---

*Evolving Agent - 让AI真正学会自我学习和进化* ☁️
