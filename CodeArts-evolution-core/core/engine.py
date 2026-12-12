"""Engine: stable façade that assembles all modules. No logic lives here."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from .config import Config
from .constitution import Constitution
from .distiller import Distiller
from .errors import ErrorRecovery
from .evolver import Candidate, Flywheel, GEPAEngine
from .gate import Gate
from .llm import LLMClient
from .logger import DEFAULT_LOGGER, Logger
from .memory import Memory
from .packaging import CompilePipeline
from .scorer import Scorer
from .skills import SkillRegistry
from .tools import ToolRegistry, schema_from_callable
from .trajectory import Trajectory
from .trigger import Trigger
from .types import Acceptance, MemoryItem, TaskResult
from .workflow import Workflow


class Engine:
    def __init__(
        self,
        workspace: Path | str,
        config: Optional[Config] = None,
        logger: Optional[Logger] = None,
    ):
        self.workspace = Path(workspace).expanduser()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.config = config or Config()
        self.log = logger or DEFAULT_LOGGER
        self.constitution = Constitution(self.workspace, self.config)
        self.gate = Gate(self.workspace, self.config, self.constitution)
        self.memory = Memory(self.workspace, self.config)
        self.scorer = Scorer(self.config)
        self.distiller = Distiller(self.workspace, self.config)
        self.trigger = Trigger(self.workspace, self.config)
        self.skills = SkillRegistry(self.workspace, self.config)
        self.trajectory = Trajectory(self.workspace, self.config)
        self.errors = ErrorRecovery(self.config)
        self.llm = LLMClient(
            self.config, cache_path=self.workspace / "llm_capabilities.json"
        )
        self.tools = ToolRegistry(self.config)
        self.gepa = GEPAEngine(self.config)
        self.flywheel = Flywheel(self.workspace, self.config)
        self.packaging = CompilePipeline(self.config)
        self.workflow = Workflow(self.workspace, self.config, self.gate, self.constitution)

    # -------- primary API -------- #
    def run_task(
        self,
        task: str,
        criteria: Sequence[Acceptance | Dict[str, Any]],
        execute: Callable[[str], str],
        task_id: Optional[str] = None,
        resume: bool = True,
        metrics: Optional[Dict[str, float]] = None,
    ) -> TaskResult:
        result = self.workflow.run(
            task, criteria, execute, task_id=task_id, resume=resume, metrics=metrics
        )
        if result.state.value == "done":
            quality = self.scorer.score(task)
            result.score = quality.score
            result.grade = quality.grade
            item = self.distiller.deposit(task, quality.score)
            result.deposited = item is not None
            if item is not None:
                self.memory.put_hot(
                    MemoryItem(
                        key=item.key, content=item.content, importance=quality.score / 10.0
                    )
                )
        tid = self.trajectory.append(
            {"task": task, "state": result.state.value, "output": result.message, "score": result.score}
        )
        result.trajectory_id = tid
        result.trigger = self.trigger.check().get("should_evolve", False)
        return result

    def verify(self, criteria: Sequence[Dict[str, Any]], text: str = "") -> Dict[str, Any]:
        result = self.gate.evaluate(criteria, text=text)
        return {"state": result.state.value, "exit_code": result.exit_code, "checks": [c.__dict__ for c in result.checks]}

    def evolve(self, prompt: str, evaluator: Optional[Callable[[str], float]] = None) -> Dict[str, Any]:
        best = self.gepa.optimise(
            prompt,
            evaluator or (lambda text: min(1.0, len(text) / 200.0)),
        )
        status = self.flywheel.propose_l2(best, evaluator, best.score if best.approved else 0.0)
        return {"version": best.version, "score": best.score, "approved": best.approved, "status": status}

    def retrieval_health(self) -> Dict[str, Any]:
        """Is COLD actually searchable? A count mismatch means a dead index.

        This check exists because `search_cold` used to return [] forever: the
        FTS shadow table was created but never written, and the failure looked
        exactly like "nothing matched". Comparing row counts makes that visible.
        """
        stats = self.memory.stats()
        cold = int(stats.get("cold", 0))
        indexed = int(stats.get("cold_indexed", 0))
        vectors = int(stats.get("vectors", 0))
        problems: List[str] = []
        if cold and indexed < cold:
            problems.append(f"fts_index_stale: {indexed}/{cold}")
        if cold and vectors < cold:
            problems.append(f"vector_index_partial: {vectors}/{cold}")
        return {
            "cold": cold,
            "fts_indexed": indexed,
            "vectors": vectors,
            "ok": not problems,
            "problems": problems,
            "fix": "engine.index_memory()" if problems else "",
        }

    def doctor(self) -> Dict[str, Any]:
        """SOP #9: monitoring health entry. Safe to poll periodically (read-only)."""
        report: Dict[str, Any] = {
            "version": self.config.get("version"),
            "memory": self.memory.stats(),
            "retrieval": self.retrieval_health(),
            "trigger": self.trigger.check(),
            "skills": self.skills.stats(),
            "trajectory": self.trajectory.stats(),
            "toolchain": self.packaging.check_toolchain(),
            "tools": self.tools.stats(),
            "llm": {
                "providers": [str(p.get("name", "unknown")) for p in self.llm.all_providers()],
                "usable": [str(p.get("name", "unknown")) for p in self.llm.ranked()],
                "capabilities": self.llm.cached_capabilities(),
            },
            "safety": {
                "allow_live_llm": self.config.get("safety.allow_live_llm", True),
                "credits_confirmed": self.config.get("safety.credits_confirmed", False),
            },
        }
        self.log.info("doctor report assembled")
        return report

    def preflight(self) -> Dict[str, Any]:
        """SOP #8 preflight gate: fail fast on unsafe config; give remediation hints.

        Never silently degrades. Returns structured verdict with exit_code.
        """
        problems: List[str] = []
        fixes: List[str] = []
        if not bool(self.config.get("safety.allow_live_llm", True)):
            problems.append("live LLM disabled")
        if not self.config.get("version"):
            problems.append("missing version")
            fixes.append("set version in config")
        if not self.workspace.exists() or not os.access(str(self.workspace), os.W_OK):
            problems.append("workspace not writable")
            fixes.append(f"check permissions on {self.workspace}")
        ok = not problems
        verdict: Dict[str, Any] = {
            "ok": ok,
            "exit_code": 0 if ok else 2,
            "problems": problems,
            "fixes": fixes,
            "safety": {
                "allow_live_llm": self.config.get("safety.allow_live_llm", True),
                "credits_confirmed": self.config.get("safety.credits_confirmed", False),
            },
        }
        if ok:
            self.log.ok("preflight passed")
        else:
            self.log.fail(f"preflight failed: {problems}")
        return verdict

    def guard(self, text: str) -> Dict[str, Any]:
        return self.constitution.enforce(text)

    def dream(self) -> Dict[str, Any]:
        return self.memory.dream_consolidate()

    # -------- memory retrieval (v1.1.0) -------- #
    def recall(self, query: str, limit: int = 5, hybrid: bool = True) -> List[Dict[str, Any]]:
        """Search COLD memory; hybrid fuses lexical recall with vector similarity."""
        rows = (
            self.memory.search_hybrid(query, limit=limit)
            if hybrid
            else self.memory.search_cold(query, limit=limit)
        )
        return [{"key": key, "content": content, "score": score} for key, content, score in rows]

    def index_memory(self) -> Dict[str, int]:
        """Rebuild the COLD FTS + vector indexes (needed once after upgrading)."""
        return self.memory.reindex_cold()

    # -------- tools (v1.1.0) -------- #
    def register_tool(self, fn=None, **kwargs):
        """Expose a Python callable to the LLM; the schema is derived, not hand-written."""
        return self.tools.register(fn, **kwargs)

    def tool_specs(self) -> List[Dict[str, Any]]:
        return self.tools.specs()

    def agent(self, task: str, max_rounds: Optional[int] = None, approved: bool = False) -> Dict[str, Any]:
        """Run a tool-calling loop against the configured provider.

        `max_rounds=None` defers to `tools.max_rounds` so the credit ceiling
        lives in one place (config) instead of being re-hardcoded per call site.
        """
        return self.tools.run_loop(
            self.llm, [{"role": "user", "content": task}], max_rounds=max_rounds, approved=approved
        )

    def capabilities(self, refresh: bool = False, provider: Optional[str] = None) -> Dict[str, Any]:
        """What the configured provider can actually do.

        Read-only by default: `refresh=False` returns the cached report (or an
        `unknown` stub) so monitoring never spends credits or makes a request.
        """
        target = None
        if provider:
            target = next(
                (p for p in self.llm.all_providers() if p.get("name") == provider), None
            )
            if target is None:
                return {"ok": False, "error": f"unknown_provider: {provider}"}
        if not refresh:
            cached = self.llm.cached_capabilities(provider)
            if cached is not None:
                return {"ok": True, "cached": True, **cached}
            return {
                "ok": False,
                "cached": False,
                "error": "no cached capability report; call capabilities(refresh=true)",
            }
        return {"ok": True, "cached": False, **self.llm.probe_capabilities(target).to_dict()}
