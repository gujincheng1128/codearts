# Unified-Evolution-Agent

> 统一自进化 Agent 框架 - 融合8个优秀自进化技能的最佳实践

## 快速开始

### 安装

```bash
# 克隆仓库
git clone https://github.com/your-org/unified-evolution-agent.git
cd unified-evolution-agent

# 安装依赖
pip install -r requirements.txt
```

### 基础使用

```python
from unified_evolution_agent import UnifiedEvolutionAgent

# 初始化
agent = UnifiedEvolutionAgent(
    base_path="./data",
    enable_learning=True,
    enable_evolution=True,
    enable_karpathy=True,
    enable_constitution=True
)

# 执行任务
result = agent.execute(
    query="修复Python代码中的TypeError错误",
    domain="coding"
)

print(result.output)
```

## 核心特性

### 🔄 三层飞轮 × 五步进化

- **第一层**：运行时即时进化（快循环）
- **第二层**：系统级全局进化（中循环）
- **第三层**：底层模型自训练（慢循环）

### 🧠 五层记忆架构

- L0: 冻结系统提示记忆
- L1: 会话归档
- L2: 技能库记忆
- L3: 向量检索
- L4: 用户画像

### 👥 四角色协作

- Orchestrator（协调者）
- Researcher（研究专家）
- Builder（工程师）
- Writer（作家）

### ⚖️ Karpathy 编程原则

- Think Before Coding
- Simplicity First
- Surgical Changes
- Goal-Driven Execution

### 🛡️ 宪法验证网关

- 代码调试域
- 网站运维域
- 内容创作域

## 文档

- [SKILL.md](./SKILL.md) - 完整技能文档
- [config.yaml](./config.yaml) - 配置文件
- [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) - 架构设计（待创建）

## 融合来源

| 来源 | 版本 | 融合内容 |
|------|------|---------|
| hermes-agent | - | 三层飞轮 + 五层记忆 |
| hermes-evolver | v2.0.0 | 五步进化体系 |
| evolving-agent | v2.3.1 | 工具注册表 + 宪法验证 |
| mirage-se-v2 | v2.3-winclaw | 八层架构 + 三阶反思 |
| xiaoxue-self-evolution | v3.6 | 四角色协作 + 15工具 |
| yanzi-self-evolution | v1.0.0 | Karpathy原则 + 配置 |
| self-improving-agent | - | 轻量日志 + Hook |

## 许可证

MIT

---

**Unified-Evolution-Agent** — 让AI真正学会自我学习、自我进化、自我超越
