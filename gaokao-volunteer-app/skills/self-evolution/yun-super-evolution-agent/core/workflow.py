"""
workflow.py — 六层闭环引擎 (Six-Layer Closed-Loop Engine)
Observe → Reuse → Execute → Reflect → Deposit → Flow
"""

import json
import logging
import time
import os
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

logger = logging.getLogger("yun_evolution.workflow")


class WorkflowStage:
    """Workflow stage constants."""
    OBSERVE = "observe"
    REUSE = "reuse"
    EXECUTE = "execute"
    REFLECT = "reflect"
    DEPOSIT = "deposit"
    FLOW = "flow"

    ALL_STAGES = [OBSERVE, REUSE, EXECUTE, REFLECT, DEPOSIT, FLOW]


@dataclass
class ObservedContext:
    """Output of Observe stage."""
    query: str
    intent: str = ""
    entities: dict = field(default_factory=dict)
    context_data: dict = field(default_factory=dict)
    timestamp: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()


@dataclass
class ReuseMatch:
    """Output of Reuse stage."""
    matched: bool = False
    source: str = ""
    content: str = ""
    similarity: float = 0.0
    memory_level: str = ""


@dataclass
class ExecuteResult:
    """Output of Execute stage."""
    content: str = ""
    tool_calls: list = field(default_factory=list)
    duration_ms: float = 0.0
    token_consumption: int = 0
    error: Optional[str] = None


@dataclass
class QualityResult:
    """Output of Reflect stage."""
    score: float = 0.0
    grade: str = "D"
    dimensions: dict = field(default_factory=dict)
    issues: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)


@dataclass
class DepositResult:
    """Output of Deposit stage."""
    deposited: bool = False
    category: str = ""
    key: str = ""
    dedup_info: dict = field(default_factory=dict)


@dataclass
class FlowSummary:
    """Output of Flow stage."""
    total_duration_ms: float = 0.0
    stages: dict = field(default_factory=dict)
    quality_score: float = 0.0
    quality_grade: str = "D"
    simplified: bool = False
    strengthened: bool = False


class WorkflowEngine:
    """Six-layer closed-loop execution engine.

    Orchestrates the Observe → Reuse → Execute → Reflect → Deposit → Flow pipeline.
    Supports simplification for simple queries and strengthening for complex queries.
    """

    def __init__(self, config: dict):
        self.config = config.get("workflow", {})
        self.enabled = self.config.get("enabled", True)
        self.quality_threshold = self.config.get("quality_threshold", 70)
        self.log_enabled = self.config.get("enable_logging", False)
        self.log_file = self.config.get("log_file", "")
        self._logs: list[dict] = []

    def run(
        self,
        query: str,
        scorer=None,
        memory_system=None,
        role_manager=None,
        corrector=None,
        trigger_engine=None,
        systems=None,
    ) -> FlowSummary:
        """Execute the full six-layer pipeline.

        Args:
            query: User input query string.
            scorer: Optional Scorer for Reflect stage.
            memory_system: Optional MemorySystem for Reuse/Deposit stages.
            role_manager: Optional RoleManager for Execute stage.
            corrector: Optional CorrectorEngine.
            trigger_engine: Optional TriggerEngine for evolution detection.
            systems: Optional SystemManager.

        Returns:
            FlowSummary with all stage results.
        """
        start_time = time.time()
        summary = FlowSummary()
        summary.stages = {s: {} for s in WorkflowStage.ALL_STAGES}

        stages_to_run = self._decide_stages(query, systems)

        # ---- Stage 1: Observe ----
        obs_start = time.time()
        context = self._observe(query, systems)
        summary.stages[WorkflowStage.OBSERVE] = {
            "duration_ms": (time.time() - obs_start) * 1000,
            "intent": context.intent,
        }

        # ---- Stage 2: Reuse ----
        reuse_start = time.time()
        reuse = self._reuse(context, memory_system)
        summary.stages[WorkflowStage.REUSE] = {
            "duration_ms": (time.time() - reuse_start) * 1000,
            "matched": reuse.matched,
        }

        # ---- Stage 3: Execute ----
        exec_start = time.time()
        result = self._execute(context, reuse, role_manager)
        summary.stages[WorkflowStage.EXECUTE] = {
            "duration_ms": (time.time() - exec_start) * 1000,
            "has_error": result.error is not None,
            "token_consumption": result.token_consumption,
        }

        # ---- Stage 4: Reflect ----
        reflect_start = time.time()
        quality = self._reflect(result, scorer, systems)
        summary.stages[WorkflowStage.REFLECT] = {
            "duration_ms": (time.time() - reflect_start) * 1000,
            "score": quality.score,
            "grade": quality.grade,
        }
        summary.quality_score = quality.score
        summary.quality_grade = quality.grade

        # ---- Stage 5: Deposit ----
        deposit_start = time.time()
        deposit = self._deposit(context, result, quality, memory_system)
        summary.stages[WorkflowStage.DEPOSIT] = {
            "duration_ms": (time.time() - deposit_start) * 1000,
            "deposited": deposit.deposited,
        }

        # ---- Stage 6: Flow ----
        summary.total_duration_ms = (time.time() - start_time) * 1000
        summary.simplified = len(stages_to_run) < len(WorkflowStage.ALL_STAGES)
        summary.strengthened = self._is_strengthened(query, systems)

        self._log_flow(query, summary)

        return summary

    def _decide_stages(self, query: str, systems=None) -> list[str]:
        """Decide which stages to run based on query simplicity/complexity.

        Simple queries skip Deposit + some Reflect steps.
        Complex/technical queries run full pipeline with strengthening.
        """
        simplified = self._should_simplify(query)
        if simplified:
            return [WorkflowStage.OBSERVE, WorkflowStage.REUSE,
                    WorkflowStage.EXECUTE, WorkflowStage.FLOW]
        return WorkflowStage.ALL_STAGES

    def _should_simplify(self, query: str) -> bool:
        """Check if query is simple enough to skip non-core stages."""
        if not query:
            return True
        # Simple: short, no technical depth
        complexity_signals = [
            len(query) > 100,
            any(kw in query.lower() for kw in
                ["分析", "对比", "实现", "架构", "测试", "优化",
                 "design", "implement", "architecture", "complex",
                 "analyze", "compare", "optimize"]),
            query.count(" ") > 20,
        ]
        return sum(complexity_signals) < 2

    def _is_strengthened(self, query: str, systems=None) -> bool:
        """Check if strengthening should be applied."""
        if not query:
            return False
        strengthen_signals = [
            any(kw in query.lower() for kw in
                ["技术", "架构", "实现", "安全", "性能",
                 "technical", "architecture", "security",
                 "complex", "creative", "design",
                 "多步骤", "多层次", "multi-step"]),
            len(query) > 200,
            query.count(" ") > 50,
        ]
        return sum(strengthen_signals) >= 2

    def _observe(self, query: str, systems=None) -> ObservedContext:
        """Stage 1: Observe — collect context and intent."""
        ctx = ObservedContext(query=query, timestamp=time.time())

        # Extract intent
        if systems and hasattr(systems, "get"):
            ios = systems.get("IOS")
            if ios and ios.enabled:
                ctx.intent = ios.recognize_intent(query)

        if not ctx.intent:
            ctx.intent = self._simple_intent_parse(query)

        logger.debug(f"Observe: intent={ctx.intent}, query_len={len(query)}")
        return ctx

    def _simple_intent_parse(self, query: str) -> str:
        """Basic intent classification."""
        q = query.lower().strip()
        intent_map = [
            (["分析", "对比", "评估", "评价", "analyze", "compare"], "分析"),
            (["创建", "写", "生成", "实现", "create", "write", "implement"], "创作"),
            (["搜索", "找", "查询", "search", "find", "lookup"], "搜索"),
            (["解释", "什么", "为什么", "explain", "what", "why"], "解释"),
            (["修改", "更新", "编辑", "update", "edit", "modify"], "修改"),
            (["测试", "运行", "执行", "test", "run", "execute"], "执行"),
            (["帮助", "help", "how", "怎么", "如何"], "帮助"),
        ]
        for keywords, intent in intent_map:
            if any(kw in q for kw in keywords):
                return intent
        return "通用"

    def _reuse(self, context: ObservedContext, memory_system=None) -> ReuseMatch:
        """Stage 2: Reuse — check existing memory for relevant matches."""
        match = ReuseMatch()
        if not memory_system:
            return match

        try:
            memories = memory_system.recall(context.query, top_k=3)
            if memories and memories[0].similarity > 0.7:
                match.matched = True
                match.source = memories[0].source
                match.similarity = memories[0].similarity
                match.content = memories[0].content
                match.memory_level = memories[0].level
        except Exception as e:
            logger.warning(f"Reuse memory recall failed: {e}")

        return match

    def _execute(self, context: ObservedContext, reuse: ReuseMatch,
                 role_manager=None) -> ExecuteResult:
        """Stage 3: Execute — generate response using role collaboration."""
        result = ExecuteResult()

        exec_start = time.time()
        try:
            if role_manager and role_manager.enabled:
                role_manager.run_pipeline(
                    query=context.query,
                    context=context.context_data,
                    reuse=reuse.content if reuse.matched else None,
                )

            result.content = f"Processed: {context.query[:100]}..."
            result.duration_ms = (time.time() - exec_start) * 1000
            result.token_consumption = len(context.query)

        except Exception as e:
            result.error = str(e)
            result.content = f"Error: {e}"
            logger.error(f"Execute failed: {e}")

        return result

    def _reflect(self, result: ExecuteResult, scorer=None,
                 systems=None) -> QualityResult:
        """Stage 4: Reflect — score quality and identify issues."""
        quality = QualityResult()

        if scorer and scorer.enabled:
            quality = scorer.evaluate(
                content=result.content,
                error=result.error,
                token_consumption=result.token_consumption,
            )

        # EROS error detection
        if systems and hasattr(systems, "get"):
            eros = systems.get("EROS")
            if eros and eros.enabled and result.error:
                recovery = eros.recover(result.error, {})
                quality.suggestions.extend(recovery.get("suggestions", []))

        # SCOS self-critique
        if systems and hasattr(systems, "get"):
            scos = systems.get("SCOS")
            if scos and scos.enabled:
                risks = scos.detect_risks(result.content)
                if risks:
                    quality.issues.extend(risks)

        return quality

    def _deposit(self, context: ObservedContext, result: ExecuteResult,
                 quality: QualityResult, memory_system=None) -> DepositResult:
        """Stage 5: Deposit — store quality results into memory."""
        deposit = DepositResult()
        if not memory_system or not memory_system.enabled:
            return deposit

        if quality.score >= self.quality_threshold:
            try:
                memory_system.remember(
                    text=result.content,
                    level="warm",
                    metadata={
                        "query": context.query,
                        "intent": context.intent,
                        "quality_score": quality.score,
                        "quality_grade": quality.grade,
                    },
                )
                deposit.deposited = True
                deposit.key = context.query[:50]
                deposit.dedup_info = {"method": "sha256+jaccard"}
            except Exception as e:
                logger.warning(f"Deposit failed: {e}")

        return deposit

    def _log_flow(self, query: str, summary: FlowSummary):
        """Record flow execution log."""
        entry = {
            "timestamp": time.time(),
            "query": query[:100],
            "total_duration_ms": round(summary.total_duration_ms, 2),
            "quality_score": summary.quality_score,
            "quality_grade": summary.quality_grade,
            "simplified": summary.simplified,
            "strengthened": summary.strengthened,
            "stages": {k: v.get("duration_ms", 0) for k, v in summary.stages.items()},
        }
        self._logs.append(entry)

        if self.log_enabled and self.log_file:
            try:
                os.makedirs(os.path.dirname(self.log_file), exist_ok=True)
                with open(self.log_file, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except Exception:
                pass

    def get_stats(self) -> dict:
        """Get workflow statistics."""
        if not self._logs:
            return {"runs": 0}
        scores = [l["quality_score"] for l in self._logs if l["quality_score"]]
        return {
            "runs": len(self._logs),
            "avg_quality": round(sum(scores) / len(scores), 2) if scores else 0,
            "avg_duration_ms": round(
                sum(l["total_duration_ms"] for l in self._logs) / len(self._logs), 2
            ),
            "simplified_rate": round(
                sum(1 for l in self._logs if l["simplified"]) / len(self._logs), 2
            ),
        }
