# OpenCode 超级融合技能体系 v2.0

> 整合 20+ 自进化技能体系的完整 Python 实现

## 架构概览

```
opencode-self-evolution/
├── SKILL.md                  # 超级融合技能定义 (架构文档)
├── README.md                 # 本文件
├── core/                     # 核心模块
│   ├── __init__.py          # 模块初始化
│   ├── workflow.py          # 六层闭环工作流引擎
│   ├── evolution.py         # 三层飞轮 × 五步演化引擎
│   ├── memory.py            # 五层记忆管理系统
│   ├── scoring.py           # 八维度质量评分引擎
│   ├── constitution.py      # 宪法安全网关
│   └── tools.py             # 15 工具集成注册表
├── scripts/                  # 执行脚本
│   ├── __init__.py
│   └── evolve_run.py        # 进化闭环启动脚本
├── memory/                   # 记忆存储目录
│   ├── __init__.py
│   ├── evolutions/          # 进化记录
│   ├── reflections/         # 反思记录
│   └── dialogues/           # 对话记录
└── references/              # 融合来源参考
    └── FUSION_ANALYSIS.md   # 融合分析报告
```

## 核心模块

### 1. WorkflowEngine - 六层闭环工作流

**文件**: `core/workflow.py`

实现完整的六层闭环工作流：

| 层级 | 阶段 | 功能 |
|------|------|------|
| 1 | Observe | 观察与感知：场景识别、上下文收集 |
| 2 | Reuse | 复用匹配：关键词/正则/语义匹配 |
| 3 | Execute | 执行：四角色协作 |
| 4 | Reflect | 反思：八维度质量评分 |
| 5 | Deposit | 沉淀：知识蒸馏 + 去重 |
| 6 | Flow | 流转：流程控制、统计、进化触发 |

**用法**:
```python
from core.workflow import WorkflowEngine

workflow = WorkflowEngine()
result = workflow.run("帮我写一个 Python 函数")
```

### 2. EvolutionEngine - 三层飞轮 × 五步演化

**文件**: `core/evolution.py`

三层飞轮：

| 层级 | 周期 | 触发 | 输出 |
|------|------|------|------|
| L1 运行时即时 | 任务级 | 工具>5次/错误恢复 | 局部补丁、踩坑记录 |
| L2 系统级全局 | 20 次 | Periodic Nudge / GEPA | 提示优化、技能淘汰 |
| L3 底层 | 天级 | 批量轨迹导出 | SFT/DPO 训练数据 |

五步演化：

1. **学习** - 提取成功/失败模式
2. **梳理** - 盘点存量能力、识别盲区
3. **补全** - 生成补充策略
4. **优化** - GEPA 系统级优化
5. **融合** - 梦境巩固、跨记忆关联

**用法**:
```python
from core.evolution import EvolutionEngine

evolution = EvolutionEngine()
trigger = evolution.check_evolution()
if trigger.should_evolve:
    result = evolution.execute_evolution(trigger)
```

### 3. MemoryManager - 五层记忆管理

**文件**: `core/memory.py`

五层记忆：

| 层级 | 名称 | 存储 | 内容 |
|------|------|------|------|
| L0 | 提示记忆 | MEMORY.md + USER.md | 项目配置、用户偏好 |
| L1 | 会话归档 | SQLite + WAL + FTS5 | 历史对话、执行轨迹 |
| L2 | 技能库 | skills/{domain}/*.yaml | 所有技能文件 |
| L3 | 向量检索 | TF-IDF/LanceDB | 语义搜索、长记忆召回 |
| L4 | 用户画像 | user_profile.json | 偏好追踪、个性化服务 |

**用法**:
```python
from core.memory import MemoryManager

memory = MemoryManager()
memory.store_memory("key", "value", category="experience")
results = memory.search("query", category="method")
```

### 4. ScoringEngine - 八维度质量评分

**文件**: `core/scoring.py`

评分维度：

| 维度 | 权重 | 评估重点 |
|------|------|----------|
| 对话深度 | 20% | 消息长度、分析深度、逻辑层次 |
| 知识广度 | 15% | 分类覆盖率、多角度引用 |
| 新颖性 | 15% | 创新指标、技术细节 |
| 可信度 | 15% | 确定性表达、验证程度 |
| 知识密度 | 10% | 知识点数量、信息浓度 |
| 多样性 | 5% | 多角度分析、替代方案 |
| 可行动性 | 10% | 具体步骤、实施方案 |
| 深度分析 | 10% | 逻辑清晰度、因果推导 |

等级评定：S(≥90) | A(≥75) | B(≥60) | C(≥40) | D(<40)

**用法**:
```python
from core.scoring import ScoringEngine

scoring = ScoringEngine()
score, dimensions, grade = scoring.evaluate("内容文本")
```

### 5. ConstitutionGuard - 宪法安全网关

**文件**: `core/constitution.py`

三域安全规则：

| 领域 | 核心规则 |
|------|----------|
| 代码调试 | 禁止直推 main / 禁止硬编码密钥 / 复杂度限制 |
| 网站运维 | 默认只读 / 写入前备份 / Dry-Run+审批 |
| 内容创作 | 敏感词过滤 / 版权检查 / 事实核查 |

**用法**:
```python
from core.constitution import ConstitutionGuard, DomainType

guard = ConstitutionGuard()
result = guard.validate("git push main", DomainType.CODING)
if not result.is_safe:
    print("阻止操作!")
```

### 6. ToolsRegistry - 15 工具集成

**文件**: `core/tools.py`

工具类别：

| 类别 | 工具 | 平均耗时 |
|------|------|----------|
| 文件操作 | read, write, edit, mkdir, delete, copy, file_info, list_dir | 0.3-5ms |
| 搜索操作 | glob, grep | 0.5-35ms |
| 系统操作 | bash | 60-90ms |
| 网络操作 | websearch, webfetch | 100-500ms |
| 记忆操作 | search_memory, store_memory | <1ms |

**用法**:
```python
from core.tools import ToolsRegistry

tools = ToolsRegistry()
result = tools._read_file("path/to/file.txt")
```

## 快速开始

### 安装

```bash
# 克隆项目
git clone <repo-url>
cd opencode-self-evolution

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows
```

### 使用进化闭环启动脚本

```bash
# 单次任务
python scripts/evolve_run.py --input "帮我写一个 Python 函数"

# 多次迭代
python scripts/evolve_run.py --input "测试任务" --iterations 5

# 详细日志
python scripts/evolve_run.py --input "复杂任务" --verbose
```

### 编程调用

```python
from core.workflow import WorkflowEngine
from core.evolution import EvolutionEngine
from core.memory import MemoryManager
from core.scoring import ScoringEngine
from core.constitution import ConstitutionGuard
from core.tools import ToolsRegistry

# 初始化所有模块
memory = MemoryManager()
scoring = ScoringEngine()
workflow = WorkflowEngine(memory_manager=memory, scoring_engine=scoring)
evolution = EvolutionEngine(memory_manager=memory, scoring_engine=scoring)
constitution = ConstitutionGuard()
tools = ToolsRegistry()

# 执行任务
result = workflow.run("用户输入")
print(f"质量评分: {result['reflection']['quality_score']}")
print(f"质量等级: {result['reflection']['quality_grade']}")
```

## 架构设计

### 八层融合架构

```
Layer 8: 安全对齐治理 (Constitution)
Layer 7: 自进化引擎 (三层飞轮 × 五步演化)
Layer 6: 增强学习飞轮
Layer 5: 元认知反思层 (八维度质量评分)
Layer 4: 行动执行 (六层闭环 + 四角色协作)
Layer 3: 代码全生命周期自动化
Layer 2: 动态记忆系统 (五层记忆)
Layer 1: 感知意图层 (场景识别 + 触发检测)
```

### 六层闭环工作流

```
Observe → Reuse → Execute → Reflect → Deposit → Flow
```

### 三层进化飞轮

```
L1: 运行时即时 (任务级)
  └─ 工具>5次触发
  └─ 局部补丁、踩坑记录

L2: 系统级全局 (20次)
  └─ Periodic Nudge
  └─ 提示优化、技能淘汰

L3: 底层模型 (天级)
  └─ 批量轨迹导出
  └─ SFT/DPO 训练数据
```

## 关键阈值

| 阈值类别 | 值 | 说明 |
|----------|----|------|
| 去重阈值 | 0.85 | Jaccard 相似度 > 0.85 视为重复 |
| 复用匹配阈值 | 0.6 | 匹配分 > 0.6 才推荐复用 |
| 质量合格线 | 60 | < 60 视为失败 |
| 沉淀门槛 | 70 | 质量 > 70 才沉淀 |
| 触发演化阈值 | 40 | > 40 启动演化 |
| 复用率目标 | > 30% | 成功复用比例 |
| 沉淀率目标 | > 50% | 高质量输出沉淀比例 |
| 工具调用阈值 | > 5 | 触发技能生成 |

## 融合来源

本项目的代码实现融合了以下 20+ 自进化技能体系：

- **yanzi-hermes-workflow** v3.1.0 - 六层闭环 + 八维度评分 + 触发检测
- **yun-unified-evolution-agent** v1.0.0 - 八层架构 + 三层飞轮 × 五步演化
- **mirage-se** v2.3 - 三阶反思 + 策略图谱 + 动态路由
- **xiaoxue-self-evolution** v3.6 - 四角色协作 + 15 真实工具
- **TREA-hermes-unified** v3.0.0 - 统一闭环引擎 + 标准化 API
- **runtime-evolution** v1.0.0 - 工具调用监控 + 踩坑检测 + 局部补丁
- **code-automation** v1.0.0 - 代码生成 + 审查 + 重构 + 测试生成
- **karpathy-guidelines** - 编码四原则
- **hermes-evolver** v2.0.0 - 五步核心技能体系 + 八步闭环
- **evolving-agent** v2.3.1 - 工具注册表 + 宪法验证 + 多模型路由

## 版本历史

| 版本 | 日期 | 更新内容 |
|------|------|----------|
| v2.0.0 | 2026-05-10 | **完整 Python 实现**：六层闭环、三层飞轮、八维评分、宪法安全、五层记忆、15 工具集成 |
| v1.0.0 | 2026-05-10 | 初始版本（架构文档） |

## 贡献

欢迎提交 PR 或 Issue！

## 许可

MIT License
