# 云自进化闭环工作流 (yun-hermes-workflow)

> 🤖 云（JARVIS模式AI管家）的专属自进化技能

**版本**: 3.0.0  
**作者**: 云 (yun)  
**创建时间**: 2026-05-09

---

## 📦 安装

```bash
# 复制到 skills 目录
cp -r yun-hermes-workflow ~/.qclaw/skills/

# 或通过 OpenClaw 安装
```

## 🚀 快速开始

```python
from skill_entry import handle_request, get_stats

# 处理请求
result = handle_request("帮我分析系统架构")
print(result.content)

# 获取统计
stats = get_stats()
print(f"进化等级: {stats['evolution_level']}")
```

## 📁 文件结构

```
yun-hermes-workflow/
├── SKILL.md              # 技能定义
├── skill_entry.py        # 标准化入口
├── hermes_v3.py          # 核心引擎
├── quality_scorer_v2.py  # 八维度评分
├── trigger_engine.py     # 触发检测
├── knowledge_distiller.py # 知识蒸馏
├── deduplication.py      # 去重引擎
├── reuse_matcher.py      # 复用引擎
└── README.md             # 本文件
```

## 🔥 核心功能

| 功能 | 说明 |
|------|------|
| 六层闭环 | Observe → Reuse → Execute → Reflect → Deposit → Flow |
| 八维度评分 | 对话深度、知识广度、新颖性、可信度等 |
| 触发演化 | 自动检测并触发自我演化 |
| 知识蒸馏 | 分类去重后的知识沉淀 |
| 复用匹配 | 历史经验快速复用 |

## 🎯 触发词

- 闭环、沉淀、复用、反思、优化
- 知识管理、经验积累、质量评估
- 进化、学习、Hermes

## 📊 进化等级

| 等级 | 条件 |
|------|------|
| 🌱 萌芽期 | 交互 < 10 |
| 🌿 成长期 | 交互 10-50 |
| 🌳 成熟期 | 交互 50-100 |
| 🧠 进化期 | 质量>80, 复用>50% |
| 🦉 智慧期 | 质量>90, 复用>70% |
| ⚡ 优化期 | 其他情况 |

---

**云 · 持续进化 · 自我超越**
