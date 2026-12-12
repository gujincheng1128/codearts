"""Integration tests: real paths, CLI, capability profile, resume."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import Config, Engine, __version__  # noqa: E402
from core.executor import execute_plan  # noqa: E402
from core.fuser import fuse  # noqa: E402
from core.loader import SkillRegistry, load_paths  # noqa: E402
from core.comparer import compare  # noqa: E402


def make_skill(tmp_path, name, caps):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    lines = "\n".join(f"| {c} | x |" for c in caps)
    (d / "SKILL.md").write_text(f"---\nversion: 1.0.0\ndescription: {name}\n---\n# {name}\n{lines}\n", encoding="utf-8")
    return str(d)


class TestCapabilityProfile:
    def test_five_steps_populated(self, tmp_path):
        p1 = make_skill(tmp_path, "web", ["frontend", "backend"])
        p2 = make_skill(tmp_path, "desk", ["desktop", "scripting"])
        engine = Engine(tmp_path, Config())
        prof = engine.profile([p1, p2])
        assert prof.inventory
        assert prof.learn
        assert isinstance(prof.gap, list)
        assert len(prof.integrate) >= 1


class TestResume:
    def test_execute_resume_is_idempotent(self, tmp_path):
        p1 = make_skill(tmp_path, "ra", ["a", "b"])
        p2 = make_skill(tmp_path, "rb", ["c", "d"])
        reg = SkillRegistry()
        specs = load_paths([p1, p2], reg)
        report = compare(specs, Config())
        plan = fuse("r", report, Config())
        calls = []

        def runner(detail):
            calls.append(detail)
            return "OK"

        r1 = execute_plan(plan, runner, tmp_path, Config())
        r2 = execute_plan(plan, runner, tmp_path, Config(), resume=True)
        assert len(r1) == len(plan.steps)
        assert len(calls) == len(plan.steps)  # second run did not re-execute
        assert all(s.ok for s in r2)
        reg.clear()


class TestCLI:
    def test_stages_cli(self):
        out = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "entry.py"), "stages"],
            capture_output=True, text=True, encoding="utf-8",
        )
        assert out.returncode == 0
        data = json.loads(out.stdout)
        assert data["stages"] == ["load", "compare", "fuse", "execute", "release"]

    def test_doctor_cli(self):
        out = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "entry.py"), "doctor"],
            capture_output=True, text=True, encoding="utf-8",
        )
        assert out.returncode == 0
        data = json.loads(out.stdout)
        assert data["version"] == __version__

    def test_fuse_cli(self, tmp_path):
        p1 = make_skill(tmp_path, "c1", ["a", "b"])
        p2 = make_skill(tmp_path, "c2", ["c", "d"])
        out = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "entry.py"), "--workspace", str(tmp_path / "ws"),
             "fuse", p1, p2, "--task", "cli test", "--no-execute"],
            capture_output=True, text=True, encoding="utf-8",
        )
        assert out.returncode == 0
        data = json.loads(out.stdout)
        assert data["state"] == "done"
        assert data["released"] is True
