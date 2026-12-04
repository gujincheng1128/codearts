# Evolving Agent 架构详解

> 本文档详细说明 Evolving Agent v2.1 的架构设计和技术实现

---

## 目录

1. [整体架构](#1-整体架构)
2. [核心模块详解](#2-核心模块详解)
3. [数据流](#3-数据流)
4. [扩展机制](#4-扩展机制)

---

## 1. 整体架构

### 1.1 八层逻辑架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Evolving Agent 八层逻辑                           │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Layer 1: 感知与意图解析层                                           │
│  ├── 任务分类（coding/site_ops/content）                            │
│  ├── 复杂度评估                                                     │
│  └── 意图提取                                                       │
│                                                                     │
│  Layer 2: 四层记忆系统                                              │
│  ├── 提示记忆（当前会话）                                           │
│  ├── 会话搜索（FTS5）                                               │
│  ├── 技能库（YAML元数据）                                           │
│  └── 用户画像（偏好学习）                                           │
│                                                                     │
│  Layer 3: 学习飞轮层                                                │
│  ├── 事件收集                                                       │
│  ├── 策略提取                                                       │
│  └── 知识蒸馏                                                       │
│                                                                     │
│  Layer 4: LLM多模型路由层                                          │
│  ├── 任务类型识别                                                   │
│  ├── 模型选择                                                       │
│  └── 成本优化                                                       │
│                                                                     │
│  Layer 5: 工具注册中心                                              │
│  ├── 代码工具                                                       │
│  ├── 内容工具                                                       │
│  ├── 数据库工具                                                     │
│  └── API工具                                                        │
│                                                                     │
│  Layer 6: 向量检索引擎                                              │
│  ├── TF-IDF向量化                                                   │
│  ├── 语义相似度                                                     │
│  └── 长记忆召回                                                     │
│                                                                     │
│  Layer 7: 宪法约束验证层                                            │
│  ├── 域规则                                                         │
│  ├── 安全边界                                                       │
│  └── 操作审计                                                       │
│                                                                     │
│  Layer 8: 策略图谱层                                                │
│  ├── DAG存储                                                        │
│  ├── 因果归因                                                       │
│  └── 策略复用                                                       │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### 1.2 核心组件关系

```
┌─────────────────────────────────────────────────────────────────┐
│                      EvolvingAgent                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ SkillManager │  │  MemoryLake  │  │StrategyGraph │        │
│  │   技能管理    │  │   记忆湖     │  │   策略图谱    │        │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘        │
│         │                 │                 │                 │
│         └────────────┬────┴─────────────────┘                 │
│                      ↓                                        │
│              ┌───────────────┐                                │
│              │   Router      │                                │
│              │   动态路由     │                                │
│              └───────┬───────┘                                │
│                      ↓                                        │
│         ┌────────────┼────────────┐                          │
│         ↓            ↓            ↓                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐                      │
│  │  技能模式 │ │ LLM模式  │ │ 工具模式  │                      │
│  └──────────┘ └──────────┘ └──────────┘                      │
│                                                                 │
│  ┌─────────────────────────────────────────────────┐          │
│  │              LearningFlywheel                    │          │
│  │                (异步学习飞轮)                      │          │
│  └─────────────────────────────────────────────────┘          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. 核心模块详解

### 2.1 SkillManager — 技能管理

```python
class SkillManager:
    """技能管理器"""
    
    def __init__(self, skills_dir: str):
        self.skills_dir = Path(skills_dir)
        self.skills: Dict[str, Skill] = {}
        self._load_skills()  # 从skills目录加载
    
    def _load_skills(self):
        """递归扫描skills目录下的所有.md文件"""
        for category_dir in self.skills_dir.iterdir():
            if category_dir.is_dir():
                for skill_file in category_dir.glob("*.md"):
                    skill = self._parse_skill_file(skill_file)
                    if skill:
                        self.skills[skill.name] = skill
    
    def find_skills(self, query: str, domain: str = None):
        """根据query和domain匹配技能"""
        # 匹配算法：tags(0.3) + triggers(0.2) + description(0.3)
        ...
```

### 2.2 LearningFlywheel — 学习飞轮

```python
class LearningFlywheel:
    """异步学习飞轮"""
    
    def __init__(self, data_dir: str, config: dict):
        self.queue: asyncio.Queue = asyncio.Queue()
        self.strategies: List[ExtractedStrategy] = []
        self.running = False
    
    async def start(self):
        """启动飞轮循环"""
        self.running = True
        while self.running:
            await self._process_queue()
            await asyncio.sleep(self.config['auto_extract_interval'])
    
    async def add_event(self, scenario_type, input_data, output_data, metadata):
        """添加学习事件"""
        event = LearningEvent(...)
        await self.queue.put(event)
    
    async def extract_strategy(self, scenario_type, min_samples):
        """从事件队列中提取策略"""
        ...
```

### 2.3 HermesClient — LLM客户端

```python
class HermesClient:
    """多模型LLM客户端"""
    
    def __init__(self, api_key: str, base_url: str):
        self.api_key = api_key
        self.base_url = base_url
        self.session = httpx.AsyncClient(timeout=60.0)
        self.stats = {'api_calls': 0, 'total_tokens': 0}
    
    async def chat_completion(self, messages, model, temperature, max_tokens):
        """发送对话完成请求"""
        ...
    
    def chat_completion_sync(self, messages, model, temperature, max_tokens):
        """同步版本"""
        return asyncio.get_event_loop().run_until_complete(
            self.chat_completion(messages, model, temperature, max_tokens)
        )
```

### 2.4 VectorStore — 向量检索

```python
class SimpleVectorStore:
    """TF-IDF向量存储"""
    
    def __init__(self, persist_dir: str = None):
        self.persist_dir = Path(persist_dir) if persist_dir else None
        self.entries: List[VectorEntry] = []
        self.vectorizer = TfidfVectorizer()
        self.matrix = None
        self._load()
    
    def add(self, id: str, text: str, metadata: dict = None):
        """添加向量"""
        entry = VectorEntry(id=id, text=text, metadata=metadata or {})
        self.entries.append(entry)
        self._rebuild_index()
    
    def search(self, query: str, top_k: int = 5) -> List[SearchResult]:
        """语义搜索"""
        query_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self.matrix).flatten()
        top_indices = scores.argsort()[-top_k:][::-1]
        return [SearchResult(entry=self.entries[i], score=scores[i]) 
                for i in top_indices]
```

---

## 3. 数据流

### 3.1 任务执行数据流

```
用户输入: "修复Python代码中的TypeError"
    │
    ▼
┌─────────────────┐
│ classify_domain │ → Domain.CODING
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ router.route() │ → complexity=0.3 → RoutingMode.SLOW
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ constitution_   │ → check rules → valid=True
│ validator       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ skill_manager   │ → find_skills(query, "coding")
│ .find_skills()  │ → [Skill("code_debug"), 0.85]
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ _execute_skill  │ → 执行代码调试技能
│ ()              │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ ExecutionResult │ → success=True, output="修复建议..."
└────────┬────────┘
         │
         ├──────────────────────┐
         │                      │
         ▼                      ▼
┌─────────────────┐    ┌─────────────────┐
│ record_execution│    │ record_learning │
│ (更新统计)      │    │ (飞轮事件)      │
└─────────────────┘    └─────────────────┘
```

### 3.2 学习飞轮数据流

```
执行事件
    │
    ▼
事件队列 (asyncio.Queue)
    │
    ▼
定期提取 (每5分钟)
    │
    ▼
┌──────────────────────────────────────┐
│ extract_strategy(scenario_type)       │
│                                       │
│ 1. 聚类相似事件                       │
│ 2. 提取共性模式                       │
│ 3. 生成策略                           │
│ 4. 验证策略有效性                     │
└─────────────────┬────────────────────┘
                  │
                  ▼
         ExtractedStrategy
                  │
                  ▼
         策略存储 (strategies.json)
                  │
                  ▼
         下次执行时优先使用
```

---

## 4. 扩展机制

### 4.1 添加新技能

```
skills/
├── coding/
│   └── my_skill.md     ← 新技能
├── site_ops/
└── content/
```

```markdown
---
name: "my_skill"
description: "我的自定义技能"
version: 1.0
tags: ["custom", "test"]
triggers: ["测试", "test"]
usage_count: 0
success_rate: 0.5
---

# My Skill

这里是技能内容...
```

### 4.2 添加新工具

```python
# tools/my_tools.py
def my_tool(param1: str, param2: int) -> dict:
    """我的自定义工具"""
    return {"result": f"{param1} - {param2}"}

# tools/__init__.py
from . import my_tools
registry._register_tool("my_tool", my_tools, "custom")
```

### 4.3 自定义宪法规则

```python
agent = EvolvingAgent(
    enable_constitution=True,
    # 自定义规则需要修改 ConstitutionValidator
)
```

---

## 版本历史

| 版本 | 日期 | 变更 |
|------|------|------|
| 2.1.0 | 2026-04-17 | 融合版：集成学习飞轮、LLM客户端、工具注册表 |
| 2.0.0 | 2026-04-10 | MIRAGE-SE架构：四层记忆、三齿轮机制 |
| 1.0.0 | 2026-04-01 | 初始版本 |
