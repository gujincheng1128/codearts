"""v2.1 hardening tests: semantic / hard timeout / shared state / contract."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import Config, Engine, __version__  # noqa: E402
from core.comparer import compare  # noqa: E402
from core.contract import resolve_mutex, validate  # noqa: E402
from core.loader import SkillRegistry, load_paths  # noqa: E402
from core.quota import CircuitBreaker, ResourceLedger, TimeoutGuard  # noqa: E402
from core.types import SkillContract  # noqa: E402
from core.utils import hybrid_similarity  # noqa: E402


def make_skill(tmp_path: Path, name: str, caps: list[str]) -> str:
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    rows = "\n".join(f"| {c} | x |" for c in caps)
    (d / "SKILL.md").write_text(
        f"---\nversion: {__version__}\ndescription: {name}\n---\n# {name}\n{rows}\n",
        encoding="utf-8",
    )
    return str(d)


def test_version_matches_core():
    # Dynamic assertion: version is declared once in core/__init__.py.
    assert __version__.startswith("2.") and len(__version__.split(".")) == 3


def test_hybrid_similarity_alias_and_legacy_switch():
    cfg = Config({"semantic": {"synonyms": {"alpha": ["甲"], "beta": ["乙"]}}})
    assert hybrid_similarity(["alpha", "beta"], ["甲", "乙"], cfg) == 1.0
    legacy = Config({"semantic": {"enabled": False}})
    assert hybrid_similarity(["alpha"], ["甲"], legacy) == 0.0


def test_compare_exposes_semantic_component(tmp_path):
    p1 = make_skill(tmp_path, "en", ["alpha", "beta"])
    p2 = make_skill(tmp_path, "cn", ["甲", "乙"])
    cfg = Config({"semantic": {"synonyms": {"alpha": ["甲"], "beta": ["乙"]}}})
    reg = SkillRegistry()
    report = compare(load_paths([p1, p2], reg), cfg)
    reg.clear()
    assert report.pairs
    assert report.pairs[0].lexical == 0.0
    assert report.pairs[0].overlap > report.pairs[0].lexical


def test_strict_contract_flags_empty_and_wrong_type():
    bad = SkillContract(name="A")
    check = validate([bad], Config({"contract": {"strict": True}}))
    assert check.ok is False
    assert "inputs:empty" in check.invalid["A"]
    assert "resources:empty" in check.invalid["A"]

    typed = SkillContract(name="B", inputs="not-a-list", outputs=["o"], tags=["t"],
                          resources={"cpu": 1}, excludes=[])
    check2 = validate([typed], Config({"contract": {"strict": True}}))
    assert "inputs:expected list[str]" in check2.invalid["B"]


def test_mutex_resolution_drops_lower_ranked():
    a = SkillContract(name="A", excludes=["B"], inputs=["x"], outputs=["y"], tags=["t"], resources={})
    b = SkillContract(name="B", excludes=["A"], inputs=["x"], outputs=["y"], tags=["t"], resources={})
    kept, dropped = resolve_mutex([a, b], ["A", "B"], Config())
    assert kept == ["A"]
    assert dropped == ["B"]


def test_quota_state_shared_across_workers(tmp_path):
    state = tmp_path / "runtime_state.json"
    cfg = Config({"quota": {"enabled": True, "limits": {"cpu": 2}}})
    l1 = ResourceLedger(cfg, state_path=state)
    res = l1.acquire("w1", {"cpu": 1})
    l2 = ResourceLedger(cfg, state_path=state)
    assert l2.usage()["cpu"] == 1
    assert l2.active() == 1
    l2.release(res.rid)
    l3 = ResourceLedger(cfg, state_path=state)
    assert l3.usage()["cpu"] == 0


def test_circuit_state_shared_across_workers(tmp_path):
    state = tmp_path / "circuit_state.json"
    cfg = Config({"guard": {"circuit_threshold": 1, "circuit_cooldown_seconds": 100}})
    cb1 = CircuitBreaker(cfg, state_path=state)
    cb1.record_failure()
    cb2 = CircuitBreaker(cfg, state_path=state)
    assert cb2.state == cb2.OPEN


def test_timeout_guard_run_limited():
    guard = TimeoutGuard(Config({"guard": {"timeout_seconds": 0.01}}))
    with pytest.raises(TimeoutError):
        guard.run_limited(lambda: time.sleep(0.05))
    assert guard.run_limited(lambda x: x + 1, 1) == 2


def test_pipeline_hard_timeout_blocks(tmp_path):
    p1 = make_skill(tmp_path, "t1", ["a"])
    p2 = make_skill(tmp_path, "t2", ["b"])

    def slow(_):
        time.sleep(0.05)
        return "late"

    e = Engine(tmp_path / "ws", Config({"guard": {"timeout_seconds": 0.01, "timeout_strict": True}}))
    r = e.fuse("strict timeout", [p1, p2], runner=slow)
    assert r.state.value == "blocked"
    assert "timeout" in r.error.lower()
    assert r.timed_out is True
    assert r.released is True


def test_pipeline_timeout_degrades_when_non_strict(tmp_path):
    p1 = make_skill(tmp_path, "d1", ["a"])
    p2 = make_skill(tmp_path, "d2", ["b"])

    def slow(_):
        time.sleep(0.03)
        return "late"

    e = Engine(tmp_path / "ws", Config({"guard": {"timeout_seconds": 0.005, "timeout_strict": False}}))
    r = e.fuse("soft timeout", [p1, p2], runner=slow)
    assert r.state.value == "done"
    assert r.timed_out is True
    assert any("TIMEOUT" in s.output for s in r.steps)


def test_full_link_trace_and_quota_wired_in_pipeline(tmp_path):
    p1 = make_skill(tmp_path, "x1", ["a", "b"])
    p2 = make_skill(tmp_path, "x2", ["c", "d"])
    e = Engine(tmp_path / "ws", Config())
    r = e.fuse("trace", [p1, p2], runner=lambda d: "OK", resources={"cpu": 1})
    assert r.state.value == "done"
    stages = {ev["stage"] for ev in e.trace_events()}
    assert {"contract", "quota", "load", "compare", "fuse", "execute", "release"} <= stages
    assert (tmp_path / "ws" / "trace.jsonl").exists()
    assert (tmp_path / "ws" / "runtime_state_quota.json").exists()
