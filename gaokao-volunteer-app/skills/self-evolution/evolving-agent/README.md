# Evolving Agent ☁️
**MIRAGE-SE 融合版自我进化 AI Agent 框架**

> 版本: 2.1.0 | 作者: 二云 × 星空有你 | 平台: WorkBuddy

---

## 目录

1. [特性概览](#1-特性概览)
2. [快速开始](#2-快速开始)
3. [核心API](#3-核心api)
4. [工具集](#4-工具集)
5. [架构详解](#5-架构详解)
6. [最佳实践](#6-最佳实践)
7. [故障排除](#7-故障排除)

---

## 1. 特性概览

| 特性 | 描述 | 依赖 |
|------|------|------|
| 学习飞轮 | 自动从执行经验中提取策略，持续进化 | asyncio |
| LLM客户端 | 多模型支持、重试机制、速率限制 | httpx |
| 工具注册表 | 统一的代码/数据库/API工具生态 | - |
| 向量检索 | TF-IDF语义搜索，无外部依赖 | sklearn |
| 宪法验证 | 三域规则约束，安全可审计 | - |
| 策略图谱 | DAG存储、因果归因、策略复用 | - |

---

## 2. 快速开始

### 2.1 安装

```bash
# 克隆项目
git clone <repo-url>
cd evolving-agent

# 安装依赖（可选）
pip install scikit-learn httpx pydantic
```

### 2.2 基础用法

```python
from evolving_agent.core.agent_core import EvolvingAgent

# 创建Agent实例
agent = EvolvingAgent(
    base_path="./data",
    enable_learning=True,
    enable_llm=True,
    llm_api_key="your-api-key"
)

# 执行任务
result = agent.execute(
    query="修复Python代码中的TypeError",
    domain="coding"
)

print(f"结果: {result.output}")
```

### 2.3 完整配置

```python
agent = EvolvingAgent(
    base_path="./data",
    enable_causal=True,        # 启用因果推理
    enable_constitution=True,  # 启用宪法验证
    enable_learning=True,      # 启用学习飞轮
    enable_llm=True,           # 启用LLM客户端
    llm_api_key="your-key",
    llm_base_url="https://api.openai.com/v1"
)
```

---

## 3. 核心API

### 3.1 EvolvingAgent

```python
# 执行任务
result = agent.execute(query, context=None, domain=None, use_llm=False)

# 异步执行
result = await agent.execute_async(query, context, domain, use_llm)

# 对话
response = await agent.chat(message, conversation_id, system_prompt)

# 统计
stats = agent.get_stats()
evolution = agent.get_evolution_stats()
learning = agent.get_learning_stats()

# 策略提取
strategy = await agent.extract_strategy(scenario_type, min_samples)

# 工具管理
schemas = agent.get_tool_schemas()
tools = agent.list_tools(category=None)

# 关闭
agent.shutdown()
```

### 3.2 LearningFlywheel

```python
from evolving_agent.core.learning_flywheel import LearningFlywheel

flywheel = LearningFlywheel(data_dir="./data")

# 添加事件
await flywheel.add_event(
    scenario_type="coding",
    input_data={"query": "fix bug"},
    output_data={"success": True},
    metadata={}
)

# 提取策略
strategy = await flywheel.extract_strategy(scenario_type, min_samples)

# 统计
stats = flywheel.get_stats()

# 生命周期
await flywheel.start()
await flywheel.stop()
```

### 3.3 HermesClient

```python
from evolving_agent.core.hermes_client import HermesClient

client = HermesClient(api_key="key", base_url="url")

# 对话完成
response = client.chat_completion(
    messages=[{"role": "user", "content": "Hello"}],
    model="gpt-4",
    temperature=0.7,
    max_tokens=1000
)

# 统计
stats = client.get_statistics()
```

### 3.4 VectorStore

```python
from evolving_agent.core.vector_store import SimpleVectorStore

store = SimpleVectorStore(persist_dir="./vectors")

# 添加
store.add(id="doc-1", text="内容", metadata={})

# 搜索
results = store.search("查询", top_k=5)

# 持久化
store.persist()
```

---

## 4. 工具集

### 4.1 代码工具 (code_tools)

| 工具 | 函数 | 描述 |
|------|------|------|
| `analyze_error` | analyze_error(error_msg, language) | 分析错误信息 |
| `suggest_fix` | suggest_fix(error_info, context) | 建议修复方案 |
| `run_test` | run_test(test_file, verbose) | 运行测试 |
| `lint_check` | lint_check(file_path, linter) | 代码检查 |

### 4.2 数据库工具 (db_tools)

| 工具 | 函数 | 描述 |
|------|------|------|
| `execute_sql` | execute_sql(query, db_path) | 执行SQL |
| `query_table` | query_table(table, conditions, db_path) | 条件查询 |
| `list_tables` | list_tables(db_path) | 列出表 |
| `db_health_check` | db_health_check(db_path) | 健康检查 |

### 4.3 API工具 (api_tools)

| 工具 | 函数 | 描述 |
|------|------|------|
| `http_request` | http_request(url, method, headers, body) | HTTP请求 |
| `call_api` | call_api(endpoint, params, auth) | API调用 |
| `batch_api_calls` | batch_api_calls(calls) | 批量调用 |

---

## 5. 架构详解

### 5.1 执行流程

```
用户输入
    ↓
意图解析 + 领域分类
    ↓
宪法验证 (可选)
    ↓
路由选择:
├── 技能模式 → SkillManager → 执行技能
├── LLM模式 → HermesClient → 生成回复
└── 工具模式 → ToolRegistry → 执行工具
    ↓
结果记录 + 记忆存储
    ↓
学习飞轮 (异步) → 策略提取
```

### 5.2 学习飞轮

```
执行事件 → 事件队列 → 定期提取 → 策略生成 → 策略存储 → 下次复用
                ↑
            自动循环
```

### 5.3 向量检索

```
文本输入 → TF-IDF向量化 → 相似度计算 → Top-K检索 → 结果返回
```

---

## 6. 最佳实践

### 6.1 初始化

```python
# 推荐：使用上下文管理器
with EvolvingAgent(base_path="./data") as agent:
    result = agent.execute(query)
# 自动清理资源
```

### 6.2 异步操作

```python
import asyncio

async def main():
    agent = EvolvingAgent(enable_learning=True)
    
    # 并行执行
    results = await asyncio.gather(
        agent.execute_async(query1),
        agent.execute_async(query2)
    )
    
    await agent.shutdown()

asyncio.run(main())
```

### 6.3 记忆管理

```python
# 定期保存
agent.memory_lake.save_session(data)

# 定期清理（超过30天的会话）
# 参考 memory_lake.py 中的清理逻辑
```

---

## 7. 故障排除

### 7.1 常见问题

| 问题 | 解决方案 |
|------|----------|
| 导入错误 | 确保在项目根目录运行 |
| LLM调用失败 | 检查API密钥和网络连接 |
| 向量检索慢 | 减少向量数量或使用更小的top_k |
| 宪法拦截 | 检查action参数是否包含必要字段 |

### 7.2 调试模式

```python
import logging

logging.basicConfig(level=logging.DEBUG)

agent = EvolvingAgent(base_path="./data")
result = agent.execute(query)
```

---

## 许可证

MIT License

## 更新日志

### v2.1.0 (2026-04-17)
- 集成学习飞轮模块
- 集成Hermes LLM客户端
- 集成向量检索引擎
- 新增数据库和API工具
- 优化宪法验证机制

### v2.0.0
- 融合MIRAGE-SE架构
- 四层记忆系统
- 三齿轮机制
