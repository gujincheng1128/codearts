"""触发检测引擎 — 修复原版语法错误"""
from datetime import datetime, timedelta
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class TriggerCondition:
    trigger_type: str
    is_triggered: bool
    score: float
    weight: float
    details: str = ""


@dataclass
class TriggerDecision:
    should_evolve: bool
    total_score: float
    priority: str
    conditions: list
    recommendation: str = ""
    timestamp: datetime = field(default_factory=datetime.now)


class TriggerEngine:
    WEIGHTS = {
        "error_rate": 0.25, "knowledge_gap": 0.30,
        "performance_drop": 0.20, "time_based": 0.10, "proactive": 0.15,
    }

    def __init__(self):
        self._last_evolution: Optional[datetime] = None
        self._last_proactive: Optional[datetime] = None
        self._error_count = 0
        self._unresolved_count = 0
        self._perf_baseline = 100.0
        self._perf_current = 100.0

    def check(self, manual: bool = False) -> TriggerDecision:
        if manual:
            return TriggerDecision(True, 100.0, "urgent", [
                TriggerCondition("manual", True, 100.0, 1.0, "用户手动触发")
            ], "立即启动演化")

        conds = [
            self._check_error_rate(),
            self._check_knowledge_gap(),
            self._check_performance_drop(),
            self._check_time_based(),
            self._check_proactive(),
        ]
        total = sum(c.score * c.weight for c in conds)
        should = total >= 40

        if total >= 80:
            pri, rec = "urgent", "紧急：建议立即演化"
        elif total >= 60:
            pri, rec = "high", "高优先级：建议尽快演化"
        elif total >= 40:
            pri, rec = "medium", "中等优先级：可考虑演化"
        else:
            pri, rec = "low", "暂无需演化"

        return TriggerDecision(should, round(total, 1), pri, conds, rec)

    def _check_error_rate(self) -> TriggerCondition:
        triggered = self._error_count >= 2
        score = min(100, self._error_count * 25) if triggered else 0.0
        return TriggerCondition("error_rate", triggered, score,
                                self.WEIGHTS["error_rate"],
                                f"错误数: {self._error_count}")

    def _check_knowledge_gap(self) -> TriggerCondition:
        triggered = self._unresolved_count >= 2
        score = min(100, self._unresolved_count * 30) if triggered else 0.0
        return TriggerCondition("knowledge_gap", triggered, score,
                                self.WEIGHTS["knowledge_gap"],
                                f"未解问题: {self._unresolved_count}")

    def _check_performance_drop(self) -> TriggerCondition:
        if self._perf_baseline == 0:
            drop = 0
        else:
            drop = (self._perf_baseline - self._perf_current) / self._perf_baseline
        triggered = drop >= 0.10
        score = min(100, drop * 300) if triggered else 0.0
        return TriggerCondition("performance_drop", triggered, score,
                                self.WEIGHTS["performance_drop"],
                                f"性能下降: {drop:.1%}")

    def _check_time_based(self) -> TriggerCondition:
        if self._last_evolution is None:
            days = 999
        else:
            days = (datetime.now() - self._last_evolution).days
        triggered = days >= 7
        score = min(100, days * 5) if triggered else 0.0
        return TriggerCondition("time_based", triggered, score,
                                self.WEIGHTS["time_based"],
                                f"距上次演化: {days} 天")

    def _check_proactive(self) -> TriggerCondition:
        if self._last_proactive is None:
            hours = 999
        else:
            hours = (datetime.now() - self._last_proactive).total_seconds() / 3600
        triggered = hours >= 24
        score = min(100, hours * 2) if triggered else 0.0
        if triggered:
            self._last_proactive = datetime.now()
        return TriggerCondition("proactive", triggered, score,
                                self.WEIGHTS["proactive"],
                                f"距上次检查: {hours:.1f} 小时")

    def record_error(self):
        self._error_count += 1

    def add_unresolved(self, count: int = 1):
        self._unresolved_count += count

    def resolve_one(self):
        self._unresolved_count = max(0, self._unresolved_count - 1)

    def update_performance(self, score: float):
        self._perf_current = score

    def mark_evolution_done(self):
        self._last_evolution = datetime.now()
        self._error_count = 0

    def get_status(self) -> dict:
        d = self.check()
        return {
            "last_evolution": self._last_evolution.isoformat() if self._last_evolution else None,
            "error_count": self._error_count,
            "unresolved_count": self._unresolved_count,
            "trigger_score": d.total_score,
            "should_evolve": d.should_evolve,
            "priority": d.priority,
        }
