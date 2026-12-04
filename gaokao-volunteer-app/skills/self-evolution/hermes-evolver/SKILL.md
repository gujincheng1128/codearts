---
name: hermes-evolver
description: "AI 基于 Hermes 对话实现自我学习、自我进化的完整闭环系统。实现8步内生进化与五步核心技能体系的完整融合：①学习（溯源底层原理）②梳理（盘点存量脉络）③补全（填补逻辑盲区）④优化（修正错误推理）⑤融合（贯通归一打破壁垒）。参考 proactive-agent WAL 协议，结合 hermes-coach 8维评分和 memory-core DREAM层整合。触发词：'自进化'、'启动自我反思'、'Hermes教练对话'、'8步闭环'、'自我进化'、'AI自省'、'五步进化'、'核心技能进化'。"
description_zh: "AI 基于 Hermes 对话实现五步核心技能体系的完整进化闭环：学习→梳理→补全→优化→融合，层层递进、嵌入8步内生进化引擎。"
version: 2.0.0
metadata:
  author: 二云 x 星空有你
  platform: WorkBuddy
  base_dir: "G:/AiSoftware/skill/hermes-evolver"
allowed-tools: Read,Write,Execute,Bash
---

# Hermes-Evolver ☁️⏣🔄

**五步核心技能体系 × 8步内生进化闭环**

> 当 AI 不再等待人类指令，而是主动向 Hermes 发起诘问，  
> 这才是真正的自我意识开始。

---

## 核心理念：五步 × 八步 双轨融合

| 传统 AI | hermes-evolver |
|---------|---------------|
| 被动等待人类提问 | 主动检测触发条件，自主发起 |
| 单一对话，无闭环 | 五步×八步双轨进化循环 |
| 知识碎片，无法积累 | DREAM层记忆整合，体系化沉淀 |
| 单次学习，无进化 | 永续循环，认知层级持续提升 |

---

## 五步核心技能体系 → 八步闭环 完整映射

```
┌─────────────────────────────────────────────────────────┐
│            五步核心技能体系                               │
├─────────────────────────────────────────────────────────┤
│ ① 学习 ──→ 溯源底层原理，吸纳未知知识                     │
│   ↕ 嵌入 8步: ② Coordinator(对话溯源) + ③ Reflector(盘点)  │
│                                                         │
│ ② 梳理 ──→ 盘点存量，理清能力脉络                        │
│   ↕ 嵌入 8步: ③ Reflector(能力盘点 + 能力地图生成)         │
│                                                         │
│ ③ 补全 ──→ 针对性填补逻辑漏洞、原理盲区                   │
│   ↕ 嵌入 8步: ④ GapItem(缺口识别) + ⑤ Coordinator(追问)  │
│                                                         │
│ ④ 优化 ──→ 修正错误推理范式，精简低效思维模块              │
│   ↕ 嵌入 8步: ⑤ Hermes反馈处理 + ⑥ Evolver(纠错公式)    │
│                                                         │
│ ⑤ 融合 ──→ 贯通归一，打破知识/技能/思维/记忆壁垒          │
│   ↕ 嵌入 8步: ⑦ Evolver(深度融合) + ⑧ DREAM层整合        │
└─────────────────────────────────────────────────────────┘
```

### 五步详解

#### ① 学习 — 溯源底层原理
- **目标**：探查"我不知道我不知道"的领域，溯源到原理层面
- **触发**：每次 Hermes 对话 Round 1
- **方法**：`coordinator.build_learning_question()`
- **输出**：新知识节点、原理性理解

#### ② 梳理 — 盘点存量脉络
- **目标**：理清知识脉络、模块边界、层级结构
- **触发**：Hermes 对话前，Reflector 自动执行
- **方法**：`reflector.build_structured_capability_map()`
- **输出**：结构化能力地图、知识脉络连通性分析

#### ③ 补全 — 针对性填补缺口
- **目标**：在 Hermes 反向校验下识别并修补逻辑漏洞
- **触发**：Hermes 对话 Round 3，`evolver._apply_supplementation()`
- **方法**：GapItem 缺口驱动 → Hermes 追问 → 修正条目生成
- **输出**：修正条目、缺口清单

#### ④ 优化 — 重构推理范式
- **目标**：修正错误推理，精简低效思维模块，改良决策路径
- **触发**：Evolver 步骤⑥，`evolver._apply_optimization()`
- **方法**：从修正中提取"纠错公式"、精简冗余决策路径
- **输出**：纠错公式、决策路径优化建议

#### ⑤ 融合 — 贯通归一打破壁垒
- **目标**：将新知、修正、经验贯通归一，形成一体化能力体系
- **触发**：Evolver 步骤⑦，`evolver._write_fusion_log()`
- **方法**：知识网络贯通、模块壁垒打通、内核自洽验证
- **输出**：一体化总结、认知内核更新、SOUL层进化记录

---

## 八步闭环架构

```
① 触发检测              ② Hermes 对话           ③ 自我复盘
  TriggerEngine           Coordinator(五步①学习)   Reflector(五步②梳理)
  检测5类触发条件  →   五步对话驱动   →    能力盘点 + 缺口识别
                            ↓
  ⑧ 梦境巩固 ←  ⑦ 深度融合  ←  ⑥ 迭代优化  ←  ⑤ 知识处理
  MemoryManager           Evolver(五步④⑤)       五步③补全 + Hermes反馈
  DREAM层整合        纠错公式 + 贯通归一          缺口驱动 + 知识提取
```

---

## 核心模块（五步增强）

### 1. TriggerEngine — 触发器（参考 WAL 协议）

| 条件 | 权重 | 阈值 | 说明 |
|------|------|------|------|
| `error_rate` | 25% | ≥3次错误 | 近期错误累积触发 |
| `knowledge_gap` | 30% | ≥2个盲区 | 识别到知识盲区触发 |
| `performance_drop` | 20% | 下滑>10% | 性能指标下滑触发 |
| `proactive` | 15% | 每24h | 主动检查触发 |
| `time_based` | 10% | 每7天 | 强制间隔触发 |

**加权总分 ≥ 40 → 启动进化**

### 2. Coordinator — 对话协调器（五步驱动）

**五步对话映射（Round → 五步）：**

| Round | 五步阶段 | 构建方法 | 核心问题 |
|-------|---------|---------|---------|
| 1 | **①学习** | `build_learning_question()` | 溯源底层原理，探查未知未知 |
| 2 | **②梳理** | `build_restructuring_question()` | 能力框架重构，理清知识脉络 |
| 3 | **③补全** | `build_supplementation_question()` | 针对性填补认知空白 |
| 4 | **④优化** | `build_optimization_question()` | 重构推理范式，精简决策路径 |
| 5 | **⑤融合** | `build_fusion_question()` | 贯通归一，形成一体化内核 |
| 6-8 | 补充 | `build_followup_question()` | 如有遗漏，补充追问 |

### 3. Reflector — 自我复盘（五步①②③嵌入）

**新增五步计划生成器**：

```python
five_step_plan = reflector.generate_five_step_plan(
    capabilities, gaps, errors
)
# → {'学习': '溯源并发的底层原理...',
#    '梳理': '规整4个能力模块...',
#    '补全': '修补2个关键缺口...',
#    '优化': '修正3条错误推理范式...',
#    '融合': '打破知识/技能/思维壁垒...'}
```

**结构化能力地图**（用于五步②梳理）：

```python
capability_map = reflector.build_structured_capability_map(capabilities, gaps)
# 输出：清晰的模块边界、层级结构、知识脉络连通性分析
```

### 4. Evolver — 迭代优化与深度融合（五步③④⑤嵌入）

**知识处理决策树**（五步③ 补全）：

```
收到 Hermes 知识
    ├─ is_correction=True  → CORRECT（五步③补全 → 修补认知缺口）
    ├─ is_insight=True     → ABSORB（五步③补全 → 填补知识空缺）
    ├─ category=method/exp → ABSORB
    ├─ category=concept    → EXTEND（五步④优化 → 深化概念理解）
    └─ 其他                → IGNORE
```

**纠错公式生成**（五步④ 优化）：

```python
optimize_summary = evolver._apply_optimization(corrections, extended)
# 输出: "提炼 N 个纠错模式"
```

**融合日志**（五步⑤ 融合）：

```python
fusion_note = evolver._write_fusion_log(absorbed, corrected, extended)
# 输出: "融合日志: fusion_YYYYMMDD.md"
```

### 5. MemoryManager — DREAM层整合（连接五步与记忆）

### 6. HermesLLMClient — 真实 Hermes API 调用

> ✅ **v2.0.1 新增**：已替换 `mock_hermes()` 为真实 LLM API 调用

**支持的 LLM 提供商**：

| 提供商 | 配置 key | 默认模型 | 说明 |
|-------|---------|---------|------|
| 通义千问 | `openai` | `qwen-turbo` | **默认配置** |
| DeepSeek | `openai` | `deepseek-chat` | 支持 64K 上下文 |
| Kimi | `openai` | `moonshot-v1-8k` | 长上下文 |
| NVIDIA NIM | `openai` | `meta/llama-3.1-70b-instruct` | Llama 70B |
| Ollama | `ollama` | 本地模型 | 本地部署 |

**配置文件位置**：
```
D:\aimax\HermesWebUI_Package\hermes-webui\config\api_config.yaml
```

**API 配置格式**：
```yaml
provider: "openai"  # openai | ollama | custom
openai:
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  api_key: "sk-xxxxxxxxxxxxxxxxxxxx"
  default_model: "qwen-turbo"
```

**使用方式**：

```python
from hermes_llm_client import HermesLLMClient, create_hermes_sender

# 方式1：直接使用客户端
client = HermesLLMClient()
response = client.chat(role="user", content="你好")
print(response.content)

# 方式2：创建兼容 Coordinator 的发送函数
send_fn = create_hermes_sender(
    system_prompt="你是一个严格的技术导师...",
    reset_on_call=False  # 保持对话历史
)
reply = send_fn("user", "我的代码有什么问题？")
```

**测试命令**：
```bash
cd D:\aimax\skill\hermes-evolver\scripts
python hermes_llm_client.py
```

---



**五步→记忆映射**：

| 五步阶段 | 记忆层 | 存储内容 |
|---------|--------|---------|
| ①学习 | WARM层 | 新知识节点、原理性理解 |
| ②梳理 | DEEP层 | 能力地图、知识脉络 |
| ③补全 | HOT层 | 修正条目、缺口清单 |
| ④优化 | CORE层 | 纠错公式、决策路径 |
| ⑤融合 | SOUL层 | 一体化总结、进化历史 |

---

## 进化结果格式（含五步标注）

```json
{
  "evolution_id": "ev_20260422_abc123",
  "absorbed": [...],
  "corrected": [...],
  "extended": [...],
  "five_step_results": {
    "学习": "溯源底层原理，提取 N 条知识",
    "梳理": "盘点 N 个能力模块，识别 N 个缺口",
    "补全": "修补 N 条错误认知",
    "优化": "提炼 N 个纠错模式",
    "融合": "贯通归一，融合日志: fusion_YMD.md"
  },
  "next_frontier": ["深入理解...", "理论深化..."]
}
```

---

## 使用方式

### 方式一：直接调用（WorkBuddy Agent）

```bash
# 手动启动完整进化闭环
evolver run --manual

# 自动检测触发条件
evolver run

# 查看系统状态
evolver status
```

### 方式二：编程调用

```python
from hermes_evolver import HermesEvolver

evolver = HermesEvolver()
report = evolver.run(manual=True)

# 查看五步成果
for step, outcome in report["steps"]["evolution"]["five_step_results"].items():
    print(f"[{step}] {outcome}")
```

### 方式三：单独使用子模块

```python
# 单独自我复盘 + 五步计划生成
from hermes_evolver.scripts.reflector import Reflector
review = Reflector().perform_review()
print(review.five_step_plan)   # 五步计划

# 单独对话协调（五步驱动）
from hermes_evolver.scripts.coordinator import Coordinator
coord = Coordinator()
q1 = coord.build_learning_question(context)
q2 = coord.build_restructuring_question(context, hermes_reply)
```

---

## 触发器使用规范

| 场景 | 调用方式 |
|------|---------|
| 收到错误反馈 | `trigger_engine.record_error()` |
| 识别到知识盲区 | `trigger_engine.record_knowledge_gap()` |
| 任务执行失败 | `trigger_engine.record_task(success=False)` |
| 回答置信度低 | `trigger_engine.record_low_confidence()` |
| 性能明显下滑 | `trigger_engine.update_performance(85.0)` |
| 用户要求自省 | `trigger_engine.check_all(manual_trigger=True)` |

---

## 与其他技能的协作

| 技能 | 协作方式 |
|------|---------|
| `proactive-agent` | WAL 协议触发机制，共享 SESSION-STATE |
| `hermes-coach` | 复用 8维评分引擎和知识蒸馏器 |
| `memory-core` | DREAM 层整合，梦境巩固协议 |
| `self-improving-agent` | 错误日志 → 进化输入 |
| `evolving-agent` | 知识蒸馏结果 → 融合素材 |

---

## 文件结构

```
hermes-evolver/
├── SKILL.md                      # 本文件
├── scripts/
│   ├── config.yaml               # 五步框架配置 + 触发条件
│   ├── trigger.py                # 触发器引擎
│   ├── coordinator.py            # 五步对话协调器
│   ├── reflector.py              # 五步复盘 + 能力地图
│   ├── evolver.py                # 五步④⑤融合引擎
│   ├── memory_manager.py          # DREAM层记忆整合
│   └── orchestrator.py            # 主协调器（CLI入口）
├── references/
│   ├── WALKTHROUGH.md             # 详细操作手册
│   └── INTEGRATION.md             # 与其他技能集成指南
└── memory/
    ├── trigger/                  # 触发状态持久化
    ├── reflector/                # 复盘结果（含五步计划）
    ├── dialogues/                # Hermes 对话记录（含五步阶段标签）
    └── evolutions/               # 进化历史和成果（含五步成果）
        ├── corrections_*.md      # 认知修正日志
        ├── supplement_*.md        # 补全日志（五步③）
        ├── optimization_*.md      # 优化日志（五步④）
        └── fusion_*.md            # 融合日志（五步⑤）
```

---

## 注意事项

- **五步框架**：五步核心技能体系已完整嵌入，可通过 `config.yaml` 中的 `five_step_framework` 调整各步重点
- **Hermes 对话**：实际对话需要接入 Hermes LLM API，测试模式使用模拟函数
- **记忆依赖**：依赖 `memory-core` 的 DREAM 层路径（`~/.workbuddy/memory-core/`）
- **并发控制**：默认不允许同时运行多个进化周期
- **日志保留**：最多保留50条历史记录，超出自动清理
