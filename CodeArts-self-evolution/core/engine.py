"""One engine, three closed-loop layers (v2.1). Stable façade; no business logic.

  CAPABILITY  learn->inventory->gap->optimize->integrate  (long-term base)
  DISPATCH    load->compare->fuse->execute->release        (realtime task)
  RELEASE     package->normalize->test->deploy->archive    (version delivery)

Four hard constraints are wired into the injected Pipeline (not duplicated in
each module): unified contract, mutex + timeout + circuit/fallback, resource
quota, and full-link tracing. v2.1 additionally persists quota/circuit state
so multiple workers share the same guard decisions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .capability import build_profile
from .comparer import compare
from .config import Config
from .contract import register_contracts, resolve_mutex, validate
from .fuser import fuse
from .loader import SkillRegistry, load_paths
from .pipeline import Pipeline, Runner
from .quota import CircuitBreaker, ResourceLedger, TimeoutGuard
from .release import Deployer, TestRunner, run_release
from .trace import Tracer
from .types import (
    CapabilityProfile,
    CapStage,
    ContractCheck,
    GateVerdict,
    Layer,
    LAYER_ORDER,
    ReleaseResult,
    RunResult,
    SkillContract,
    SystemReport,
)
from .utils import Logger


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
        self.log = logger or Logger(min_level=str(self.config.get("logging.min_level", "OK")))
        # v2.1 shared components; quota + circuit survive across workers.
        self.tracer = Tracer(self.config)
        state_base = self.workspace / str(self.config.get("runtime.state_file", "runtime_state.json"))
        quota_state = state_base.with_name(f"{state_base.stem}_quota{state_base.suffix}")
        circuit_state = state_base.with_name(f"{state_base.stem}_circuit{state_base.suffix}")
        self.ledger = ResourceLedger(self.config, state_path=quota_state)
        self.circuit = CircuitBreaker(self.config, state_path=circuit_state)
        self.timeout = TimeoutGuard(self.config)
        self.contracts: Dict[str, SkillContract] = {}
        self.pipeline = Pipeline(
            self.workspace,
            self.config,
            self.log,
            tracer=self.tracer,
            ledger=self.ledger,
            circuit=self.circuit,
            timeout=self.timeout,
            contract_check=self._check_contracts,
        )

    # ------------------------------------------------------------------ capability
    def profile(self, paths: List[str]) -> CapabilityProfile:
        """CAPABILITY layer: build the five-step base profile."""
        registry = SkillRegistry()
        specs = [s for s in load_paths(paths, registry, self.config) if s.exists]
        report = compare(specs, self.config)
        profile = build_profile(report, self.config)
        registry.clear()
        for stage, items in (
            (CapStage.LEARN, profile.learn),
            (CapStage.INVENTORY, profile.inventory),
            (CapStage.GAP, profile.gap),
            (CapStage.OPTIMIZE, profile.optimize),
            (CapStage.INTEGRATE, profile.integrate),
        ):
            self.tracer.emit(
                Layer.CAPABILITY.value,
                stage.value,
                True,
                f"{len(items)} items",
            )
        self.persist_trace()
        return profile

    # -------------------------------------------------------------------- dispatch
    def _check_contracts(self, specs: List[Any]) -> ContractCheck:
        """Build/validate contracts, then mark skills to drop on mutex/strict errors."""
        contracts = register_contracts(specs, self.contracts, self.config)
        check = validate(contracts, self.config)
        if check.mutex_conflicts or check.invalid:
            ranked = [c.name for c in contracts]
            kept, dropped = resolve_mutex(contracts, ranked, self.config)
            check.degraded = sorted(set(check.degraded) | set(dropped) | set(check.invalid.keys()))
        self.tracer.emit(
            Layer.DISPATCH.value,
            "contract",
            check.ok,
            f"mutex={len(check.mutex_conflicts)} missing={len(check.missing)} "
            f"invalid={len(check.invalid)} degraded={check.degraded}",
        )
        return check

    def fuse(
        self,
        task: str,
        paths: List[str],
        runner: Optional[Runner] = None,
        do_execute: bool = True,
        resources: Optional[Dict[str, float]] = None,
    ) -> RunResult:
        """DISPATCH layer. All four constraints are enforced inside Pipeline."""
        result = self.pipeline.run(
            task,
            paths,
            runner or (lambda _: "OK"),
            do_execute=do_execute,
            resources=resources,
        )
        self.persist_trace()
        return result

    def auto(self, paths: List[str], task: str = "", runner: Optional[Runner] = None) -> RunResult:
        """Auto-trigger dispatch when >= threshold skills are requested."""
        result = self.pipeline.auto(paths, task, runner or (lambda _: "OK"))
        self.persist_trace()
        return result

    # --------------------------------------------------------------------- release
    def release(
        self,
        source: Path | str,
        test_runner: Optional[TestRunner] = None,
        deployer: Optional[Deployer] = None,
        target: Optional[Path | str] = None,
        gate: Optional[GateVerdict] = None,
    ) -> ReleaseResult:
        """RELEASE layer: version delivery with rollback on failure.

        `gate` is the dispatch verdict (e.g. from a previous `fuse()` result);
        required only when `delivery.require_gate` is enabled.
        """
        result = run_release(
            source=Path(source).expanduser(),
            workspace=self.workspace,
            config=self.config,
            tracer=self.tracer,
            test_runner=test_runner,
            deployer=deployer,
            target=Path(target).expanduser() if target else None,
            gate=gate,
        )
        self.tracer.emit(
            Layer.RELEASE.value,
            "result",
            result.state.value == "done",
            f"rollback={result.rolled_back} error={result.error}",
        )
        self.persist_trace()
        return result

    # ----------------------------------------------------------------------- system
    def run_system(
        self,
        paths: List[str],
        source: Optional[Path | str] = None,
        test_runner: Optional[TestRunner] = None,
    ) -> SystemReport:
        """One call drives all three layers in order (capability -> dispatch -> release)."""
        self.profile(paths)
        self.fuse("system run", paths, do_execute=False)
        if source is not None:
            self.release(source, test_runner=test_runner)
        self.persist_trace()
        return self.system_report()

    def system_report(self) -> SystemReport:
        return SystemReport(
            version=str(self.config.get("version")),
            layers=[l.value for l in LAYER_ORDER],
            contracts=len(self.contracts),
            active_reservations=self.ledger.active(),
            trace_events=len(self.tracer.events()),
            circuit_open=self.circuit.state == "open",
            doctor=self.doctor(),
        )

    def stages(self) -> List[str]:
        return self.pipeline.stages()

    def layers(self) -> List[str]:
        return [l.value for l in LAYER_ORDER]

    def trace_events(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.tracer.events()]

    def persist_trace(self) -> Path:
        """Flush the full-link trace to workspace for cross-process traceability."""
        path = self.workspace / "trace.jsonl"
        if self.tracer.events():
            self.tracer.flush_jsonl(path)
        return path

    def doctor(self) -> Dict[str, Any]:
        return {
            "version": self.config.get("version"),
            "layers": self.layers(),
            "stages": self.stages(),
            "auto_trigger_threshold": self.config.get("auto_trigger_threshold"),
            "contract": {
                "enforce": self.config.get("contract.enforce"),
                "mutex_enabled": self.config.get("contract.mutex_enabled"),
                "strict": self.config.get("contract.strict"),
            },
            "semantic": {
                "enabled": self.config.get("semantic.enabled"),
                "weight_lexical": self.config.get("semantic.weight_lexical"),
                "weight_ngram": self.config.get("semantic.weight_ngram"),
            },
            "guard": {
                "circuit": self.circuit.snapshot(),
                "timeout_seconds": self.timeout.seconds,
                "timeout_strict": self.config.get("guard.timeout_strict"),
                "fallback_enabled": self.config.get("guard.fallback_enabled"),
            },
            "quota": {"limits": self.ledger.limits(), "usage": self.ledger.usage()},
            "runtime_state": str(self.workspace / str(self.config.get("runtime.state_file", "runtime_state.json"))),
            "trace": self.tracer.summary(),
            "release_stages": [str(s) for s in self.config.get("delivery.stages", [])],
        }
