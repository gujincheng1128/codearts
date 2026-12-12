"""reporter.py - 验收数据落盘：JSON 原始报告 + Markdown 可读报告。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


def write_json(data: dict[str, Any], path: str | Path) -> Path:
    """把数据写成 UTF-8 JSON，返回实际写入路径。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def export_markdown(data: dict[str, Any], output: str | Path) -> Path:
    """把验收结果导出为 Markdown 报告。"""
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)

    raw_passed = data.get("passed")
    checks: dict[str, Any] = data.get("checks", {})
    # 三态结论：None/未验证 与 False/未通过 必须区分，避免「没跑门禁」被写成「不通过」
    if raw_passed is None or (not checks and not data.get("verified", True)):
        conclusion = "⚪ 未验证（尚未执行门禁）"
    elif bool(raw_passed):
        conclusion = "✅ 通过"
    else:
        conclusion = "🔴 未通过"
    missing: list[str] = data.get("missing_tools", [])
    degraded = bool(data.get("degraded")) or bool(missing)
    files: list[str] = data.get("files", [])
    task: str = data.get("task", "")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        "# AI 编码流水线 · 验收报告",
        "",
        f"- 生成时间：{now}",
        f"- 任务：{task or '(未指定)'}",
        f"- 总体结论：{conclusion}",
        "",
        "## 门禁检查",
        "",
        "| 检查项 | 结果 | 状态 | 输出摘要 |",
        "|--------|------|------|----------|",
    ]
    if checks:
        for name, detail in checks.items():
            ok = bool(detail.get("passed"))
            status = str(detail.get("status", "passed" if ok else "failed"))
            text = str(detail.get("output", "")).replace("\n", " ")
            if len(text) > 160:
                text = text[:160] + "..."
            if status == "unavailable":
                label, mark = "⚠️ 工具缺失", "unavailable"
            elif ok:
                label, mark = "✅ 通过", "passed"
            else:
                label, mark = "🔴 失败", "failed"
            lines.append(f"| {name} | {label} | {mark} | {text} |")
    else:
        lines.append("| (无) | - | - | 本次未启用任何门禁 |")

    if missing:
        missing_text = ", ".join(str(item) for item in missing)
        lines.extend(
            [
                "",
                f"> ⚠️ 以下检查因工具未安装而**无法执行**，属于环境问题，不代表代码或测试失败：{missing_text}",
                ">",
                "> 补装命令：`pip install ruff mypy pytest pytest-cov`",
            ]
        )

    if degraded and not missing:
        lines.extend(["", "> ⚠️ 本次验收结果为**降级通过**：部分检查未完全验证。"])

    lines.extend(["", "## 产出文件", ""])
    if files:
        lines.extend(f"- `{item}`" for item in files)
    else:
        lines.append("- (无)")

    lines.extend(
        [
            "",
            "## 变更摘要",
            "",
            f"本次流水线生成 {len(files)} 个文件，任务：{task or '(未指定)'}。",
            "",
            "---",
            "",
            "由 ai-coding-pipeline 自动生成。",
            "",
        ]
    )

    target.write_text("\n".join(lines), encoding="utf-8")
    return target


__all__ = ["export_markdown", "write_json"]
