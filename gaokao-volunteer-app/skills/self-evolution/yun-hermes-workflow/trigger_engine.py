"""
Hermes 触发检测引擎 - 融合 hermes-workflow SKILL.md
基于多条件加权的触发检测机制

触发类型与权重：
- error_rate (25%) - 近期错误数 ≥ 3 且错误率 > 10%
- knowledge_gap (30%) - 未解问题 + 低置信回答 ≥ 2
- performance_drop (20%) - 性能基线下降 ≥ 10%
- time_based (10%) - 距上次进化 ≥ 7 天
- proactive (15%) - 距上次主动检查 ≥ 24h
- manual (-) - 手动触发

触发决策：
- 分数 ≥ 40 → 启动演化
- 分数 ≥ 60 → 高优先级
- 分数 ≥ 80 → 紧急
"""
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field


@dataclass
class TriggerCondition:
    """触发条件"""
    trigger_type: str
    is_triggered: bool
    score: float  # 0-100
    details: str
    weight: float


@dataclass
class TriggerDecision:
    """触发决策"""
    should_evolve: bool
    total_score: float
    priority: str  # "low" | "medium" | "high" | "urgent"
    conditions: List[TriggerCondition]
    recommendation: str
    timestamp: datetime = field(default_factory=datetime.now)


class TriggerEngine:
    """
    触发检测引擎
    
    多条件加权评分，决定是否启动八步演化
    """
    
    def __init__(self):
        # 触发条件权重
        self._weights = {
            "error_rate": 0.25,
            "knowledge_gap": 0.30,
            "performance_drop": 0.20,
            "time_based": 0.10,
            "proactive": 0.15
        }
        
        # 阈值配置
        self._thresholds = {
            "error_count": 3,
            "error_rate": 0.10,
            "knowledge_gap_count": 2,
            "performance_drop": 0.10,
            "days_since_evolution": 7,
            "hours_since_check": 24
        }
        
        # 状态追踪
        self._last_evolution: Optional[datetime] = None
        self._last_proactive_check: Optional[datetime] = None
        self._error_history: List[Dict] = []
        self._unresolved_questions: List[str] = []
        self._performance_baseline: float = 100.0
        self._current_performance: float = 100.0
    
    def check_triggers(self, manual: bool = False) -> TriggerDecision:
        """
        检查所有触发条件
        
        Args:
            manual: 是否手动触发
        
        Returns:
            TriggerDecision: 触发决策
        """
        conditions: List[TriggerCondition] = []
        
        # 手动触发优先
        if manual:
            return TriggerDecision(
                should_evolve=True,
                total_score=100.0,
                priority="urgent",
                conditions=[TriggerCondition(
                    trigger_type="manual",
                    is_triggered=True,
                    score=100.0,
                    details="用户手动触发",
                    weight=1.0
                )],
                recommendation="立即启动八步演化"
            )
        
        # 1. 错误率检测 (25%)
        error_condition = self._check_error_rate()
        conditions.append(error_condition)
        
        # 2. 知识盲区检测 (30%)
        knowledge_condition = self._check_knowledge_gap()
        conditions.append(knowledge_condition)
        
        # 3. 性能下降检测 (20%)
        performance_condition = self._check_performance_drop()
        conditions.append(performance_condition)
        
        # 4. 时间驱动检测 (10%)
        time_condition = self._check_time_based()
        conditions.append(time_condition)
        
        # 5. 主动检查检测 (15%)
        proactive_condition = self._check_proactive()
        conditions.append(proactive_condition)
        
        # 计算总分
        total_score = sum(
            c.score * c.weight
            for c in conditions
        )
        
        # 决定是否演化
        should_evolve = total_score >= 40
        
        # 确定优先级
        if total_score >= 80:
            priority = "urgent"
            recommendation = "紧急：强烈建议立即启动演化"
        elif total_score >= 60:
            priority = "high"
            recommendation = "高优先级：建议尽快启动演化"
        elif total_score >= 40:
            priority = "medium"
            recommendation = "中等优先级：可考虑启动演化"
        else:
            priority = "low"
            recommendation = "暂无需演化，继续监控"
        
        return TriggerDecision(
            should_evolve=should_evolve,
            total_score=round(total_score, 1),
            priority=priority,
            conditions=conditions,
            recommendation=recommendation
        )
    
    def _check_error_rate(self) -> TriggerCondition:
        """检查错误率"""
        recent_errors = [e for e in self._error_history 
                        if datetime.now() - e.get("time", datetime.min) < timedelta(hours=24)]
        
        error_count = len(recent_errors)
        total_recent = max(error_count + 10, 20)  # 假设近期总交互
        error_rate = error_count / total_recent
        
        is_triggered = (error_count >= self._thresholds["error_count"] and 
                       error_rate > self._thresholds["error_rate"])
        
        score = 0.0
        if is_triggered:
            score = min(100, error_rate * 500)  # 错误率10%=50分
        
        return TriggerCondition(
            trigger_type="error_rate",
            is_triggered=is_triggered,
            score=score,
            details=f"近期错误数: {error_count}, 错误率: {error_rate:.1%}",
            weight=self._weights["error_rate"]
        )
    
    def _check_knowledge_gap(self) -> TriggerCondition:
        """检查知识盲区"""
        gap_count = len(self._unresolved_questions)
        
        is_triggered = gap_count >= self._thresholds["knowledge_gap_count"]
        
        score = 0.0
        if is_triggered:
            score = min(100, gap_count * 30)  # 每个问题30分
        
        return TriggerCondition(
            trigger_type="knowledge_gap",
            is_triggered=is_triggered,
            score=score,
            details=f"未解问题数: {gap_count}",
            weight=self._weights["knowledge_gap"]
        )
    
    def _check_performance_drop(self) -> TriggerCondition:
        """检查性能下降"""
        if self._performance_baseline == 0:
            drop_rate = 0
        else:
            drop_rate = (self._performance_baseline - self._current_performance) / self._performance_baseline
        
        is_triggered = drop_rate >= self._thresholds["performance_drop"]
        
        score = 0.0
        if is_triggered:
            score = min(100, drop_rate * 300)  # 下降10%=30分
        
        return TriggerCondition(
            trigger_type="performance_drop",
            is_triggered=is_triggered,
            score=score,
            details=f"性能下降: {drop_rate:.1%}",
            weight=self._weights["performance_drop"]
        )
    
    def _check_time_based(self) -> TriggerCondition:
        """检查时间驱动"""
        if self._last_evolution is None:
            days_since = 999 从未进化
        else:
            days_since = (datetime.now() - self._last_evolution).days
        
        is_triggered = days_since >= self._thresholds["days_since_evolution"]
        
        score = 0.0
        if is_triggered:
            score = min(100, days_since * 5)  # 每天5分
        
        return TriggerCondition(
            trigger_type="time_based",
            is_triggered=is_triggered,
            score=score,
            details=f"距上次进化: {days_since} 天",
            weight=self._weights["time_based"]
        )
    
    def _check_proactive(self) -> TriggerCondition:
        """检查主动检查"""
        if self._last_proactive_check is None:
            hours_since = 999
        else:
            hours_since = (datetime.now() - self._last_proactive_check).total_seconds() / 3600
        
        is_triggered = hours_since >= self._thresholds["hours_since_check"]
        
        score = 0.0
        if is_triggered:
            score = min(100, hours_since * 2)  # 每小时2分
        
        # 更新最后检查时间
        if is_triggered:
            self._last_proactive_check = datetime.now()
        
        return TriggerCondition(
            trigger_type="proactive",
            is_triggered=is_triggered,
            score=score,
            details=f"距上次检查: {hours_since:.1f} 小时",
            weight=self._weights["proactive"]
        )
    
    # 状态更新方法
    def record_error(self, error: Dict) -> None:
        """记录错误"""
        error["time"] = datetime.now()
        self._error_history.append(error)
        
        # 保留最近100条
        if len(self._error_history) > 100:
            self._error_history = self._error_history[-100:]
    
    def add_unresolved_question(self, question: str) -> None:
        """添加未解问题"""
        self._unresolved_questions.append(question)
    
    def resolve_question(self, question: str) -> None:
        """解决未解问题"""
        if question in self._unresolved_questions:
            self._unresolved_questions.remove(question)
    
    def update_performance(self, score: float) -> None:
        """更新性能分数"""
        self._current_performance = score
    
    def mark_evolution_complete(self) -> None:
        """标记进化完成"""
        self._last_evolution = datetime.now()
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态"""
        decision = self.check_triggers()
        
        return {
            "last_evolution": self._last_evolution.isoformat() if self._last_evolution else None,
            "last_check": self._last_proactive_check.isoformat() if self._last_proactive_check else None,
            "error_count": len(self._error_history),
            "unresolved_count": len(self._unresolved_questions),
            "performance_current": self._current_performance,
            "performance_baseline": self._performance_baseline,
            "trigger_score": decision.total_score,
            "should_evolve": decision.should_evolve,
            "priority": decision.priority
        }


# 全局实例
_trigger_engine: Optional[TriggerEngine] = None


def get_trigger_engine() -> TriggerEngine:
    """获取全局触发引擎实例"""
    global _trigger_engine
    if _trigger_engine is None:
        _trigger_engine = TriggerEngine()
    return _trigger_engine


def check_evolution_trigger(manual: bool = False) -> TriggerDecision:
    """检查是否需要触发演化"""
    return get_trigger_engine().check_triggers(manual)
