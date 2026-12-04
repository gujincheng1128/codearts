# 角色切换记忆继承

> 多角色协作中的上下文传递与记忆继承机制

## 问题背景

多角色协作时，每个子任务是独立 spawn 的独立会话，如何确保：
1. 上一个角色的产出被下一个角色正确继承
2. 历史决策被后续角色理解
3. 避免重复工作

## 继承机制

### 继承内容

| 类型 | 内容 | 格式 |
|------|------|------|
| 任务上下文 | 原始任务目标 | 简述 |
| 上游产出 | 上一个角色的产出 | 结构化报告 |
| 决策历史 | 之前的路由决策 | 决策链 |
| 约束条件 | 已确认的要求 | 清单 |

### 继承格式

```markdown
## 任务上下文
[原始任务]

## 历史产出
### 角色A (产出时间)
[产出内容]

### 角色B (产出时间)
[产出内容]

## 决策链
1. [时间] 路由至 [角色] - 原因
2. [时间] 路由至 [角色] - 原因

## 约束条件
- [条件1]
- [条件2]
```

## 实现代码

### 记忆容器

```python
from dataclasses import dataclass, field
from typing import List, Dict, Any
from datetime import datetime

@dataclass
class RoleOutput:
    """角色产出"""
    role: str
    timestamp: str
    content: str
    format: str = "markdown"

@dataclass
class Decision:
    """路由决策"""
    timestamp: str
    target_role: str
    reason: str
    task: str

@dataclass
class RoleMemory:
    """角色协作记忆"""
    original_task: str = ""
    outputs: List[RoleOutput] = field(default_factory=list)
    decisions: List[Decision] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    
    def add_output(self, role: str, content: str):
        """添加角色产出"""
        self.outputs.append(RoleOutput(
            role=role,
            timestamp=datetime.now().isoformat(),
            content=content
        ))
    
    def add_decision(self, target_role: str, reason: str, task: str):
        """添加决策"""
        self.decisions.append(Decision(
            timestamp=datetime.now().isoformat(),
            target_role=target_role,
            reason=reason,
            task=task
        ))
    
    def generate_context(self) -> str:
        """生成上下文传递给下一个角色"""
        lines = ["## 任务上下文", self.original_task, ""]
        
        if self.outputs:
            lines.append("## 历史产出")
            for o in self.outputs:
                lines.append(f"### {o.role} ({o.timestamp})")
                lines.append(o.content)
                lines.append("")
        
        if self.decisions:
            lines.append("## 决策链")
            for i, d in enumerate(self.decisions, 1):
                lines.append(f"{i}. {d.timestamp} 路由至 {d.target_role} - {d.reason}")
            lines.append("")
        
        if self.constraints:
            lines.append("## 约束条件")
            for c in self.constraints:
                lines.append(f"- {c}")
        
        return "\n".join(lines)
```

### 使用示例

```python
# 初始化记忆
memory = RoleMemory()
memory.original_task = "撰写关于 OpenAI API 的技术文档"

# 角色A 执行完成
memory.add_output("研究专家", "已收集 OpenAI API 文档，信息确认无误")

# 路由至下一个角色
memory.add_decision(
    target_role="作家",
    reason="信息已收集完成，需要转化为文档",
    task="请基于以下信息撰写技术文档..."
)

# 生成传递给下一个角色的上下文
context = memory.generate_context()
# 输出给作家角色
```

## 持久化存储

### 存储位置

```
.qclaw/memory/role-collab/
├── {session-id}.json    # 按会话存储
└── history/            # 历史记录
```

### 存储格式

```json
{
  "session_id": "xxx",
  "original_task": "xxx",
  "outputs": [
    {
      "role": "research-specialist",
      "timestamp": "2026-05-06T12:00:00",
      "content": "..."
    }
  ],
  "decisions": [
    {
      "timestamp": "2026-05-06T12:05:00",
      "target_role": "writer",
      "reason": "信息已收集完成",
      "task": "..."
    }
  ],
  "constraints": [],
  "created_at": "...",
  "updated_at": "..."
}
```

## 检查清单

- [ ] 记忆容器是否完整？
- [ ] 是否支持上下文生成？
- [ ] 是否支持持久化存储？
- [ ] 是否支持历史回溯？

---

_Last Updated: 2026-05-06_