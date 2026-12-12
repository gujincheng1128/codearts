"""v2.3 hardening tests: numeric guards, corrupt-input tolerance, structure.

Covers the three-phase pass: refactor (finite_float helper, merged _sync_from),
robustness (NaN/Inf/corrupt JSON/non-string paths), and regression of every
concrete defect that was reproduced before fixing.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.config import Config  # noqa: E402
from core.contract import contract_from_spec  # noqa: E402
from core.engine import Engine  # noqa: E402
from core.fuser import fuse  # noqa: E402
from core.loader import load_paths, parse_skill_md, should_auto_trigger  # noqa: E402
from core.quota import CircuitBreaker, ResourceLedger  # noqa: E402
from core.state_store import StateStore  # noqa: E402
from core.types import SkillSpec  # noqa: E402
from core.utils import finite_float, read_json  # noqa: E402


# ------------------------------------------------------------ finite_float helper
def test_finite_float_rejects_non_finite():
    assert finite_float(float("nan"), 7.0) == 7.0
    assert finite_float(float("inf"), 7.0) == 7.0
    assert finite_float(float("-inf"), 7.0) == 7.0
    assert finite_float("abc", 7.0) == 7.0
    assert finite_float(None, 7.0) == 7.0
    assert finite_float(3.5, 7.0) == 3.5


def test_finite_float_minimum_clamp():
    assert finite_float(-5, 0.0, minimum=0.0) == 0.0
    assert finite_float(float("nan"), 0.0, minimum=0.0) == 0.0
    assert finite_float(2.25, 0.0, minimum=0.0) == 2.25


# ------------------------------------------------------------ quota numeric guards
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), "abc", -1])
def test_quota_rejects_bad_amounts(tmp_path, bad):
    cfg = Config({"quota": {"enabled": True, "limits": {"cpu": 1}}})
    ledger = ResourceLedger(cfg, state_path=tmp_path / "q.json")
    with pytest.raises(Exception):
        ledger.acquire("x", {"cpu": bad})
    assert ledger.usage()["cpu"] == 0.0


def test_quota_bad_amount_rejected_even_when_disabled(tmp_path):
    """Validation runs unconditionally; disabled quota must not re-admit NaN."""
    cfg = Config({"quota": {"enabled": False, "limits": {"cpu": 1}}})
    ledger = ResourceLedger(cfg, state_path=tmp_path / "q.json")
    with pytest.raises(Exception):
        ledger.acquire("x", {"cpu": float("nan")})
    assert ledger.usage()["cpu"] == 0.0


def test_quota_corrupt_state_recovers(tmp_path):
    """A torn state file with nan usage must not poison the ledger after restore."""
    state = tmp_path / "q.json"
    state.write_text(json.dumps({"usage": {"cpu": float("nan")}, "reservations": {}}), encoding="utf-8")
    cfg = Config({"quota": {"enabled": True, "limits": {"cpu": 1}}})
    ledger = ResourceLedger(cfg, state_path=state)
    assert math.isfinite(ledger.usage()["cpu"]), "nan must be neutralized on restore"
    # A fresh reservation must still work against a clean ledger.
    ledger.acquire("x", {"cpu": 1})


def test_circuit_breaker_corrupt_state_recovers(tmp_path):
    state = tmp_path / "cb.json"
    state.write_text(
        json.dumps({"state": "open", "consecutive_failures": float("nan"), "opened_at": float("nan")}),
        encoding="utf-8",
    )
    cb = CircuitBreaker(Config(), state_path=state)
    snap = cb.snapshot()
    # Corrupt opened_at degrades to 0 => "opened long ago" => half_open is a
    # valid, non-stuck outcome. The hard guarantee is: fails normalized, state
    # remains a recognized value (never nan/NaN-driven).
    assert snap["state"] in ("open", "half_open", "closed")
    assert snap["consecutive_failures"] == 0


# ------------------------------------------------------------ corrupt JSON tolerance
def test_read_json_corrupt_returns_default(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{broken", encoding="utf-8")
    assert read_json(f, {"fallback": True}) == {"fallback": True}


def test_read_json_unicode_error_returns_default(tmp_path):
    f = tmp_path / "bad.json"
    f.write_bytes(b"\xff\xfe\x00broken")
    assert read_json(f, "safe") == "safe"


def test_read_json_missing_returns_default(tmp_path):
    assert read_json(tmp_path / "missing.json", {"d": 1}) == {"d": 1}


def test_state_store_corrupt_load_and_update(tmp_path):
    f = tmp_path / "state.json"
    f.write_text("not json{", encoding="utf-8")
    store = StateStore(f)
    assert store.load({}) == {}

    def bump(d):
        d["n"] = d.get("n", 0) + 1
        return d["n"]

    assert store.update(bump) == 1
    assert store.load()["n"] == 1


# ------------------------------------------------------------ non-string path input
def test_load_paths_skips_non_strings(tmp_path):
    reg = object()  # loader only calls registry.put; use a real one below
    from core.loader import SkillRegistry

    reg = SkillRegistry()
    specs = load_paths([123, None, 45.6, "", "  "], reg, Config())
    assert specs == []
    assert reg.count() == 0


def test_load_paths_mixed_valid_invalid(tmp_path):
    p = tmp_path / "good"
    p.mkdir()
    (p / "SKILL.md").write_text("---\nname: good\nversion: 1.0\n---\n# good\n", encoding="utf-8")
    from core.loader import SkillRegistry

    specs = load_paths([123, str(p), None, str(p)], SkillRegistry(), Config())
    assert len(specs) == 1  # dedup + non-string skipped


def test_should_auto_trigger_skips_non_strings():
    assert should_auto_trigger([123, None, "a", "a", "b"], Config()) is True
    assert should_auto_trigger([123, None], Config()) is False


# ------------------------------------------------------------ frontmatter numeric guard
def test_frontmatter_nan_resource_dropped(tmp_path):
    p = tmp_path / "s"
    p.mkdir()
    (p / "SKILL.md").write_text(
        "---\nname: s\nversion: 1.0\nresources: {cpu: nan, handles: 4}\n---\n# s\n",
        encoding="utf-8",
    )
    spec = parse_skill_md(p / "SKILL.md")
    assert "cpu" not in spec.resources
    assert spec.resources["handles"] == 4.0
    contract = contract_from_spec(spec)
    assert "cpu" not in contract.resources


# ------------------------------------------------------------ CLI trace corrupt tolerance
def test_cli_trace_skips_corrupt_lines(tmp_path):
    from scripts.entry import main as cli_main

    ws = tmp_path / "ws"
    ws.mkdir()
    trace = ws / "trace.jsonl"
    trace.write_text(
        '{"seq":1,"ok":true}\nNOT JSON\n{"seq":2,"ok":true}\n',
        encoding="utf-8",
    )
    code = cli_main(["--workspace", str(ws), "trace"])
    assert code == 0


# ------------------------------------------------------------ structural regression
def test_fuse_empty_report_raises():
    from core.types import CompareReport
    from core.types import FusionError

    with pytest.raises(FusionError):
        fuse("g", CompareReport(), Config())


def test_engine_handles_non_string_paths(tmp_path):
    eng = Engine(tmp_path / "ws")
    result = eng.auto([123, None], "t")
    assert result.state.value in ("ready", "blocked")


def test_releaser_and_release_modules_distinct():
    """Structural guard: cleanup stage and delivery layer stay separate modules."""
    import core.releaser as stage
    import core.release as layer

    assert hasattr(stage, "release")       # dispatch RELEASE stage
    assert hasattr(layer, "run_release")   # RELEASE layer
    assert stage.release is not layer.run_release
