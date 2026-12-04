"""
Hermes V3 自进化闭环引擎 - 完整融合版
整合：六层闭环 + 八步演化 + 八维度评分 + 触发检测 + 知识蒸馏

基于：
1. hermes.py (D:\aimax\minimax\minimax\工作路径\hermes\hermes.py)
2. hermes-workflow SKILL.md (G:\AiSoftware\skill\hermes-workflow\SKILL.md)

架构：
┌─────────────────────────────────────────────────────────────┐
│                     触 发 层 (Trigger)                       │
├─────────────────────────────────────────────────────────────┤
│                     六 层 闭 环 (Workflow)                   │
│  Observe → Reuse → Execute → Reflect → Deposit → Flow      │
├─────────────────────────────────────────────────────────────┤
│                   八 步 演 化 (Evolution)                    │
│  ①学习 ②梳理 ③补全 ④优化 ⑤融合 → 梦境巩固                  │
├─────────────────────────────────────────────────────────────┤
│                   八 维 评 分 (Scoring)                      │
├─────────────────────────────────────────────────────────────┤
│                   知 识 蒸 馏 (Distillation)                 │
└─────────────────────────────────────────────────────────────┘
"""
from datetime import datetime
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field

# 导入子模块
from deduplication import DeduplicationEngine, DeduplicationResult
from reuse_matcher import ReuseEngine, ReuseMatch
from quality_scorer_v2 import QualityScorerV2, QualityResultV2
from trigger_engine import TriggerEngine, TriggerDecision
from knowledge_distiller import KnowledgeDistiller, DistillationResult


@dataclass
class ObservedContext:
    """观察上下文"""
    user_input: str
    scene_type: str
    intent: str
    entities: List[str]
    keywords: List[str]
    related_memories: List[str]
    sentiment: str


@dataclass
class HermesResult:
    """Hermes 处理结果"""
    response: str
    success: bool
    
    # 六层闭环结果
    observed: ObservedContext
    reuse_match: ReuseMatch
    quality: QualityResultV2
    dedup: DeduplicationResult
    
    # 指标
    metrics: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvolutionResult:
    """演化结果"""
    triggered: bool
    trigger_decision: TriggerDecision
    steps_completed: List[str]
    knowledge_distilled: Optional[DistillationResult]
    improvements: List[str]


class HermesV3:
    """
    Hermes V3 自进化闭环引擎
    
    核心功能：
    1. 六层闭环工作流
    2. 八步自演化（触发检测）
    3. 八维度质量评分
    4. 知识蒸馏与去重
    """
    
    def __init__(self):
        # 初始化子引擎
        self.dedup_engine = DeduplicationEngine()
        self.reuse_engine = ReuseEngine()
        self.quality_scorer = QualityScorerV2()
        self.trigger_engine = TriggerEngine()
        self.distiller = KnowledgeDistiller()
        
        # 统计
        self._total_interactions = 0
        self._reuse_hits = 0
        self._dedup_count = 0
        self._evolutions = 0
        self._quality_history: List[float] = []
    
    # ============== 六层闭环 ==============
    
    def run(
        self,
        user_input: str,
        scene_type: str = "general",
        execute_func: Callable = None,
        context: Dict[str, Any] = None
    ) -> HermesResult:
        """
        执行六层闭环
        
        流程：Observe → Reuse → Execute → Reflect → Deposit → Flow
        """
        self._total_interactions += 1
        
        # 1. Observe（观察）
        observed = self._observe(user_input, scene_type, context)
        
        # 2. Reuse（复用）
        reuse_match = self.reuse_engine.find_best_match(
            observed.user_input,
            observed.scene_type,
            observed.keywords
        )
        if reuse_match.is_matched:
            self._reuse_hits += 1
        
        # 3. Execute（执行）
        response = self._execute(observed, reuse_match, execute_func)
        
        # 4. Reflect（反思）
        quality = self.quality_scorer.evaluate(
            observed.user_input,
            response,
            context
        )
        self._quality_history.append(quality.score)
        
        # 5. Deposit（沉淀）
        dedup = self.dedup_engine.check_duplicate(
            response,
            observed.scene_type,
            observed.intent
        )
        if dedup.is_deduplicated:
            self._dedup_count += 1
        
        # 6. Flow（流转）
        self._record_flow(observed, reuse_match, quality, dedup)
        
        return HermesResult(
            response=response,
            success=quality.score >= 60,
            observed=observed,
            reuse_match=reuse_match,
            quality=quality,
            dedup=dedup,
            metrics={
                "scene_type": scene_type,
                "timestamp": datetime.now().isoformat()
            }
        )
    
    def _observe(
        self,
        user_input: str,
        scene_type: str,
        context: Dict[str, Any]
    ) -> ObservedContext:
        """观察层：解析输入，识别场景"""
        # 提取关键词
        import re
        keywords = re.findall(r'[\u4e00-\u9fa5a-zA-Z0-9]{2,}', user_input)
        
        # 识别意图（简化）
        intent = "query"
        if "?" in user_input or "？" in user_input:
            intent = "question"
        elif "帮我" in user_input or "请" in user_input:
            intent = "request"
        elif "为什么" in user_input:
            intent = "why"
        elif "怎么" in user_input or "如何" in user_input:
            intent = "how"
        
        # 提取实体（简化）
        entities = []
        entity_patterns = [r'Python', r'JavaScript', r'Docker', r'Git', r'API']
        for pattern in entity_patterns:
            if re.search(pattern, user_input, re.I):
                entities.append(pattern)
        
        return ObservedContext(
            user_input=user_input,
            scene_type=scene_type,
            intent=intent,
            entities=entities,
            keywords=keywords[:10],
            related_memories=[],
            sentiment="neutral"
        )
    
    def _execute(
        self,
        observed: ObservedContext,
        reuse_match: ReuseMatch,
        execute_func: Callable
    ) -> str:
        """执行层：生成响应"""
        if execute_func:
            return execute_func(observed, reuse_match)
        
        if reuse_match.is_matched and reuse_match.rule:
            # 使用复用规则
            return reuse_match.rule.execute_logic
        
        # 默认响应
        return f"[HermesV3] 已处理: {observed.user_input[:50]}..."
    
    def _record_flow(
        self,
        observed: ObservedContext,
        reuse_match: ReuseMatch,
        quality: QualityResultV2,
        dedup: DeduplicationResult
    ) -> None:
        """流转层：记录日志"""
        # 可以扩展为写入日志文件或数据库
        pass
    
    # ============== 八步演化 ==============
    
    def check_evolution(self, manual: bool = False) -> TriggerDecision:
        """检查是否需要触发演化"""
        return self.trigger_engine.check_triggers(manual)
    
    def evolve(self, manual: bool = False) -> EvolutionResult:
        """
        执行八步演化
        
        流程：
        ①触发检测 → ②自我复盘 → ③对话协调 → ④缺口识别
        → ⑤内源学习 → ⑥迭代优化 → ⑦深度融合 → ⑧梦境巩固
        """
        # 1. 触发检测
        trigger_decision = self.trigger_engine.check_triggers(manual)
        
        if not trigger_decision.should_evolve:
            return EvolutionResult(
                triggered=False,
                trigger_decision=trigger_decision,
                steps_completed=[],
                knowledge_distilled=None,
                improvements=["暂不需要演化"]
            )
        
        steps_completed: List[str] = []
        improvements: List[str] = []
        
        # 2. 自我复盘
        review = self._self_review()
        steps_completed.append("①自我复盘")
        
        # 3. 缺口识别
        gaps = self._identify_gaps(review)
        steps_completed.append("④缺口识别")
        
        # 4. 内源学习
        learning = self._internal_learning(gaps)
        steps_completed.append("⑤内源学习")
        
        # 5. 迭代优化
        self._iterate_optimize(learning)
        steps_completed.append("⑥迭代优化")
        
        # 6. 深度融合
        self._deep_fusion()
        steps_completed.append("⑦深度融合")
        
        # 7. 知识蒸馏
        # 这里可以传入近期的对话记录
        distill_result = self.distiller.distill(
            [{"role": "system", "content": str(review)}],
            source="evolution"
        )
        steps_completed.append("知识蒸馏")
        
        # 标记进化完成
        self.trigger_engine.mark_evolution_complete()
        self._evolutions += 1
        
        improvements.extend(gaps)
        
        return EvolutionResult(
            triggered=True,
            trigger_decision=trigger_decision,
            steps_completed=steps_completed,
            knowledge_distilled=distill_result,
            improvements=improvements
        )
    
    def _self_review(self) -> Dict[str, Any]:
        """自我复盘"""
        avg_quality = sum(self._quality_history[-10:]) / max(len(self._quality_history[-10:]), 1)
        
        return {
            "total_interactions": self._total_interactions,
            "reuse_hit_rate": self._reuse_hits / max(self._total_interactions, 1),
            "avg_quality": avg_quality,
            "dedup_rate": self._dedup_count / max(self._total_interactions, 1)
        }
    
    def _identify_gaps(self, review: Dict) -> List[str]:
        """缺口识别"""
        gaps = []
        
        if review["reuse_hit_rate"] < 0.3:
            gaps.append("复用率偏低，需积累更多经验")
        
        if review["avg_quality"] < 70:
            gaps.append("平均质量偏低，需提升响应质量")
        
        if review["dedup_rate"] < 0.5:
            gaps.append("去重率偏低，可能存在重复沉淀")
        
        return gaps
    
    def _internal_learning(self, gaps: List[str]) -> List[str]:
        """内源学习"""
        # 从缺口中提取学习点
        learnings = []
        for gap in gaps:
            if "复用率" in gap:
                learnings.append("加强经验沉淀和模式提取")
            elif "质量" in gap:
                learnings.append("优化响应策略和质量控制")
            elif "去重" in gap:
                learnings.append("增强去重检测机制")
        
        return learnings
    
    def _iterate_optimize(self, learnings: List[str]) -> None:
        """迭代优化"""
        # 应用学习成果
        for learning in learnings:
            # 可以扩展为具体的优化动作
            pass
    
    def _deep_fusion(self) -> None:
        """深度融合"""
        # 整合知识网络
        pass
    
    # ============== 统计与报告 ==============
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        avg_quality = sum(self._quality_history) / max(len(self._quality_history), 1)
        reuse_rate = self._reuse_hits / max(self._total_interactions, 1)
        dedup_rate = self._dedup_count / max(self._total_interactions, 1)
        
        return {
            "total_interactions": self._total_interactions,
            "reuse_hits": self._reuse_hits,
            "reuse_hit_rate": f"{reuse_rate:.1%}",
            "dedup_count": self._dedup_count,
            "dedup_rate": f"{dedup_rate:.1%}",
            "avg_quality": f"{avg_quality:.1f}/100",
            "evolutions": self._evolutions,
            "evolution_level": self._calculate_evolution_level(avg_quality, reuse_rate),
            
            # 子模块统计
            "trigger_status": self.trigger_engine.get_status(),
            "knowledge_stats": self.distiller.get_stats()
        }
    
    def _calculate_evolution_level(self, avg_quality: float, reuse_rate: float) -> str:
        """计算进化等级"""
        total = self._total_interactions
        
        if total < 10:
            return "🌱 萌芽期"
        elif total < 50:
            return "🌿 成长期"
        elif total < 100:
            return "🌳 成熟期"
        elif avg_quality > 80 and reuse_rate > 0.5:
            return "🧠 进化期"
        elif avg_quality > 90 and reuse_rate > 0.7:
            return "🦉 智慧期"
        else:
            return "⚡ 优化期"


# 全局实例
_hermes_v3: Optional[HermesV3] = None


def get_hermes() -> HermesV3:
    """获取全局 Hermes V3 实例"""
    global _hermes_v3
    if _hermes_v3 is None:
        _hermes_v3 = HermesV3()
    return _hermes_v3


# 便捷函数
def run_hermes(user_input: str, scene_type: str = "general") -> HermesResult:
    """运行 Hermes 闭环"""
    return get_hermes().run(user_input, scene_type)


def evolve_hermes(manual: bool = False) -> EvolutionResult:
    """触发 Hermes 演化"""
    return get_hermes().evolve(manual)


def get_hermes_stats() -> Dict[str, Any]:
    """获取 Hermes 统计"""
    return get_hermes().get_statistics()


if __name__ == "__main__":
    # 测试
    hermes = HermesV3()
    
    print("=" * 60)
    print("Hermes V3 自进化闭环引擎测试")
    print("=" * 60)
    
    # 测试六层闭环
    result = hermes.run("介绍一下Python的特点", "chat")
    print(f"\n响应: {result.response[:50]}...")
    print(f"质量: {result.quality.score} {result.quality.grade_emoji} {result.quality.grade}")
    print(f"复用: {result.reuse_match.is_matched}")
    print(f"去重: {result.dedup.is_deduplicated}")
    
    # 检查演化
    print("\n" + "=" * 60)
    print("演化检查:")
    trigger = hermes.check_evolution()
    print(f"触发分数: {trigger.total_score}")
    print(f"建议: {trigger.recommendation}")
    
    # 统计
    print("\n" + "=" * 60)
    print("统计信息:")
    stats = hermes.get_statistics()
    print(f"总交互: {stats['total_interactions']}")
    print(f"进化等级: {stats['evolution_level']}")
