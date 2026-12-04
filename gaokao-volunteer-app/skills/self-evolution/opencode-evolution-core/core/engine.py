"""统一进化引擎 — 六层闭环 + 触发检测 + 统计"""
from datetime import datetime
from typing import Optional, Callable
from dataclasses import dataclass, field

from .memory import FiveLayerMemory
from .scoring import QualityScorer, QualityResult
from .trigger import TriggerEngine, TriggerDecision
from .distiller import KnowledgeDistiller, DistillResult
from .dedup import DeduplicationEngine, DedupResult
from .reuse import ReuseEngine, ReuseMatch, ReuseRule


@dataclass
class ObservedContext:
    user_input: str
    scene_type: str
    intent: str
    keywords: list
    entities: list


@dataclass
class EngineResult:
    response: str
    success: bool
    observed: ObservedContext
    reuse: ReuseMatch
    quality: QualityResult
    dedup: DedupResult
    metrics: dict = field(default_factory=dict)


class EvolutionEngine:
    def __init__(self, base_path: str = "./data"):
        self.memory = FiveLayerMemory(base_path)
        self.scorer = QualityScorer()
        self.trigger = TriggerEngine()
        self.distiller = KnowledgeDistiller()
        self.dedup = DeduplicationEngine()
        self.reuse = ReuseEngine()
        self._interactions = 0
        self._reuse_hits = 0
        self._quality_history: list[float] = []

    def run(self, user_input: str, scene_type: str = "general",
            execute_func: Callable = None, context: dict = None) -> EngineResult:
        self._interactions += 1
        ctx = context or {}

        observed = self._observe(user_input, scene_type)
        reuse = self.reuse.best_match(user_input, scene_type, observed.keywords)
        if reuse.is_matched:
            self._reuse_hits += 1
        response = self._execute(observed, reuse, execute_func)
        quality = self.scorer.evaluate(user_input, response, ctx)
        self._quality_history.append(quality.score)
        dedup = self.dedup.check(response, scene_type, observed.intent)
        self._record_flow(observed, reuse, quality, dedup)

        return EngineResult(
            response=response,
            success=quality.score >= 40,
            observed=observed,
            reuse=reuse,
            quality=quality,
            dedup=dedup,
            metrics={"scene_type": scene_type, "timestamp": datetime.now().isoformat()},
        )

    def _observe(self, text: str, scene_type: str) -> ObservedContext:
        import re
        keywords = re.findall(r"[\u4e00-\u9fa5a-zA-Z0-9]{2,}", text)
        intent = "query"
        qm = chr(0xFF1F)
        if "?" in text or qm in text:
            intent = "question"
        elif "\u5e2e\u6211" in text or "\u8bf7" in text:
            intent = "request"
        elif "\u600e\u4e48" in text or "\u5982\u4f55" in text:
            intent = "how"
        elif "\u4e3a\u4ec0\u4e48" in text:
            intent = "why"
        entities = []
        for p in [r"Python", r"Docker", r"Git", r"API", r"SQL", r"Linux"]:
            if re.search(p, text, re.I):
                entities.append(p)
        return ObservedContext(text, scene_type, intent, keywords[:15], entities)

    @staticmethod
    def _execute(observed: ObservedContext, reuse: ReuseMatch,
                 execute_func: Callable = None) -> str:
        if execute_func:
            return execute_func(observed, reuse)
        if reuse.is_matched and reuse.rule:
            return reuse.rule.template
        return f"[EvolutionEngine] 已处理: {observed.user_input[:80]}..."

    def _record_flow(self, observed, reuse, quality, dedup):
        pass

    def check_evolution(self, manual: bool = False) -> TriggerDecision:
        return self.trigger.check(manual)

    def evolve(self, manual: bool = False) -> dict:
        decision = self.trigger.check(manual)
        if not decision.should_evolve and not manual:
            return {"triggered": False, "reason": "暂不需要演化"}
        steps = ["触发检测"]
        review = self._self_review()
        steps.append("自我复盘")
        gaps = [k for k, v in review.items() if isinstance(v, (int, float)) and v < 0.3]
        steps.append("缺口识别")
        self.trigger.mark_evolution_done()
        steps.append("进化完成")
        return {"triggered": True, "steps": steps, "gaps": gaps, "review": review}

    def _self_review(self) -> dict:
        recent = self._quality_history[-10:] or [0]
        avg_q = sum(recent) / len(recent)
        return {
            "total_interactions": self._interactions,
            "reuse_rate": self._reuse_hits / max(self._interactions, 1),
            "avg_quality": avg_q,
        }

    def get_stats(self) -> dict:
        avg_q = sum(self._quality_history) / max(len(self._quality_history), 1)
        reuse_rate = self._reuse_hits / max(self._interactions, 1)
        level = self._calc_level(avg_q, reuse_rate)
        return {
            "total_interactions": self._interactions,
            "reuse_hits": self._reuse_hits,
            "reuse_rate": f"{reuse_rate:.1%}",
            "avg_quality": f"{avg_q:.1f}/100",
            "evolution_level": level,
            "trigger_status": self.trigger.get_status(),
        }

    @staticmethod
    def _calc_level(avg_q: float, reuse_rate: float) -> str:
        if avg_q > 90 and reuse_rate > 0.7:
            return "wisdom-period"
        elif avg_q > 80 and reuse_rate > 0.5:
            return "evolution-period"
        else:
            return "growth-period"

    def close(self):
        self.memory.close()
