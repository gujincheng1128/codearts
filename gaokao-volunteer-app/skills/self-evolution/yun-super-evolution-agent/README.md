# 云超级进化Agent (Yun Super Evolution Agent)

> 融合四个优秀自进化技能的最佳实践，打造统一的AI自我进化框架

## 目录

- [概述](#概述)
- [核心能力](#核心能力)
- [架构设计](#架构设计)
- [快速开始](#快速开始)
- [详细使用](#详细使用)
- [配置说明](#配置说明)
- [API文档](#api文档)
- [示例](#示例)
- [测试](#测试)
- [常见问题](#常见问题)
- [贡献指南](#贡献指南)
- [许可证](#许可证)

---

## 概述

### 什么是云超级进化Agent？

云超级进化Agent（Yun Super Evolution Agent）是一个统一的AI自我进化框架，融合了四个优秀自进化技能的最佳实践：

1. **yun-hermes-workflow** (v3.0.0) - 六层闭环、八维度评分、知识蒸馏
2. **yun-unified-evolution-agent** (v1.0.0) - 八层架构、四角色协作、15个工具
3. **unified-evolution-skill** (v1.0.0) - 七层记忆、五维度触发、五大纠错
4. **hermes-self-evolution-framework** (v1.0.0) - 八系统整合、执行链路、性能数据记录

### 为什么需要这个技能？

| 问题 | 解决方案 |
|------|---------|
| AI缺乏自我进化能力 | 提供六层闭环 + 五维度触发 + 五大纠错 |
| 记忆系统不完善 | 提供七层记忆系统（L0-L6） |
| 输出质量不可控 | 提供八维度质量评分（S/A/B/C/D级） |
| 知识沉淀效率低 | 提供知识蒸馏 + 去重机制 |
| 系统整合度低 | 提供八系统整合（AROS/IOS/EROS/SCOS等） |

---

## 核心能力

### 1. 六层闭环执行

```
Observe → Reuse → Execute → Reflect → Deposit → Flow
```

- **Observe**: 场景识别、意图解析、上下文收集
- **Reuse**: 经验匹配、历史复用、快速响应
- **Execute**: 任务执行、响应生成、结果输出
- **Reflect**: 质量评估、问题识别、改进建议
- **Deposit**: 知识固化、去重存储、经验沉淀
- **Flow**: 流程控制、日志记录、指标统计

### 2. 八维度质量评分

| 维度 | 权重 | 等级评定 |
|------|------|---------|
| 对话深度 | 20% | S(≥90) / A(≥75) / B(≥60) / C(≥40) / D(<40) |
| 知识广度 | 15% | 同上 |
| 新颖性 | 15% | 同上 |
| 可信度 | 15% | 同上 |
| 知识密度 | 10% | 同上 |
| 多样性 | 5% | 同上 |
| 可行动性 | 10% | 同上 |
| 深度分析 | 10% | 同上 |

### 3. 七层记忆系统

```
L0: 冻结系统提示记忆 (MEMORY.md + USER.md)
L1: 会话归档 (SQLite + FTS5)
L2: 技能库记忆 (skills/{domain}/*.yaml)
L3: 向量检索 (TF-IDF + LanceDB)
L4: 用户画像 (user_profile.json)
L5: 工作记忆 (working_memory.json)
L6: 元记忆 (meta_memory.json)
```

### 4. 五维度触发检测

| 触发条件 | 权重 | 阈值 |
|----------|------|------|
| error_rate | 25% | 错误率 > 10% |
| knowledge_gap | 30% | 未解问题 ≥ 2 |
| performance_drop | 20% | 性能下降 ≥ 10% |
| time_based | 10% | 距上次进化 ≥ 7天 |
| proactive | 15% | 每100次交互 |

### 5. 五大纠错方法

1. **推理纠错** - 纠正推理错误
2. **知识纠错** - 纠正知识错误
3. **响应纠错** - 纠正响应错误
4. **意图纠错** - 纠正意图理解错误
5. **记忆纠错** - 纠正记忆错误

### 6. 八系统整合

1. **AROS** - 自适应响应操作系统
2. **IOS** - 意图理解操作系统
3. **EROS** - 错误恢复操作系统
4. **SCOS** - 自我批判操作系统
5. **提升计划** - 3个月提升计划
6. **ROS** - 规则优化操作系统
7. **KMOS** - 知识管理操作系统
8. **TPOS** - 思考步骤优化操作系统

### 7. 四角色协作

```
Orchestrator (协调者) → 任务拆解、路由决策
Researcher (研究专家) → 搜索验证、交叉对比
Builder (工程师) → 实现调试、测试部署
Writer (作家) → 叙事表达、结构化输出
```

### 8. 15个真实工具

- **文件操作** (8): read, write, edit, mkdir, delete, copy, file_info, list_dir
- **搜索操作** (2): glob, grep
- **系统操作** (1): bash
- **网络操作** (2): websearch, webfetch
- **记忆操作** (2): search_memory, store_memory

---

## 架构设计

```
┌─────────────────────────────────────────────────────────────────┐
│              Yun Super Evolution Agent 融合架构                  │
├─────────────────────────────────────────────────────────────────┤
│ 第一层：感知层（AROS + IOS）                                      │
│ 第二层：记忆层（七层记忆）                                        │
│ 第三层：推理层（TPOS）                                           │
│ 第四层：执行层（四角色协作 + 15个工具）                           │
│ 第五层：反思层（EROS + SCOS + 八维度评分）                        │
│ 第六层：进化层（五维度触发 + 五大纠错 + 提升计划）                │
│ 第七层：知识层（KMOS + 六层闭环）                                │
│ 第八层：治理层（ROS + 规则优化）                                 │
└─────────────────────────────────────────────────────────────────┘
```

详细架构说明请参考 [SKILL.md](./SKILL.md#二架构设计融合版)

---

## 快速开始

### 安装

#### 方法1：手动安装（推荐）

```powershell
# 1. 复制技能目录到OpenClaw技能目录
Copy-Item -Recurse "D:\AiSof\skill\yun-super-evolution-agent" "C:\Users\Administrator\.agents\skills\"

# 2. 重启OpenClaw Gateway
openclaw gateway restart

# 3. 验证技能是否已加载
openclaw skills list
```

#### 方法2：通过skillhub_install安装（如果已发布）

```powershell
skillhub_install install_skill yun-super-evolution-agent
```

### 基础使用

```python
from yun_super_evolution_agent import SuperEvolutionAgent

# 创建Agent
agent = SuperEvolutionAgent(
    base_path="./data",
    enable_memory=True,
    enable_scoring=True,
    enable_trigger=True,
    enable_correction=True,
    enable_roles=True
)

# 处理请求
result = agent.process("帮我分析这个问题")
print(result["content"])
print(f"质量分: {result['metadata']['quality_score']}")
print(f"等级: {result['metadata']['quality_grade']}")
```

---

## 详细使用

### 记忆操作

```python
# 记忆知识点
agent.remember("Python性能优化方法", level="hot")

# 回忆知识点
memories = agent.recall("Python")
for m in memories:
    print(m["text"])

# 遗忘知识点
agent.forget("过时的知识点")

# 记忆巩固（将短期记忆转为长期记忆）
agent.consolidate()
```

### 质量评分

```python
# 评分单个响应
score = agent.score_response("这是一个回答")
print(f"总分: {score['total']}")
print(f"等级: {score['grade']}")
for dim, data in score["dimensions"].items():
    print(f"  {dim}: {data['score']} (权重{data['weight']})")

# 批量评分
responses = ["回答1", "回答2", "回答3"]
scores = [agent.score_response(r) for r in responses]
avg_score = sum(s["total"] for s in scores) / len(scores)
print(f"平均分为: {avg_score}")
```

### 触发检测

```python
# 检查是否需要进化
trigger_result = agent.check_trigger()
if trigger_result["should_evolve"]:
    print(f"需要进化！优先级: {trigger_result['priority']}")
    print(f"触发维度: {trigger_result['triggered_dimensions']}")
    
    # 执行进化
    report = agent.run_evolution()
    print(report)
```

### 纠错改进

```python
# 纠错单个响应
correction = agent.correct_response("这是一个有错误的回答")
if correction["has_error"]:
    print(f"发现错误: {correction['error_type']}")
    print(f"改进建议: {correction['suggestions']}")
    print(f"改进后回答: {correction['corrected_response']}")

# 批量纠错
responses = ["回答1", "回答2", "回答3"]
corrections = [agent.correct_response(r) for r in responses]
success_rate = sum(1 for c in corrections if not c["has_error"]) / len(corrections)
print(f"成功率: {success_rate * 100}%")
```

### 获取统计

```python
# 获取Agent统计信息
stats = agent.get_stats()
print(f"总执行次数: {stats['total_executions']}")
print(f"成功率: {stats['success_rate']}")
print(f"平均质量分: {stats['avg_quality_score']}")
print(f"进化等级: {stats['evolution_level']}")
print(f"复用率: {stats['reuse_rate']}")
print(f"沉淀率: {stats['deposit_rate']}")
```

---

## 配置说明

配置文件位于 `config/config.yaml`，包含以下配置节：

### 六层闭环

```yaml
workflow:
  enabled: true
  stages:
    - observe
    - reuse
    - execute
    - reflect
    - deposit
    - flow
  quality_threshold: 70  # 质量>70才沉淀
```

### 八维度评分

```yaml
scoring:
  enabled: true
  dimensions:
    dialogue_depth:
      weight: 0.20
      threshold: 90
    # ... 其他维度
```

### 七层记忆

```yaml
memory:
  enabled: true
  layers:
    L0:
      enabled: true
      files: ["MEMORY.md", "USER.md"]
    L1:
      enabled: true
      db_path: "./data/sessions.db"
    # ... 其他层
```

详细配置说明请参考 [SKILL.md](./SKILL.md#五配置管理)

---

## API文档

### SuperEvolutionAgent 类

#### 初始化

```python
agent = SuperEvolutionAgent(
    base_path: str = "./data",
    enable_memory: bool = True,
    enable_scoring: bool = True,
    enable_trigger: bool = True,
    enable_correction: bool = True,
    enable_roles: bool = True
)
```

#### 主要方法

| 方法 | 参数 | 返回值 | 说明 |
|------|------|--------|------|
| `process(query)` | `query: str` | `dict` | 处理用户请求 |
| `remember(text, level)` | `text: str, level: str` | `bool` | 记忆知识点 |
| `recall(query, level)` | `query: str, level: str` | `list` | 回忆知识点 |
| `forget(query, level)` | `query: str, level: str` | `bool` | 遗忘知识点 |
| `consolidate()` | - | `int` | 记忆巩固 |
| `score_response(response)` | `response: str` | `dict` | 评分响应 |
| `check_trigger()` | - | `dict` | 检查触发条件 |
| `correct_response(response)` | `response: str` | `dict` | 纠错响应 |
| `run_evolution(manual)` | `manual: bool` | `dict` | 运行进化 |
| `get_stats()` | - | `dict` | 获取统计信息 |
| `update_config(config)` | `config: dict` | `bool` | 更新配置 |

---

## 示例

### 示例1：基础使用

```python
from yun_super_evolution_agent import SuperEvolutionAgent

# 创建Agent
agent = SuperEvolutionAgent()

# 处理请求
result = agent.process("什么是AI自我进化？")
print(result["content"])
```

### 示例2：记忆管理

```python
# 记忆知识点
agent.remember("Hermes是AI自我进化框架", level="hot")
agent.remember("八维度评分包括对话深度、知识广度等", level="warm")

# 回忆知识点
memories = agent.recall("Hermes")
for m in memories:
    print(m["text"])

# 记忆巩固
consolidated = agent.consolidate()
print(f"巩固了 {consolidated} 条记忆")
```

### 示例3：质量评分

```python
# 评分响应
response = "AI自我进化是指AI系统能够自我学习、自我改进、持续提升的能力。"
score = agent.score_response(response)
print(f"总分: {score['total']}")
print(f"等级: {score['grade']}")
```

### 示例4：触发检测与进化

```python
# 检查触发条件
trigger = agent.check_trigger()
if trigger["should_evolve"]:
    print("触发进化！")
    
    # 运行进化
    report = agent.run_evolution(manual=True)
    print(report)
```

详细示例请参考 `examples/` 目录

---

## 测试

### 运行测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行特定测试
pytest tests/test_workflow.py -v
pytest tests/test_scorer.py -v
pytest tests/test_memory.py -v

# 运行测试并生成覆盖率报告
pytest tests/ --cov=core --cov-report=html
```

### 测试覆盖

| 模块 | 测试文件 | 覆盖率目标 |
|------|---------|-----------|
| 六层闭环 | `tests/test_workflow.py` | ≥80% |
| 八维度评分 | `tests/test_scorer.py` | ≥80% |
| 七层记忆 | `tests/test_memory.py` | ≥80% |
| 五维度触发 | `tests/test_trigger.py` | ≥80% |
| 五大纠错 | `tests/test_corrector.py` | ≥80% |

---

## 常见问题

### Q1: 这个技能与四个源技能有什么区别？

**A**: 这个技能是四个源技能的融合版，取各家之长，去各家之短，打造统一的、简化的、可执行的自我进化框架。

### Q2: 如何选择使用哪个技能？

**A**: 
- 如果只需要工作流引擎 → 使用 `yun-hermes-workflow`
- 如果需要完整框架 + 工具 → 使用 `yun-unified-evolution-agent`
- 如果只需要核心模块 → 使用 `unified-evolution-skill`
- 如果需要执行链路 + 系统整合 → 使用 `hermes-self-evolution-framework`
- 如果需要统一解决方案 → 使用 `yun-super-evolution-agent`（本技能）

### Q3: 这个技能的性能如何？

**A**: 由于融合了多个技能，性能可能不如单个技能。但通过简化架构、优化关键路径，可以达到可接受的性能水平。

### Q4: 如何贡献代码？

**A**: 欢迎提交PR到 `D:\AiSof\skill\yun-super-evolution-agent\`，或联系作者（云）。

---

## 贡献指南

### 贡献流程

1. Fork 本技能仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 提交 Pull Request

### 代码规范

- 遵循 PEP 8 代码规范
- 添加类型注解
- 编写单元测试
- 更新文档

---

## 许可证

[MIT License](./LICENSE)

---

**最后更新时间**: 2026-06-05 17:53  
**版本**: v1.0.0

---

> **Yun Super Evolution Agent** — 让AI真正学会自我学习、自我进化、自我超越
