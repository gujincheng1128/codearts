"""
trigger.py — 五维度触发引擎 (Five-Dimension Trigger Engine)
"""

import json
import time
import os
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("yun_evolution.trigger")


@dataclass
class TriggerResult:
    """Result of trigger evaluation."""
    should_evolve: bool = False
    priority: str = "normal"  # normal / high / urgent
    scores: dict = field(default_factory=dict)
    triggers: list = field(default_factory=list)
    total_score: float = 0.0
    timestamp: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()


class TriggerEngine:
    """Five-dimension trigger evaluation engine.

    Dimensions:
      - error_rate: Trigger when error rate > threshold (25%)
      - knowledge_gap: Trigger when unresolved questions >= threshold (30%)
      - performance_drop: Trigger when performance drops >= threshold (20%)
      - time_based: Trigger when time since last evolution (10%)
      - proactive: Trigger every N interactions (15%)
    """

    def __init__(self, config: dict):
        self.config = config.get("trigger", {})
        self.enabled = self.config.get("enabled", True)
        self.decision_threshold = self.config.get("decision_threshold", 40)
        self.high_threshold = self.config.get("high_priority_threshold", 60)
        self.urgent_threshold = self.config.get("urgent_threshold", 80)
        self._dimensions = self.config.get("dimensions", {})
        self._state_file = os.path.join(
            os.path.dirname(__file__), "..", "data", "trigger_state.json"
        )
        self._interaction_count = 0
        self._error_count = 0
        self._last_evolution_time: Optional[float] = None
        self._load_state()

    def evaluate(self, errors: list[str] = None,
                 knowledge_gaps: list[str] = None,
                 performance_data: dict = None) -> TriggerResult:
        """Evaluate all trigger dimensions and determine if evolution is needed.

        Args:
            errors: List of recent error messages.
            knowledge_gaps: List of unresolved questions.
            performance_data: Dict with response_time, token_consumption, etc.

        Returns:
            TriggerResult with evolution decision.
        """
        result = TriggerResult()
        if not self.enabled:
            return result

        self._interaction_count += 1

        dim_scores = {}
        active_triggers = []

        for dim_key, dim_cfg in self._dimensions.items():
            method = getattr(self, f"_check_{dim_key}", None)
            if method:
                score, triggered = method(
                    errors=errors or [],
                    knowledge_gaps=knowledge_gaps or [],
                    performance_data=performance_data or {},
                )
                dim_scores[dim_key] = score
                if triggered:
                    active_triggers.append(dim_key)
                    logger.info(f"Trigger activated: {dim_key} (score={score})")

        result.scores = dim_scores
        result.triggers = active_triggers

        # Weighted total score
        total = 0.0
        total_weight = 0.0
        for dim_key, score in dim_scores.items():
            weight = self._dimensions.get(dim_key, {}).get("weight", 0.10)
            total += score * weight
            total_weight += weight

        result.total_score = round((total / total_weight) * 100, 2) if total_weight > 0 else 0

        # Determine priority
        if result.total_score >= self.urgent_threshold:
            result.priority = "urgent"
        elif result.total_score >= self.high_threshold:
            result.priority = "high"
        elif result.total_score >= self.decision_threshold:
            result.priority = "normal"
        else:
            result.priority = "none"

        result.should_evolve = result.total_score >= self.decision_threshold

        if result.should_evolve:
            logger.info(
                f"Evolution triggered: score={result.total_score}, "
                f"priority={result.priority}, triggers={active_triggers}"
            )
        else:
            logger.debug(
                f"Trigger check: {result.total_score}/{self.decision_threshold}, "
                f"no evolution needed"
            )

        self._save_state()
        return result

    def _check_error_rate(self, errors: list[str], knowledge_gaps: list[str],
                          performance_data: dict) -> tuple[float, bool]:
        """Check error rate trigger dimension."""
        dim_cfg = self._dimensions.get("error_rate", {})
        threshold = dim_cfg.get("threshold", 0.10)

        self._error_count += len(errors)
        total = self._interaction_count
        error_rate = self._error_count / max(1, total)

        score = min(100, (error_rate / max(0.001, threshold)) * 100)
        triggered = error_rate > threshold

        return round(score, 1), triggered

    def _check_knowledge_gap(self, errors: list[str], knowledge_gaps: list[str],
                             performance_data: dict) -> tuple[float, bool]:
        """Check knowledge gap trigger dimension."""
        dim_cfg = self._dimensions.get("knowledge_gap", {})
        threshold = dim_cfg.get("threshold", 2)

        gap_count = len(knowledge_gaps)
        score = min(100, (gap_count / max(1, threshold)) * 100)
        triggered = gap_count >= threshold

        return round(score, 1), triggered

    def _check_performance_drop(self, errors: list[str], knowledge_gaps: list[str],
                                performance_data: dict) -> tuple[float, bool]:
        """Check performance drop trigger dimension."""
        dim_cfg = self._dimensions.get("performance_drop", {})
        threshold = dim_cfg.get("threshold", 0.10)

        current_perf = performance_data.get("response_time_ms", 1000)
        baseline_perf = performance_data.get("baseline_response_time_ms", 800)

        if baseline_perf <= 0:
            return 0.0, False

        drop = (current_perf - baseline_perf) / baseline_perf
        score = min(100, (drop / max(0.001, threshold)) * 100)
        triggered = drop >= threshold

        return round(score, 1), triggered

    def _check_time_based(self, errors: list[str], knowledge_gaps: list[str],
                          performance_data: dict) -> tuple[float, bool]:
        """Check time-based trigger dimension."""
        dim_cfg = self._dimensions.get("time_based", {})
        threshold = dim_cfg.get("threshold", 7)  # days

        if self._last_evolution_time is None:
            return 100.0, True  # Never evolved -> trigger

        elapsed_days = (time.time() - self._last_evolution_time) / 86400
        score = min(100, (elapsed_days / max(1, threshold)) * 100)
        triggered = elapsed_days >= threshold

        return round(score, 1), triggered

    def _check_proactive(self, errors: list[str], knowledge_gaps: list[str],
                         performance_data: dict) -> tuple[float, bool]:
        """Check proactive trigger dimension."""
        dim_cfg = self._dimensions.get("proactive", {})
        threshold = dim_cfg.get("threshold", 100)

        ratio = self._interaction_count / max(1, threshold)
        score = min(100, ratio * 100)
        triggered = self._interaction_count >= threshold

        return round(score, 1), triggered

    def record_evolution(self):
        """Record that evolution has occurred."""
        self._last_evolution_time = time.time()
        self._error_count = 0
        self._interaction_count = 0
        self._save_state()

    def get_stats(self) -> dict:
        """Get trigger engine stats."""
        return {
            "enabled": self.enabled,
            "interaction_count": self._interaction_count,
            "error_count": self._error_count,
            "last_evolution": self._last_evolution_time,
            "decision_threshold": self.decision_threshold,
        }

    def _save_state(self):
        """Persist trigger state."""
        try:
            os.makedirs(os.path.dirname(self._state_file), exist_ok=True)
            with open(self._state_file, "w") as f:
                json.dump({
                    "interaction_count": self._interaction_count,
                    "error_count": self._error_count,
                    "last_evolution_time": self._last_evolution_time,
                }, f)
        except Exception:
            pass

    def _load_state(self):
        """Load persisted trigger state."""
        try:
            if os.path.exists(self._state_file):
                with open(self._state_file) as f:
                    state = json.load(f)
                    self._interaction_count = state.get("interaction_count", 0)
                    self._error_count = state.get("error_count", 0)
                    self._last_evolution_time = state.get("last_evolution_time")
        except Exception:
            pass
