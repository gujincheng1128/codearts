"""test_skill_health.py - 技能健康度回归测试。

分两批守护点，来自两轮巡检：

第一轮（4 项）：
1. 门禁能区分「工具缺失」与「测试失败」，覆盖率检查真实生效
2. 重试次数默认值与 SKILL.md 约定一致（10 次）
3. 仓库内不再存在占位实现与恒真断言
4. 元数据 name 与 SKILL.md 的 name 一致

第二轮（8 项）：
5. ``unavailable`` 不得拖垮整体 ``passed``（应降级通过而非判失败）
6. 工具缺失时 selfcheck 不得谎称「门禁已拦截」
7. ``code`` 允许跳过 ``init`` 直接调用
8. 不同任务不得静默覆盖同一生成文件
9. 未跑门禁时报告不得写成「未通过」
10. 文档与代码一致（版本号、state 取值、重试默认值、PATH 表述）
11. 无陈旧产物与缓存残留
12. 无 git 依赖声明
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest

from ai_coding_pipeline.__main__ import build_parser
from ai_coding_pipeline.debugger import MAX_ATTEMPTS, retry
from ai_coding_pipeline.gate import (
    STATUS_FAILED,
    STATUS_PASSED,
    STATUS_UNAVAILABLE,
    probe_tools,
    run_gate,
)
from ai_coding_pipeline.generator import generate
from ai_coding_pipeline.pipeline import Pipeline

SKILL_ROOT = Path(__file__).resolve().parent
SELF_TEST_FILE = Path(__file__).name
PYPROJECT = """[tool.pytest.ini_options]
pythonpath = ["."]
testpaths = ["tests"]
"""
TOOLS_ALL_PRESENT = all(probe_tools().values())


def _write_project(root: Path, *, failing: bool = False) -> None:
    """建立一个最小可跑项目。"""
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "src" / "__init__.py").write_text('"""src."""\n', encoding="utf-8")
    (root / "tests" / "__init__.py").write_text('"""tests."""\n', encoding="utf-8")
    (root / "src" / "calc.py").write_text(
        'def add(a: int, b: int) -> int:\n    """加法。"""\n    return a + b\n',
        encoding="utf-8",
    )
    body = (
        "def test_ok() -> None:\n    assert 1 == 2\n"
        if failing
        else "from src.calc import add\n\n\ndef test_add() -> None:\n    assert add(1, 2) == 3\n"
    )
    (root / "tests" / "test_calc.py").write_text(body, encoding="utf-8")
    (root / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")


def _needle(*parts: str) -> str:
    """拼出检测用的关键字，避免本文件自身被误判。"""
    return "".join(parts)


# ============================================================ 第一轮守护点
class TestGateSemantics:
    """门禁三态语义。"""

    def test_gate_status_values_are_legal(self, tmp_path: Path) -> None:
        _write_project(tmp_path)
        result = run_gate(
            tmp_path, {"ruff": True, "mypy": True, "pytest": True, "coverage": 80}
        )
        for detail in result["checks"].values():
            assert detail["status"] in {STATUS_PASSED, STATUS_FAILED, STATUS_UNAVAILABLE}
            assert "tool" in detail

    def test_full_tools_produce_complete_pass(self, tmp_path: Path) -> None:
        if not TOOLS_ALL_PRESENT:
            pytest.skip("当前解释器工具不全，跳过完整验收断言")
        _write_project(tmp_path)
        result = run_gate(
            tmp_path, {"ruff": True, "mypy": True, "pytest": True, "coverage": 80}
        )
        assert result["passed"] is True
        assert result["degraded"] is False
        assert result["missing_tools"] == []
        assert result["checks"]["coverage"]["status"] == STATUS_PASSED

    def test_probe_tools_covers_all_checks(self) -> None:
        assert set(probe_tools()) == {"ruff", "mypy", "pytest", "coverage"}

    def test_coverage_is_independent_check(self, tmp_path: Path) -> None:
        _write_project(tmp_path)
        result = run_gate(tmp_path, {"pytest": True, "coverage": 80})
        assert "coverage" in result["checks"], "coverage 不能被静默跳过"

    def test_real_failure_still_fails(self, tmp_path: Path) -> None:
        _write_project(tmp_path, failing=True)
        result = run_gate(tmp_path, {"pytest": True})
        assert result["passed"] is False
        assert result["checks"]["pytest"]["status"] == STATUS_FAILED

    def test_empty_acceptance_is_not_a_pass(self, tmp_path: Path) -> None:
        """没启用任何检查时，不能把「没验证」当「验证通过」。"""
        _write_project(tmp_path)
        result = run_gate(tmp_path, {})
        assert result["checks"] == {}
        assert result["passed"] is False


class TestRetryDefaults:
    """重试次数约定。"""

    def test_max_attempts_is_ten(self) -> None:
        assert MAX_ATTEMPTS == 10
        skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        assert "连续 10 次失败" in skill

    def test_retry_emits_diagnostic_at_threshold(self) -> None:
        report = retry(
            [sys.executable, "-c", "import sys; sys.exit(1)"],
            max_retries=MAX_ATTEMPTS,
            base_delay=0,
            sleep_fn=lambda _seconds: None,
        )
        assert report["attempts"] == MAX_ATTEMPTS
        assert report["success"] is False
        assert report["diagnostic"]

    def test_cli_default_matches_constant(self) -> None:
        args = build_parser().parse_args(["debug"])
        assert args.max_retries == MAX_ATTEMPTS


class TestNoStubs:
    """占位与恒真断言。"""

    def test_no_stub_implementations(self) -> None:
        stub_def = _needle("def ", "placeholder")
        offenders: list[str] = []
        for path in SKILL_ROOT.rglob("*.py"):
            if "__pycache__" in path.parts or path.name in {SELF_TEST_FILE, "selfcheck.py"}:
                continue
            if stub_def in path.read_text(encoding="utf-8", errors="replace"):
                offenders.append(path.name)
        assert not offenders, f"仍有空壳实现: {offenders}"

    def test_no_tautological_assertions(self) -> None:
        tautology = _needle("assert ", "True")
        offenders: list[str] = []
        for path in SKILL_ROOT.rglob("test_*.py"):
            if "__pycache__" in path.parts or path.name == SELF_TEST_FILE:
                continue
            if tautology in path.read_text(encoding="utf-8", errors="replace"):
                offenders.append(path.name)
        assert not offenders, f"仍有恒真断言: {offenders}"

    def test_legacy_stub_files_removed(self) -> None:
        legacy = ["impl_python.py", "test_python.py", "impl_selftest.py", "test_selftest.py"]
        remaining = [name for name in legacy if (SKILL_ROOT / name).exists()]
        assert not remaining, f"旧版占位文件仍然存在: {remaining}"


class TestMetadataConsistency:
    """元数据与文档一致性。"""

    def test_meta_name_matches_skill_md(self) -> None:
        meta: dict[str, Any] = json.loads(
            (SKILL_ROOT / "_skillhub_meta.json").read_text(encoding="utf-8")
        )
        declared = _read_frontmatter_field("name")
        assert declared == SKILL_ROOT.name, (
            f"SKILL.md name={declared!r} 与目录名 {SKILL_ROOT.name!r} 不一致"
        )
        assert meta["name"] == declared

    def test_skill_md_paths_point_to_self(self) -> None:
        text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        for line in text.splitlines():
            if "技能目录" in line and "\\" in line:
                assert SKILL_ROOT.name in line, f"路径未指向自身: {line.strip()}"


# ============================================================ 第二轮守护点
def _read_frontmatter_field(field: str) -> str:
    """读取 SKILL.md frontmatter 中的某个字段。"""
    for line in (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip()
    return ""


class TestUnavailableDoesNotTaint:
    """P1：unavailable 不得把整体判成失败。"""

    def test_unavailable_yields_degraded_pass(self, tmp_path: Path, monkeypatch) -> None:
        import ai_coding_pipeline.gate as gate_mod

        _write_project(tmp_path)
        monkeypatch.setattr(
            gate_mod,
            "probe_tools",
            lambda: {"ruff": False, "mypy": True, "pytest": True, "coverage": True},
        )
        result = run_gate(tmp_path, {"ruff": True, "pytest": True})
        assert result["checks"]["ruff"]["status"] == STATUS_UNAVAILABLE
        assert result["passed"] is True, "缺工具不应把验收判为失败"
        assert result["degraded"] is True
        assert result["missing_tools"] == ["ruff"]

    def test_all_unavailable_still_not_failed(self, tmp_path: Path, monkeypatch) -> None:
        import ai_coding_pipeline.gate as gate_mod

        _write_project(tmp_path)
        monkeypatch.setattr(
            gate_mod,
            "probe_tools",
            lambda: {"ruff": False, "mypy": False, "pytest": False, "coverage": False},
        )
        result = run_gate(tmp_path, {"ruff": True, "pytest": True})
        assert result["passed"] is True
        assert result["degraded"] is True
        assert set(result["missing_tools"]) == {"ruff", "pytest"}

    def test_failure_with_unavailable_still_fails(self, tmp_path: Path, monkeypatch) -> None:
        """真实失败必须压过降级，不能被 degraded 掩盖。"""
        import ai_coding_pipeline.gate as gate_mod

        _write_project(tmp_path, failing=True)
        monkeypatch.setattr(
            gate_mod,
            "probe_tools",
            lambda: {"ruff": False, "mypy": True, "pytest": True, "coverage": True},
        )
        result = run_gate(tmp_path, {"ruff": True, "pytest": True})
        assert result["passed"] is False
        assert result["degraded"] is True


class TestSelfcheckHonesty:
    """P2：工具缺失时 selfcheck 不得谎称门禁已拦截。"""

    def test_selfcheck_does_not_fake_gate_block(self, monkeypatch) -> None:
        import ai_coding_pipeline.gate as gate_mod
        import ai_coding_pipeline.selfcheck as selfcheck_mod

        monkeypatch.setattr(
            gate_mod,
            "probe_tools",
            lambda: {"ruff": False, "mypy": False, "pytest": False, "coverage": False},
        )
        monkeypatch.setattr(
            selfcheck_mod,
            "probe_tools",
            lambda: {"ruff": False, "mypy": False, "pytest": False, "coverage": False},
        )
        report = selfcheck_mod.run_selfcheck()
        assert report["passed"] is False, "工具缺失时自检不能整体通过"
        assert report["checks"]["gate_blocks"]["passed"] is False
        assert "未验证" in report["checks"]["gate_blocks"]["detail"]

    def test_selfcheck_passes_when_tools_ready(self) -> None:
        if not TOOLS_ALL_PRESENT:
            pytest.skip("工具不全，跳过硬性通过断言")
        import ai_coding_pipeline.selfcheck as selfcheck_mod

        report = selfcheck_mod.run_selfcheck()
        assert report["passed"] is True
        assert report["checks"]["gate_blocks"]["passed"] is True


class TestCodeWithoutInit:
    """P3：code 允许跳过 init。"""

    def test_code_on_empty_dir_succeeds(self, tmp_path: Path) -> None:
        project = tmp_path / "fresh"
        result = Pipeline(project).code("读取 CSV 并按列求和")
        assert result["state"] == "done"
        assert (project / "src").is_dir()
        assert (project / "tests").is_dir()
        assert (project / "pyproject.toml").is_file()
        for path in result["files"]:
            assert Path(path).is_file()

    def test_code_creates_importable_package(self, tmp_path: Path) -> None:
        project = tmp_path / "pkg"
        Pipeline(project).code("统计文本词数")
        assert (project / "src" / "__init__.py").is_file()
        assert (project / "tests" / "__init__.py").is_file()


class TestNoSilentOverwrite:
    """P4：不同任务不得覆盖同一文件。"""

    def test_different_tasks_get_distinct_files(self, tmp_path: Path) -> None:
        p = Pipeline(tmp_path)
        a = p.code("读取 CSV 并按列求和")
        b = p.code("表格数据汇总")
        assert a["module"] != b["module"], "不同任务生成了相同模块名"
        assert Path(a["files"][0]).exists()
        assert Path(b["files"][0]).exists()
        assert Path(a["files"][0]).name != Path(b["files"][0]).name

    def test_same_task_is_idempotent(self, tmp_path: Path) -> None:
        p = Pipeline(tmp_path)
        a = p.code("读取 CSV 并按列求和")
        b = p.code("读取 CSV 并按列求和")
        assert a["module"] == b["module"], "同一任务应稳定复用同一模块"

    @pytest.mark.parametrize(
        ("task", "pattern"),
        [
            ("读取 CSV 并按列求和", "csv_sum"),
            ("解析 JSON 配置", "json_read"),
            ("统计文本词数", "text_stats"),
            ("实现订单处理器", "generic"),
        ],
    )
    def test_module_name_carries_pattern_prefix(self, task: str, pattern: str) -> None:
        assert generate(task).pattern == pattern

    def test_generated_test_imports_real_module(self, tmp_path: Path) -> None:
        """测试文件里的 import 必须指向实际生成的模块名。"""
        p = Pipeline(tmp_path)
        result = p.code("读取 CSV 并按列求和")
        impl = Path(result["files"][0])
        test = Path(result["files"][1])
        test_text = test.read_text(encoding="utf-8")
        assert f"from src.{impl.stem} import" in test_text


class TestReportHonesty:
    """P5：未跑门禁不得写成「未通过」。"""

    def test_report_without_gate_shows_unverified(self, tmp_path: Path) -> None:
        p = Pipeline(tmp_path)
        result = p.report()
        text = Path(result["report_path"]).read_text(encoding="utf-8")
        assert "未验证" in text
        assert "未通过" not in text, "从未跑门禁却输出未通过，属误导"

    def test_report_reflects_degraded(self, tmp_path: Path, monkeypatch) -> None:
        import ai_coding_pipeline.gate as gate_mod

        monkeypatch.setattr(
            gate_mod,
            "probe_tools",
            lambda: {"ruff": False, "mypy": True, "pytest": True, "coverage": True},
        )
        _write_project(tmp_path)
        p = Pipeline(tmp_path)
        p.accept(acceptance={"ruff": True, "pytest": True})
        result = p.report()
        text = Path(result["report_path"]).read_text(encoding="utf-8")
        assert "unavailable" in text
        assert "工具缺失" in text


class TestDocumentationCodeParity:
    """P6-P11：文档与代码不得矛盾。"""

    @property
    def skill_text(self) -> str:
        return (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")

    def test_version_aligned_everywhere(self) -> None:
        declared = _read_frontmatter_field("version").strip('"')
        pyproject = (SKILL_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        meta: dict[str, Any] = json.loads(
            (SKILL_ROOT / "_skillhub_meta.json").read_text(encoding="utf-8")
        )
        init_text = (SKILL_ROOT / "ai_coding_pipeline" / "__init__.py").read_text(
            encoding="utf-8"
        )
        init_version = re.search(r'__version__\s*=\s*"([^"]+)"', init_text)
        assert init_version is not None
        assert declared == pyproject.split('version = "')[1].split('"')[0]
        assert declared == meta["version"]
        assert declared == init_version.group(1)

    def test_no_git_dependency_declared(self) -> None:
        assert "git" not in _read_frontmatter_field("runtime").lower()
        assert "+ git" not in self.skill_text

    def test_path_guidance_is_consistent(self) -> None:
        """不得同时声称「要在 PATH」和「无需 PATH」。"""
        text = self.skill_text
        assert "无需把这些工具加入 PATH" in text
        assert "可在 PATH 中调用" not in text

    def test_retry_example_matches_default(self) -> None:
        assert "--max-retries 5" not in self.skill_text
        assert "--max-retries 10" in self.skill_text

    def test_state_values_documented_are_real(self) -> None:
        states = set(
            re.findall(r'"state":\s*"([a-z]+)"', "\n".join(
                p.read_text(encoding="utf-8")
                for p in (SKILL_ROOT / "ai_coding_pipeline").rglob("*.py")
            ))
        )
        states |= set(
            re.findall(r"state\s*=\s*\"([a-z]+)\"", "\n".join(
                p.read_text(encoding="utf-8")
                for p in (SKILL_ROOT / "ai_coding_pipeline").rglob("*.py")
            ))
        )
        documented = re.search(r"result\.state\)\s*#\s*(.+)", self.skill_text)
        assert documented is not None
        claimed = {s.strip() for s in documented.group(1).split("/")}
        assert claimed <= states, f"文档声称的 state {claimed} 超出代码实际 {states}"

    def test_title_matches_name(self) -> None:
        declared = _read_frontmatter_field("name")
        title = next(
            line for line in self.skill_text.splitlines() if line.startswith("# ")
        )
        assert declared in title


class TestNoSideEffects:
    """构造与只读命令不得在磁盘上留下痕迹。"""

    def test_constructor_does_not_create_directory(self, tmp_path: Path) -> None:
        """Pipeline() 只记录路径，不应建目录。"""
        target = tmp_path / "not-created-yet"
        Pipeline(target)
        assert not target.exists(), "构造 Pipeline 时不应创建项目目录"

    def test_debug_text_creates_nothing(self, tmp_path: Path) -> None:
        """纯错误分类不需要项目目录，也不该凭空造一个。"""
        target = tmp_path / "debug-target"
        p = Pipeline(target)
        result = p.debug(error="FileNotFoundError: data.csv")
        assert result["category"] == "path"
        assert not target.exists(), "debug 文本分类不应创建目录"

    def test_accept_on_missing_dir_reports_cleanly(self, tmp_path: Path) -> None:
        """对不存在的项目跑门禁，应给出明确结论而不是抛异常或造假报告。"""
        target = tmp_path / "missing"
        result = Pipeline(target).accept(acceptance={"pytest": True})
        assert result["passed"] is False
        assert result["checks"] == {}
        assert "不存在" in result["summary"]
        assert not target.exists()

    def test_report_on_missing_dir_does_not_crash(self, tmp_path: Path) -> None:
        target = tmp_path / "missing-report"
        result = Pipeline(target).report()
        assert Path(result["report_path"]).is_file()
        text = Path(result["report_path"]).read_text(encoding="utf-8")
        assert "未验证" in text

    def test_cli_debug_defaults_path_to_none(self) -> None:
        args = build_parser().parse_args(["debug", "--error", "boom"])
        assert args.path is None, "debug 默认不应带 ./my-project"

    def test_cli_other_commands_keep_default_path(self) -> None:
        for argv in (["init"], ["code", "--task", "x"], ["accept"], ["report"]):
            args = build_parser().parse_args(argv)
            assert args.path == "./my-project"


class TestHygiene:
    """P12：无陈旧产物与缓存。"""

    def test_no_stale_acceptance_reports(self) -> None:
        for name in ("acceptance_report.json", "acceptance_report_selftest.json"):
            assert not (SKILL_ROOT / name).exists(), f"陈旧产物仍在: {name}"

    def test_caches_are_gitignored_not_tracked(self) -> None:
        """缓存目录本身由工具运行产生，关键是它们必须被 .gitignore 排除。"""
        gi = (SKILL_ROOT / ".gitignore").read_text(encoding="utf-8")
        for cache in ("__pycache__/", ".mypy_cache/", ".ruff_cache/", ".pytest_cache/"):
            assert cache in gi, f".gitignore 未排除 {cache}"

    def test_no_venv_or_workspace_pollution(self) -> None:
        """技能目录内不得有虚拟环境或压测工作区这类大体积污染。"""
        pollution = {".venv", "venv", "workspace_stress", "my-project", "dist", "build"}
        found = [p.name for p in SKILL_ROOT.rglob("*") if p.is_dir() and p.name in pollution]
        assert not found, f"存在工作区污染: {found}"

    def test_gitignore_present(self) -> None:
        gi = SKILL_ROOT / ".gitignore"
        assert gi.is_file()
        text = gi.read_text(encoding="utf-8")
        for entry in ("__pycache__/", ".mypy_cache/", ".ruff_cache/", ".pytest_cache/"):
            assert entry in text

    def test_stress_test_metadata_updated(self) -> None:
        text = (SKILL_ROOT / "stress_test.py").read_text(encoding="utf-8")
        declared = _read_frontmatter_field("name")
        assert declared in text or "QuWork-ai-coding-pipeline" in text


@pytest.mark.parametrize("module", ["gate", "debugger", "pipeline", "reporter", "selfcheck", "generator"])
def test_modules_import_cleanly(module: str) -> None:
    __import__(f"ai_coding_pipeline.{module}")
