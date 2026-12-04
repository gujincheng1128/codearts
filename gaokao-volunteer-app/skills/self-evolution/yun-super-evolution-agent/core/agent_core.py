"""
agent_core.py — 超级进化Agent 核心 (Super Evolution Agent Core)

Top-level orchestrator that integrates all 8 subsystems:
  - WorkflowEngine (六层闭环)
  - Scorer (八维度评分)
  - MemorySystem (七层记忆)
  - TriggerEngine (五维度触发)
  - CorrectorEngine (五大纠错)
  - SystemManager (八系统整合)
  - RoleManager (四角色协作)
  - Distillation & Performance logging
"""

import json
import time
import os
import yaml
import logging
from typing import Optional

from .workflow import WorkflowEngine, FlowSummary
from .scorer import Scorer, ScoreResult
from .memory import MemorySystem
from .trigger import TriggerEngine, TriggerResult
from .corrector import CorrectorEngine, CorrectionResult
from .systems import SystemManager
from .roles import RoleManager

logger = logging.getLogger("yun_evolution.agent.core")


class SuperEvolutionAgent:
    """Unified Super Evolution Agent — the top-level entry point.

    Integrates six-layer workflow, eight-dimension scoring, seven-layer memory,
    five-dimension trigger, five-method correction, eight-system architecture,
    and four-role collaboration.

    Usage:
        agent = SuperEvolutionAgent(config_path="config/config.yaml")
        result = agent.process(
            query="How do I optimize this database query?",
            context={"domain": "database"},
        )
    """

    def __init__(self, config: Optional[dict] = None,
                 config_path: Optional[str] = None):
        """Initialize the evolution agent.

        Args:
            config: Dict config (takes precedence over file).
            config_path: Path to YAML config file (used if config is None).
        """
        # Load config
        self.config = config or self._load_config(config_path or self._default_config_path())

        # Initialize all subsystems
        self.workflow = WorkflowEngine(self.config)
        self.scorer = Scorer(self.config)
        self.memory = MemorySystem(self.config)
        self.trigger = TriggerEngine(self.config)
        self.corrector = CorrectorEngine(self.config)
        self.systems = SystemManager(self.config)
        self.roles = RoleManager(self.config)

        # Performance data
        self.performance_data = self._load_performance()
        self._interaction_count = 0

        logger.info("SuperEvolutionAgent initialized")

    def _default_config_path(self) -> str:
        """Default config path relative to skill root."""
        return os.path.join(
            os.path.dirname(__file__), "..", "config", "config.yaml"
        )

    def _load_config(self, config_path: str) -> dict:
        """Load configuration from YAML file."""
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            logger.warning(f"Config load failed: {e}, using empty config")
            return {}

    # ---- Main processing pipeline ----

    def process(self, query: str, context: dict = None) -> dict:
        """Process a query through the full evolution pipeline.

        This is the main entry point. It runs:
        1. Workflow (observe → reuse → execute → reflect → deposit → flow)
        2. Quality scoring
        3. Correction (if issues found)
        4. Trigger evaluation (for self-evolution)
        5. Performance logging

        Args:
            query: User input string.
            context: Optional dict with extra context (domain, categories, etc.).

        Returns:
            Dict with processing results.
        """
        start_time = time.time()
        context = context or {}
        self._interaction_count += 1

        # ---- 1. Workflow ----
        flow_summary = self.workflow.run(
            query=query,
            scorer=self.scorer,
            memory_system=self.memory,
            role_manager=self.roles,
            corrector=self.corrector,
            trigger_engine=self.trigger,
            systems=self.systems,
        )

        # ---- 2. Score ----
        score_result = self.scorer.evaluate(
            content=query,
            **context,
        )

        # ---- 3. Correct (if score is low) ----
        corrections = []
        if score_result.total_score < 60:
            correction_results = self.corrector.correct_all(
                content=query,
                context={"query": query, **context},
            )
            corrections = [r.to_dict() if hasattr(r, 'to_dict') else {
                "method": r.method,
                "success": r.success,
                "corrections": r.corrections,
                "score_delta": r.score_delta,
            } for r in correction_results]

        # ---- 4. Trigger evaluation ----
        trigger_result = self.trigger.evaluate(
            errors=context.get("errors", []),
            knowledge_gaps=context.get("knowledge_gaps", []),
            performance_data={
                "response_time_ms": (time.time() - start_time) * 1000,
                "token_consumption": context.get("tokens", 0),
                "baseline_response_time_ms": self.performance_data.get(
                    "avg_response_time_ms", 1000
                ),
            },
        )

        # ---- 5. Performance logging ----
        total_ms = (time.time() - start_time) * 1000
        self._record_performance({
            "interaction": self._interaction_count,
            "query": query[:100],
            "response_time_ms": total_ms,
            "quality_score": score_result.total_score,
            "quality_grade": score_result.grade,
            "workflow_simplified": flow_summary.simplified,
            "should_evolve": trigger_result.should_evolve,
            "corrections_applied": len(corrections),
        })

        # ---- 6. Build result ----
        result = {
            "processed": True,
            "query": query,
            "metrics": {
                "duration_ms": round(total_ms, 2),
                "quality_score": score_result.total_score,
                "quality_grade": score_result.grade,
                "interaction": self._interaction_count,
            },
            "workflow": {
                "simplified": flow_summary.simplified,
                "strengthened": flow_summary.strengthened,
                "stages": flow_summary.stages,
            },
            "dimension_scores": {
                k: {"score": v["score"], "weight": v["weight"]}
                for k, v in score_result.dimensions.items()
            } if hasattr(score_result, 'dimensions') else {},
            "corrections": corrections,
            "trigger": {
                "should_evolve": trigger_result.should_evolve,
                "priority": trigger_result.priority,
                "total_score": trigger_result.total_score,
                "active_triggers": trigger_result.triggers,
            },
            "evolution_needed": trigger_result.should_evolve,
        }

        return result

    # ---- Evolution ----

    def evolve(self) -> dict:
        """Run the self-evolution process.

        Analyzes performance data, identifies improvement areas,
        and updates internal configurations.

        Returns:
            Dict with evolution results.
        """
        if not self.trigger.enabled:
            return {"evolved": False, "reason": "Trigger engine disabled"}

        result = {
            "evolved": True,
            "timestamp": time.time(),
            "improvements": [],
            "config_updates": {},
        }

        # Analyze performance
        perf = self._analyze_performance()

        # Generate improvements from systems
        systems_result = self.systems.run_all({
            "content": json.dumps(perf),
            "performance": perf,
        })

        for sys_name, sys_result in systems_result.items():
            if hasattr(sys_result, "suggestions") and sys_result.suggestions:
                result["improvements"].extend({
                    "system": sys_name,
                    "suggestions": sys_result.suggestions,
                })

        # Record evolution
        self.trigger.record_evolution()

        logger.info(f"Evolution completed: {len(result['improvements'])} improvements")
        return result

    # ---- Memory interface ----

    def remember(self, text: str, level: str = "warm",
                 metadata: dict = None) -> bool:
        """Store something into memory."""
        return self.memory.remember(text, level=level, metadata=metadata)

    def recall(self, query: str, top_k: int = 5) -> list:
        """Retrieve from memory."""
        return self.memory.recall(query, top_k=top_k)

    # ---- Statistics ----

    def get_stats(self) -> dict:
        """Get complete agent statistics."""
        return {
            "interactions": self._interaction_count,
            "workflow": self.workflow.get_stats(),
            "scorer": self.scorer.get_stats(),
            "memory": self.memory.get_stats(),
            "trigger": self.trigger.get_stats(),
            "corrector": self.corrector.get_stats(),
            "systems": self.systems.get_status_all(),
            "roles": self.roles.get_profile_all(),
            "performance": self.performance_data,
        }

    def get_status(self) -> str:
        """Get a human-readable status string."""
        stats = self.get_stats()
        lines = [
            f"🤖 Super Evolution Agent v{self.config.get('base', {}).get('version', '?')}",
            f"📊 Interactions: {stats['interactions']}",
            "",
            "--- Workflow ---",
            f"  Runs: {stats['workflow'].get('runs', 0)}",
            f"  Avg quality: {stats['workflow'].get('avg_quality', 'N/A')}",
            f"  Avg duration: {stats['workflow'].get('avg_duration_ms', 'N/A')}ms",
            f"  Simplified rate: {stats['workflow'].get('simplified_rate', 'N/A')}",
            "",
            "--- Memory ---",
            f"  Working: {stats['memory'].get('working_memory_size', 0)} items",
            "",
            "--- Trigger ---",
            f"  Should evolve: {self.trigger.evaluate().should_evolve}",
            "",
            "--- Corrector ---",
        ]
        for method, s in stats.get("corrector", {}).items():
            lines.append(f"  {method}: {s.get('attempts', 0)} att, {s.get('success_rate', 0)} success")
        lines.append("")
        lines.append("--- Systems ---")
        for name, status in stats.get("systems", {}).items():
            s = status.get("enabled", False)
            lines.append(f"  {'✅' if s else '⛔'} {name}")
        return "\n".join(lines)

    # ---- Performance tracking ----

    def _record_performance(self, entry: dict):
        """Record a performance data point."""
        try:
            data = self.performance_data
            entries = data.setdefault("history", [])
            entries.append(entry)

            # Keep last 1000 entries
            if len(entries) > 1000:
                data["history"] = entries[-1000:]

            # Recalculate averages
            recent = entries[-100:]
            if recent:
                data["avg_response_time_ms"] = round(
                    sum(e["response_time_ms"] for e in recent) / len(recent), 2
                )
                data["avg_quality_score"] = round(
                    sum(e["quality_score"] for e in recent) / len(recent), 2
                )
                data["total_interactions"] = self._interaction_count

            self._save_performance(data)
        except Exception as e:
            logger.warning(f"Performance record failed: {e}")

    def _analyze_performance(self) -> dict:
        """Analyze performance data for evolution decisions."""
        data = self.performance_data
        history = data.get("history", [])
        recent = history[-50:] if len(history) > 50 else history

        if not recent:
            return {"error": "no_data"}

        return {
            "avg_response_time_ms": data.get("avg_response_time_ms", 0),
            "avg_quality_score": data.get("avg_quality_score", 0),
            "total_interactions": self._interaction_count,
            "recent_responses": [
                {
                    "time": e.get("response_time_ms", 0),
                    "quality": e.get("quality_score", 0),
                    "grade": e.get("quality_grade", "D"),
                }
                for e in recent[-10:]  # Last 10
            ],
        }

    # ---- Persistence ----

    def _load_performance(self) -> dict:
        """Load performance data from disk."""
        path = self.config.get("performance", {}).get(
            "data_file",
            os.path.join(
                os.path.dirname(__file__), "..", "data", "performance_data.json"
            ),
        )
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {"history": []}

    def _save_performance(self, data: dict):
        """Save performance data to disk."""
        path = self.config.get("performance", {}).get(
            "data_file",
            os.path.join(
                os.path.dirname(__file__), "..", "data", "performance_data.json"
            ),
        )
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Save performance failed: {e}")

    def close(self):
        """Graceful shutdown — persist all state."""
        self._save_performance(self.performance_data)
        logger.info("SuperEvolutionAgent shutdown complete")
