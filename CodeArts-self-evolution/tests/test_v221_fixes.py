"""v2.2.1 regression tests: trace dedup, contract fields, atomic state,
plan-digest resume, cooperative cancel, comparer precompute equivalence.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.comparer import compare, pair_score_equivalent  # noqa: E402
from core.config import Config  # noqa: E402
from core.contract import contract_from_spec, validate  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.executor import execute_plan  # noqa: E402
from core.loader import parse_skill_md  # noqa: E402
from core.quota import CancellationToken, ResourceLedger, run_cancellable  # noqa: E402
from core.state_store import StateError, StateStore  # noqa: E402
from core.trace import Tracer  # noqa: E402
from core.types import FusionPlan, FusionStep, SkillSpec  # noqa: E402


# ---------------------------------------------------------------- severe 1
def test_flush_jsonl_is_idempotent(tmp_path):
    """Repeated flush (as Engine.persist_trace does) must not duplicate rows."""
    t = Tracer(Config(), run_id="unit")
    for i in range(5):
        t.emit("dispatch", f"s{i}", True)
    out = tmp_path / "trace.jsonl"
    assert t.flush_jsonl(out) == 5
    assert t.flush_jsonl(out) == 0
    assert t.flush_jsonl(out) == 0
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(rows) == 5
    assert len({r["seq"] for r in rows}) == 5


def test_engine_repeated_persist_no_dup(tmp_path):
    """Engine.profile + fuse each persist trace; audit rows must stay unique."""

    def skill(name):
        p = tmp_path / name
        p.mkdir(exist_ok=True)
        (p / "SKILL.md").write_text(f"---\nname: {name}\nversion: 1.0\n---\n# {name}\n", encoding="utf-8")
        return str(p)

    paths = [skill("alpha"), skill("beta")]
    eng = Engine(tmp_path / "ws")
    eng.profile(paths)
    eng.fuse("x", paths, runner=lambda d: "OK")
    f = tmp_path / "ws" / "trace.jsonl"
    rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
    keys = [(r["run_id"], r["seq"]) for r in rows]
    assert len(keys) == len(set(keys)), "duplicate (run_id, seq) in trace.jsonl"


# ---------------------------------------------------------------- severe 2
def _write_skill(tmp_path, name, frontmatter):
    p = tmp_path / name
    p.mkdir()
    (p / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: 1.0\n{frontmatter}\n---\n# {name}\n", encoding="utf-8"
    )
    return str(p)


def test_contract_fields_parsed_inline(tmp_path):
    path = _write_skill(
        tmp_path, "alpha", "excludes: [beta, gamma]\nresources: {cpu: 2, handles: 8}"
    )
    spec = parse_skill_md(Path(path) / "SKILL.md")
    assert spec.excludes == ["beta", "gamma"]
    assert spec.resources == {"cpu": 2.0, "handles": 8.0}
    contract = contract_from_spec(spec)
    assert contract.excludes == ["beta", "gamma"]
    assert contract.resources["cpu"] == 2.0


def test_contract_fields_parsed_block(tmp_path):
    path = _write_skill(
        tmp_path, "beta",
        "excludes:\n  - alpha\n  - delta\nresources:\n  gpu_memory: 512\n  cpu: 1",
    )
    spec = parse_skill_md(Path(path) / "SKILL.md")
    assert spec.excludes == ["alpha", "delta"]
    assert spec.resources == {"gpu_memory": 512.0, "cpu": 1.0}


def test_auto_contract_mutex_intercepts(tmp_path):
    """Mutex conflict now detected from SKILL.md alone (no hand-built contract)."""
    a = _write_skill(tmp_path, "alpha", "excludes: [beta]")
    b = _write_skill(tmp_path, "beta", "excludes: [alpha]")
    sa = parse_skill_md(Path(a) / "SKILL.md")
    sb = parse_skill_md(Path(b) / "SKILL.md")
    check = validate([contract_from_spec(sa), contract_from_spec(sb)], Config())
    assert ["alpha", "beta"] in check.mutex_conflicts
    assert check.ok is False


def test_legacy_spec_still_valid(tmp_path):
    path = _write_skill(tmp_path, "plain", "")
    spec = parse_skill_md(Path(path) / "SKILL.md")
    c = contract_from_spec(spec)
    assert c.excludes == [] and c.resources == {}


# ---------------------------------------------------------------- medium 3
def test_state_store_update_is_atomic(tmp_path):
    store = StateStore(tmp_path / "state.json")

    def add_one(data):
        data["n"] = data.get("n", 0) + 1
        return data["n"]

    assert store.update(add_one) == 1
    assert store.update(add_one) == 2
    assert store.load()["n"] == 2
    assert (tmp_path / "state.json.lock").exists(), "stable lock file must exist"


def test_quota_two_instances_share_accounting(tmp_path):
    """Two workers must not both pass the same quota check."""
    cfg = Config({"quota": {"enabled": True, "limits": {"cpu": 1}}})
    path = tmp_path / "quota.json"
    a = ResourceLedger(cfg, state_path=path)
    b = ResourceLedger(cfg, state_path=path)
    a.acquire("worker-a", {"cpu": 1})
    with pytest.raises(Exception):
        b.acquire("worker-b", {"cpu": 1})  # must see worker-a's usage
    assert b.usage()["cpu"] == 1.0


def test_lock_file_timeout_fails_closed(tmp_path):
    """A contended lock beyond timeout raises StateError (no silent write)."""
    store = StateStore(tmp_path / "s.json", lock_timeout_seconds=0.05)
    other = StateStore(tmp_path / "s.json", lock_timeout_seconds=1.0)
    with other.locked():
        with pytest.raises(StateError):
            with store.locked():
                pass


# ---------------------------------------------------------------- medium 4
def test_resume_skips_when_digest_matches(tmp_path):
    plan = FusionPlan(goal="g", steps=[FusionStep(1, "a", "s1"), FusionStep(2, "b", "s2")],
                      digest="D1")
    calls = []
    r1 = execute_plan(plan, lambda d: calls.append(d) or "OK", tmp_path, Config())
    assert len(r1) == 2 and len(calls) == 2
    r2 = execute_plan(plan, lambda d: calls.append(d) or "OK", tmp_path, Config())
    assert len(calls) == 2, "matching digest should replay from done markers"


def test_resume_rejects_stale_digest(tmp_path):
    """Changed plan with same step.order must re-execute, not skip."""
    old = FusionPlan(goal="g", steps=[FusionStep(1, "a", "x", detail="old")], digest="OLD")
    calls = []
    execute_plan(old, lambda d: calls.append(d) or "OK", tmp_path, Config())
    assert calls == ["old"]
    new = FusionPlan(goal="g", steps=[FusionStep(1, "a", "x", detail="NEW")], digest="NEW")
    execute_plan(new, lambda d: calls.append(d) or "OK", tmp_path, Config())
    assert calls == ["old", "NEW"], "stale digest must invalidate done markers"


# ---------------------------------------------------------------- minor 5
def test_cancellation_token():
    token = CancellationToken()
    assert token.is_cancelled() is False
    token.cancel()
    assert token.is_cancelled() is True
    with pytest.raises(TimeoutError):
        token.check()


def test_run_cancellable_adapter():
    token = CancellationToken()

    def runner(detail, tok):
        tok.check()
        return f"done:{detail}"

    assert run_cancellable(runner, "x", token) == "done:x"
    token.cancel()
    with pytest.raises(TimeoutError):
        run_cancellable(runner, "y", token)


def test_precompute_scoring_matches_reference():
    """Cache-based hybrid scoring must be numerically identical to the original."""
    cfg = Config()
    specs = [
        SkillSpec(name="a", path="", capabilities=frozenset({"frontend", "react"})),
        SkillSpec(name="b", path="", capabilities=frozenset({"frontend", "vue"})),
        SkillSpec(name="c", path="", capabilities=frozenset({"backend", "api"})),
        SkillSpec(name="d", path="", capabilities=frozenset({"frontier", "react"})),
    ]
    for i in range(len(specs)):
        for j in range(i + 1, len(specs)):
            assert pair_score_equivalent(specs[i], specs[j], cfg)
    report = compare(specs, cfg)
    assert len(report.pairs) == 6
