# 统一进化技能系统

融合多个 AI Agent 技能系统的统一框架。

## 融合来源

| 源文件 | 行数 | 功能 |
|--------|------|------|
| memory_v3.py | 671 | 七层记忆系统 |
| orchestrator.py | 355 | 六层闭环引擎 |
| trigger.py | 308 | 五维度触发检测 |
| eight_dim_scorer.py | 455 | 八维度质量评分 |
| self_correction.py | 321 | 五大纠错方法 |

## 架构

```
unified-evolution-skill/
├── config.py           # 统一配置
├── __init__.py         # 主入口
├── core/
│   ├── __init__.py     # 模块导出
│   ├── memory.py       # 七层记忆系统
│   ├── trigger.py      # 五维度触发检测
│   ├── workflow.py     # 六层闭环引擎
│   ├── scorer.py       # 八维度评分
│   └── corrector.py    # 五大纠错
└── tests/              # 单元测试
```

## 使用方法

```python
from unified_evolution_skill import create_skill

skill = create_skill()

# 记忆
skill.remember("知识点", level="hot")

# 回忆
results = skill.recall("关键词")

# 评分
score = skill.score_response("回答内容")

# 纠错
correction = skill.correct_response("回答内容")

# 执行进化
report = skill.run_evolution(manual=True)
```

## 优化点

### 去冗余
- 移除重复的状态管理代码
- 合并相似的路径检测逻辑
- 删除未使用的导入和函数

### 精简
- 每个函数不超过50行
- 每个模块不超过500行
- 使用 dataclass 简化数据结构

### 规范
- 统一使用 pathlib.Path
- 统一错误处理
- 统一日志格式

### 性能优化
- 简化数据库连接管理
- 优化FTS5触发器
- 精简状态保存逻辑

## 运行测试

```bash
cd unified-evolution-skill
pytest tests/ -v
```
