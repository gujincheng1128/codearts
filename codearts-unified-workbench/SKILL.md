---
name: codearts-unified-workbench
description: 多技能统一融合执行工作台。当任务同时需要多个技能时，不再分别执行再拼凑，而是自动走「加载→比对→融合→执行→释放」五阶段闭环：按功能分类载入技能机制清单、同类比对识别真源与变体、输出去重补漏的统一方案、预算内单轮执行、任务结束立即释放并归档。内置五步核心技能体系（学习→梳理→补全→优化→融合）与三条铁律。触发词：技能融合、多技能、统一执行、融合方案、比对学习、技能去重、加载技能、释放、归档、fusion。
version: "1.0.0"
license: MIT
compatibility: codearts
agent_created: true
metadata:
  mode: fusion-workbench
  entry: scripts/fusion_pipeline.py
  python: ">=3.9"
  dependencies: "无（纯标准库）"
  sources_root: G:\AiSof\skill
  source_count: 217
  tested: selftest 10/10 + 真实库 217 技能实测通过
---

# codearts-unified-workbench · 多技能统一融合执行工作台 v1.0.0

> 一句话：**多个同类技能不再分别执行再拼凑结果——一次加载、比对出真源、融合成一份统一方案、执行完立即释放。**

由 **217 个既有技能**（含 20+ 个自进化内核变体、8+ 个视频链技能、13 个 Remotion 套件等）按功能融合而成：
去重、补漏、可落地、可测试、可回滚。

---

## 1. 30 秒上手

```bash
cd C:/Users/Administrator/.codearts/skills/codearts-unified-workbench/scripts

# ① 扫描分类（默认来源根：../_sources，可用 --root 覆盖）
python fusion_pipeline.py scan --root "G:/AiSof/skill"

# ② 同类比对：相似度矩阵 TOP 对 + 变体去重组与真源判定
python fusion_pipeline.py compare --root "G:/AiSof/skill"

# ③ 融合：输出去重后的统一方案 markdown
python fusion_pipeline.py fuse --root "G:/AiSof/skill" --out ../references/unified-plan.md

# ④ 执行：五阶段状态机写 .fuse-work/state.json（预算内单轮）
python fusion_pipeline.py run --plan ../references/unified-plan.md

# ⑤ 释放：任务结束立即清理工作区，可选归档 release.log（幂等）
python fusion_pipeline.py release --archive ../references

# 自检（逻辑+边界+异常 10 项，离线零依赖）
python fusion_pipeline.py selftest
```

---

## 2. 何时使用

- 用户要求**同时使用多个技能**完成一个任务（如「做视频+配音+字幕+剪映草稿」）；
- 要求**技能融合/比对学习/取长补短**（如「把这几个自进化技能融合成一个」）；
- 要求**输出统一执行方案**而不是逐技能拼凑；
- 要求任务结束后**立即释放**技能上下文（不残留状态）。

单一技能能解决的任务，直接用该技能，**不必**走本流程（避免过度编排）。

---

## 3. 统一执行流程（五阶段闭环）

```
加载 load ──► 比对 compare ──► 融合 fuse ──► 执行 run ──► 释放 release
 技能清单      相似度矩阵       去重统一方案    预算内单轮     立即清理+归档
```

| 阶段 | 动作 | 失败时的正确行为 |
|------|------|------------------|
| ① 加载 | `scan` 一次性载入分类后的机制清单（frontmatter 解析 + 分类规则），**不逐个全文执行** | 缺失/损坏的技能跳过并记录警告，不中断 |
| ② 比对 | `compare` 输出组内相似度矩阵（TOP 100 对）+ 变体去重组，判定**真源** | 未知名抛 `KeyError`，先修正再比 |
| ③ 融合 | `fuse` 按分类合并机制脉络与清单条目，Jaccard ≥ 0.5 去重，输出统一方案 | 空技能集也输出最小可用方案 |
| ④ 执行 | `run` 按统一方案走五步进化，状态写 `state.json`；检测未释放/损坏旧状态时**重置不续跑** | 方案文件缺失抛 `FileNotFoundError` |
| ⑤ 释放 | `release` 删除 `.fuse-work/`，归档 `release.log`；**幂等**（不存在也算成功） | 状态损坏直接清理，不报错卡死 |

### 三条铁律（融合自 opencode-self-evolution，20 个源技能的共同漏洞修复）

1. **未验收，不沉淀。** 只有 `selftest`/实测通过的能力才写入技能库与长期记忆；推断只进易失层。
2. **预算内循环。** 轮数、时长、连续同类失败任一超限即 `BLOCKED` 交给人；禁止「再试一次」式无限循环。
3. **一切可回滚。** 任何技能修改留版本与证据；安装前备份原件，`rollback` 永远可用。

### 五步核心技能体系（融合自 hermes-evolver / m3-evolution，嵌入五阶段）

| 步骤 | 嵌入阶段 | 动作 |
|------|----------|------|
| ① 学习 | 加载 | 研学来源技能的底层原理与架构（不猜测，读原文） |
| ② 梳理 | 加载 | 分类地图：盘点能力边界与层级（scan 的分类输出） |
| ③ 补全 | 比对 | 识别盲区与缺口：变体链里谁缺什么，由真源补齐 |
| ④ 优化 | 融合 | 精简冗余（去重）、修正错误推理、统一规范 |
| ⑤ 融合 | 执行 | 贯通新旧，形成一体化方案并落地验证 |

---

## 4. 技能分类地图（217 个来源实测）

| 类别 | 数量 | 代表 | 融合结论 |
|------|------|------|----------|
| 视频制作链 | 21 | shortvideo-studio、jianying-automation、wbfilm、openfilm、hypit、doubao-voice、remotion-*（13） | **shortvideo-studio 是路由真源**（只做编排不实现）；Remotion 13 个由 `remotion-best-practices` 统一路由；openfilm/wbfilm 分工「内核规范 vs 一键出片」 |
| 自进化/闭环内核 | 60+ | xiaoxue-core、yanzi-self-evolution、yun-super-evolution-agent、TREA-*、Dumate-self-evolution、mirage-se-v2、opencode-self-evolution、m3-integrated 等 | 同源变体链最长。共识机制：六层闭环 + 八维评分 + 五层记忆 + 触发冷却 + 知识蒸馏 + 宪法网关。**最优实践**：opencode-self-evolution 的三条铁律与证据门；Dumate/TREA 5.0 的纯标准库可执行实现 |
| 编码流程与质量 | 30+ | ai-coding-pipeline、karpathy-guidelines、code-review-checklist、agent-loop-engineering、loop-engineering | Karpathy 四原则为行为底座；code-review 五阶段核查（P0-P3 分级）；agent-loop-engineering 的 Done/Done-with-Risk/Blocked 完成语义与 Docs/ 状态持久化 |
| 高考领域 | 4 | dumate-gaokao-assistant、gaokao-volunteer-plus、zhangxuefeng-skill、gaokao-assistant | 领域技能层，不并入内核，按需引用 |
| 工具与编排 | 40+ | ai-hub、llm-api-tester、nvidia-model-switcher、memos、cli-anything-*、dsh-self-evolution | ai-hub 做本地 AI 路由；llm-api-tester 提供零依赖 API 验活范式（已吸收进宪法护栏的「探活再调用」） |

> 完整清单、逐技能机制与去重组判定见 `references/unified-plan.md`（自动生成，可随时用 `fuse` 重建）。

---

## 5. 融合后的统一机制基座

所有多技能任务按以下基座执行（每个机制都来自实测过的来源技能，标注真源）：

| 机制 | 真源 | 规则 |
|------|------|------|
| 记忆分层 | opencode-self-evolution | HOT（任务内）/ WARM（7 天）/ COLD（importance ≥ 6 才晋升）/ SOUL（必须用户确认）/ DREAM（只存关系） |
| 完成判定 | agent-loop-engineering | 只有自动验证+功能验证证据足够才 `Done`；`Done with Risk` 必须写明局限；`Blocked` 必须说明缺什么 |
| 评分（参考项） | yun-hermes-workflow 八维 | **评分不替代完成门**，仅提示改进方向 |
| 触发冷却 | TREA/Dumate | 加权 ≥40 触发、≥60 高优、≥80 紧急可绕冷却；默认冷却 6h；`check()` 纯只读 |
| 知识蒸馏 | Dumate-self-evolution | 只沉淀「可复用路径」；同分类 Jaccard ≥ 0.92 合并；质量门禁阈值 ×0.6 |
| 安全护栏 | Dumate 宪法网关 | 危险命令拦截、路径白名单、写前备份、全量审计、trash > rm |
| 消耗确认 | shortvideo-studio | 任何云端/积分消耗动作先向用户确认，未确认不得调用 |
| API 探活 | llm-api-tester | 依赖外部 API 的链路先探活（验 key/验网络），降级路径常备（如 doubao → SAPI） |

---

## 6. 边界与防呆（动手前必读）

1. ✅ **只读融合来源**：`G:\AiSof\skill` 下所有技能目录一律只读；融合产物只写入本技能目录与用户技能安装目录。
2. ✅ **不重复造轮子**：领域实现（视频剪辑、TTS、高考数据）留原位，本技能只做路由与融合编排。
3. ✅ **路径覆盖**：默认来源根 `scripts/../_sources`，实际用 `--root` 指向技能库；换机无需改代码。
4. ✅ **编码兼容**：Windows GBK 控制台输出按原编码 + `errors=replace`，防崩溃；文件一律 UTF-8 读写。
5. ✅ **释放纪律**：`run` 之后必须 `release`；释放是幂等的，宁可多放一次，不可残留状态。
6. ✅ **回滚 = 删除本技能目录**，不触碰任何来源技能。

---

## 7. 测试与质量门禁

```bash
python scripts/fusion_pipeline.py selftest   # 10 项：逻辑+边界+异常
```

覆盖的边界用例：根目录缺失（`FileNotFoundError`）、root 是文件（`NotADirectoryError`）、
无 frontmatter 兜底、空目录跳过、隐藏目录忽略、空列表比对/融合、Jaccard 空串/相同串、
未知名比对（`KeyError`）、损坏状态重置、幂等释放、方案文件缺失。
**未过 selftest 不得安装，不得宣布完成。**

---

## 8. 安装与归档

- **安装位置**：`C:\Users\Administrator\.codearts\skills\codearts-unified-workbench\`
- **归档位置**：`references/unified-plan.md`（统一方案）、`references/fusion-manifest.md`（来源清单）、`references/release.log`（释放审计）
- **升级方式**：改 `scripts/fusion_pipeline.py` → 跑 `selftest` → 重新 `fuse` 刷新方案 → 记录版本。

## 9. 文件结构

```
codearts-unified-workbench/
├── SKILL.md                      # 本文件 — 统一执行方案 v1.0.0
├── scripts/
│   └── fusion_pipeline.py        # 五阶段引擎（scan/compare/fuse/run/release/selftest）
├── references/
│   ├── unified-plan.md           # 自动生成的去重融合方案（217 来源实测）
│   ├── fusion-manifest.md        # 来源清单与分类归档
│   └── release.log               # 释放审计（追加式 JSONL）
└── ARCHIVE.md                    # 归档记录（融合日期、来源数、自检结果）
```
