# 路由决策日志

> 记录所有角色路由决策，用于分析优化

## 日志格式

```json
{
  "log_id": "xxx",
  "timestamp": "2026-05-06T12:38:00",
  "session_id": "xxx",
  "original_task": "xxx",
  "keywords_detected": ["关键词1", "关键词2"],
  "routing_decision": {
    "target_role": "writer",
    "confidence": "high",
    "reason": "匹配关键词：写、文档"
  },
  "execution": {
    "spawned": true,
    "subagent_id": "xxx",
    "duration_ms": 5000,
    "status": "success"
  },
  "output_summary": "xxx"
}
```

## 存储位置

```
.qclaw/logs/role-routing/
├── {date}.jsonl    # 按日期存储
└── archive/        # 历史归档
```

## 日志分析

### 分析维度

| 维度 | 指标 |
|------|------|
| 路由准确率 | 决策是否被后续确认 |
| 平均执行时间 | 角色执行效率 |
| 角色使用分布 | 各角色使用频率 |
| 错误率 | 路由失败或角色产出问题 |

### 分析报告模板

```markdown
## 路由决策分析报告

### 统计概览
- 总决策数：xxx
- 路由准确率：xx%

### 角色使用分布
| 角色 | 使用次数 | 占比 |
|------|---------|------|
| 协调者 | xx | xx% |
| 研究专家 | xx | xx% |
| 作家 | xx | xx% |
| 构建者 | xx | xx% |

### 问题分析
- [问题1]: [改进建议]
- [问题2]: [改进建议]

### 优化建议
- [建议1]
- [建议2]
```

## 自动分析触发

| 触发条件 | 动作 |
|---------|------|
| 每小时 | 汇总统计 |
| 每天 | 生成日报 |
| 每周 | 路由优化建议 |

## 检查清单

- [x] 日志格式定义
- [x] 存储位置规划
- [x] 分析维度定义
- [x] 触发规则

---

_Last Updated: 2026-05-06_