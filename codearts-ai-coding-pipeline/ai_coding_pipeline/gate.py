"""gate.py - 真实验收门禁：ruff / mypy / pytest / 覆盖率。

全部通过 sys.executable -m 调用，不依赖外部 PATH，规避 Windows
工具安装到 Scripts 目录但不在 PATH 的环境问题。

关键设计：区分三种检查结果，并且**不让环境问题冒充代码问题**。

- ``passed``      : 检查通过
- ``failed``      : 检查真实失败（代码或测试本身有问题）
- ``unavailable`` : 该检查依赖的工具在当前解释器环境缺失，属于环境问题

整体判定语义：

- 只要有一项 ``failed``                       -> ``passed=False``
- 没有 ``failed`` 但有 ``unavailable``          -> ``passed=True`` + ``degraded=True``
  （代码本身没问题，只是没验全；调用方可根据 ``degraded`` 决定是否放行）
- 全部 ``passed``                               -> ``passed=True`` + ``degraded=False``
- 未启用任何检查                               -> ``passed=False``，不把「没验证」当「验证通过」

覆盖率单独成项：缺少 pytest-cov 时仍然会跑 pytest（单元测试结果依旧有意义），
覆盖率则明确标记为 ``unavailable``，并给出安装命令。
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

#: 检查项 -> 提供该能力的 Python 模块名
TOOLS: dict[str, str] = {
    "ruff": "ruff",
    "mypy": "mypy",
    "pytest": "pytest",
    "coverage": "pytest_cov",
}

#: 一键补齐全部门禁依赖
INSTALL_HINT = "pip install ruff mypy pytest pytest-cov"

STATUS_PASSED = "passed"
STATUS_FAILED = "failed"
STATUS_UNAVAILABLE = "unavailable"


def tool_available(module: str) -> bool:
    """判断当前解释器能否导入某个模块。"""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def probe_tools() -> dict[str, bool]:
    """探测各项门禁所需工具是否就绪，返回 {检查项: 是否可用}。"""
    return {name: tool_available(module) for name, module in TOOLS.items()}


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> tuple[bool, str]:
    """在指定项目目录执行命令，返回 (是否成功, 合并输出)。"""
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            check=False,
        )
        output = (result.stdout or "") + (result.stderr or "")
        return result.returncode == 0, output.strip()
    except FileNotFoundError:
        return False, f"命令不存在: {cmd}"
    except subprocess.TimeoutExpired:
        return False, f"命令超时(180s): {cmd}"
    except OSError as exc:
        return False, f"执行失败: {exc}"


def _record(
    checks: dict[str, dict[str, Any]],
    name: str,
    ok: bool,
    output: str,
    status: str | None = None,
) -> None:
    """登记一项检查结果。"""
    checks[name] = {
        "passed": ok,
        "status": status or (STATUS_PASSED if ok else STATUS_FAILED),
        "tool": TOOLS.get(name, name),
        "output": output[-1200:],
    }


def _record_unavailable(checks: dict[str, dict[str, Any]], name: str, reason: str = "") -> None:
    """登记一项「工具缺失」的结果，与真实失败明确区分。

    注意：``passed`` 在这里仍然为 False（这一项确实没验成），但整体判定
    会把它当作 degraded 而不是 failed，详见 :func:`run_gate`。
    """
    module = TOOLS.get(name, name)
    detail = reason or (
        f"当前解释器环境缺少模块 '{module}'（{sys.executable}）。"
        f"这是环境问题，不是代码或测试失败。安装命令：{INSTALL_HINT}"
    )
    checks[name] = {
        "passed": False,
        "status": STATUS_UNAVAILABLE,
        "tool": module,
        "output": detail,
    }


def run_gate(project_path: str | Path, acceptance: dict[str, Any] | None = None) -> dict[str, Any]:
    """按配置执行验收门禁。

    Args:
        project_path: 项目根目录，需含 src/ 与 tests/。
        acceptance: 例如 {"ruff": True, "mypy": True, "pytest": True, "coverage": 80}。

    Returns:
        {
          "passed": bool,            # 没有 failed 即 True（unavailable 不阻断）
          "degraded": bool,          # 是否有检查因环境缺失而未执行
          "checks": {名称: {"passed", "status", "tool", "output"}},
          "missing_tools": [检查项],  # 因工具缺失而无法执行的检查项
          "summary": str,            # 一句话结论
        }
    """
    acceptance = acceptance or {}
    root = Path(project_path).resolve()
    checks: dict[str, dict[str, Any]] = {}
    missing: list[str] = []

    available = probe_tools()

    env = os.environ.copy()
    src_path = str(root / "src")
    env["MYPYPATH"] = src_path + os.pathsep + env.get("MYPYPATH", "")

    if acceptance.get("ruff"):
        if not available["ruff"]:
            _record_unavailable(checks, "ruff")
            missing.append("ruff")
        else:
            ok, out = _run([sys.executable, "-m", "ruff", "check", "src", "tests"], root, env)
            _record(checks, "ruff", ok, out)

    if acceptance.get("mypy"):
        if not available["mypy"]:
            _record_unavailable(checks, "mypy")
            missing.append("mypy")
        else:
            ok, out = _run([sys.executable, "-m", "mypy", "src", "tests"], root, env)
            _record(checks, "mypy", ok, out)

    if acceptance.get("pytest"):
        try:
            threshold = int(acceptance.get("coverage", 0) or 0)
        except (TypeError, ValueError):
            threshold = 0

        cov_ready = threshold > 0 and available["coverage"]
        cmd = [sys.executable, "-m", "pytest", "tests", "-q"]
        if cov_ready:
            cmd.extend(["--cov=src", f"--cov-fail-under={threshold}"])

        if not available["pytest"]:
            _record_unavailable(checks, "pytest")
            missing.append("pytest")
        else:
            ok, out = _run(cmd, root, env)
            _record(checks, "pytest", ok, out)

        if threshold > 0:
            if not available["coverage"]:
                _record_unavailable(checks, "coverage")
                missing.append("coverage")
            elif checks.get("pytest", {}).get("status") == STATUS_UNAVAILABLE:
                _record_unavailable(checks, "coverage", "pytest 未执行，覆盖率无法统计")
                missing.append("coverage")
            else:
                pytest_ok = bool(checks["pytest"]["passed"])
                _record(
                    checks,
                    "coverage",
                    pytest_ok,
                    f"覆盖率门禁 >= {threshold}%，随 pytest --cov-fail-under 执行"
                    + ("（通过）" if pytest_ok else "（未达标或测试失败）"),
                )

    failed = [name for name, item in checks.items() if item["status"] == STATUS_FAILED]
    degraded = bool(missing)
    passed = bool(checks) and not failed

    if not checks:
        summary = "未启用任何门禁检查，结果不代表已验证"
    elif failed:
        summary = f"存在失败项: {', '.join(failed)}"
    elif degraded:
        summary = f"代码检查通过，但有检查因工具缺失未执行: {', '.join(missing)}"
    else:
        summary = "全部检查通过"

    return {
        "passed": passed,
        "degraded": degraded,
        "checks": checks,
        "missing_tools": missing,
        "summary": summary,
    }


__all__ = [
    "INSTALL_HINT",
    "STATUS_FAILED",
    "STATUS_PASSED",
    "STATUS_UNAVAILABLE",
    "TOOLS",
    "probe_tools",
    "run_gate",
    "tool_available",
]
