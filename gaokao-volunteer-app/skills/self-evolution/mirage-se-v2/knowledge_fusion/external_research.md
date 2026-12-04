# MIRAGE-SE 外部知识融合报告
> 融合时间: 2026-04-17 14:54
> 来源: 联网搜索 + 技能调研

---

## 一、核心知识来源

| 来源 | 关键贡献 |
|------|----------|
| **Hermes Agent** | Skill自动生成机制、混合持久记忆架构、闭环学习 |
| **Agent Memory 综述** | 三层记忆架构（短期/情景/语义）、Mem0/Zep对比 |
| **Agentic RAG** | 多步推理检索、动态工作流、知识锚定生成 |
| **Self-Evolving Agents Survey** | 单Agent优化路径、多Agent协作框架、领域落地 |

---

## 二、新增知识要点

### 2.1 Hermes Agent 闭环学习机制

```
用户任务 → Agent规划执行 → 成功 → 自动生成Skill文件 → 写入持久记忆
                                    ↓
                              评估效果 → 调整策略
                                    ↓
下次类似任务 → 直接加载Skill + 记忆 → 执行更快质量更高
```

**核心创新**: Skill文件 = 经验的结构化沉淀，来源是Agent自动生成，非人工编写

### 2.2 三层记忆架构 (新融合)

| 层级 | 内容 | 生命周期 | MIRAGE-SE对应 |
|------|------|----------|---------------|
| **短期记忆** | 上下文窗口、Message数组 | 会话级 | Layer1感知输入 |
| **情景记忆** | 历史事件、对话日志、经验轨迹 | 跨会话 | Layer2动态记忆沉淀 |
| **语义记忆** | 提炼事实、用户偏好、项目上下文 | 永久 | Layer2策略图谱 |

### 2.3 Mem0 长期记忆实现方案

```python
# 核心三阶段循环
提取阶段 → 向量化 → 存储 → 检索 → 注入Prompt
```

**最佳实践**:
- 记忆衰减机制（归档/折叠过时情景记忆）
- 处理矛盾信息（更新而非追加）
- 隐私隔离（user_id硬隔离）

### 2.4 Self-Evolving Agents 优化路径

```
单Agent优化: 行为优化 → 提示工程 → 记忆增强 → 工具调用
多Agent协作: 自动构建 → 协作优化 → 工作流自动化
领域落地:    生物医药/编程/金融/法律
评估体系:    基准测试 + LLM评估 + 安全对齐
```

---

## 三、融合到MIRAGE-SE的改进点

### 3.1 Layer2 记忆系统增强

| 改进项 | 来源 | 实现方向 |
|--------|------|----------|
| Skill自动生成机制 | Hermes | 任务完成后自动生成.md Skill文件 |
| 记忆衰减 | Mem0 | 添加TTL和访问频率权重 |
| 矛盾处理 | Mem0 | 新记忆覆盖旧冲突事实 |
| 三层记忆统一管理 | Agent Memory Survey | 短期/情景/语义统一向量索引 |

### 3.2 Layer6 自学习飞轮增强

| 改进项 | 来源 | 实现方向 |
|--------|------|----------|
| 合成数据生成 | Self-Evolving Survey | 失败轨迹→正负样本对 |
| DPO微调 | Hermes | 执行验证→偏好优化 |
| 课程学习调度 | Self-Evolving Survey | 按置信度自动排布训练难度 |

### 3.3 新增组件建议

```
新增组件:
├── skill_generator.py    # Hermes风格Skill自动生成
├── memory_decay.py       # Mem0风格记忆衰减
├── episodic_memory.py    # 情景记忆管理
└── semantic_memory.py    # 语义记忆管理
```

---

## 四、关键技术对比

### 4.1 记忆系统对比

| 框架 | 短期记忆 | 情景记忆 | 语义记忆 | 特色 |
|------|----------|----------|----------|------|
| **MIRAGE-SE** | ✅ 上下文窗口 | ✅ 经验轨迹 | ✅ 策略图谱 | 因果归因 |
| **Hermes** | ✅ 上下文窗口 | ✅ 会话日志 | ✅ 持久记忆 | Skill自动生成 |
| **Mem0** | ❌ | ✅ | ✅ | 向量检索封装 |
| **Agent Memory** | ✅ | ✅ | ✅ | 三层架构清晰 |

### 4.2 进化机制对比

| 框架 | 闭环学习 | 策略沉淀 |宪法约束 | 场景化 |
|------|----------|----------|---------|--------|
| **MIRAGE-SE** | ✅ | ✅ 策略图谱 | ✅ 验证网关 | ✅ 三大场景 |
| **Hermes** | ✅ | ✅ Skill文件 | ❌ | ❌ |
| **Self-Evolving Survey** | ✅ | ✅ | ❌ | 领域落地 |

---

## 五、行动项

- [ ] 1. 在 memory_lake.py 中添加 Skill 自动生成功能
- [ ] 2. 添加记忆衰减机制（TTL + 访问频率）
- [ ] 3. 实现三层记忆统一检索接口
- [ ] 4. 在 reflector.py 中添加矛盾记忆处理
- [ ] 5. 更新 SKILL.md 反映新的融合知识

---

## 六、参考资料

1. Hermes Agent 完全指南 (2026-04-15) - https://ofox.ai/zh/blog/hermes-agent-self-improving-ai-complete-guide-2026/
2. Agent内存管理进阶 (2026-04-08) - https://qubittool.com/zh/blog/ai-agent-memory-management
3. Awesome-AI-Memory - https://github.com/IAAR-Shanghai/Awesome-AI-Memory
4. Awesome-Self-Evolving-Agents - https://github.com/EvoAgentX/Awesome-Self-Evolving-Agents
5. 2025年Memory最全综述 - https://zhuanlan.zhihu.com/p/1985435669187825983
6. Evo-Memory - https://arxiv.org/abs/2511.20857
