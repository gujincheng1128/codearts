"""Source-level anti-regression gate (shortvideo-studio pattern).

Checks documentation/code consistency and forbids known-bad patterns.
Run: python scripts/selfcheck.py [--root PATH] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import __version__  # noqa: E402

FORBIDDEN_PATTERNS = {
    "bare_except": re.compile(r"except\s*:"),
    "swallow_all": re.compile(r"except\s+Exception\s*:\s*(?:pass|\.\.\.)\s*$", re.MULTILINE),
    "shell_true": re.compile(r"shell\s*=\s*True"),
    "hardcoded_drive": re.compile(r"[\"'][A-Za-z]:\\\\[^\"']+[\"']"),
}

VERSION_RE = re.compile(r"^version:\s*[\"']?([\d.]+)", re.MULTILINE)
CHANGELOG_RE = re.compile(r"^##\s*\[?v?([\d.]+)", re.MULTILINE)
PY = Path(__file__).resolve().parent.parent


def check(root: Path) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    skill_md = root / "SKILL.md"
    skill_text = skill_md.read_text(encoding="utf-8") if skill_md.exists() else ""
    found_version = VERSION_RE.search(skill_text)
    version_ok = bool(found_version and found_version.group(1) == __version__)
    checks.append({"name": "version_consistency", "ok": version_ok,
                   "detail": f"core={__version__} skillmd={found_version.group(1) if found_version else 'missing'}"})

    changelog = root / "docs" / "CHANGELOG.md"
    change_text = changelog.read_text(encoding="utf-8") if changelog.exists() else ""
    versions = CHANGELOG_RE.findall(change_text)
    log_ok = bool(versions and versions[0] == __version__)
    checks.append({"name": "changelog_head", "ok": log_ok, "detail": f"head={versions[0] if versions else 'none'}"})

    core_dir = root / "core"
    py_files = sorted(core_dir.glob("*.py")) if core_dir.exists() else []
    forbidden_hits: List[str] = []
    for path in py_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in FORBIDDEN_PATTERNS.items():
            for match in pattern.finditer(text):
                line = text[: match.start()].count("\n") + 1
                forbidden_hits.append(f"{path.name}:{line}:{label}")
    checks.append({"name": "forbidden_patterns", "ok": not forbidden_hits,
                   "detail": "; ".join(forbidden_hits) if forbidden_hits else "clean"})

    required_modules = 17
    actual_modules = len([p for p in py_files if p.name != "__pycache__"])
    checks.append({"name": "module_count", "ok": actual_modules >= required_modules,
                   "detail": f"expected>={required_modules} actual={actual_modules}"})

    # v1.1.0 anti-regression: COLD retrieval used to build an FTS table nobody ever
    # wrote to, so search_cold returned [] on every machine with FTS5 and the LIKE
    # fallback below it never ran. If these anchors disappear, the bug is back.
    sources = {path.name: path.read_text(encoding="utf-8", errors="replace") for path in py_files}
    markers = {
        "fts_indexed_on_promote": ("memory.py", ("_index_row", "promote")),
        "scan_fallback": ("memory.py", ("_scan_rows", "cold_scan_limit")),
        "reindex_entrypoint": ("memory.py", ("reindex_cold",)),
        "token_bag_index": ("memory.py", ("_bag", "_fts_query")),
        "vector_fusion": ("memory.py", ("search_hybrid", "weight_vector")),
        "tool_schema_derivation": ("tools.py", ("schema_from_callable", "get_type_hints")),
        "capability_probe": ("llm.py", ("probe_capabilities", "_tools_probe", "_vision_probe")),
        "health_visibility": ("engine.py", ("retrieval_health", "index_memory")),
    }
    missing = [
        f"{label}:{module}" for label, (module, tokens) in markers.items()
        for token in tokens if token not in sources.get(module, "")
    ]
    checks.append({"name": "v110_augment_markers", "ok": not missing,
                   "detail": "; ".join(sorted(set(missing))) if missing else "all v1.1.0 anchors present"})

    failed = [c for c in checks if not c["ok"]]
    return {"failed": len(failed), "checks": checks, "version": __version__}


def preflight(root: Path) -> Dict[str, Any]:
    """Environment preflight (SOP #8/#9): config file safety gates present.

    Returns a check-style dict; never mutates state. Idempotent and poll-safe.
    """
    checks: List[Dict[str, Any]] = []
    config_path = root / "config.yaml"
    config_ok = config_path.exists()
    if config_ok:
        text = config_path.read_text(encoding="utf-8")
        safety_ok = "safety:" in text and "credits_confirmed" in text
        checks.append({"name": "safety_gate_declared", "ok": safety_ok,
                       "detail": "credits_confirmed present" if safety_ok else "missing safety.credits_confirmed"})
    else:
        checks.append({"name": "config_file", "ok": False, "detail": "config.yaml missing"})
    tests_ok = (root / "tests").is_dir() and len(list((root / "tests").glob("test_*.py"))) >= 1
    checks.append({"name": "tests_present", "ok": tests_ok, "detail": "test files found" if tests_ok else "no tests"})

    # v1.1.0: the retrieval/probe/tool knobs must be declared in the shipped config,
    # otherwise a user editing config.yaml cannot see them and the defaults drift.
    if config_ok:
        config_text = config_path.read_text(encoding="utf-8")
        for key in ("cold_scan_limit", "vector_dim", "weight_lexical", "max_tokens",
                    "bypass_proxy", "min_gap_seconds", "allow_dangerous"):
            checks.append({"name": f"config_key:{key}", "ok": key in config_text,
                           "detail": "declared" if key in config_text else "missing from config.yaml"})
        tests_dir = root / "tests"
        augment = tests_dir / "test_v110_augment.py"
        checks.append({"name": "v110_tests", "ok": augment.exists(),
                       "detail": "present" if augment.exists() else "tests/test_v110_augment.py missing"})

    failed = sum(1 for c in checks if not c["ok"])
    return {"failed": failed, "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(PY))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--doctor", action="store_true", help="include environment preflight")
    parser.add_argument("--preflight", action="store_true", help="alias of --doctor")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    report = check(root)
    all_checks: List[Dict[str, Any]] = list(report["checks"])
    failed_total = int(report["failed"])
    if args.doctor or args.preflight:
        pre = preflight(root)
        all_checks += list(pre["checks"])
        failed_total += int(pre["failed"])
    report["checks"] = all_checks
    report["failed"] = failed_total
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"yun-evo-core selfcheck v{report['version']}")
        for item in all_checks:
            flag = "OK  " if item.get("ok") else "FAIL"
            print(f"  [{flag}] {item.get('name')}: {item.get('detail')}")
        print(f"failed={failed_total}")
    return 1 if failed_total else 0


if __name__ == "__main__":
    raise SystemExit(main())
