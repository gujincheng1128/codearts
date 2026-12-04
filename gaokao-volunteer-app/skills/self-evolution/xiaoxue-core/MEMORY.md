# MEMORY.md - 精心整理的长期记忆

_来自每日笔记的精华智慧。定期回顾 memory/YYYY-MM-DD.md 文件，将值得永久保留的内容更新到本文档。_

_每日事件和会话笔记，请写到 memory/YYYY-MM-DD.md。_

## 用户偏好

- **称呼**：星空有你
- **沟通风格**：简洁直接，中文
- **技术偏好**：AI工具、技能管理、数据安全、自动化
- **主要项目**：高考志愿填报系统

## 决策与上下文

### 2026-07-18 路径迁移与技能安装

**决策**：将 xiaoxue-core 和 xiaoxue-hermes-dialogue 从旧路径迁移到当前 DuMate 技能安装目录

**位置**：
- 开发目录：`D:\AiSof\skill\xiaoxue-core\`
- 安装目录：`C:\Users\Administrator\AppData\Roaming\qianfan-desktop-app\qianfan_desk_xdg\579f4206172f44c084f669beec56d982\data\skills\user\xiaoxue-core\`

**路径迁移映射**：
- `G:/AiSoftware/Dumate/*` → `D:/AiSof/Dumate/*`
- `D:/Dumate/*` → `D:/AiSof/Dumate/*`
- `D:/aimax/skill` → `D:/AiSof/skill`
- `D:/aimax/claw/Hermes Agent` → `D:/AiSof/Hermes`
- 已删除目录（qianfan、shaxiang、.qclaw、lingjiespirit）从白名单移除

**核心能力**：
- 三层进化飞轮：技能(即时) → 记忆(任务后) → 系统(周期性)
- 七层记忆系统：L0会话→L1 HOT→L2 WARM→L3 COLD→L4 SOUL→L5 语义→L6 技能库→L7 元记忆
- 学习飞轮：经验收集 → 策略提取 → 能力沉淀
- 三阶反思：结果校验 → 路径归因 → 因果反事实
- Hermes对话：空闲检测 + 6种话题 + 知识蒸馏

**已实现模块**：
- `core/learning_flywheel.py` - 学习飞轮引擎
- `core/memory_lake.py` - 四层记忆系统
- `core/memory_v3.py` - 七层统一记忆系统
- `core/intent_analyzer.py` - 7层意图分析
- `core/reflection.py` - 三阶反思协议
- `core/constitution.py` - 宪法约束系统
- `scripts/orchestrator.py` - 主调度器

**权限白名单**：
- D:\AiSof\Dumate\.qianfan
- D:\AiSof\Dumate\工作区
- D:\AiSof\skill

## 经验教训

### 相关系统位置

| 系统 | 路径 | 用途 |
|------|------|------|
| 二云的记忆系统 | D:\DiamondMemory\ | 独立完整记忆系统 |
| 二云的技能系统 | D:\AiSof\skill\ | 技能开发目录 |
| DuMate 技能安装 | C:\Users\...\data\skills\user\ | DuMate 技能安装目录 |


[DuMate AI生成]