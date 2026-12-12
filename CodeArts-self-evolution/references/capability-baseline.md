# 能力层基线 · capability-baseline

> 由 longer-skill-fusion-engine 能力层对本批 61 个真实技能实测生成。
> 复用引擎 v2.2.0，未改动任何源技能。

- 扫描原始行数：111 → 唯一路径：76 → 存在：61
- 含 SKILL.md：54；驱动引擎加载路径：60
- 致命缺失：15（mirage-se / dual-agent-evolution / huxia-* / four-roles 等，非本批落地范围）

## 五类功能分类地图

| 类别 | 技能数 | 真源/融合结论 | 成员 |
|---|---|---|---|
| 自进化/闭环内核 | 23 | longer-evo-core（自有内核）+ opencode-self-evolution（三条铁律/证据门） | Dumate-self-evolution、SKILL.md for the Memos skill、TREA-hermes-evolution、TREA-hermes-unified、TREA-self-evolution、ai-hub、codearts-unified-workbench、dumate-gaokao |
| 工具与编排层 | 12 | ai-hub（本地 AI 路由）+ llm-api-tester（探活再调用范式） | >-、QuWork-unified-three-layer-orchestration、ai-coding-pipeline、cli-anything-photoshop、cli-anything-wps、code-review-checklist、dsh-self-evolution、evo-fusion、llm-a |
| 视频制作链 | 19 | shortvideo-studio（路由真源）+ remotion-best-practices（13 套件路由）+ openfilm（时间线内核） | doubao-voice、hypit、jianying-automation、openfilm、remotion-best-practices、remotion-captions、remotion-create、remotion-docs、remotion-interactivity、remotion-license、 |
| 编码流程与质量 | 3 | karpathy-guidelines（行为底座）+ code-review-checklist（P0-P3 门禁） | Agent Loop Engineering、karpathy-guidelines、loop-engineering |
| 高考领域技能 | 3 | gaokao-volunteer-plus（数据真源，领域层按需引用不并入内核） | gaokao-assistant、gaokao-volunteer、zhangxuefeng-perspective |

## 能力层五步产出（引擎实测）

### learn（40 项）
- **2024→2025**
- **529**
- **h9**
- **严重通胀**
- **中外合作办学**
- **中度通胀**
- **中等**
- **位次**
- #
- 1
- 10
- 11

### inventory（52 项）
- longer-evo-core_v1.0.1_20261117_120608@1.0.1 (126L)
- opencode-evo-fusion@1.2.0 (159L)
- codearts-unified-workbench@1.0.0 (170L)
- QuWork-unified-three-layer-orchestration@1.0.0 (42L)
- shortvideo-studio@1.2.8 (469L)
- jianying-automation@1.3.1 (172L)
- wbfilm@0.2.0 (103L)
- openfilm@1.0.0 (103L)
- hypit@x (328L)
- doubao-voice@1.1.0 (376L)
- remotion-best-practices@4.0.543 (122L)
- remotion-captions@4.0.543 (42L)

### gap（6 项）
- frontend
- backend
- scripting
- local_ai
- environment
- permissions

### optimize（4 项）
- merge redundant set: Dumate-self-evolution, TREA-self-evolution
- merge redundant set: TREA-hermes-unified, yanzi-hermes-workflow
- review low-coverage skill: remotion-upgrade
- review low-coverage skill: remotion-license

### integrate（2 项）
- unified flow across 52 skills -> 2 redundancy groups removed
- one execution plan; skills loaded on demand and released at task end
