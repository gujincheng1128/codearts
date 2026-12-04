# Hermes-Evolver 集成指南

## 与其他技能的双向集成

### 1. hermes-coach 集成

**输入**：
- hermes-coach 的 8维评分结果 → Reflector 的能力盘点输入
- coach 知识蒸馏的知识点 → Evolver 的吸收来源

**输出**：
- Evolver 的进化成果 → coach 的训练数据
- five_step_results → coach 的学习飞轮

```python
# 集成示例
from hermes_coach.scripts.coach import HermesCoach
from hermes_evolver.scripts.reflector import Reflector

coach = HermesCoach()
reflector = Reflector()

# Coach 评分 → Reflector 能力盘点
score = coach.evaluate_dialogue(dialogue_history)
reflector.update_capability_score("knowledge", score.depth_score)
```

### 2. memory-core 集成

**DREAM 层连接**：

| hermes-evolver 阶段 | memory-core 层 | 接口 |
|---------------------|---------------|------|
| 五步①学习 | WARM | `memory_manager.write_warm()` |
| 五步②梳理 | DEEP | `memory_manager.write_deep()` |
| 五步③补全 | HOT | `memory_manager.write_hot()` |
| 五步④优化 | CORE | `memory_manager.write_core()` |
| 五步⑤融合 | SOUL | `memory_manager.write_soul()` |

### 3. proactive-agent 集成

**WAL 协议触发**：

```python
# 当 WAL 检测到需要自省时，触发 hermes-evolver
if wal_signal.requires_self_reflection:
    from hermes_evolver.scripts.orchestrator import HermesEvolver
    evolver = HermesEvolver()
    evolver.run(evolution_id=wal_signal.session_id)
```

### 4. evolving-agent 集成

**知识蒸馏管道**：

```
evolving-agent 知识蒸馏
       ↓
Evolver 吸收条目（absorbed）
       ↓
SOUL 层更新
       ↓
下次 Hermes 对话的上下文增强
```

## Hermes API 接入指南

将 `orchestrator.py` 中的 `mock_hermes()` 替换为真实 API：

```python
# 替换前
dialogue_record = coordinator.run_dialogue(
    context=context,
    send_message_fn=mock_hermes
)

# 替换后
import requests

def send_to_hermes(role: str, content: str) -> str:
    response = requests.post(
        "https://your-hermes-api.com/v1/chat",
        json={"messages": [{"role": role, "content": content}]},
        headers={"Authorization": "Bearer YOUR_KEY"},
        timeout=60
    )
    return response.json()["choices"][0]["message"]["content"]

dialogue_record = coordinator.run_dialogue(
    context=context,
    send_message_fn=send_to_hermes
)
```

## 五步框架自定义

在 `config.yaml` 中调整各步权重和焦点：

```yaml
five_step_framework:
  phases:
    - name: 学习
      weight: 0.25        # 提高学习阶段的重视程度
      focus: 溯源底层原理
    - name: 梳理
      weight: 0.15
      focus: 能力框架重构
    - name: 补全
      weight: 0.30        # 重点补全缺口
      focus: 逻辑漏洞修补
    - name: 优化
      weight: 0.20
      focus: 推理范式修正
    - name: 融合
      weight: 0.10
      focus: 体系归一
```
