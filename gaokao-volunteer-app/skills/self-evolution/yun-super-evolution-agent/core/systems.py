"""
systems.py — 八系统整合 (Eight-System Integration Architecture)

AROS: Adaptive Response Operating System
IOS: Intent Understanding Operating System
EROS: Error Recovery Operating System
SCOS: Self-Critique Operating System
ImprovementPlan: 3-month improvement plan
ROS: Rule Optimization Operating System
KMOS: Knowledge Management Operating System
TPOS: Thinking Step Optimization Operating System
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("yun_evolution.systems")


# ---- Base system class ----

class BaseSystem:
    """Base class for all eight systems."""

    def __init__(self, name: str, config: dict):
        self.name = name
        self.config = config
        self.enabled = config.get("enabled", True)
        self.modules = config.get("modules", [])

    def process(self, context: dict) -> dict:
        raise NotImplementedError

    def get_status(self) -> dict:
        return {
            "name": self.name,
            "enabled": self.enabled,
            "modules": self.modules,
        }


# ---- AROS: Adaptive Response Operating System ----

@dataclass
class AROSResult:
    response_score: float = 0.0
    redundancy_detected: bool = False
    redundancy_count: int = 0
    strengthening_applied: bool = False
    suggestions: list = field(default_factory=list)


class AROS(BaseSystem):
    """Adaptive Response OS — detect redundancy, strengthen core responses."""

    def __init__(self, config: dict):
        super().__init__("AROS", config)

    def process(self, context: dict) -> AROSResult:
        result = AROSResult()
        if not self.enabled:
            return result

        content = context.get("content", "")

        # Detect redundancy
        if "redundancy_detector" in self.modules:
            redundancy_markers = [
                "如前所述", "如上所述", "as mentioned", "as stated",
                "再次强调", "重复", "again",
            ]
            result.redundancy_count = sum(
                1 for m in redundancy_markers if m in content
            )
            result.redundancy_detected = result.redundancy_count > 1

        # Strengthening
        if "response_strengthener" in self.modules:
            if len(content) < 50 and context.get("is_complex", False):
                result.strengthening_applied = True
                result.suggestions.append("Expand response with more detail")

        result.response_score = max(
            0, 100 - result.redundancy_count * 10
        )
        return result


# ---- IOS: Intent Understanding Operating System ----

@dataclass
class IOSResult:
    intent: str = "general"
    confidence: float = 0.0
    validated: bool = False
    validation_notes: list = field(default_factory=list)


class IOS(BaseSystem):
    """Intent Understanding OS — recognize and validate user intent."""

    def __init__(self, config: dict):
        super().__init__("IOS", config)

    def process(self, context: dict) -> IOSResult:
        result = IOSResult()
        if not self.enabled:
            return result

        query = context.get("query", "")
        result.intent = self.recognize_intent(query)

        if "intent_recognizer" in self.modules:
            result.confidence = self._calculate_confidence(query, result.intent)

        if "intent_validator" in self.modules and result.confidence < 0.5:
            result.validated = False
            result.validation_notes.append("Low confidence, intent may be incorrect")
        else:
            result.validated = True

        return result

    def recognize_intent(self, query: str) -> str:
        """Classify query intent into categories."""
        q = query.lower().strip()
        intent_map = [
            (["create", "write", "implement", "build", "make", "设计", "实现", "创建"], "creation"),
            (["search", "find", "lookup", "query", "what is", "搜索", "查找", "查询"], "search"),
            (["analyze", "compare", "evaluate", "assess", "review", "分析", "对比", "评估"], "analysis"),
            (["explain", "describe", "clarify", "how", "why", "解释", "说明", "描述"], "explanation"),
            (["fix", "debug", "error", "bug", "issue", "修复", "问题", "错误"], "debugging"),
            (["update", "change", "modify", "edit", "修改", "更新", "编辑"], "modification"),
            (["help", "guide", "tutorial", "帮助", "教程", "指南"], "help"),
            (["test", "validate", "verify", "测试", "验证", "检查"], "testing"),
        ]
        for keywords, intent in intent_map:
            if any(kw in q for kw in keywords):
                return intent
        return "general"

    def _calculate_confidence(self, query: str, intent: str) -> float:
        """Calculate confidence in intent recognition."""
        intent_specific = {
            "creation": ["create", "write", "implement", "build", "new", "make", "设计", "实现"],
            "search": ["search", "find", "what", "where", "who", "搜索", "查找"],
            "analysis": ["analyze", "compare", "difference", "versus", "分析", "对比"],
            "explanation": ["explain", "how", "does", "why", "mean", "解释", "原理"],
            "debugging": ["error", "bug", "fail", "wrong", "not working", "错误", "问题"],
            "modification": ["change", "update", "add", "remove", "修改", "添加"],
            "help": ["help", "how to", "guide", "tutorial", "帮助"],
            "testing": ["test", "run", "check", "validate", "测试", "运行"],
        }
        keywords = intent_specific.get(intent, [])
        if not keywords:
            return 0.3
        matches = sum(1 for kw in keywords if kw in query.lower())
        return min(0.95, matches / max(1, len(keywords) * 0.5))


# ---- EROS: Error Recovery Operating System ----

@dataclass
class EROSResult:
    error_detected: bool = False
    error_type: str = ""
    recovery_applied: bool = False
    recovery_strategy: str = ""
    recovered_content: str = ""
    suggestions: list = field(default_factory=list)


class EROS(BaseSystem):
    """Error Recovery OS — detect and recover from errors."""

    def __init__(self, config: dict):
        super().__init__("EROS", config)

    def process(self, context: dict) -> EROSResult:
        result = EROSResult()
        if not self.enabled:
            return result

        error = context.get("error", "")
        if not error:
            return result

        if "error_detector" in self.modules:
            result.error_detected = True
            result.error_type = self._classify_error(error)

        if "error_recovery_engine" in self.modules:
            recovery = self.recover(error, context)
            result.recovery_applied = recovery.get("applied", False)
            result.recovery_strategy = recovery.get("strategy", "")
            result.suggestions = recovery.get("suggestions", [])

        return result

    def _classify_error(self, error: str) -> str:
        """Categorize error type."""
        error_map = [
            (["timeout", "time out", "超时"], "timeout"),
            (["not found", "not exist", "no such", "不存在", "没有找到"], "not_found"),
            (["permission", "denied", "access", "权限", "拒绝"], "permission"),
            (["syntax", "parse", "invalid", "语法", "无效"], "syntax"),
            (["connection", "network", "refused", "连接", "网络"], "network"),
            (["memory", "overflow", "limit", "内存", "超过"], "resource_exhaustion"),
        ]
        for keywords, etype in error_map:
            if any(kw in error.lower() for kw in keywords):
                return etype
        return "unknown"

    def recover(self, error: str, context: dict) -> dict:
        """Generate recovery strategy for an error."""
        etype = self._classify_error(error)
        strategies = {
            "timeout": {
                "applied": True,
                "strategy": "Retry with shorter timeout or split request",
                "suggestions": [
                    "Reduce request size",
                    "Increase timeout if appropriate",
                    "Retry once",
                ],
            },
            "not_found": {
                "applied": True,
                "strategy": "Check path/resource existence before accessing",
                "suggestions": [
                    "Verify resource path",
                    "Check file permissions",
                    "List directory contents",
                ],
            },
            "permission": {
                "applied": True,
                "strategy": "Request elevated permissions or change target",
                "suggestions": [
                    "Use allowed directory",
                    "Check file ownership",
                ],
            },
            "syntax": {
                "applied": True,
                "strategy": "Fix syntax and retry",
                "suggestions": [
                    "Verify syntax",
                    "Check closing brackets/quotes",
                ],
            },
            "network": {
                "applied": True,
                "strategy": "Check connectivity and retry",
                "suggestions": [
                    "Verify network connectivity",
                    "Check if service is reachable",
                    "Retry with backoff",
                ],
            },
            "unknown": {
                "applied": True,
                "strategy": "General retry with debug info",
                "suggestions": [
                    "Collect more context",
                    "Simplify the request",
                    "Try alternative approach",
                ],
            },
        }
        return strategies.get(etype, strategies["unknown"])


# ---- SCOS: Self-Critique Operating System ----

@dataclass
class SCOSResult:
    risks_detected: list = field(default_factory=list)
    risk_score: float = 0.0
    critique_applied: bool = False
    suggestions: list = field(default_factory=list)


class SCOS(BaseSystem):
    """Self-Critique OS — detect high-risk responses."""

    def __init__(self, config: dict):
        super().__init__("SCOS", config)

    def process(self, context: dict) -> SCOSResult:
        result = SCOSResult()
        if not self.enabled:
            return result

        content = context.get("content", "")

        if "self_critique_engine" in self.modules:
            result.risks_detected = self.detect_risks(content)
            result.risk_score = len(result.risks_detected) * 15

        if "high_risk_detector" in self.modules:
            high_risks = self._detect_high_risk(content)
            result.risks_detected.extend(high_risks)
            result.risk_score = len(result.risks_detected) * 15

        if result.risk_score > 20:
            result.critique_applied = True
            result.suggestions = [
                "Review response for accuracy",
                "Add caveats or disclaimers",
                "Consider alternative framing",
            ]

        return result

    def detect_risks(self, content: str) -> list[str]:
        """Detect quality risks in content."""
        risks = []
        risk_signals = {
            "Overly confident without evidence": [
                "毫无疑问", "绝对", "一定", "always", "definitely",
            ],
            "Missing citation for numbers": [
                "%", "统计", "比例", "percentage", "statistics",
            ],
            "Vague or hedged language": [
                "some experts say", "it is believed",
                "有人可能认为", "据说",
            ],
        }
        for risk, signals in risk_signals.items():
            if any(s in content for s in signals):
                risks.append(risk)
        return risks

    def _detect_high_risk(self, content: str) -> list[str]:
        """Detect high-risk content patterns."""
        high_risks = []
        patterns = {
            "Medical/health advice": ["诊断", "治疗", "药物", "dose", "prescribe"],
            "Financial advice": ["投资", "购买股票", "invest", "buy stock"],
            "Legal advice": ["法律建议", "起诉", "律师", "legal advice"],
        }
        for risk, signals in patterns.items():
            if any(s in content.lower() for s in signals):
                high_risks.append(risk)
        return high_risks


# ---- ImprovementPlan: 3-month improvement plan ----

@dataclass
class ImprovementResult:
    modules_improved: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)


class ImprovementPlan(BaseSystem):
    """3-month improvement cycle for memory, context, task decomposition, error avoidance."""

    def __init__(self, config: dict):
        super().__init__("ImprovementPlan", config)

    def process(self, context: dict) -> ImprovementResult:
        result = ImprovementResult()
        if not self.enabled:
            return result

        performance_data = context.get("performance", {})

        for module in self.modules:
            fn = getattr(self, f"_improve_{module}", None)
            if fn:
                suggestions = fn(performance_data)
                if suggestions:
                    result.modules_improved.append(module)
                    result.suggestions.extend(suggestions)

        return result

    def _improve_memory_improvement(self, perf: dict) -> list[str]:
        """Memory usage improvement suggestions."""
        suggestions = []
        mem_pct = perf.get("memory_usage_pct", 0)
        if mem_pct > 80:
            suggestions.append("Consolidate/reduce memory items")
        return suggestions

    def _improve_context_improvement(self, perf: dict) -> list[str]:
        """Context handling improvement suggestions."""
        suggestions = []
        ctx_len = perf.get("context_length", 0)
        if ctx_len > 5000:
            suggestions.append("Summarize/truncate conversation context")
        return suggestions

    def _improve_task_decomposition_improvement(self, perf: dict) -> list[str]:
        """Task decomposition improvement suggestions."""
        suggestions = []
        task_failures = perf.get("task_failure_rate", 0)
        if task_failures > 0.2:
            suggestions.append("Break complex tasks into smaller subtasks")
        return suggestions

    def _improve_error_avoidance_improvement(self, perf: dict) -> list[str]:
        """Error avoidance improvement suggestions."""
        suggestions = []
        err_rate = perf.get("error_rate", 0)
        if err_rate > 0.1:
            suggestions.append("Add pre-check steps before execution")
        return suggestions


# ---- ROS: Rule Optimization Operating System ----

@dataclass
class ROSResult:
    rules_reviewed: list = field(default_factory=list)
    optimization_suggestions: list = field(default_factory=list)


class ROS(BaseSystem):
    """Rule Optimization OS — review and optimize rules."""

    def __init__(self, config: dict):
        super().__init__("ROS", config)

    def process(self, context: dict) -> ROSResult:
        result = ROSResult()
        if not self.enabled:
            return result
        return result


# ---- KMOS: Knowledge Management Operating System ----

@dataclass
class KMOSResult:
    knowledge_extracted: int = 0
    knowledge_retrieved: list = field(default_factory=list)
    knowledge_updated: bool = False


class KMOS(BaseSystem):
    """Knowledge Management OS — extract, retrieve, update knowledge."""

    def __init__(self, config: dict):
        super().__init__("KMOS", config)

    def process(self, context: dict) -> KMOSResult:
        result = KMOSResult()
        if not self.enabled:
            return result
        return result


# ---- TPOS: Thinking Step Optimization Operating System ----

@dataclass
class TPOSResult:
    redundancy_detected: bool = False
    simplification_applied: bool = False
    strengthening_applied: bool = False
    suggestions: list = field(default_factory=list)


class TPOS(BaseSystem):
    """Thinking Step Optimization OS — standardize, simplify, strengthen reasoning."""

    def __init__(self, config: dict):
        super().__init__("TPOS", config)

    def process(self, context: dict) -> TPOSResult:
        result = TPOSResult()
        if not self.enabled:
            return result
        return result


# ---- System Manager ----

class SystemManager:
    """Manages all eight systems.

    Provides unified access to AROS, IOS, EROS, SCOS,
    ImprovementPlan, ROS, KMOS, TPOS.
    """

    def __init__(self, config: dict):
        self.config = config.get("systems", {})
        self.enabled = self.config.get("enabled", True)
        self.systems: dict[str, BaseSystem] = {}

        self._init_all()

    def _init_all(self):
        """Initialize all eight systems from config."""
        system_classes = {
            "AROS": AROS,
            "IOS": IOS,
            "EROS": EROS,
            "SCOS": SCOS,
            "improvement_plan": ImprovementPlan,
            "ROS": ROS,
            "KMOS": KMOS,
            "TPOS": TPOS,
        }
        for sys_key, sys_cls in system_classes.items():
            sys_config = self.config.get(sys_key, {})
            if sys_config.get("enabled", True):
                try:
                    self.systems[sys_key] = sys_cls(sys_config)
                except Exception as e:
                    logger.warning(f"Failed to init {sys_key}: {e}")

    def get(self, name: str) -> Optional[BaseSystem]:
        """Get a system by name."""
        return self.systems.get(name)

    def run_all(self, context: dict) -> dict:
        """Run all enabled systems on the given context."""
        results = {}
        if not self.enabled:
            return results

        for name, system in self.systems.items():
            try:
                results[name] = system.process(context)
            except Exception as e:
                logger.warning(f"System {name} failed: {e}")
                results[name] = {"error": str(e)}

        return results

    def get_status_all(self) -> dict:
        """Get status of all systems."""
        return {
            name: sys.get_status()
            for name, sys in self.systems.items()
        }
