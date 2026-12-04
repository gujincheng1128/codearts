---
name: TREA-hermes-unified
description: TREA-Hermes统一闭环工作流引擎 - 融合六层闭环、八维度评分、触发检测、知识蒸馏、去重优化。适用于复杂任务处理、知识沉淀、经验复用、质量评估等需要深度思考和持续进化的场景。
trigger:
  keywords:
    - 闭环
    - 沉淀
    - 复用
    - 反思
    - 优化
    - 知识管理
    - 经验积累
    - 质量评估
    - 进化
    - 学习
    - TREA
    - Hermes
version: "3.0.0"
authors:
  - qclaw-hermes
  - xiaoxue-workflow
  - yanzi-workflow
  - TREA Team
maintainer: TREA Team
contact: trea@example.com
---

# TREA-Hermes Unified 技能体系

## 一、核心能力

### 1. 六层闭环执行
| 阶段 | 功能 | 输出 |
|------|------|------|
| Observe | 场景识别、意图解析、上下文收集 | ObservedContext |
| Reuse | 经验匹配、历史复用、快速响应 | ReuseMatch |
| Execute | 任务执行、响应生成、结果输出 | Response |
| Reflect | 质量评估、问题识别、改进建议 | QualityResult |
| Deposit | 知识固化、去重存储、经验沉淀 | DepositResult |
| Flow | 流程控制、日志记录、指标统计 | FlowSummary |

### 2. 八维度质量评分
| 维度 | 权重 | 评估重点 |
|------|------|----------|
| 对话深度 | 20% | 消息长度、分析深度 |
| 知识广度 | 15% | 分类覆盖率 |
| 新颖性 | 15% | 创新指标、技术细节 |
| 可信度 | 15% | 确定性表达、验证程度 |
| 知识密度 | 10% | 知识点数量 |
| 多样性 | 5% | 多角度分析 |
| 可行动性 | 10% | 具体步骤、实施方案 |
| 深度分析 | 10% | 逻辑清晰度、因果推导 |

**等级评定**：S(≥90) | A(≥75) | B(≥60) | C(≥40) | D(<40)

### 3. 触发检测引擎
| 触发条件 | 权重 | 阈值 |
|----------|------|------|
| error_rate | 25% | 错误率 > 10% |
| knowledge_gap | 30% | 未解问题 ≥ 2 |
| performance_drop | 20% | 性能下降 ≥ 10% |
| time_based | 10% | 距上次进化 ≥ 7天 |
| proactive | 15% | 定期检查 |

**触发决策**：≥40分启动演化 | ≥60分高优先级 | ≥80分紧急

### 4. 知识蒸馏分类
| 分类 | Emoji | 内容类型 |
|------|-------|----------|
| experience | 💡 | 经验、实践、案例、教训 |
| method | 🔧 | 方法、步骤、流程、方案 |
| tool | 🛠️ | 工具、框架、库、API |
| concept | 📝 | 概念、定义、原理、核心 |
| anti-pattern | ⚠️ | 避免、陷阱、错误、注意 |

### 5. 去重机制
- **快速哈希**：SHA256(content + scene_type)
- **语义相似度**：Jaccard相似度算法
- **阈值**：0.85（相似度≥0.85视为重复）

## 二、使用场景

### 必须使用
- 复杂任务（> 3步）
- 决策制定或方案设计
- 涉及知识积累和沉淀
- 用户明确要求闭环处理

### 推荐使用
- 问题诊断和解决
- 技术选型和架构设计
- 方案规划和实施
- 经验总结和复盘

### 可选使用
- 简单查询（单步完成）
- 纯信息检索
- 一次性任务（无需沉淀）

## 三、进化等级

| 等级 | 条件 | 描述 |
|------|------|------|
| 🌱 萌芽期 | 交互 < 10 | 初始学习阶段 |
| 🌿 成长期 | 交互 10-50 | 快速积累阶段 |
| 🌳 成熟期 | 交互 50-100 | 稳定发展阶段 |
| 🧠 进化期 | 质量 > 80，复用率 > 50% | 自我进化阶段 |
| 🦉 智慧期 | 质量 > 90，复用率 > 70% | 高级智能阶段 |
| ⚡ 高效期 | 其他情况 | 高效运行阶段 |

## 四、关键阈值

| 阈值类型 | 值 | 说明 |
|----------|----|------|
| 去重阈值 | 0.85 | 相似度≥0.85视为重复 |
| 复用匹配阈值 | 0.6 | 匹配分≥0.6才推荐复用 |
| 质量合格线 | 60 | ≥60视为成功 |
| 沉淀门槛 | 70 | 质量>70才沉淀 |
| 复用率目标 | >30% | 成功复用比例 |
| 沉淀率目标 | >50% | 高质量输出沉淀比例 |

## 五、API 接口

### 主要方法

```python
from skill_entry import handle_request, get_stats, check_evolution

# 处理请求
result = handle_request("帮我分析问题")
print(result.content)

# 获取统计
stats = get_stats()
print(f"进化等级: {stats['evolution_level']}")

# 检查演化
evolution = check_evolution()
if evolution["should_evolve"]:
    print(f"需要进化: {evolution['priority']}")
```

### 返回结构

```python
{
    "content": str,           # 响应内容
    "success": bool,          # 是否成功
    "metadata": {
        "quality_score": float,   # 0-100
        "quality_grade": str,     # S/A/B/C/D
        "used_reuse": bool,       # 是否使用复用
        "is_deduplicated": bool,  # 是否去重
        "evolution_level": str    # 进化等级
    },
    "confidence": float       # 置信度 0-1
}
```

## 六、成功指标

| 指标 | 目标 | 说明 |
|------|------|------|
| 复用率 | >30% | 成功复用历史经验的比例 |
| 沉淀率 | >50% | 高质量输出沉淀比例 |
| 去重率 | >80% | 避免重复沉淀的比例 |
| 质量分 | >75 | 平均质量分数 |
| 进化率 | >90% | 成功完成演化的比例 |

## 七、部署方式

### 安装依赖
```bash
pip install pydantic pydantic-settings sqlalchemy aiosqlite python-dotenv requests
```

### 运行方式
```bash
# 直接运行
python skill_entry.py

# 作为模块导入
from skill_entry import handle_request
```

### 配置环境变量
```bash
HERMES_API_KEY=your-api-key
HERMES_LLM_PROVIDER=openai
HERMES_MODEL_NAME=gpt-4
```

## 八、文件结构

```
TREA-hermes-unified/
├── SKILL.md              # 技能定义文件
├── skill_entry.py        # 技能入口（标准化接口）
├── hermes_unified.py     # 统一引擎核心
├── config.py             # 配置模块
├── database.py           # 数据库模块
├── observe.py            # 观察引擎
├── execute.py            # 执行引擎
├── reflect.py            # 反思引擎
├── deposit.py            # 沉淀引擎
├── reuse.py              # 复用引擎
├── flow.py               # 流程控制
├── quality_scorer.py     # 质量评分
├── trigger_engine.py     # 触发检测
├── knowledge_distiller.py # 知识蒸馏
├── deduplication.py      # 去重引擎
└── README.md             # 使用说明
```

## 九、版本历史

| 版本 | 日期 | 更新内容 |
|------|------|----------|
| 3.0.0 | 2026-05-09 | 融合三个工作流项目，统一架构命名为 TREA-hermes-unified |
| 2.0.0 | 2026-05-08 | 添加八维度评分、触发检测 |
| 1.0.0 | 2026-05-07 | 初始版本，六层闭环 |

## 十、许可证

MIT License - 详见 LICENSE 文件

---

**技能位置**: D:\aimax\trae\skill\TREA-hermes-unified  
**备份位置**: G:\AiSoftware\skill\TREA-hermes-unified  
**版本**: 3.0.0  
**作者**: TREA Team
