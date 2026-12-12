"""v2.3.1 gap-fix regression tests — all 6 gaps reproduced before fixing.

F: release rollback must not delete a pre-existing target (data loss).
A: Config numeric fields reject NaN/Inf (finite-number validation).
B: NaN cannot poison timeout / similarity at config or duck-typed sinks.
D: invalid numeric config raises ConfigError, never raw ValueError.
E: duplicate skill names cannot produce self-pairs / collapsed ranking.
G: StateStore.locked() closes fd when the pre-lock seed step fails.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.comparer import compare
from core.config import Config
from core.quota import TimeoutGuard
from core.release import run_release
from core.state_store import StateStore
from core.types import ConfigError, SkillSpec
from core.utils import hybrid_similarity

# ---------------------------------------------------------------- F: rollback


def _release_with_deployer(tmp_path, target, deployer):
    src = tmp_path / "skill"
    src.mkdir(exist_ok=True)
    (src / "SKILL.md").write_text("x", encoding="utf-8")
    return run_release(
        source=src,
        workspace=tmp_path / "ws",
        config=Config({"delivery": {"deploy_required_tests": False}}),
        test_runner=lambda s: True,
        deployer=deployer,
        target=target,
    )


def test_rollback_preserves_preexisting_target(tmp_path):
    """F: a target that existed before deploy must survive a failed deploy."""
    target = tmp_path / "preexisting"
    target.mkdir()
    (target / "user_data.txt").write_text("KEEP", encoding="utf-8")

    def bad_deploy(source, dest):
        (Path(dest) / "partial.txt").write_text("p", encoding="utf-8")
        return False

    result = _release_with_deployer(tmp_path, target, bad_deploy)
    assert result.state.value == "blocked"
    assert result.rolled_back is False
    assert target.exists()
    assert (target / "user_data.txt").read_text(encoding="utf-8") == "KEEP"


def test_rollback_still_cleans_newly_created_target(tmp_path):
    """F: a target created by this deploy IS ours to remove on failure."""
    target = tmp_path / "fresh"

    def bad_deploy(source, dest):
        Path(dest).mkdir(parents=True, exist_ok=True)
        (Path(dest) / "partial.txt").write_text("p", encoding="utf-8")
        return False

    result = _release_with_deployer(tmp_path, target, bad_deploy)
    assert result.state.value == "blocked"
    assert result.rolled_back is True
    assert not target.exists()


# ---------------------------------------------------------------- A/D: config


@pytest.mark.parametrize(
    "data,label",
    [
        ({"guard": {"timeout_seconds": float("nan")}}, "timeout"),
        ({"guard": {"timeout_seconds": float("inf")}}, "timeout_inf"),
        ({"semantic": {"weight_lexical": float("nan")}}, "weight"),
        ({"quota": {"limits": {"cpu": float("nan")}}}, "limit"),
        ({"overlap_redundant": float("nan")}, "overlap"),
        ({"max_steps": float("nan")}, "max_steps_nan"),
        ({"max_steps": "abc"}, "max_steps_str"),
        ({"guard": {"circuit_threshold": True}}, "bool_rejected"),
    ],
)
def test_config_rejects_nonfinite_and_invalid(data, label):
    """A + D: NaN/Inf/bool/str all raise ConfigError (never ValueError)."""
    with pytest.raises(ConfigError):
        Config(data)


def test_config_defaults_unchanged():
    cfg = Config()
    assert cfg.get("guard.timeout_seconds") == 30
    assert cfg.get("semantic.weight_lexical") == 0.6
    assert cfg.get("max_steps") == 50


# ---------------------------------------------------------------- B: sinks


def test_timeout_guard_rejects_nan_even_via_duck_config():
    """B: nan timeout at the sink falls back to a safe finite value."""
    class Duck:
        def get(self, key, default=None):
            return float("nan") if key == "guard.timeout_seconds" else default

    guard = TimeoutGuard(Duck())  # type: ignore[arg-type]
    assert guard.seconds == 30.0
    assert guard.run_limited(lambda: "ok") == "ok"


def test_hybrid_similarity_rejects_nan_weight_via_duck_config():
    """B: a nan weight from a duck config cannot turn overlap into nan."""
    class Duck:
        def get(self, key, default=None):
            if key == "semantic.weight_lexical":
                return float("nan")
            if key == "semantic.weight_ngram":
                return 0.4
            if key == "semantic.enabled":
                return True
            return default

    score = hybrid_similarity({"alpha"}, {"beta"}, Duck())
    assert score == score  # not nan
    assert 0.0 <= score <= 1.0


def test_compare_verdict_not_complementary_on_nan_weight():
    """B: similarity verdict stays valid even with a poisoned weight config."""
    class Duck:
        def get(self, key, default=None):
            if key == "semantic.weight_lexical":
                return float("nan")
            if key == "semantic.weight_ngram":
                return 0.4
            if key == "semantic.enabled":
                return True
            return default

    a = SkillSpec(name="a", path="", capabilities=frozenset({"alpha", "x"}))
    b = SkillSpec(name="b", path="", capabilities=frozenset({"beta", "y"}))
    report = compare([a, b], Duck())  # type: ignore[arg-type]
    overlap = report.pairs[0].overlap
    assert overlap == overlap  # not nan
    assert report.pairs[0].verdict in ("redundant", "complementary", "distinct")


# ---------------------------------------------------------------- E: dup names


def test_compare_dedups_duplicate_names():
    """E: direct compare() with duplicate names yields no self-pair."""
    a = SkillSpec(name="dup", path="/a", capabilities=frozenset({"alpha"}))
    b = SkillSpec(name="dup", path="/b", capabilities=frozenset({"beta"}))
    report = compare([a, b], Config())
    assert len(report.ranked) == 1
    assert all(p.a != p.b for p in report.pairs)


def test_load_paths_dedups_same_skill_two_path_forms(tmp_path):
    """E: load_paths de-duplicates one skill passed as dir and as SKILL.md.

    Note: spec.name is derived from the directory name, so two *different*
    paths cannot collide on name at this layer; the real duplicate-name risk
    is at compare() (hand-built specs), covered by the test above. Here we
    lock the path-level dedup that keeps the same skill from loading twice.
    """
    from core.loader import SkillRegistry, load_paths

    a = tmp_path / "alpha"
    a.mkdir()
    (a / "SKILL.md").write_text("---\nversion: 1.0\n---\n", encoding="utf-8")
    specs = load_paths([str(a), str(a / "SKILL.md")], SkillRegistry(), Config())
    assert len(specs) == 1


def test_name_comes_from_directory_not_frontmatter(tmp_path):
    """E: documents the loader's name rule (dir basename wins over `name:`)."""
    from core.loader import SkillRegistry, load_paths

    d = tmp_path / "real_dir"
    d.mkdir()
    (d / "SKILL.md").write_text("---\nname: declared_name\nversion: 1.0\n---\n", encoding="utf-8")
    specs = load_paths([str(d)], SkillRegistry(), Config())
    assert specs[0].name == "real_dir"


# ---------------------------------------------------------------- G: fd leak


def test_state_store_lock_closes_fd_on_seed_failure(monkeypatch, tmp_path):
    """G: a failure in the pre-lock seed step must not leak the file descriptor."""
    import core.state_store as mod

    store = StateStore(tmp_path / "state.json")
    real_fstat = os.fstat

    def boom(fd):
        raise OSError("simulated fstat failure")

    monkeypatch.setattr(mod.os, "fstat", boom)
    with pytest.raises(OSError):
        with store.locked():
            pass
    monkeypatch.setattr(mod.os, "fstat", real_fstat)

    # With the fixed code the fd is closed; re-acquiring with a healthy fstat
    # must succeed (on Windows a leaked fd would keep byte-0 locked).
    with store.locked():
        pass
