"""Unit tests for fusion engine core modules."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import Config, Engine, __version__  # noqa: E402
from core.comparer import compare  # noqa: E402
from core.fuser import fuse  # noqa: E402
from core.loader import SkillRegistry, load_paths, parse_skill_md  # noqa: E402
from core.types import SkillSpec  # noqa: E402
from core.utils import content_hash, dedup, jaccard, tokens  # noqa: E402


def make_skill(tmp_path, name, caps, version="1.0.0"):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    cap_lines = "\n".join(f"| {c} | module {c} |" for c in caps)
    (d / "SKILL.md").write_text(
        f"---\nname: {name}\nversion: {version}\ndescription: 描述 {name}\n---\n"
        f"# {name}\n\n触发词: {name}, 测试\n\n| 能力 | 说明 |\n{cap_lines}\n",
        encoding="utf-8",
    )
    return str(d)


class TestUtils:
    def test_dedup_and_hash(self):
        assert dedup(["a", "b", "a", "c"]) == ["a", "b", "c"]
        assert len(content_hash("abc")) == 16
        assert content_hash("abc") == content_hash("abc")

    def test_jaccard_edges(self):
        assert jaccard([], []) == 1.0
        assert jaccard(["a"], []) == 0.0
        assert jaccard(["a", "b"], ["a", "b"]) == 1.0

    def test_tokens(self):
        assert "abc" in tokens("使用 abc 模块和 融合引擎")


class TestLoader:
    def test_parse_skill_md(self, tmp_path):
        p = make_skill(tmp_path, "skillA", ["alpha", "beta"])
        spec = parse_skill_md(Path(p) / "SKILL.md")
        assert spec.name == "skillA"
        assert spec.version == "1.0.0"
        assert "alpha" in spec.capabilities
        assert "skillA" in spec.triggers

    def test_load_dedup_and_registry(self, tmp_path):
        p = make_skill(tmp_path, "skillB", ["gamma"])
        reg = SkillRegistry()
        specs = load_paths([p, p], reg)
        assert len(specs) == 1
        assert reg.count() == 1
        assert reg.clear() == 1
        assert reg.count() == 0

    def test_missing_path_yields_exists_false(self, tmp_path):
        reg = SkillRegistry()
        specs = load_paths([str(tmp_path / "nope")], reg)
        assert specs[0].exists is False
        reg.clear()

    def test_auto_trigger(self, tmp_path):
        cfg = Config()
        from core.loader import should_auto_trigger

        assert should_auto_trigger(["a"], cfg) is False
        assert should_auto_trigger(["a", "b"], cfg) is True


class TestCompareFuse:
    def test_redundant_and_complementary(self, tmp_path):
        p1 = make_skill(tmp_path, "x", ["a", "b", "c", "d"])
        p2 = make_skill(tmp_path, "y", ["a", "b", "c", "d"])  # near-identical
        p3 = make_skill(tmp_path, "z", ["m", "n", "o", "p"])  # distinct
        reg = SkillRegistry()
        specs = load_paths([p1, p2, p3], reg)
        report = compare(specs, Config())
        assert any(pair.verdict == "redundant" for pair in report.pairs)
        assert any(pair.verdict == "distinct" for pair in report.pairs)
        assert len(report.redundancy_groups) >= 1
        reg.clear()

    def test_fuse_single_plan_dedups(self, tmp_path):
        p1 = make_skill(tmp_path, "a1", ["a", "b", "c", "d"])
        p2 = make_skill(tmp_path, "a2", ["a", "b", "c", "d"])
        reg = SkillRegistry()
        specs = load_paths([p1, p2], reg)
        report = compare(specs, Config())
        plan = fuse("统一方案", report, Config())
        assert len(plan.steps) >= 1
        assert plan.dedup_saved >= 1
        assert plan.digest
        reg.clear()


class TestEngineAndVersion:
    def test_version(self):
        assert isinstance(__version__, str) and __version__.startswith("2.")

    def test_five_stages(self, tmp_path):
        engine = Engine(tmp_path, Config())
        assert engine.stages() == ["load", "compare", "fuse", "execute", "release"]
