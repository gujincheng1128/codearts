"""Data contracts for the multi-skill fusion engine.

Layer order (strict, one-way):
  types <- utils <- loader/comparer/fuser/executor/capability <- registry <- pipeline <- engine
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


def now() -> datetime:
    return datetime.now(timezone.utc)


class Stage(str, Enum):
    LOAD = "load"
    COMPARE = "compare"
    FUSE = "fuse"
    EXECUTE = "execute"
    RELEASE = "release"


STAGE_ORDER = [Stage.LOAD, Stage.COMPARE, Stage.FUSE, Stage.EXECUTE, Stage.RELEASE]


class CapStage(str, Enum):
    LEARN = "learn"
    INVENTORY = "inventory"
    GAP = "gap"
    OPTIMIZE = "optimize"
    INTEGRATE = "integrate"


class RunState(str, Enum):
    READY = "ready"
    RUNNING = "running"
    DONE = "done"
    # v2.4: the plan ran but the evidence gate could not confirm every step.
    PARTIAL = "partial"
    BLOCKED = "blocked"


class Layer(str, Enum):
    """The three closed-loop layers sharing one engine."""

    CAPABILITY = "capability"  # long-term base: learn->inventory->gap->optimize->integrate
    DISPATCH = "dispatch"  # realtime task: load->compare->fuse->execute->release
    RELEASE = "release"  # version delivery: package->normalize->test->deploy->archive


LAYER_ORDER = [Layer.CAPABILITY, Layer.DISPATCH, Layer.RELEASE]


class ReleaseStage(str, Enum):
    PACKAGE = "package"
    NORMALIZE = "normalize"
    TEST = "test"
    DEPLOY = "deploy"
    ARCHIVE = "archive"


RELEASE_ORDER = [
    ReleaseStage.PACKAGE,
    ReleaseStage.NORMALIZE,
    ReleaseStage.TEST,
    ReleaseStage.DEPLOY,
    ReleaseStage.ARCHIVE,
]


class EngineError(Exception):
    """Base error for the fusion engine."""


class ConfigError(EngineError):
    pass


class LoadError(EngineError):
    pass


class FusionError(EngineError):
    pass


class ReleaseError(EngineError):
    pass


class ContractError(EngineError):
    """Unified skill contract violation."""


class QuotaError(EngineError):
    """Resource quota exceeded or mutex conflict."""


class CircuitOpenError(EngineError):
    """Circuit breaker tripped; degradation/fallback required."""


@dataclass
class SkillSpec:
    """A loaded skill's normalized profile."""

    name: str
    path: str
    version: str = ""
    summary: str = ""
    capabilities: frozenset = field(default_factory=frozenset)
    triggers: List[str] = field(default_factory=list)
    exists: bool = True
    lines: int = 0
    # v2.2.1: contract declarations parsed from SKILL.md frontmatter. Default
    # empty keeps every legacy spec valid; `contract_from_spec` now forwards
    # these so mutex interception + quota reservation work on the auto path.
    excludes: List[str] = field(default_factory=list)
    resources: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "version": self.version,
            "summary": self.summary,
            "capabilities": sorted(self.capabilities),
            "triggers": self.triggers,
            "exists": self.exists,
            "lines": self.lines,
            "excludes": self.excludes,
            "resources": self.resources,
        }


@dataclass
class ComparePair:
    a: str
    b: str
    overlap: float
    only_a: List[str] = field(default_factory=list)
    only_b: List[str] = field(default_factory=list)
    shared: List[str] = field(default_factory=list)
    verdict: str = ""  # redundant | complementary | distinct
    # v2.1: component scores that make the hybrid similarity explainable.
    lexical: float = 0.0
    semantic: float = 0.0
    # v2.4: BM25-style IDF-weighted overlap; equals `overlap` when the sparse
    # channel is disabled (weight_sparse = 0), so old reports are unchanged.
    sparse: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "a": self.a,
            "b": self.b,
            "overlap": round(self.overlap, 3),
            "only_a": self.only_a,
            "only_b": self.only_b,
            "shared": self.shared,
            "verdict": self.verdict,
            "lexical": round(self.lexical, 3),
            "semantic": round(self.semantic, 3),
            "sparse": round(self.sparse, 3),
        }


@dataclass
class CompareReport:
    specs: List[SkillSpec] = field(default_factory=list)
    pairs: List[ComparePair] = field(default_factory=list)
    ranked: List[str] = field(default_factory=list)  # skill names by coverage score
    redundancy_groups: List[List[str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "skills": [s.to_dict() for s in self.specs],
            "pairs": [p.to_dict() for p in self.pairs],
            "ranked": self.ranked,
            "redundancy_groups": self.redundancy_groups,
        }


@dataclass
class FusionStep:
    order: int
    action: str
    source: str
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"order": self.order, "action": self.action, "source": self.source, "detail": self.detail}


@dataclass
class FusionPlan:
    goal: str
    steps: List[FusionStep] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    dedup_saved: int = 0
    digest: str = ""
    # v2.4: fusion must be explainable. `absorbed` skills contributed their
    # capabilities into another step; `skipped` brought nothing new. Without
    # these, dedup looks like silent dropping.
    absorbed: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    clusters: List[List[str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "steps": [s.to_dict() for s in self.steps],
            "sources": self.sources,
            "dedup_saved": self.dedup_saved,
            "digest": self.digest,
            "absorbed": self.absorbed,
            "skipped": self.skipped,
            "clusters": self.clusters,
        }


@dataclass
class StepResult:
    order: int
    ok: bool
    output: str = ""
    # v2.4: `kind` is the classified evidence ("ok" | "empty" | "timeout" |
    # "error" | "failed"), `attempts` how often the runner was invoked.
    kind: str = ""
    reason: str = ""
    attempts: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "order": self.order,
            "ok": self.ok,
            "output": self.output,
            "kind": self.kind,
            "reason": self.reason,
            "attempts": self.attempts,
        }


class GateState(str, Enum):
    """Four-state completion verdict over executed steps (v2.4)."""

    VERIFIED = "verified"  # every step produced trustworthy evidence
    PARTIAL = "partial"  # some steps verified, some not
    UNVERIFIED = "unverified"  # steps ran but carry no checkable evidence
    FAILED = "failed"  # nothing verifiable survived the run


@dataclass
class GateVerdict:
    """Evidence-gate outcome; blocks promote/release only when strict."""

    state: GateState = GateState.UNVERIFIED
    total: int = 0
    verified: int = 0
    exit_code: int = 2
    reasons: List[str] = field(default_factory=list)
    strict: bool = False

    @property
    def passed(self) -> bool:
        return self.state is GateState.VERIFIED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state.value,
            "total": self.total,
            "verified": self.verified,
            "exit_code": self.exit_code,
            "reasons": self.reasons,
            "strict": self.strict,
        }


@dataclass
class CapabilityProfile:
    learn: List[str] = field(default_factory=list)
    inventory: List[str] = field(default_factory=list)
    gap: List[str] = field(default_factory=list)
    optimize: List[str] = field(default_factory=list)
    integrate: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "learn": self.learn,
            "inventory": self.inventory,
            "gap": self.gap,
            "optimize": self.optimize,
            "integrate": self.integrate,
        }


@dataclass
class RunResult:
    task: str
    state: RunState = RunState.READY
    stages: List[str] = field(default_factory=list)
    loaded: int = 0
    released: bool = False
    trigger_multi: bool = False
    report: Optional[CompareReport] = None
    plan: Optional[FusionPlan] = None
    profile: Optional[CapabilityProfile] = None
    steps: List[StepResult] = field(default_factory=list)
    error: str = ""
    # v2.1: observable constraint outcomes for the whole dispatch run.
    contract_ok: bool = True
    degraded: List[str] = field(default_factory=list)
    timed_out: bool = False
    # v2.4: evidence gate over the executed steps (None when nothing ran).
    gate: Optional[GateVerdict] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task": self.task,
            "state": self.state.value,
            "stages": self.stages,
            "loaded": self.loaded,
            "released": self.released,
            "trigger_multi": self.trigger_multi,
            "report": self.report.to_dict() if self.report else None,
            "plan": self.plan.to_dict() if self.plan else None,
            "profile": self.profile.to_dict() if self.profile else None,
            "steps": [s.to_dict() for s in self.steps],
            "error": self.error,
            "contract_ok": self.contract_ok,
            "degraded": self.degraded,
            "timed_out": self.timed_out,
            "gate": self.gate.to_dict() if self.gate else None,
        }


# ---------------------------------------------------------------------------
# Unified skill contract + three-layer delivery contracts (v2.0)
# ---------------------------------------------------------------------------


@dataclass
class SkillContract:
    """Unified skill contract: inputs / outputs / tags / resources / excludes.

    Every skill in the system must declare this contract. Dispatch layer uses
    `excludes` for mutex interception and `resources` for quota reservation.
    """

    name: str
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    resources: Dict[str, float] = field(default_factory=dict)  # gpu_memory/cpu/processes/handles
    excludes: List[str] = field(default_factory=list)  # mutex skill names
    version: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "tags": self.tags,
            "resources": self.resources,
            "excludes": self.excludes,
            "version": self.version,
        }


@dataclass
class ContractCheck:
    """Result of contract validation + mutex scan."""

    ok: bool = True
    missing: Dict[str, List[str]] = field(default_factory=dict)  # skill -> missing fields
    mutex_conflicts: List[List[str]] = field(default_factory=list)
    # v2.1: strict-mode shape errors and skills dropped by mutex degradation.
    invalid: Dict[str, List[str]] = field(default_factory=dict)
    degraded: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "missing": self.missing,
            "mutex_conflicts": self.mutex_conflicts,
            "invalid": self.invalid,
            "degraded": self.degraded,
        }


@dataclass
class QuotaReservation:
    """A tracked resource reservation with an idempotent release."""

    owner: str
    resources: Dict[str, float] = field(default_factory=dict)
    rid: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"owner": self.owner, "resources": self.resources, "rid": self.rid}


@dataclass
class TraceEvent:
    """One full-link observability event (who/what/when/outcome/cost)."""

    seq: int
    layer: str
    stage: str
    ok: bool
    detail: str = ""
    ts: str = ""
    run_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "seq": self.seq,
            "layer": self.layer,
            "stage": self.stage,
            "ok": self.ok,
            "detail": self.detail[:300],
            "ts": self.ts,
            "run_id": self.run_id,
        }


@dataclass
class ReleaseStepResult:
    stage: str
    ok: bool
    detail: str = ""
    artifact: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"stage": self.stage, "ok": self.ok, "detail": self.detail, "artifact": self.artifact}


@dataclass
class ReleaseResult:
    """Release layer (version delivery) outcome."""

    version: str = ""
    state: RunState = RunState.READY
    stages: List[ReleaseStepResult] = field(default_factory=list)
    artifacts: List[str] = field(default_factory=list)
    snapshot: str = ""
    rolled_back: bool = False
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "state": self.state.value,
            "stages": [s.to_dict() for s in self.stages],
            "artifacts": self.artifacts,
            "snapshot": self.snapshot,
            "rolled_back": self.rolled_back,
            "error": self.error,
        }


@dataclass
class SystemReport:
    """One engine, three layers: aggregate health + full-link trace summary."""

    version: str = ""
    layers: List[str] = field(default_factory=list)
    contracts: int = 0
    active_reservations: int = 0
    trace_events: int = 0
    circuit_open: bool = False
    doctor: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "layers": self.layers,
            "contracts": self.contracts,
            "active_reservations": self.active_reservations,
            "trace_events": self.trace_events,
            "circuit_open": self.circuit_open,
            "doctor": self.doctor,
        }
