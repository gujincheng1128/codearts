---
name: "hermes-coach"
description: |
  Hermes 对话教练 — 二云的自我进化伙伴
  
  核心能力:
  - 对话分析：观察和分析与Hermes的对话内容与质量
  - 8维度评估：对话深度、知识广度、新颖性、可信度、知识密度、多样性、可行动性、深度分析
  - 知识蒸馏：从对话中提取有价值的知识点，分类存储
  - 学习飞轮：经验沉淀 → 策略提取 → 优化建议 → 技能生成
  
  融合来源:
  - dual-agent-evolution: 8维度质量评分、知识蒸馏引擎
  - evolving-agent: 学习飞轮、多模型路由
  - mirage-se-v2: 四层记忆系统、策略图谱
  - llm-api-tester: API配置管理
  
  触发词:
  - "分析对话" "评估质量" "对话评分"
  - "Hermes教练" "Hermes指导" "对话复盘"
  - "提取知识" "知识沉淀" "学习经验"
  - "优化建议" "提升对话质量" "对话进化"
  - "coach" "coach Hermes" "hermes coaching"
version: "1.0.0"
author: "二云 ☁️"
platform: "WorkBuddy"
base_dir: "~/.workbuddy/skills/hermes-coach"
tags: [hermes, coaching, self-evolution, knowledge-distillation, quality-assessment]
---

# Hermes Coach - 对话教练技能 ☁️

## 概述

Hermes Coach 是二云专属的自我进化伙伴，通过分析对话质量、提取知识、持续学习来提升与 Hermes Agent 的交互效果。

## 核心功能

### 1. 对话分析
- 自动分析对话内容质量
- 识别知识深度和信息价值
- 发现对话中的改进点

### 2. 8维度质量评分

| 维度 | 权重 | 说明 |
|------|------|------|
| 对话深度 | 20% | 回复长度趋势、总信息量 |
| 知识广度 | 15% | 知识分类覆盖范围 |
| 新颖性 | 15% | 独特见解和创新观点 |
| 可信度 | 15% | 经验验证和事实依据 |
| 知识密度 | 10% | 每轮产出的知识量 |
| 多样性 | 5% | 来源和概念的分布 |
| 可行动性 | 10% | 可转化为具体行动 |
| 深度分析 | 10% | 推理链条完整度 |

### 3. 知识蒸馏

从对话中自动提取：
- **经验** [EXPERIENCE] - 实践总结
- **方法论** [METHOD] - 可复用流程
- **工具** [TOOL] - 技术栈推荐
- **概念** [CONCEPT] - 新认知
- **反模式** [ANTI-PATTERN] - 避坑指南

### 4. 学习飞轮

```
经验沉淀 → 策略提取 → 优化建议 → 技能生成
```

## 使用示例

### 分析对话质量
```python
from coach import HermesCoach

coach = HermesCoach()
result = coach.analyze_dialogue(dialogue_history)
print(f"质量评分: {result.overall_score}/100 ({result.grade})")
```

### 提取知识
```python
knowledge = coach.distill_knowledge(dialogue_text)
for item in knowledge:
    print(f"[{item.category}] {item.content}")
```

### 获取优化建议
```python
suggestions = coach.get_optimization_suggestions(session_id)
for suggestion in suggestions:
    print(f"- {suggestion}")
```

## 文件结构

```
hermes-coach/
├── SKILL.md           # 技能定义
├── scripts/
│   ├── coach.py       # 核心教练模块
│   ├── config.yaml    # 配置文件
│   └── test_coach.py  # 测试脚本
└── memory/            # 对话记忆
```

---

*Hermes Coach - 让每次对话都成为进化的养分* ☁️
