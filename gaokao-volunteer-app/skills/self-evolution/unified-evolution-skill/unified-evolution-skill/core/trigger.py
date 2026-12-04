"""
触发检测引擎 - 五维度触发检测
"""
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass

_log = logging.getLogger("TriggerEngine")


@dataclass
class TriggerCondition:
    """触发条件"""
    trigger_type: str
    raw_score: float
    normalized_score: float
    weight: float
    threshold: float
    fired: bool
    details: str = ""


@dataclass
class TriggerResult:
    """触发检测结果"""
    should_evolve: bool
    trigger_score: float
    trigger_level: str
    conditions: List[TriggerCondition]
    primary_trigger: str
    reason: str
    timestamp: str = ""
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> dict:
        return {
            "should_evolve": self.should_evolve,
            "trigger_score": round(self.trigger_score, 2),
            "trigger_level": self.trigger_level,
            "primary_trigger": self.primary_trigger,
            "reason": self.reason,
            "timestamp": self.timestamp,
        }


class TriggerEngine:
    """触发检测引擎 - 五维度"""
    
    def __init__(self, base_dir: str = None):
        from config import get_config
        config = get_config(base_dir)
        self.state_dir = config.data_dir / "trigger"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.weights = config.trigger.weights
        self.thresholds = config.trigger.thresholds
        self.min_score = config.trigger.min_trigger_score
        self._load_state()
        _log.info(f"TriggerEngine 初始化完成")
    
    def _load_state(self):
        state_file = self.state_dir / "state.json"
        if state_file.exists():
            self._state = json.loads(state_file.read_text(encoding="utf-8"))
        else:
            self._state = {
                "error_count": 0, "total_tasks": 0, "error_rate": 0.0,
                "performance_baseline": 100.0, "performance_current": 100.0,
                "unanswered_questions": 0, "low_confidence_count": 0,
                "last_evolution": None, "last_proactive_check": None,
            }
    
    def _save_state(self):
        state_file = self.state_dir / "state.json"
        state_file.write_text(json.dumps(self._state, ensure_ascii=False, indent=2), encoding="utf-8")
    
    def record_error(self):
        self._state["error_count"] = self._state.get("error_count", 0) + 1
        total = max(1, self._state.get("total_tasks", 1))
        self._state["error_rate"] = (self._state["error_count"] / total) * 100
        self._save_state()
    
    def record_task(self, success: bool = True):
        self._state["total_tasks"] = self._state.get("total_tasks", 0) + 1
        if not success:
            self._state["error_count"] = self._state.get("error_count", 0) + 1
        total = max(1, self._state.get("total_tasks", 1))
        self._state["error_rate"] = (self._state["error_count"] / total) * 100
        self._save_state()
    
    def record_knowledge_gap(self, count: int = 1):
        self._state["unanswered_questions"] = self._state.get("unanswered_questions", 0) + count
        self._save_state()
    
    def update_performance(self, score: float):
        baseline = self._state.get("performance_baseline", 100.0)
        if baseline == 100.0:
            self._state["performance_baseline"] = score
        else:
            self._state["performance_baseline"] = baseline * 0.7 + score * 0.3
        self._state["performance_current"] = score
        self._save_state()
    
    def mark_evolution_done(self):
        self._state["last_evolution"] = datetime.now().isoformat()
        self._state["error_count"] = 0
        self._state["unanswered_questions"] = 0
        self._state["low_confidence_count"] = 0
        self._state["performance_baseline"] = self._state.get("performance_current", 100.0)
        self._save_state()
    
    def check_all(self, manual_trigger: bool = False) -> TriggerResult:
        if manual_trigger:
            return TriggerResult(
                should_evolve=True, trigger_score=100.0, trigger_level="HIGH",
                conditions=[], primary_trigger="manual", reason="手动触发自省",
            )
        
        conditions = [
            self._check_error_rate(),
            self._check_knowledge_gap(),
            self._check_performance_drop(),
            self._check_time_based(),
            self._check_proactive(),
        ]
        
        total = sum(c.normalized_score * c.weight for c in conditions if c.fired)
        fired = [c for c in conditions if c.fired]
        
        if fired:
            primary = max(fired, key=lambda c: c.normalized_score * c.weight)
            primary_trigger, reason = primary.trigger_type, primary.details
        else:
            primary_trigger, reason = "none", "无触发条件满足"
        
        level = self._determine_level(total)
        
        self._state["last_proactive_check"] = datetime.now().isoformat()
        self._save_state()
        
        _log.info(f"[Trigger] score={total:.1f} level={level} primary={primary_trigger}")
        
        return TriggerResult(
            should_evolve=total >= self.min_score, trigger_score=total, trigger_level=level,
            conditions=conditions, primary_trigger=primary_trigger, reason=reason,
        )
    
    def _determine_level(self, score: float) -> str:
        if score >= 80:
            return "CRITICAL"
        elif score >= 60:
            return "HIGH"
        elif score >= self.min_score:
            return "MEDIUM"
        elif score >= 20:
            return "LOW"
        return "IDLE"
    
    def _check_error_rate(self) -> TriggerCondition:
        w = self.weights.get("error_rate", 0.25)
        thr = self.thresholds.get("error_rate", 3)
        error_count = self._state.get("error_count", 0)
        error_rate = self._state.get("error_rate", 0.0)
        normalized = min((error_count / thr) * 60 + (error_rate / 100) * 40, 100) if error_count > 0 else 0.0
        fired = error_count >= thr and error_rate > 10
        return TriggerCondition("error_rate", float(error_count), normalized, w, float(thr), fired,
                                f"错误数={error_count} 错误率={error_rate:.1f}%")
    
    def _check_knowledge_gap(self) -> TriggerCondition:
        w = self.weights.get("knowledge_gap", 0.30)
        thr = self.thresholds.get("knowledge_gap", 2)
        gap = self._state.get("unanswered_questions", 0) + self._state.get("low_confidence_count", 0)
        normalized = min((gap / thr) * 80, 100) if gap > 0 else 0.0
        fired = gap >= thr
        return TriggerCondition("knowledge_gap", float(gap), normalized, w, float(thr), fired,
                                f"未解问题={self._state.get('unanswered_questions', 0)}")
    
    def _check_performance_drop(self) -> TriggerCondition:
        w = self.weights.get("performance_drop", 0.20)
        thr = self.thresholds.get("performance_drop", 10)
        baseline = self._state.get("performance_baseline", 100.0)
        current = self._state.get("performance_current", 100.0)
        drop = ((baseline - current) / baseline) * 100 if baseline > 0 else 0.0
        normalized = min(drop * 5, 100) if drop > 0 else 0.0
        fired = drop >= thr
        return TriggerCondition("performance_drop", drop, normalized, w, float(thr), fired,
                                f"基线={baseline:.1f} 当前={current:.1f} 下滑={drop:.1f}%")
    
    def _check_time_based(self) -> TriggerCondition:
        w = self.weights.get("time_based", 0.10)
        thr = self.thresholds.get("time_based_hours", 168)
        last = self._state.get("last_evolution")
        hours_since = (datetime.now() - datetime.fromisoformat(last)).total_seconds() / 3600 if last else float("inf")
        normalized = min((hours_since / thr) * 80, 100) if hours_since >= thr * 0.5 else 0.0
        fired = hours_since >= thr
        return TriggerCondition("time_based", hours_since, normalized, w, float(thr), fired,
                                f"距上次进化={hours_since:.1f}h")
    
    def _check_proactive(self) -> TriggerCondition:
        w = self.weights.get("proactive", 0.15)
        thr = self.thresholds.get("proactive_interval", 24)
        last = self._state.get("last_proactive_check")
        hours_since = (datetime.now() - datetime.fromisoformat(last)).total_seconds() / 3600 if last else float("inf")
        normalized = min((hours_since / thr) * 70, 100) if hours_since >= thr else 0.0
        fired = hours_since >= thr
        return TriggerCondition("proactive", hours_since, normalized, w, float(thr), fired,
                                f"距上次检查={hours_since:.1f}h")
    
    def get_metrics(self) -> dict:
        return dict(self._state)
    
    def get_status(self) -> dict:
        result = self.check_all()
        return {
            "should_evolve": result.should_evolve,
            "trigger_score": round(result.trigger_score, 2),
            "trigger_level": result.trigger_level,
            "primary_trigger": result.primary_trigger,
            "reason": result.reason,
            "metrics": self._state,
        }
