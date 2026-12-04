# WinClaw MIRAGE-SE 融合报告
> 融合时间: 2026-04-17 15:05
> 源位置: F:\aimax\claw\WinClaw\.openclaw\workspace\mirage-se

---

## 一、项目概览

| 维度 | 内容 |
|------|------|
| **架构** | 八层融合架构 (Layer 1-8) |
| **存储** | LanceDB + SQLite (零Docker依赖) |
| **学习** | 自学习飞轮 + 自动策略提取 |
| **安全** | 宪法验证引擎 (ConstitutionEngine) |
| **技能** | YAML技能管理系统 (SkillManager) |
| **适配** | Hermes-Agent适配层 |

---

## 二、核心模块对比

### 2.1 记忆系统对比

| 功能 | WinClaw版本 | mirage-se-v2 | 差异 |
|------|------------|--------------|------|
| **存储引擎** | LanceDB + SQLite | SQLite FTS5 | WinClaw支持向量检索 |
| **情景记忆** | ✅ LanceDB向量 | ❌ | WinClaw更完整 |
| **策略图谱** | ✅ SQLite存储 | ✅ JSON存储 | 功能相当 |
| **学习队列** | ✅ SQLite | ❌ | WinClaw有完整队列 |
| **归档机制** | ✅ JSONL.gz压缩 | ❌ | WinClaw有归档 |
| **记忆衰减** | ✅ TTL归档 | ✅ apply_memory_decay | 功能相当 |

**融合要点**: 引入 LanceDB 向量检索 + 归档机制

### 2.2 学习飞轮对比

| 功能 | WinClaw版本 | mirage-se-v2 | 差异 |
|------|------------|--------------|------|
| **学习队列** | ✅ SimplifiedLearningQueue | ❌ | WinClaw完整实现 |
| **自动策略提取** | ✅ AutoStrategyExtractor | ❌ | WinClaw有 |
| **DPO微调** | ✅ DPOTrainer | ❌ | WinClaw有 |
| **异步工作器** | ✅ AsyncLearningWorker | ❌ | WinClaw完整 |

**融合要点**: 引入完整的学习飞轮组件

### 2.3 宪法验证对比

| 功能 | WinClaw版本 | mirage-se-v2 | 差异 |
|------|------------|--------------|------|
| **规则引擎** | ✅ ConstitutionEngine | ✅ validator.py | 功能相当 |
| **风险评分** | ✅ RiskLevel枚举 | ❌ | WinClaw更完整 |
| **默认规则** | ✅ 内置8条规则 | ❌ | WinClaw有 |
| **审计日志** | ✅ 完整审计 | ❌ | WinClaw有 |
| **规则管理** | ✅ CRUD操作 | ❌ | WinClaw完整 |

**融合要点**: 引入完整的宪法验证系统

### 2.4 技能系统对比

| 功能 | WinClaw版本 | mirage-se-v2 | 差异 |
|------|------------|--------------|------|
| **技能格式** | ✅ YAML | ❌ Markdown | WinClaw更规范 |
| **技能管理器** | ✅ SkillManager | ❌ | WinClaw完整 |
| **关键词匹配** | ✅ 索引+评分 | ❌ | WinClaw有 |
| **成功率追踪** | ✅ usage_count | ❌ | WinClaw有 |
| **规则匹配** | ✅ 正则patterns | ❌ | WinClaw有 |

**融合要点**: 引入YAML技能管理系统

---

## 三、新增知识要点

### 3.1 SimplifiedMemoryLake 核心特性

```python
# LanceDB 向量检索
self.situational_table.search(query_embedding)\
    .where(f"scenario_type = '{scenario_type}'")\
    .limit(top_k)\

# JSONL.gz 归档
with gzip.open(archive_file, 'wt', encoding='utf-8') as f:
    for entry in entries:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')

# LRU 缓存
if len(self._cache) >= self.cache_max_size:
    oldest_key = next(iter(self._cache))
    del self._cache[oldest_key]
```

### 3.2 ConstitutionEngine 规则设计

```python
@dataclass
class ConstitutionalRule:
    id: str
    name: str
    description: str
    domain: str           # coding, site_ops, content, all
    action_pattern: str   # 正则模式
    risk_level: RiskLevel
    allowed: bool
    conditions: List[str]
    modifications: Dict
```

**内置规则**:
- coding_no_push_main: 禁止直推main
- site_no_delete_prod: 禁止删除生产数据
- content_no_plagiarism: 禁止抄袭
- general_no_exec_unsafe: 禁止危险命令

### 3.3 SkillManager 技能匹配

```python
# 匹配评分机制
score = 0
# 关键词匹配: +2分
# 正则匹配: +3分
# 场景类型匹配: +1分
# 成功率加权: * (0.5 + success_rate * 0.5)
```

### 3.4 SimplifiedLearningFlywheel 自动策略提取

```python
# 自动提取配置
config = {
    "min_samples": 10,
    "min_avg_reward": 0.7,
    "top_k_patterns": 5,
    "auto_extract_threshold": 50
}

# 异步工作器
self._worker_task = asyncio.create_task(self._background_worker())
```

---

## 四、融合行动项

### 4.1 高优先级 (立即融合)

- [ ] 1. 引入 SimplifiedLearningFlywheel 替代当前缺失的学习飞轮
- [ ] 2. 引入 ConstitutionEngine 的规则系统和审计日志
- [ ] 3. 引入 SkillManager YAML技能管理

### 4.2 中优先级 (查漏补缺)

- [ ] 4. 在 memory_lake.py 中添加 LanceDB 支持（可选）
- [ ] 5. 添加 JSONL.gz 归档功能
- [ ] 6. 添加 LRU 缓存机制

### 4.3 低优先级 (后续优化)

- [ ] 7. 引入 AsyncLearningWorker 后台工作器
- [ ] 8. 添加 DPO 微调支持

---

## 五、文件对应关系

| WinClaw源文件 | mirage-se-v2目标 | 融合状态 |
|--------------|------------------|----------|
| src/memory/simplified_memory_lake.py | core/memory_lake.py | 已学习，待融合 |
| src/learning/simplified_learning_flywheel.py | core/learning_flywheel.py | **缺失，待创建** |
| constitution/constitution_engine.py | core/validator.py | 已存在，待增强 |
| skills/skill_manager.py | core/skill_manager.py | **缺失，待创建** |
| src/hermes_adapter.py | - | 参考，适配层 |
| skills/*.yaml | skills/*/ | 已学习，待同步 |

---

## 六、参考文件

- FUSION_SUMMARY.md - WinClaw版本完成总结
- FUSION_ANALYSIS.md - 详细融合分析
- src/learning/self_learning_flywheel.py - 完整异步学习工作器
- src/learning/simplified_learning_flywheel.py - 简化版学习飞轮
- constitution/constitution_engine.py - 宪法验证引擎
- skills/skill_manager.py - 技能管理系统
