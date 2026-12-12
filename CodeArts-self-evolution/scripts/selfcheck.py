"""Source-level anti-regression gate + environment preflight.

Run: python scripts/selfcheck.py [--root PATH] [--json] [--doctor/--preflight]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

PY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PY))

from core import __version__  # noqa: E402

FORBIDDEN = {
    "bare_except": re.compile(r"except\s*:"),
    "swallow_all": re.compile(r"except\s+Exception\s*:\s*(?:pass|\.\.\.)\s*$", re.MULTILINE),
    "shell_true": re.compile(r"shell\s*=\s*True"),
    "hardcoded_drive": re.compile(r"[\"'][A-Za-z]:\\\\[^\"']+[\"']"),
}
VERSION_RE = re.compile(r"^version:\s*[\"']?([\d.]+)", re.MULTILINE)


def check(root: Path) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    skill_text = (root / "SKILL.md").read_text(encoding="utf-8") if (root / "SKILL.md").exists() else ""
    m = VERSION_RE.search(skill_text)
    checks.append({"name": "version_consistency", "ok": bool(m and m.group(1) == __version__),
                   "detail": f"core={__version__} skillmd={m.group(1) if m else 'missing'}"})

    core_dir = root / "core"
    py_files = sorted(core_dir.glob("*.py")) if core_dir.exists() else []
    hits: List[str] = []
    for path in py_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in FORBIDDEN.items():
            for match in pattern.finditer(text):
                line = text[: match.start()].count("\n") + 1
                hits.append(f"{path.name}:{line}:{label}")
    checks.append({"name": "forbidden_patterns", "ok": not hits, "detail": "; ".join(hits) or "clean"})

    stages_present = all((root / "core" / f"{n}.py").exists() for n in
                         ("loader", "comparer", "fuser", "executor", "releaser", "capability", "pipeline"))
    checks.append({"name": "five_stage_modules", "ok": stages_present,
                   "detail": "all stage modules present" if stages_present else "missing stage module"})

    # v2.0: three-layer + four-constraint modules all present
    v2_modules = ("contract", "quota", "trace", "release")
    v2_present = all((root / "core" / f"{n}.py").exists() for n in v2_modules)
    checks.append({"name": "three_layer_modules", "ok": v2_present,
                   "detail": "contract/quota/trace/release present" if v2_present else "missing v2 module"})

    # v2.1: cross-worker state + hybrid similarity must be present and wired.
    v21_state = (root / "core" / "state_store.py").exists()
    utils_text = (root / "core" / "utils.py").read_text(encoding="utf-8", errors="replace")
    hybrid_present = "def hybrid_similarity" in utils_text
    checks.append({"name": "v21_hardening_modules", "ok": v21_state and hybrid_present,
                   "detail": f"state_store={v21_state} hybrid_similarity={hybrid_present}"})

    # v2.2.1: the six fixes must be present in source (self-healing gate).
    trace_text = (root / "core" / "trace.py").read_text(encoding="utf-8", errors="replace")
    contract_text = (root / "core" / "contract.py").read_text(encoding="utf-8", errors="replace")
    quota_text = (root / "core" / "quota.py").read_text(encoding="utf-8", errors="replace")
    executor_text = (root / "core" / "executor.py").read_text(encoding="utf-8", errors="replace")
    comparer_text = (root / "core" / "comparer.py").read_text(encoding="utf-8", errors="replace")
    fix_markers = {
        "trace_dedup": "seen.add" in trace_text and "(self._run_id, e.seq)" in trace_text,
        "contract_frontmatter": "spec.excludes" in contract_text and "spec.resources" in contract_text,
        "os_file_lock": "msvcrt" in quota_text or "fcntl" in (root / "core" / "state_store.py").read_text(encoding="utf-8", errors="replace"),
        "atomic_update": "self._store.update" in quota_text,
        "digest_resume": "digest_matches" in executor_text,
        "cooperative_cancel": "class CancellationToken" in quota_text,
        "precompute_compare": "_precompute" in comparer_text,
    }
    checks.append({"name": "v221_fix_markers", "ok": all(fix_markers.values()),
                   "detail": ", ".join(f"{k}={'Y' if v else 'N'}" for k, v in fix_markers.items())})

    # v2.3.0: three-phase hardening markers (refactor / robustness / tests).
    utils_text2 = (root / "core" / "utils.py").read_text(encoding="utf-8", errors="replace")
    loader_text = (root / "core" / "loader.py").read_text(encoding="utf-8", errors="replace")
    v23_markers = {
        "finite_float": "def finite_float" in utils_text2 and "math.isfinite" in utils_text2,
        "read_json_tolerant": "except (OSError, ValueError, UnicodeError)" in utils_text2,
        "quota_amount_guard": "_validate_amounts" in quota_text and "math.isfinite(value)" in quota_text,
        "path_type_filter": "isinstance(p, str)" in loader_text,
        "hardening_tests": (root / "tests" / "test_v23_hardening.py").exists(),
    }
    checks.append({"name": "v230_hardening_markers", "ok": all(v23_markers.values()),
                   "detail": ", ".join(f"{k}={'Y' if v else 'N'}" for k, v in v23_markers.items())})

    # v2.3.1: gap-fix markers (rollback ownership / config finite / dup names / fd).
    config_text2 = (root / "core" / "config.py").read_text(encoding="utf-8", errors="replace")
    release_text = (root / "core" / "release.py").read_text(encoding="utf-8", errors="replace")
    state_text2 = (root / "core" / "state_store.py").read_text(encoding="utf-8", errors="replace")
    v231_markers = {
        "finite_number": "def _finite_number" in config_text2 and "math.isfinite(number)" in config_text2,
        "rollback_ownership": "target_existed_before" in release_text and "created_target" in release_text,
        "dup_name_guard": "seen_names" in loader_text,
        "lock_fd_safety": "os.fstat(fd).st_size" in state_text2 and "seed the lock byte INSIDE" in state_text2,
        "gap_tests": (root / "tests" / "test_v231_gaps.py").exists(),
    }
    checks.append({"name": "v231_gap_markers", "ok": all(v231_markers.values()),
                   "detail": ", ".join(f"{k}={'Y' if v else 'N'}" for k, v in v231_markers.items())})

    # v2.4: cross-library augmentation markers (family fusion / evidence gate /
    # sparse score / retry budget). Each marker is a wiring check, not a comment.
    fuser_text = (root / "core" / "fuser.py").read_text(encoding="utf-8", errors="replace")
    gate_text = (root / "core" / "gate.py").read_text(encoding="utf-8", errors="replace") if (root / "core" / "gate.py").exists() else ""
    types_text = (root / "core" / "types.py").read_text(encoding="utf-8", errors="replace")
    pipeline_text = (root / "core" / "pipeline.py").read_text(encoding="utf-8", errors="replace")
    v24_markers = {
        "family_fusion": "redundancy_groups" in fuser_text and "absorbed" in fuser_text,
        "evidence_executor": "classify_output(" in executor_text and "if ok:" in executor_text,
        "gate_module": "def evaluate(" in gate_text and "class GateState" in types_text,
        "gate_wired": "evaluate_gate(" in pipeline_text and "blocks_promotion(" in pipeline_text,
        "sparse_channel": "def sparse_similarity" in utils_text2 and "weight_sparse" in utils_text2,
        "retry_budget": "def backoff_delay" in utils_text2 and "retry.attempts" in executor_text,
        "v24_tests": (root / "tests" / "test_v24_augment.py").exists(),
    }
    checks.append({"name": "v24_augment_markers", "ok": all(v24_markers.values()),
                   "detail": ", ".join(f"{k}={'Y' if v else 'N'}" for k, v in v24_markers.items())})

    tests_ok = len(list((root / "tests").glob("test_*.py"))) >= 1 if (root / "tests").is_dir() else False
    checks.append({"name": "tests_present", "ok": tests_ok, "detail": "yes" if tests_ok else "no"})

    failed = sum(1 for c in checks if not c["ok"])
    return {"failed": failed, "checks": checks, "version": __version__}


def preflight(root: Path) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    cfg = root / "config.yaml"
    ok = cfg.exists() and "release:" in cfg.read_text(encoding="utf-8")
    checks.append({"name": "release_policy_declared", "ok": ok, "detail": "release policy present" if ok else "missing"})
    safety_ok = False
    if cfg.exists():
        t = cfg.read_text(encoding="utf-8")
        safety_ok = "auto_trigger_threshold" in t
    checks.append({"name": "auto_trigger_declared", "ok": safety_ok, "detail": "yes" if safety_ok else "no"})
    # v2.0: four mandatory constraints must be declared in config
    if cfg.exists():
        t = cfg.read_text(encoding="utf-8")
        constraints = {
            "contract:": "unified contract",
            "mutex_enabled": "mutex interception",
            "circuit_threshold": "circuit breaker",
            "quota:": "resource quota",
            "trace:": "full-link tracing",
        }
        for token, label in constraints.items():
            declared = token in t
            checks.append({"name": f"constraint_{label.replace(' ', '_')}", "ok": declared,
                           "detail": "declared" if declared else "missing"})
        v21_tokens = {
            "semantic:": "hybrid_semantic_similarity",
            "timeout_strict": "hard_timeout",
            "state_file": "shared_runtime_state",
            "strict:": "strict_contract_validation",
        }
        for token, label in v21_tokens.items():
            declared = token in t
            checks.append({"name": f"v21_{label}", "ok": declared,
                           "detail": "declared" if declared else "missing"})
        v24_tokens = {
            "fuse:": "family_group_merge",
            "gate:": "evidence_gate",
            "retry:": "step_retry_budget",
            "weight_sparse": "sparse_similarity_channel",
        }
        for token, label in v24_tokens.items():
            declared = token in t
            checks.append({"name": f"v24_{label}", "ok": declared,
                           "detail": "declared" if declared else "missing"})
    return {"failed": sum(1 for c in checks if not c["ok"]), "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=str(PY))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--doctor", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    report = check(root)
    all_checks: List[Dict[str, Any]] = list(report["checks"])
    failed_total = int(report["failed"])
    if args.doctor or args.preflight:
        pre = preflight(root)
        all_checks += list(pre["checks"])
        failed_total += int(pre["failed"])
    if args.json:
        report["checks"] = all_checks
        report["failed"] = failed_total
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"longer-skill-fusion-engine selfcheck v{report['version']}")
        for item in all_checks:
            print(f"  [{'OK  ' if item['ok'] else 'FAIL'}] {item['name']}: {item['detail']}")
        print(f"failed={failed_total}")
    return 1 if failed_total else 0


if __name__ == "__main__":
    raise SystemExit(main())
