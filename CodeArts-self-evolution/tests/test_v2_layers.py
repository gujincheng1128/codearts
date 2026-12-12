"""v2.0 three-layer + four-constraint tests (unit / boundary / integration)."""

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import Config, Engine, Layer, __version__  # noqa: E402
from core.contract import check_pair_mutex, validate  # noqa: E402
from core.quota import CircuitBreaker, ResourceLedger, fallback  # noqa: E402
from core.trace import Tracer  # noqa: E402
from core.types import (  # noqa: E402
    CircuitOpenError,
    QuotaError,
    SkillContract,
    TraceEvent,
)


def cfg(**overrides):
    return Config(overrides)


# --------------------------------------------------------------- unit: contract
def test_contract_mutex_symmetric():
    a = SkillContract(name="A", excludes=["B"], inputs=["x"], outputs=["y"], tags=["t"], resources={})
    b = SkillContract(name="B", excludes=[], inputs=["x"], outputs=["y"], tags=["t"], resources={})
    assert check_pair_mutex(a, b) is True
    assert check_pair_mutex(b, a) is True


def test_validate_detects_mutex_conflict():
    contracts = [
        SkillContract(name="A", excludes=["B"], inputs=["x"], outputs=["y"], tags=["t"], resources={}),
        SkillContract(name="B", excludes=["A"], inputs=["x"], outputs=["y"], tags=["t"], resources={}),
    ]
    check = validate(contracts, cfg())
    assert check.ok is False
    assert ["A", "B"] in check.mutex_conflicts


def test_validate_ok_when_no_conflict():
    contracts = [
        SkillContract(name="A", inputs=["x"], outputs=["y"], tags=["t"], resources={}),
        SkillContract(name="B", inputs=["x"], outputs=["y"], tags=["t"], resources={}),
    ]
    assert validate(contracts, cfg()).ok is True


# --------------------------------------------------------------- unit: quota
def test_quota_acquire_release():
    ledger = ResourceLedger(cfg(quota={"enabled": True, "limits": {"gpu_memory": 100, "cpu": 4}}))
    r = ledger.acquire("sk", {"gpu_memory": 60, "cpu": 2})
    assert ledger.active() == 1
    assert ledger.usage()["gpu_memory"] == 60
    assert ledger.release(r.rid) is True
    assert ledger.release(r.rid) is False  # idempotent
    assert ledger.usage()["gpu_memory"] == 0


def test_quota_exceeded_raises():
    ledger = ResourceLedger(cfg(quota={"enabled": True, "limits": {"gpu_memory": 50}}))
    ledger.acquire("a", {"gpu_memory": 40})
    with pytest.raises(QuotaError):
        ledger.acquire("b", {"gpu_memory": 20})


def test_quota_negative_rejected():
    ledger = ResourceLedger(cfg(quota={"enabled": True, "limits": {"cpu": 4}}))
    with pytest.raises(QuotaError):
        ledger.acquire("a", {"cpu": -1})


# --------------------------------------------------------------- unit: circuit
def test_circuit_opens_after_threshold():
    cb = CircuitBreaker(cfg(guard={"circuit_threshold": 2, "circuit_cooldown_seconds": 100}))
    assert cb.state == cb.CLOSED
    cb.record_failure()
    assert cb.state == cb.CLOSED
    cb.record_failure()
    assert cb.state == cb.OPEN
    with pytest.raises(CircuitOpenError):
        cb.before_call()


def test_circuit_success_resets():
    cb = CircuitBreaker(cfg(guard={"circuit_threshold": 2}))
    cb.record_failure()
    cb.record_success()
    cb.record_failure()
    assert cb.state == cb.CLOSED


def test_fallback_switch():
    target = object()
    assert fallback(target, cfg(guard={"fallback_enabled": True}), "why") is target
    with pytest.raises(CircuitOpenError):
        fallback(target, cfg(guard={"fallback_enabled": False}), "why")


# --------------------------------------------------------------- unit: trace
def test_trace_event_sanitization_and_cap():
    tracer = Tracer(cfg(trace={"enabled": True, "max_events": 3}), run_id="r1")
    tracer.emit("dispatch", "load", True, "sk-abcdefghijklmnop token")
    events = tracer.events()
    assert "***" in events[0].detail
    for i in range(10):
        tracer.emit("dispatch", "step", True, str(i))
    assert len(tracer.events()) == 3
    assert tracer.summary()["run_id"] == "r1"


def test_trace_flush(tmp_path):
    tracer = Tracer(cfg(), run_id="r")
    tracer.emit("release", "package", True, "ok")
    p = tmp_path / "trace.jsonl"
    assert tracer.flush_jsonl(p) == 1
    assert p.read_text(encoding="utf-8").strip().startswith("{")


# --------------------------------------------------------------- integration
def test_engine_three_layers_and_version():
    e = Engine(tmp := ROOT / ".wt_layer", Config())
    import shutil

    shutil.rmtree(tmp, ignore_errors=True)
    assert __version__.startswith("2.")
    assert e.layers() == ["capability", "dispatch", "release"]
    report = e.system_report()
    assert report.layers == ["capability", "dispatch", "release"]
    assert report.version == __version__
    shutil.rmtree(tmp, ignore_errors=True)


def test_release_flow_default_local(tmp_path):
    src = tmp_path / "skill"
    src.mkdir()
    (src / "SKILL.md").write_text("---\nversion: 2.0.0\n---\n# demo\n", encoding="utf-8")
    e = Engine(tmp_path / "ws", Config())
    result = e.release(src, test_runner=lambda s: True)
    assert result.state.value == "done"
    assert result.snapshot and Path(result.snapshot).exists()


def test_release_rollback_on_failed_deploy(tmp_path):
    src = tmp_path / "skill"
    src.mkdir()
    (src / "SKILL.md").write_text("---\nversion: 2.0.0\n---\n", encoding="utf-8")
    target = tmp_path / "installed"
    e = Engine(tmp_path / "ws", Config())

    def failing_deploy(source, dest):
        # v2.3.1: simulate a partial deploy that created the target, so there
        # is something to roll back (a no-op False deploys nothing to undo).
        Path(dest).mkdir(parents=True, exist_ok=True)
        (Path(dest) / "partial.txt").write_text("partial", encoding="utf-8")
        return False

    result = e.release(
        src,
        test_runner=lambda s: True,
        deployer=failing_deploy,
        target=target,
    )
    assert result.state.value == "blocked"
    assert result.rolled_back is True


def test_fuse_constraints_do_not_break_v1(tmp_path):
    e = Engine(tmp_path / "ws", Config())
    r = e.fuse("t", [str(ROOT), str(ROOT / "core")], do_execute=False)
    assert r.state.value in ("done", "blocked")
    assert r.released is True
