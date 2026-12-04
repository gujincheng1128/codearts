# OpenCode 超级融合技能 — 融合分析报告

> 创建时间: 2026-05-10
> 融合版本: v2.0.0
> 分析来源: 20+ 自进化Agent技能体系

---

## 一、分析范围

本次融合分析了以下目录的全部技能文件：

| # | 来源路径 | 关键文件 | 行数 |
|---|---------|---------|------|
| 1 | G:\AiSoftware\skilll\yanzi-hermes-workflow\ | SKILL.md + 9个脚本 | 329+ |
| 2 | G:\AiSoftware\skill\yun-unified-evolution-agent\ | SKILL.md + config.yaml + README | 541+ |
| 3 | D:\aimax\claw\WinClaw\.openclaw\workspace\mirage-se\ | skills/skill_system.py, skill_manager.py, core/**, learning/**, safety/** | 3000+ |
| 4 | G:\AiSoftware\skill\xiaoxue-self-evolution\ | SKILL.md | 231 |
| 5 | G:\AiSoftware\skill\TREA-hermes-unified\ | SKILL.md | 232 |
| 6 | G:\AiSoftware\skill\TREA-hermes-evolution\ | SKILL.md | 86 |
| 7 | G:\AiSoftware\skill\yun-hermes-workflow\ | SKILL.md + README + 6个脚本 | 199+ |
| 8 | D:\aimax\claw\.workbuddy\skills\runtime-evolution\ | SKILL.md + 3个脚本 | 161+ |
| 9 | G:\AiSoftware\skill\xiaoxue-hermes-workflow\ | SKILL.md | 373 |
| 10 | G:\AiSoftware\skill\xiaoxue-hermes-dialogue\ | SKILL.md + scripts | 266+ |
| 11 | G:\AiSoftware\skill\xiaoxue-evolution\ | SKILL.md (DEPRECATED) | 234 |
| 12 | G:\AiSoftware\skill\xiaoxue-core\ | SKILL.md + core/*.py | 198+ |
| 13 | G:\AiSoftware\skill\hermes-agent-自进化机制\ | SKILL.md | 543 |
| 14 | G:\AiSoftware\skill\_archived\agent-evolution-flywheel\ | SKILL.md | 189 |
| 15 | D:\aimax\opencode\op\.opencode\skills\code-automation\ | SKILL.md | 831 |
| 16 | D:\aimax\opencode\op\.opencode\skills\opencode-self-evolution\ | SKILL.md v1.0.0 | 134 |

---

## 二、核心对比矩阵

| 能力领域 | yanzi | yun-unified | mirage-se | xiaoxue | TREA | runtime | code-auto |
|---------|-------|------------|-----------|---------|------|---------|-----------|
| 六层闭环 | ★★★★★ | ★★★★ | ★★ | ★★★ | ★★★★★ | - | - |
| 八维度评分 | ★★★★★ | ★★★ | ★★★ | ★★★★ | ★★★★ | - | - |
| 触发检测 | ★★★★★ | ★★★ | ★★★ | ★★★ | ★★★★ | ★★★ | - |
| 知识蒸馏 | ★★★★★ | ★★★ | ★★★ | ★★★ | ★★★★ | - | - |
| 去重引擎 | ★★★★★ | - | - | - | ★★★★ | - | - |
| 复用引擎 | ★★★★★ | - | - | - | ★★★ | - | - |
| 三层飞轮 | - | ★★★★★ | ★★★ | ★★★★ | - | - | - |
| 五步演化 | ★★★★ | ★★★★★ | ★★ | ★★★ | - | - | - |
| 宪法安全 | - | ★★★ | ★★★★★ | ★★ | - | - | - |
| 策略图谱 | - | - | ★★★★★ | - | - | - | - |
| 因果反思 | - | - | ★★★★★ | ★★★ | - | - | - |
| 四角色协作 | - | ★★★★ | - | ★★★★★ | - | - | - |
| 15工具 | - | ★★★ | - | ★★★★★ | - | - | - |
| 代码生成 | - | - | - | - | - | - | ★★★★★ |
| 代码审查 | - | - | - | - | - | - | ★★★★★ |
| 重构 | - | - | - | - | - | - | ★★★★★ |
| 测试生成 | - | - | - | - | - | - | ★★★★★ |
| Karpathy原则 | - | ★★★ | - | ★★★ | - | - | - |
| 运行时监控 | - | - | - | - | - | ★★★★★ | - |
| 局部补丁 | - | - | - | - | - | ★★★★★ | - |
| 踩坑检测 | - | - | - | - | - | ★★★★★ | - |
| 动态路由 | - | - | ★★★★★ | - | - | - | - |
| 学习飞轮 | - | ★★★ | ★★★★★ | ★★★★ | - | - | - |
| 梦境巩固 | ★★★★ | - | - | - | ★★ | - | - |

---

## 三、融合决策

### 3.1 架构选择

| 决策 | 选择来源 | 理由 |
|------|---------|------|
| 八层架构 | yun-unified-evolution-agent | 最完整的层级划分，覆盖从感知到安全的全部维度 |
| 六层闭环 | yanzi-hermes-workflow | 最完整的工作流引擎，Observe→Reuse→Execute→Reflect→Deposit→Flow |
| 融合扩展 | 增加Layer 3(代码自动化)和Layer 1底层(运行时监控) | 补全编码生命周期和实时进化能力 |

### 3.2 核心引擎选择

| 组件 | 主来源 | 增强来源 |
|------|--------|---------|
| 工作流引擎 | yanzi-hermes v3.1 (六层闭环) | TREA-hermes-unified (标准化API) |
| 进化引擎 | yun-unified (三层飞轮×五步) | mirage-se (策略图谱+因果反思) |
| 评分系统 | yanzi (八维度评分) | mirage-se (三阶反思) |
| 安全网关 | mirage-se (宪法验证) | yun-unified (三域规则) |
| 记忆系统 | mirage-se (SQLite+FTS5+向量) | yun-unified (五层分层) |
| 代码引擎 | code-automation (全生命周期) | karpathy-guidelines (编码原则) |
| 运行时引擎 | runtime-evolution (监控/补丁) | yanzi (触发检测) |
| 角色协作 | xiaoxue (四角色) | yun-unified (Orchestrator核心) |

### 3.3 去重策略

| 重复内容 | 保留选择 | 理由 |
|---------|---------|------|
| 五步演化(yanzi)×五步演化(yun-unified) | yun-unified版本 | 更细粒度，与三层飞轮对齐 |
| 触发检测(yanzi)×触发检测(mirage-se) | yanzi版本 | 5维度加权评分更完整 |
| 去重(SHA256+Jaccard)多处出现 | yanzi版本 | 实现最完整，阈值体系最成熟 |
| 知识蒸馏五分类多处出现 | yanzi版本 | 分类最清晰，评价体系完整 |
| 进化等级体系多处出现 | yanzi版本 | 6级分级最细化 |

---

## 四、融合后新能力

融合后新增的**跨来源组合能力**（单一来源不具备的）：

1. **八层架构 + 六层闭环**: 将工作流引擎置于第4层，形成"架构即流程"
2. **三层飞轮 + 运行时监控**: L1层级注入runtime-evolution的实时监控/补丁能力
3. **代码自动化 + Karpathy原则**: 代码全生命周期受编码四原则约束
4. **宪法安全 + 代码审查**: 安全规则自动嵌入代码审查流程
5. **四角色 + 六层闭环**: Execute阶段由四角色协作完成，而非单体执行
6. **触发检测 + 踩坑检测**: 运行时错误直接作为进化触发信号
7. **知识蒸馏 + 策略图谱**: 蒸馏出的知识自动成为策略图谱节点

---

## 五、安装位置

- **技能文件**: `.opencode/skills/opencode-self-evolution/SKILL.md`
- **分析报告**: `.opencode/skills/opencode-self-evolution/references/FUSION_ANALYSIS.md`
- **融合归档**: 本文档同时记录所有来源的分析

---

## 六、归档记录

| 项目 | 内容 |
|------|------|
| 技能名称 | opencode-self-evolution |
| 融合版本 | v2.0.0 |
| 融合日期 | 2026-05-10 |
| 融合来源数 | 20+ |
| 覆盖层级 | 8层 |
| 核心模块 | 六层闭环 / 三层飞轮×五步演化 / 四角色协作 / 八维度评分 / 宪法验证 / 代码自动化 / 运行时监控 |
| 工具数量 | 15个真实工具 |
| 触发词 | 30+ |
