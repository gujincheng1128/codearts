"""v2.4 gap-fix regressions: group-merge fusion, evidence-checked execution,
sparse (BM25) similarity channel, four-state gate, retry/backoff.

Each test pins the behaviour the pre-v2.4 code had (in the docstring) and then
asserts the fixed behaviour, so a revert fails loudly instead of silently.
"""

import json

from core.comparer import compare, pair_score_equivalent
from core.config import Config
from core.engine import Engine
from core.executor import execute_plan
from core.fuser import fuse
from core.gate import blocks_promotion, evaluate
from core.loader import SkillRegistry, load_paths
from core.types import FusionPlan, FusionStep, GateState, GateVerdict, StepResult
from core.utils import (
    backoff_delay,
    classify_output,
    corpus_idf,
    hybrid_similarity,
    jaccard,
    retry,
    sparse_similarity,
)


def make_skill(tmp_path, name, caps):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    rows = "\n".join(f"| {c} | module {c} |" for c in caps)
    (d / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: 1.0.0\ndescription: 描述 {name}\n---\n"
        f"# {name}\n\n触发词: {name}\n\n| 能力 | 说明 |\n{rows}\n",
        encoding="utf-8",
    )
    return str(d)


# ------------------------------------------------------- 1. group-merge fusion
def test_redundant_family_collapses_into_one_step(tmp_path):
    """Pre-v2.4: every surviving skill owned a step and `redundancy_groups` was
    never read, so a redundant family was still queued one step per member."""
    paths = [
        make_skill(tmp_path, "alpha", ["read", "search", "index", "rank"]),
        make_skill(tmp_path, "beta", ["read", "search", "index", "rank", "cache"]),
        make_skill(tmp_path, "gamma", ["deploy", "rollback"]),
    ]
    reg = SkillRegistry()
    report = compare(load_paths(paths, reg), Config())
    assert report.redundancy_groups, "family must be detected first"
    plan = fuse("统一检索与发布", report, Config())
    assert len(plan.steps) < len(report.ranked)
    assert plan.clusters and plan.absorbed
    assert plan.dedup_saved >= 1
    assert any("fused " in s.detail for s in plan.steps), "a step must be an explicit fusion unit"
    payload = plan.to_dict()
    assert payload["absorbed"] == plan.absorbed and payload["clusters"] == plan.clusters
    reg.clear()


def test_group_merge_can_be_disabled(tmp_path):
    paths = [
        make_skill(tmp_path, "alpha", ["read", "search", "index", "rank"]),
        make_skill(tmp_path, "beta", ["read", "search", "index", "rank", "cache"]),
    ]
    reg = SkillRegistry()
    report = compare(load_paths(paths, reg), Config())
    merged = fuse("g", report, Config())
    legacy = fuse("g", report, Config({"fuse": {"group_merge": False}}))
    assert len(legacy.steps) >= len(merged.steps)
    assert merged.digest != legacy.digest
    reg.clear()


def test_every_skill_is_accounted_for(tmp_path):
    """A reduced plan must stay explainable: absorbed, skipped or a step owner."""
    paths = [
        make_skill(tmp_path, "alpha", ["read", "search"]),
        make_skill(tmp_path, "beta", ["read", "search"]),
        make_skill(tmp_path, "gamma", ["read"]),  # fully covered by alpha/beta
    ]
    reg = SkillRegistry()
    report = compare(load_paths(paths, reg), Config())
    plan = fuse("g", report, Config())
    accounted = set(plan.absorbed) | set(plan.skipped) | {s.source for s in plan.steps}
    assert set(report.ranked) <= accounted
    reg.clear()


# ------------------------------------------------------- 2. evidence executor
def test_timeout_output_is_not_checkpointed(tmp_path):
    """Pre-v2.4: any returned string counted as success, so a degraded step was
    written into `done` and skipped forever on resume."""
    plan = FusionPlan(goal="g", steps=[FusionStep(1, "a", "s", detail="one")], digest="D1")
    calls = []
    execute_plan(plan, lambda d: calls.append(d) or "TIMEOUT: degraded", tmp_path, Config())
    assert len(calls) == 1
    state_path = tmp_path / "fusion_state.json"
    # Nothing verified => nothing checkpointed (v2.3 wrote the marker regardless).
    assert not state_path.exists() or "1" not in json.loads(
        state_path.read_text(encoding="utf-8")
    ).get("done", {})
    results = execute_plan(plan, lambda d: calls.append(d) or "real output", tmp_path, Config())
    assert len(calls) == 2, "a failed step must re-run on resume"
    assert results[0].ok is True


def test_failed_step_result_records_kind_and_reason(tmp_path):
    plan = FusionPlan(goal="g", steps=[FusionStep(1, "a", "s", detail="one")], digest="D1b")
    results = execute_plan(plan, lambda d: "ValueError: nope", tmp_path, Config())
    assert results[0].ok is False
    assert results[0].kind == "error"
    assert "ValueError" in results[0].reason
    assert results[0].to_dict()["kind"] == "error"


def test_transient_failure_retries_then_succeeds(tmp_path):
    plan = FusionPlan(goal="g", steps=[FusionStep(1, "a", "s", detail="one")], digest="D2")
    seen = []

    def flaky(detail):
        seen.append(detail)
        return "ValueError: transient" if len(seen) < 3 else "final report content"

    cfg = Config({"retry": {"attempts": 3, "base": 0.0, "cap": 0.0}})
    slept = []
    results = execute_plan(plan, flaky, tmp_path, cfg, sleep=slept.append)
    assert len(seen) == 3
    assert results[0].ok is True and results[0].attempts == 3
    assert len(slept) == 2, "backoff must sleep between attempts only"


def test_exception_from_runner_propagates_after_budget(tmp_path):
    plan = FusionPlan(goal="g", steps=[FusionStep(1, "a", "s", detail="one")], digest="D3")
    attempts = []

    def boom(detail):
        attempts.append(detail)
        raise RuntimeError("hard failure")

    cfg = Config({"retry": {"attempts": 2, "base": 0.0}})
    try:
        execute_plan(plan, boom, tmp_path, cfg, sleep=lambda s: None)
    except RuntimeError as exc:
        assert "hard failure" in str(exc)
    else:  # pragma: no cover - the retry loop must never swallow the error
        raise AssertionError("runner exception was swallowed")
    assert len(attempts) == 2


# ------------------------------------------------------------- 3. sparse score
def test_sparse_channel_defaults_off_and_is_orthogonal():
    a = {"read", "search", "index"}
    b = {"read", "search", "index", "rank", "cache", "deploy"}
    plain = hybrid_similarity(a, b, Config())
    weighted = hybrid_similarity(a, b, Config({"semantic": {"weight_sparse": 0.3}}))
    assert plain != weighted
    assert 0.0 <= weighted <= 1.0
    assert sparse_similarity(a, a) == 1.0
    assert sparse_similarity(a, set()) == 0.0
    assert sparse_similarity(set(), set()) == 1.0
    # a short skill matching a long one is credited above the reverse pairing
    assert 0.0 < sparse_similarity({"read", "search"}, a) < 1.0


def test_corpus_idf_downweights_boilerplate_capability():
    common = {"read", "search", "write"}
    idf = corpus_idf([common, common | {"x1"}, common | {"x2"}, {"rare", "audit", "diff"}])
    assert idf["rare"] > idf["read"], "a capability in 1 of 4 skills must outweigh boilerplate"
    # The payoff is discrimination inside a mixed set: agreeing on the rare
    # capability must beat agreeing on the one every skill declares, even though
    # both are a single shared term out of two (plain Jaccard cannot tell them).
    query = {"rare", "read"}
    rare_hit = sparse_similarity(query, {"rare"}, idf=idf)
    boiler_hit = sparse_similarity(query, {"read"}, idf=idf)
    assert rare_hit > boiler_hit
    # ...while Jaccard is completely blind to that difference.
    assert jaccard(query, {"rare"}) == jaccard(query, {"read"})


def test_comparer_sparse_stays_equivalent(tmp_path):
    paths = [
        make_skill(tmp_path, "alpha", ["read", "search", "index"]),
        make_skill(tmp_path, "beta", ["read", "search", "rank"]),
    ]
    reg = SkillRegistry()
    specs = load_paths(paths, reg)
    configs = [
        Config(),
        Config({"semantic": {"weight_sparse": 0.25}}),
        Config({"semantic": {"weight_sparse": 0.5, "idf_corpus": True}}),
        Config({"semantic": {"enabled": False}}),
    ]
    for cfg in configs:
        for i, sa in enumerate(specs):
            for sb in specs[i + 1 :]:
                assert pair_score_equivalent(sa, sb, cfg), (sa.name, sb.name)
        report = compare(specs, cfg)
        assert report.pairs
        for pair in report.pairs:
            assert 0.0 <= pair.sparse <= 1.0
            assert 0.0 <= pair.overlap <= 1.0
    reg.clear()


def test_default_scores_unchanged_from_v231(tmp_path):
    """weight_sparse=0 must reproduce the historical formula bit-for-bit."""
    from core.utils import dice, jaccard, ngrams

    a = {"read", "search", "index", "rank"}
    b = {"read", "search", "deploy"}
    cfg = Config()
    lexical = jaccard(a, b)
    ja, jb = " ".join(sorted(a)), " ".join(sorted(b))
    ng = 0.5 * dice(ngrams(ja, 2), ngrams(jb, 2)) + 0.5 * dice(ngrams(ja, 3), ngrams(jb, 3))
    expected = round((0.6 * lexical + 0.4 * ng) / 1.0, 6)
    assert hybrid_similarity(a, b, cfg) == expected


# ------------------------------------------------------------- 4. gate states
def test_gate_four_states():
    cfg = Config()
    ok = [StepResult(1, True, "detailed evidence text", kind="ok")]
    verified = evaluate(ok, cfg)
    assert verified.state is GateState.VERIFIED and verified.exit_code == 0
    assert verified.passed is True

    mixed = ok + [StepResult(2, False, "TIMEOUT: degraded", kind="timeout")]
    partial = evaluate(mixed, cfg)
    assert partial.state is GateState.PARTIAL and partial.exit_code == 2
    assert partial.verified == 1 and partial.total == 2

    thin = evaluate([StepResult(1, True, "", kind="ok")], Config({"gate": {"min_evidence_chars": 20}}))
    assert thin.state is GateState.UNVERIFIED and thin.exit_code == 3

    dead = [StepResult(1, False, "ValueError: x", kind="error")]
    assert evaluate(dead, cfg).state is GateState.FAILED
    assert evaluate(dead, cfg).exit_code == 1

    assert evaluate([], cfg).state is GateState.UNVERIFIED
    assert evaluate(ok, cfg, total_steps=3).state is GateState.PARTIAL


def test_gate_strictness_is_opt_in():
    strict = Config({"gate": {"strict": True}})
    dead = [StepResult(1, False, "boom", kind="error", reason="boom")]
    partial = [
        StepResult(1, True, "evidence", kind="ok"),
        StepResult(2, False, "boom", kind="error", reason="boom"),
    ]
    assert blocks_promotion(evaluate(dead, strict), strict) is True
    assert blocks_promotion(evaluate(partial, strict), strict) is False  # allow_partial
    no_partial = Config({"gate": {"strict": True, "allow_partial": False}})
    assert blocks_promotion(evaluate(partial, no_partial), no_partial) is True
    assert blocks_promotion(evaluate(partial, Config()), Config()) is False  # default off
    off = Config({"gate": {"enabled": False, "strict": True}})
    assert blocks_promotion(evaluate(dead, off), off) is False


def test_gate_requires_declared_evidence_markers():
    cfg = Config({"gate": {"evidence": [{"order": 1, "contains": "diff --git"}]}})
    res = [StepResult(1, True, "commit 1234567\n" + "x" * 40, kind="ok")]
    assert evaluate(res, cfg).state is GateState.UNVERIFIED
    res[0].output = "diff --git a/x b/x\n" + "x" * 40
    verdict = evaluate(res, cfg)
    assert verdict.state is GateState.VERIFIED
    optional = Config({"gate": {"evidence": [{"order": 1, "contains": "zzz", "optional": True}]}})
    assert evaluate([StepResult(1, True, "anything at all", kind="ok")], optional).passed


# ------------------------------------------------------- 5. pipeline + release
def test_pipeline_gate_defaults_keep_done(tmp_path):
    """Backward compatibility: a non-strict gate records but never changes the
    historical `done` outcome."""
    p = make_skill(tmp_path, "alpha", ["read", "search"])
    e = Engine(tmp_path / "ws", Config())
    r = e.fuse("统一检索", [p], runner=lambda d: "evidence body here", do_execute=True)
    assert r.state.value == "done"
    assert r.gate is not None and r.gate.state is GateState.VERIFIED
    assert r.to_dict()["gate"]["state"] == "verified"


def test_pipeline_strict_gate_downgrades_thin_evidence(tmp_path):
    p = make_skill(tmp_path, "alpha", ["read", "search"])
    e = Engine(tmp_path / "ws", Config({"gate": {"strict": True, "min_evidence_chars": 80}}))
    r = e.fuse("统一检索", [p], runner=lambda d: "tiny", do_execute=True)
    assert r.state.value == "blocked"
    assert "evidence gate" in r.error


def test_release_refuses_unverified_run_when_required(tmp_path):
    src = tmp_path / "skill"
    src.mkdir()
    (src / "SKILL.md").write_text("---\nversion: 2.4.0\n---\n# demo\n", encoding="utf-8")
    e = Engine(tmp_path / "ws", Config({"delivery": {"require_gate": True}}))
    blocked = e.release(
        src,
        test_runner=lambda s: True,
        gate=GateVerdict(state=GateState.UNVERIFIED, total=2, verified=0, exit_code=3),
    )
    assert blocked.state.value == "blocked"
    assert "evidence gate" in blocked.error

    passed = e.release(
        src,
        test_runner=lambda s: True,
        gate=GateVerdict(state=GateState.VERIFIED, total=1, verified=1, exit_code=0),
        target=tmp_path / "installed",
    )
    assert passed.state.value == "done"

    no_verdict = e.release(src, test_runner=lambda s: True)
    assert no_verdict.state.value == "blocked"


def test_release_without_gate_still_works_by_default(tmp_path):
    src = tmp_path / "skill"
    src.mkdir()
    (src / "SKILL.md").write_text("---\nversion: 2.4.0\n---\n# demo\n", encoding="utf-8")
    e = Engine(tmp_path / "ws2", Config())
    assert e.release(src, test_runner=lambda s: True).state.value == "done"


# ------------------------------------------------------------- 6. pure helpers
def test_classify_output_shapes():
    assert classify_output("")[0] == "empty"
    assert classify_output("   ")[0] == "empty"
    assert classify_output("TIMEOUT: degraded")[0] == "timeout"
    assert classify_output("timed out after 30s")[0] == "timeout"
    assert classify_output("Traceback (most recent call last):\nOSError")[0] == "error"
    assert classify_output("ValueError: bad")[0] == "error"
    assert classify_output("FAILED to write report")[0] == "failed"
    # keyword-only mentions must not be mistaken for a failure
    assert classify_output("docs/error-handling.md updated, all checks pass")[0] == "ok"
    assert classify_output("Reviewed 12 files, no exceptions found")[0] == "ok"


def test_retry_and_backoff_helpers():
    assert backoff_delay(1, 0.5, 30) == 0.5
    assert backoff_delay(6, 0.5, 30) == 16.0
    assert backoff_delay(20, 0.5, 30) == 30.0
    calls = []

    def flaky():
        calls.append(1)
        return "ValueError: nope" if len(calls) < 2 else "fine"

    value, used, kind = retry(flaky, attempts=3, base=0.0, sleep=lambda s: None)
    assert (value, used, kind) == ("fine", 2, "ok")
    _, used, kind = retry(lambda: "TIMEOUT: x", attempts=2, base=0.0, sleep=lambda s: None)
    assert (used, kind) == (2, "timeout")

    def raiser():
        raise KeyError("boom")

    try:
        retry(raiser, attempts=1)
    except KeyError:
        pass
    else:  # pragma: no cover
        raise AssertionError("retry must re-raise after the budget")


def test_nan_config_cannot_poison_new_fields():
    for bad in ({"semantic": {"weight_sparse": float("nan")}},
                {"semantic": {"bm25_b": 1.5}},
                {"retry": {"attempts": 0}},
                {"gate": {"min_evidence_chars": -1}},
                {"gate": {"evidence": "not-a-list"}}):
        try:
            Config(bad)
        except Exception as exc:
            assert type(exc).__name__ == "ConfigError", bad
        else:  # pragma: no cover
            raise AssertionError(f"config accepted invalid value: {bad}")
