"""selfcheck.py - 真实能力自检：生成代码→跑通测试→门禁拦截。

与旧版只检查依赖不同，这里用临时项目做端到端验证：
1. 生成的代码必须是真实实现（不得含 assert True / pass 占位）
2. 生成的测试必须在 pytest 下真实通过
3. 故意注入失败测试后门禁必须判失败（证明门禁不是摆设）
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any

from .gate import (
    INSTALL_HINT,
    STATUS_FAILED,
    STATUS_UNAVAILABLE,
    probe_tools,
    run_gate,
)
from .generator import generate


def _write_project(root: Path) -> None:
    """创建最小可运行项目骨架。"""
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "tests").mkdir(parents=True, exist_ok=True)
    (root / "src" / "__init__.py").write_text('"""src."""\n', encoding="utf-8")
    (root / "tests" / "__init__.py").write_text('"""tests."""\n', encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\npythonpath = ["."]\ntestpaths = ["tests"]\n',
        encoding="utf-8",
    )


def run_selfcheck() -> dict[str, Any]:
    """执行自检，返回结构化结果。"""
    checks: dict[str, dict[str, Any]] = {}
    passed = True

    version_ok = sys.version_info >= (3, 13)
    checks["python"] = {
        "passed": version_ok,
        "detail": f"{sys.version.split()[0]} (>=3.13)",
    }
    passed = passed and version_ok

    tools = probe_tools()
    ready = [name for name, ok in tools.items() if ok]
    lacking = [name for name, ok in tools.items() if not ok]
    checks["tools"] = {
        "passed": not lacking,
        "detail": (
            "全部就绪: " + ", ".join(ready)
            if not lacking
            else f"缺失: {', '.join(lacking)} —— 补装: {INSTALL_HINT}"
        ),
    }
    # 工具缺失属于环境问题：记录但不阻断「代码生成/门禁拦截」这类核心能力判定
    passed = passed and not lacking

    try:
        generated = generate("读取 CSV 并按列求和")
        real_code = (
            "assert True" not in generated.test
            and "def placeholder" not in generated.implementation
            and "def test_" in generated.test
        )
    except Exception as exc:  # noqa: BLE001 - 自检需要捕获所有异常
        generated = None
        real_code = False
        checks["generator"] = {"passed": False, "detail": str(exc)}
        passed = False
    if generated is not None:
        checks["generator"] = {
            "passed": real_code,
            "detail": f"pattern={generated.pattern}, function={generated.function}",
        }
        passed = passed and real_code

    with tempfile.TemporaryDirectory(prefix="wb-pipeline-selftest-") as tmp:
        root = Path(tmp)
        _write_project(root)
        if generated is not None:
            (root / "src" / f"{generated.module}.py").write_text(
                generated.implementation, encoding="utf-8"
            )
            (root / "tests" / f"test_{generated.module}.py").write_text(
                generated.test, encoding="utf-8"
            )

        good = run_gate(root, {"pytest": True})
        good_state = good["checks"].get("pytest", {}).get("status", "")
        if good_state == STATUS_UNAVAILABLE:
            # pytest 本身缺失时，既无法证明“好的能过”，也无法证明“坏的会被拦”。
            # 必须报告为未验证，而不是把「跑不起来」当成通过。
            checks["pytest_pass"] = {
                "passed": False,
                "detail": "pytest 不可用，单元测试环节未验证",
            }
            checks["gate_blocks"] = {
                "passed": False,
                "detail": "pytest 不可用，门禁拦截能力未验证（不是拦截成功）",
            }
            passed = False
        else:
            checks["pytest_pass"] = {
                "passed": bool(good["passed"]),
                "detail": str(good["checks"].get("pytest", {}).get("output", ""))[-300:],
            }
            passed = passed and bool(good["passed"])

            bad_file = root / "tests" / "test_intentionally_failing.py"
            bad_file.write_text(
                "def test_must_fail() -> None:\n"
                "    assert 1 == 2, 'selfcheck intentional failure'\n",
                encoding="utf-8",
            )
            bad = run_gate(root, {"pytest": True})
            bad_status = bad["checks"].get("pytest", {}).get("status", "")
            # 判据是「这一项真实失败了」，而不是「整体 passed 为假」——
            # 后者在工具缺失时也会为假，会造成假通过。
            blocked = bad_status == STATUS_FAILED
            checks["gate_blocks"] = {
                "passed": blocked,
                "detail": "失败测试被门禁拦截" if blocked else "门禁未拦截失败测试",
            }
            passed = passed and blocked

    return {"passed": passed, "checks": checks}


def format_selfcheck(report: dict[str, Any]) -> str:
    """把自检结果格式化为终端输出。"""
    lines = [
        "=" * 60,
        " CodeArts-ai-coding-pipeline SELFCHECK（真实能力验证）",
        "=" * 60,
        "",
    ]
    for name, detail in report["checks"].items():
        status = "✅" if detail["passed"] else "🔴"
        lines.append(f"  {status} {name}: {detail['detail']}")
    lines.extend(
        [
            "",
            "=" * 60,
            " ✅ 全部通过 —— 生成真实代码、测试真实通过、门禁真实拦截"
            if report["passed"]
            else " 🔴 存在失败项",
            "=" * 60,
        ]
    )
    return "\n".join(lines)
