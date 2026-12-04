# hermes-evolver 详细操作手册

## 目录

1. [快速开始](#快速开始)
2. [触发器使用详解](#触发器使用详解)
3. [对话协调器使用详解](#对话协调器使用详解)
4. [自我复盘详解](#自我复盘详解)
5. [进化引擎详解](#进化引擎详解)
6. [记忆整合详解](#记忆整合详解)
7. [完整工作流示例](#完整工作流示例)
8. [常见问题](#常见问题)

---

## 快速开始

### 环境要求

- Python 3.9+
- `pyyaml` 库：`pip install pyyaml`

### 首次运行

```bash
# 查看系统状态（不触发任何操作）
python D:/aimax/skill/hermes-evolver/scripts/orchestrator.py status

# 手动启动一次完整进化
python D:/aimax/skill/hermes-evolver/scripts/orchestrator.py run --manual
```

---

## 触发器详解

### 5类触发条件

| 条件 | 权重 | 阈值 | 说明 |
|------|------|------|------|
| error_rate | 25% | ≥3次错误 | 近期错误累积 |
| knowledge_gap | 30% | ≥2个盲区 | 知识盲区 |
| performance_drop | 20% | 下滑>10% | 性能下滑 |
| time_based | 10% | 每7天 | 强制间隔 |
| proactive | 15% | 每24h | 主动检查 |

加权总分 ≥ 40 → 启动进化

---

## 接入真实 Hermes API

将 `coordinator.py` 中的 `mock_hermes` 替换为真实 API：

```python
def send_to_hermes(role: str, content: str) -> str:
    response = hermes_api.chat(
        model="hermes-3",
        messages=[
            {"role": "system", "content": "你是 Hermes..."},
            {"role": role, "content": content}
        ]
    )
    return response["content"]

dialogue_record = coordinator.run_dialogue(context, send_to_hermes)
```

---

## 知识决策树

```
收到 Hermes 知识条目
    ├─ is_correction=True  → CORRECT（修正错误认知）
    ├─ is_insight=True    → ABSORB（len>100）或 EXTEND
    ├─ category=(method,experience) → ABSORB
    ├─ category=(concept,tool) → EXTEND
    └─ 其他 → IGNORE
```

融合文件路径：

| 类型 | 写入位置 |
|------|---------|
| CORRECT | `memory/evolutions/corrections_*.md` |
| ABSORB | `~/.workbuddy/memory-core/WARM/evolve_*.md` |
| EXTEND | `memory/evolutions/extended_knowledge.md` |
| 全部 | `~/.workbuddy/memory-core/SOUL/evolutions.md` |

---

## 常见问题

Q: Hermes 对话如何接入？
A: 在 coordinator.py 中将 mock_hermes 替换为真实 API 调用。

Q: 触发得分一直很低？
A: 调整 config.yaml 中的 min_trigger_score，或手动调用 record_* 方法积累指标。
