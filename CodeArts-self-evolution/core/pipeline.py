"""Five-stage auto pipeline: LOAD -> COMPARE -> FUSE -> EXECUTE -> RELEASE.

Auto rule: when >= threshold skills are requested together, run the whole flow
automatically. RELEASE ALWAYS runs in a finally block, even on error.

v2.1: all four mandatory constraints are wired here (not only in Engine.fuse):
unified contract, mutex/circuit/fallback, quota, and full-link tracing. Each
guard is injected by Engine so Pipeline stays side-effect free and testable.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .capability import build_profile
from .comparer import compare
from .config import Config
from .executor import Runner, execute_plan
from .fuser import fuse
from .gate import blocks_promotion, evaluate as evaluate_gate
from .loader import SkillRegistry, load_paths, should_auto_trigger
from .quota import CircuitBreaker, ResourceLedger, TimeoutGuard, fallback
from .releaser import release
from .trace import Tracer
from .types import (
    CircuitOpenError,
    ConfigError,
    ContractCheck,
    ContractError,
    Layer,
    QuotaError,
    RunResult,
    RunState,
    Stage,
    STAGE_ORDER,
)
from .utils import Logger


class Pipeline:
    def __init__(
        self,
        workspace: Path | str,
        config: Config,
        logger: Optional[Logger] = None,
        tracer: Optional[Tracer] = None,
        ledger: Optional[ResourceLedger] = None,
        circuit: Optional[CircuitBreaker] = None,
        timeout: Optional[TimeoutGuard] = None,
        contract_check: Optional[Callable[[List[Any]], ContractCheck]] = None,
    ):
        self.workspace = Path(workspace).expanduser()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.config = config
        self.log = logger or Logger()
        self.tracer = tracer
        self.ledger = ledger
        self.circuit = circuit
        self.timeout = timeout
        self.contract_check = contract_check

    # ------------------------------------------------------------------ helpers
    def _emit(self, stage: str, ok: bool, detail: str = "", layer: str = Layer.DISPATCH.value) -> None:
        if self.tracer is not None:
            self.tracer.emit(layer, stage, ok, detail)

    def stages(self) -> List[str]:
        return [s.value for s in STAGE_ORDER]

    def auto(
        self,
        paths: List[str],
        task: str = "",
        runner: Optional[Runner] = None,
        resources: Optional[Dict[str, float]] = None,
    ) -> RunResult:
        """Auto entry: detect multi-skill need, run full flow, release at end."""
        multi = should_auto_trigger(paths, self.config)
        if not multi:
            return RunResult(task=task or "single-skill (no fusion needed)", state=RunState.READY, trigger_multi=False)
        return self.run(
            task or f"fuse {len(paths)} skills",
            paths,
            runner or (lambda _: "OK"),
            resources=resources,
        )

    # ---------------------------------------------------------------------- run
    def run(
        self,
        task: str,
        paths: List[str],
        runner: Runner,
        do_execute: bool = True,
        resources: Optional[Dict[str, float]] = None,
    ) -> RunResult:
        """Run all five stages. RELEASE is guaranteed via finally."""
        result = RunResult(task=task, state=RunState.RUNNING, trigger_multi=True)
        registry = SkillRegistry()
        temp_paths: List[Path] = []
        reservation = None
        started = time.monotonic()
        fallback_enabled = bool(self.config.get("guard.fallback_enabled", True))

        try:
            # CIRCUIT (constraint 2) - fail fast before any loading work.
            if self.circuit is not None:
                self.circuit.before_call()
                self._emit("circuit", True, self.circuit.state)

            # QUOTA (constraint 3)
            if resources and self.ledger is not None:
                try:
                    reservation = self.ledger.acquire("fuse", resources)
                    self._emit("quota", True, str(resources))
                except QuotaError as exc:
                    self._emit("quota", False, str(exc))
                    if not fallback_enabled:
                        raise
                    self.log.warn(f"quota denied -> degraded: {exc}")
                    result.degraded.append("quota-denied")

            # LOAD
            specs = load_paths(paths, registry, self.config)
            valid_specs = [s for s in specs if s.exists]
            result.loaded = len(valid_specs)
            result.stages.append(Stage.LOAD.value)
            self._emit("load", bool(valid_specs), f"{result.loaded} skills")
            self.log.ok(f"LOAD: {result.loaded} skills")
            if not valid_specs:
                raise ConfigError("no valid skill paths to load")
            specs = valid_specs

            # CONTRACT (constraint 1) - wired into the pipeline, not an afterthought.
            if self.contract_check is not None:
                check = self.contract_check(specs)
                result.contract_ok = check.ok
                detail = (
                    f"mutex={len(check.mutex_conflicts)} missing={len(check.missing)} "
                    f"invalid={len(check.invalid)}"
                )
                self._emit("contract", check.ok, detail)
                blocked = bool(check.missing) or bool(check.invalid)
                if blocked and not fallback_enabled:
                    raise ContractError(detail)
                drop = set(check.degraded)
                if check.invalid:
                    drop.update(check.invalid.keys())
                if drop:
                    if not fallback_enabled:
                        raise ContractError(f"degradation disabled; offending={sorted(drop)}")
                    before = len(specs)
                    specs = [s for s in specs if s.name not in drop]
                    result.degraded.extend(sorted(drop))
                    self.log.warn(f"contract -> degraded, dropped {before - len(specs)} skills: {sorted(drop)}")
                    if not specs:
                        raise ContractError("all skills dropped by contract degradation")
                    self._emit("contract_degrade", True, ",".join(sorted(drop)))

            # COMPARE
            report = compare(specs, self.config)
            result.report = report
            result.stages.append(Stage.COMPARE.value)
            self._emit("compare", True, f"{len(report.pairs)} pairs")
            self.log.info(f"COMPARE: {len(report.pairs)} pairs, {len(report.redundancy_groups)} redundant groups")

            # FUSE
            plan = fuse(task, report, self.config)
            result.plan = plan
            result.stages.append(Stage.FUSE.value)
            self._emit("fuse", True, f"{len(plan.steps)} steps")
            self.log.ok(f"FUSE: {len(plan.steps)} steps, saved {plan.dedup_saved} redundant")

            # capability five-step (co-built, does not add a pipeline stage)
            result.profile = build_profile(report, self.config)

            # EXECUTE with v2.1 hard timeout at every step.
            if do_execute:
                strict_timeout = bool(self.config.get("guard.timeout_strict", True))

                def guarded(detail: str) -> str:
                    if self.timeout is None:
                        return runner(detail)
                    try:
                        return self.timeout.run_limited(runner, detail)
                    except TimeoutError as exc:
                        result.timed_out = True
                        self._emit("timeout", False, str(exc))
                        if strict_timeout:
                            raise
                        self.log.warn(f"step timeout -> degraded: {exc}")
                        return "TIMEOUT: degraded"

                result.steps = execute_plan(plan, guarded, self.workspace, self.config)
                result.stages.append(Stage.EXECUTE.value)
                self._emit("execute", True, f"{len(result.steps)} steps")
                failed = [r for r in result.steps if not r.ok]
                if failed:
                    self.log.warn(f"EXECUTE: {len(failed)} steps without evidence")
                else:
                    self.log.ok(f"EXECUTE: {len(result.steps)} steps done")
                # v2.4: judge what actually came back, not just that we returned.
                result.gate = evaluate_gate(result.steps, self.config, len(plan.steps))
                self._emit(
                    "gate",
                    result.gate.passed,
                    f"{result.gate.state.value} {result.gate.verified}/{result.gate.total}",
                )

            # TIMEOUT budget (overall, advisory event even when no step timed out).
            if self.timeout is not None and self.timeout.expired(started) and not result.timed_out:
                self._emit("timeout", False, "overall budget exceeded")

            verdict = result.gate
            if verdict is not None and blocks_promotion(verdict, self.config):
                result.state = RunState.PARTIAL if verdict.verified else RunState.BLOCKED
                result.error = (
                    f"evidence gate: {verdict.state.value}; " + "; ".join(verdict.reasons[:3])
                )
                self._emit("gate_blocked", False, result.state.value)
                self.log.fail(result.error)
            else:
                result.state = RunState.DONE
                self._emit("done", True, result.state.value)
        except CircuitOpenError as exc:
            target = fallback(self.config.get("guard.degrade_to", "local"), self.config, str(exc))
            result.state = RunState.BLOCKED
            result.error = f"CircuitOpenError: fallback={target}"
            self._emit("circuit", False, result.error)
        except Exception as exc:  # noqa: BLE001 - pipeline boundary records then releases
            result.state = RunState.BLOCKED
            result.error = f"{type(exc).__name__}: {exc}"
            self._emit("error", False, result.error)
            self.log.fail(result.error)
        finally:
            # RELEASE - always, immediately after task end
            receipt = release(registry, self.workspace, self.config, temp_paths)
            result.released = bool(receipt.get("ok"))
            result.stages.append(Stage.RELEASE.value)
            self._emit("release", bool(result.released), f"residue={receipt.get('residue')}")
            self.log.ok(f"RELEASE: {receipt['released']} handles dropped, residue={receipt['residue']}")
            if reservation is not None and self.ledger is not None:
                self.ledger.release(reservation.rid)
            if self.circuit is not None:
                if result.state.value == RunState.DONE.value:
                    self.circuit.record_success()
                else:
                    self.circuit.record_failure()
                snapshot = self.circuit.snapshot()
                self._emit("circuit", snapshot["state"] != "open", str(snapshot))
            result.degraded = sorted(set(result.degraded))
        return result
