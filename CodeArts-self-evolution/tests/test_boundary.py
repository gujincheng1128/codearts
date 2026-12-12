"""Boundary and exception tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import Config, Engine  # noqa: E402
from core.fuser import fuse  # noqa: E402
from core.types import CompareReport, ConfigError, FusionError  # noqa: E402
from core.utils import jaccard  # noqa: E402


def make_skill(tmp_path, name, caps):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    lines = "\n".join(f"| {c} | x |" for c in caps)
    (d / "SKILL.md").write_text(f"---\nversion: 1.0.0\ndescription: {name}\n---\n# {name}\n{lines}\n", encoding="utf-8")
    return str(d)


class TestConfigBoundary:
    def test_invalid_overlap(self):
        with pytest.raises(ConfigError):
            Config({"overlap_redundant": 1.5})

    def test_invalid_order(self):
        with pytest.raises(ConfigError):
            Config({"overlap_redundant": 0.2, "overlap_distinct": 0.5})

    def test_invalid_max_steps(self):
        with pytest.raises(ConfigError):
            Config({"max_steps": 0})

    def test_missing_config_file(self, tmp_path):
        with pytest.raises(ConfigError):
            Config.load(tmp_path / "none.yaml")


class TestFuseBoundary:
    def test_empty_report_raises(self):
        with pytest.raises(FusionError):
            fuse("goal", CompareReport(), Config())

    def test_jaccard_empty(self):
        assert jaccard([], []) == 1.0


class TestPipelineBoundary:
    def test_no_valid_paths_blocked_but_released(self, tmp_path):
        engine = Engine(tmp_path, Config())
        result = engine.fuse("x", [str(tmp_path / "nope")], do_execute=False)
        assert result.state.value == "blocked"
        assert result.released is True
        assert "release" in result.stages

    def test_single_skill_auto_noop(self, tmp_path):
        p = make_skill(tmp_path, "solo", ["alpha"])
        engine = Engine(tmp_path, Config())
        result = engine.auto([p], "single")
        assert result.trigger_multi is False
        assert result.state.value == "ready"

    def test_release_zero_residue(self, tmp_path):
        p1 = make_skill(tmp_path, "r1", ["a", "b"])
        p2 = make_skill(tmp_path, "r2", ["c", "d"])
        engine = Engine(tmp_path, Config())
        result = engine.fuse("t", [p1, p2], runner=lambda d: "done")
        assert result.released is True
        assert result.loaded == 2
        assert result.stages[-1] == "release"

    def test_exception_still_releases(self, tmp_path):
        p1 = make_skill(tmp_path, "e1", ["a"])
        p2 = make_skill(tmp_path, "e2", ["b"])
        engine = Engine(tmp_path, Config())

        def boom(_):
            raise RuntimeError("boom")

        result = engine.fuse("t", [p1, p2], runner=boom)
        assert result.state.value == "blocked"
        assert result.released is True
        assert "boom" in result.error
