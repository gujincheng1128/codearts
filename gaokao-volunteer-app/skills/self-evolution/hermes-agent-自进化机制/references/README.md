# Hermes Agent 自进化机制 - 参考资料

本目录存放与 Hermes Agent 自进化机制研究相关的补充材料和参考文档。

---

## 官方资源

### 核心文档
- **官方文档**：https://hermes-agent.nousresearch.com/docs/
- **GitHub 主仓库**：https://github.com/NousResearch/hermes-agent
- **自进化仓库**：https://github.com/NousResearch/hermes-agent-self-evolution
- **Skills Hub**：https://agentskills.io / https://hermeshub.xyz

### 中文资源
- **官方中文站**：https://hermesagentai.cn/
- **技术深潜文章**：https://jishuzhan.net/article/2044220591486599170

---

## 核心技术概念

### 三层进化飞轮
1. **运行时即时进化**（快循环）
   - 自动技能生成
   - 补丁式技能迭代
   - 跨会话记忆检索

2. **系统级全局进化**（中循环）
   - GEPA 提示反向传播
   - DSPy 自动提示优化
   - 全局技能筛选

3. **底层模型自训练**（慢循环）
   - 轨迹回流训练
   - Atropos RL 环境
   - SFT/DPO数据反哺

### 五层记忆架构
- **L1** 冻结系统提示记忆（MEMORY.md + USER.md）
- **L2** 会话归档（SQLite + FTS5）
- **L3** 技能库记忆（SKILL.md）
- **L4** 外部记忆提供商（Hindsight/Honcho/Mem0 等）
- **L5** 元记忆/进化日志

### 关键机制
- **Success-Driven Learning**：成功驱动学习闭环
- **Periodic Nudge**：周期性反思触发器
- **Patch 优先**：增量修改而非全量重写
- **四级渐进加载**：Tier 0-3 按需加载策略
- **双 Agent 体系**：运行时 Agent + 进化 Agent

---

## 对比清单

### Hermes vs 传统 Agent

| 维度 | Hermes | 传统 Agent |
|------|--------|----------|
| 进化本质 | 三层闭环全进化 | 静态权重 |
| 学习触发 | 所有任务完成即学习 | 仅失败纠错 |
| 经验复用 | 自动封装技能 | 无经验沉淀 |
| 记忆机制 | 五层持久记忆 | 会话结束清空 |
| 模型反哺 | 轨迹回流微调 | 无数据回流 |

---

## 应用借鉴要点

### 可借鉴的设计
1. 分层记忆架构（热/温/冷数据分离）
2. 四级渐进加载（控制 token 成本）
3. Patch 优先策略（保障稳定性）
4. Periodic Nudge（自主管理记忆）
5. 双 Agent 体系（运行时 + 进化分离）

### 工程权衡
- Token 效率是核心约束
- 冻结缓存稳定性（固定内容 + 固定格式）
- 开放标准（拒绝厂商锁定）

---

## 相关技能推荐

- `ai-agent-基础概念` - AI Agent 基础概念与架构
- `llm-微调技术` - LLM 微调与持续学习技术
- `记忆系统设计` - AI 系统记忆架构设计模式
- `提示工程最佳实践` - 提示优化与反向传播技术

---

## 维护记录

| 日期 | 更新内容 | 更新人 |
|------|---------|-------|
| 2026-04-21 | 初始版本，整理参考资料 | 艳子 |
