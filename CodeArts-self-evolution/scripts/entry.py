"""CLI: auto / fuse / profile / stages / doctor.

Structured JSON on stdout, errors on stderr, exit 0/1/2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import Config, Engine  # noqa: E402


def _paths(raw: List[str]) -> List[str]:
    out: List[str] = []
    for item in raw:
        out.extend(p.strip() for p in item.split(",") if p.strip())
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="longer-skill-fusion-engine")
    parser.add_argument("--workspace", "-w", default=None)
    parser.add_argument("--config", "-c", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    p_fuse = sub.add_parser("fuse", help="load->compare->fuse->execute->release")
    p_fuse.add_argument("paths", nargs="+", help="skill dirs or SKILL.md paths")
    p_fuse.add_argument("--task", default="")
    p_fuse.add_argument("--no-execute", action="store_true")

    p_auto = sub.add_parser("auto", help="auto-trigger fusion when >=N skills")
    p_auto.add_argument("paths", nargs="+")
    p_auto.add_argument("--task", default="")

    p_prof = sub.add_parser("profile", help="build five-step capability profile (capability layer)")
    p_prof.add_argument("paths", nargs="+")

    p_rel = sub.add_parser("release", help="run version-delivery flow (release layer)")
    p_rel.add_argument("source", help="skill source directory")
    p_rel.add_argument("--target", default=None, help="deploy target directory")

    p_sys = sub.add_parser("system", help="run all three layers in one engine")
    p_sys.add_argument("paths", nargs="+")
    p_sys.add_argument("--source", default=None, help="optional release source dir")

    sub.add_parser("layers", help="list three layers")
    sub.add_parser("stages", help="list five dispatch stages")
    sub.add_parser("trace", help="dump full-link trace events")
    sub.add_parser("doctor", help="health report (three layers + constraints)")

    args = parser.parse_args(argv)
    workspace = Path(args.workspace).expanduser().resolve() if args.workspace else ROOT / ".workspace"
    try:
        config = Config.load(Path(args.config)) if args.config else Config()
        engine = Engine(workspace, config)
        result: Any
        if args.command == "fuse":
            result = engine.fuse(args.task or "fuse", _paths(args.paths), do_execute=not args.no_execute).to_dict()
        elif args.command == "auto":
            result = engine.auto(_paths(args.paths), args.task).to_dict()
        elif args.command == "profile":
            result = engine.profile(_paths(args.paths)).to_dict()
        elif args.command == "release":
            from pathlib import Path as _Path

            result = engine.release(
                args.source,
                target=_Path(args.target) if args.target else None,
            ).to_dict()
        elif args.command == "system":
            result = engine.run_system(
                _paths(args.paths),
                source=args.source,
            ).to_dict()
        elif args.command == "layers":
            result = {"layers": engine.layers(), "stages": engine.stages()}
        elif args.command == "stages":
            result = {"stages": engine.stages()}
        elif args.command == "trace":
            trace_file = workspace / "trace.jsonl"
            events: List[Any] = []
            skipped = 0
            if trace_file.exists():
                # v2.3 hardening: a torn/corrupt line must not crash `trace`;
                # skip it and report the count so the audit stays trustworthy.
                for line in trace_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.strip():
                        continue
                    try:
                        events.append(json.loads(line))
                    except (ValueError, TypeError):
                        skipped += 1
            summary = {"total": len(events)}
            if skipped:
                summary["skipped_corrupt"] = skipped
            result = {"source": str(trace_file), "events": events, "summary": summary}
        elif args.command == "doctor":
            result = engine.doctor()
        else:  # pragma: no cover
            parser.error("unknown command")
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        state = result.get("state") if isinstance(result, dict) else None
        return 2 if state in ("blocked", "BLOCKED") else 0
    except Exception as exc:  # noqa: BLE001 - CLI boundary: always emit JSON error
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
