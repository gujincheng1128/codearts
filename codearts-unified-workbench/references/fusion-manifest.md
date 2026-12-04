# 融合来源清单（fusion-manifest）

> 归档日期：2026-11-17 · 来源根：`G:\AiSof\skill`（实测 217 个技能目录，15 个无 SKILL.md 已跳过）
> 本清单是 `codearts-unified-workbench v1.0.0` 的融合来源审计记录。
> 可随时重建：`python scripts/fusion_pipeline.py fuse --root G:/AiSof/skill --out references/unified-plan.md`

## 一、用户点名清单（55 项，实际存在的处理结果）

| 用户指定 | 状态 | 分类 | 融合落点 |
|---|---|---|---|
| shortvideo-studio v1.2.8 | ✅ 已读 | 视频制作链 | 路由真源：统一参数集、路由决策表、积分确认、质量门禁 G1-G6 |
| jianying-automation v1.3.1 | ✅ 已读 | 视频制作链 | ffmpeg 无头剪辑 + 草稿生成；TTS 优先级降级链（doubao→sapi→none） |
| wbfilm v0.2.0 | ✅ 已读 | 视频制作链 | 一键出片；doctor 三级判读（FAIL 才阻断） |
| openfilm v1.0.0 | ✅ 已读 | 视频制作链 | film.html 内核规范真源；「同一 t 画同一帧」硬约束 |
| hypit | ✅ 已读 | 视频制作链 | 导演级复刻编排（参考片证据优先） |
| doubao-voice v1.1.0 | ✅ 已读 | 视频制作链 | 5 模式 TTS；音色库离线查询 |
| Remotion 套件 ×13 | ✅ 已读 | 视频制作链 | remotion-best-practices 统一路由 12 个细分；docs 检索范式 |
| ai-hub | ✅ 已读 | 工具与编排 | 本地 AI 目标接入矩阵 + 路由策略 |
| cli-anything-photoshop/wps/zotero | ✅ 存在 | 工具与编排 | CLI 化办公/文献工具（领域层引用） |
| xiaoxue-core v4.0.0 | ✅ 已读 | 自进化内核 | 七层记忆 L0-L7、统一进化引擎、知识蒸馏 |
| m3-integrated v1.0.0 | ✅ 已读 | 自进化/编码 | 五层记忆 + 三层飞轮 + 四角色 + 五步进化 |
| ai-coding-pipeline v1.0.0 | ✅ 已读 | 编码流程 | TDD 红绿重构 + ruff/mypy/pytest 验收门禁 |
| opencode-self-evolving-memory v1.0.0 | ✅ 已读 | 自进化内核 | 记忆 8 字段 gate、证据先固化再写入 |
| workbuddy-agent-self-evolution v1.0.0 | ✅ 已读 | 自进化内核 | 12+ 技能融合映射表（上游技能→落点） |
| TREA-self-evolution v5.0.0 | ✅ 已读 | 自进化内核 | 六层闭环+三层飞轮纯标准库实现（与 Dumate 5.0 同源） |
| opencode-self-evolution | ✅ 已读 | 自进化内核 | **三条铁律真源**：未验收不沉淀/预算内循环/补丁可回滚 |
| Dumate-self-evolution v5.0.0 | ✅ 已读 | 自进化内核 | 纯标准库可执行内核（unified_evo）、宪法网关、L2 晋级门禁 |
| dsh-self-evolution | ⚠ 无 SKILL.md（有 cli.py/config.yaml） | 工具与编排 | 仅作目录结构参考，未融合 |
| llm-api-tester | ✅ 已读 | 工具与编排 | 零依赖 API 批测范式 → 吸收为「探活再调用」护栏 |
| evolving-agent v2.3.1 | ✅ 已读 | 自进化内核 | 学习飞轮 + 多模型路由 + 定时调度 |
| mirage-se / dual-agent-evolution / huxia-evolution / huxia-hermes-dialogue / huxia-dual-evolution / agent-evolution-flywheel / four-roles / runtime-evolution / hermes-dialogue | ❌ 目录不存在 | — | 经扫描确认 `G:\AiSof\skill` 下无此目录；相关机制由 mirage-se-v2 / hermes-evolver / xiaoxue-core 覆盖 |
| mirage-se-v2 v2.3 | ✅ 已读 | 自进化内核 | 八层融合架构 + 三阶反思 + 因果归因 |
| huxia-core | ✅ 存在 | 自进化内核 | 知识蒸馏/版本管理要点（随 workbuddy 映射表引用） |
| hermes-agent-自进化机制 | ✅ 存在 | 自进化内核 | Hermes 三层飞轮/冻结记忆/分级加载 |
| hermes-evolver v2.0.0 | ✅ 已读 | 自进化内核 | **五步核心技能体系真源**（学习→梳理→补全→优化→融合 × 八步闭环） |
| code-review-checklist v3.0 | ✅ 已读 | 编码质量 | 五阶段核查、P0-P3 分级、「先读后改/改了必须验证」双铁律 |
| karpathy-guidelines | ✅ 已读 | 编码质量 | **四原则行为底座**：先思考/简洁优先/精准修改/目标驱动 |
| nvidia-model-switcher | ✅ 已读 | 工具与编排 | 模型切换插件（领域层引用） |
| loop-engineering / agent-loop-engineering | ✅ 已读 | 编码质量 | **Done/Done-with-Risk/Blocked 完成语义真源**；有界循环、停止门禁、Docs/ 状态持久化 |
| yun-super-evolution-agent v1.0.0 | ✅ 已读 | 自进化内核 | 六层闭环 + 八维评分真源（S/A/B/C/D） |
| dumate-gaokao-assistant / gaokao-volunteer-plus / zhangxuefeng-skill / gaokao-assistant | ✅ 存在 | 高考领域 | 领域技能层，不并入内核 |
| yanzi-hermes-workflow / yanzi-self-evolution v2.0.0 | ✅ 已读 | 自进化内核 | 常驻入口/按需执行分层加载架构 |
| yanzi-self-evolution_core_backup | ⚠ 无 SKILL.md | — | 备份目录，跳过 |
| TREA-hermes-unified v3.0.0 | ✅ 已读 | 自进化内核 | 触发检测引擎权重表（error/knowledge_gap/performance/time/proactive） |
| TREA-hermes-evolution | ✅ 存在 | 自进化内核 | TREA-Hermes 特性矩阵 |
| TREA-CI/CD-Pipeline | ⚠ 无根 SKILL.md（子目录有） | 编码质量 | CI/CD 流水线（领域层引用） |
| opencode-evolution-core | ✅ 存在 | 自进化内核 | 融合来源清单同 opencode-self-evolution |
| memos | ✅ 已读 | 工具与编排 | API 封装范式：JSON 错误输出 + 退出码纪律 |
| hermes-evolver/scripts | ✅ 存在 | 自进化内核 | config.yaml 结构参考 |
| D:\aimax\claw\.workbuddy\skills\four-roles / runtime-evolution | ❌ 路径不存在 | — | 由 m3-integrated 四角色、yun 闭环覆盖 |

## 二、额外吸收（扫描发现的高价值来源）

- **unified-media-evolution-orchestration / unified-three-layer-orchestration**（视频编排变体，并入视频链去重组）
- **m3-suite / longer-evo-core / unified_evo / eris-agent / eryun-core / prometheus / sisyphus**（自进化变体，进比对矩阵）
- **deer-* 系列**（数据/PPT/视频生成领域技能，领域层引用）
- 全部 217 个技能的完整机制脉络与去重组判定见 `unified-plan.md`。

## 三、去重结论（同类变体链 → 真源）

| 变体链 | 真源 | 其余变体处理 |
|---|---|---|
| 自进化内核（20+ 个） | Dumate/TREA 5.0（可执行）+ opencode-self-evolution（铁律） | 其余只读引用，机制映射进统一基座第 5 节 |
| 视频编排层 | shortvideo-studio（路由 only） | jianying/wbfilm/openfilm/hypit 引擎原地保留 |
| Remotion | remotion-best-practices（Router） | 12 个细分技能按需加载 |
| 编码流程 | karpathy 四原则 + code-review 五阶段 + agent-loop 三态完成 | ai-coding-pipeline 合并三者 |
| 记忆分层 | opencode-self-evolution 五层读写规则 | xiaoxue 七层 / m3 五层作为历史参考 |
