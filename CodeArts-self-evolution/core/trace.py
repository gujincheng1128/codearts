"""Full-link tracing (v2.0): every layer/stage emits an immutable event.

Events are kept in-memory (bounded) and can be flushed to JSONL for audit.
No secrets: details are sanitized via utils.sanitize before storing.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import Config
from .types import TraceEvent, now
from .utils import atomic_write_json, content_hash, sanitize


class Tracer:
    """Append-only, bounded event log with a stable run_id."""

    def __init__(self, config: Config, run_id: str = "") -> None:
        self._enabled = bool(config.get("trace.enabled", True))
        self._max = int(config.get("trace.max_events", 500))
        self._events: List[TraceEvent] = []
        self._seq = 0
        # v2.1: a stable per-process run id makes appended JSONL auditable.
        self._run_id = run_id or content_hash(f"{time.time_ns()}:{os.getpid()}")[:12]
        self._lock = threading.RLock()

    @property
    def run_id(self) -> str:
        return self._run_id

    def emit(self, layer: str, stage: str, ok: bool, detail: str = "") -> TraceEvent:
        with self._lock:
            self._seq += 1
            event = TraceEvent(
                seq=self._seq,
                layer=layer,
                stage=stage,
                ok=bool(ok),
                detail=sanitize(str(detail)),
                ts=now().isoformat(),
                run_id=self._run_id,
            )
            if self._enabled:
                self._events.append(event)
                if len(self._events) > self._max:
                    self._events.pop(0)
            return event

    def events(self) -> List[TraceEvent]:
        with self._lock:
            return list(self._events)

    def summary(self) -> Dict[str, Any]:
        with self._lock:
            total = len(self._events)
            failed = sum(1 for e in self._events if not e.ok)
            return {"total": total, "failed": failed, "run_id": self._run_id}

    def flush_jsonl(self, path: Path) -> int:
        """Append only events not already persisted (dedupe by run_id+seq).

        v2.2.1 fix: the previous version appended the *cumulative* event list
        on every call. Because `Engine` calls `persist_trace()` after each
        layer, one run wrote the same events 2-4x (16 unique -> 42 rows),
        inflating audit counts and scrambling the timeline.

        Now existing rows are indexed by (run_id, seq) and only unseen events
        are appended, making repeated flushes idempotent — even across Engine
        instances that deliberately share a run_id. Returns newly written count.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        events = self.events()
        if not events:
            return 0
        seen: set = set()
        if path.exists():
            try:
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.strip():
                        continue
                    try:
                        row = json.loads(line)
                    except (ValueError, TypeError):
                        continue  # skip corrupt/torn lines, never fail the flush
                    seen.add((str(row.get("run_id", "")), row.get("seq")))
            except OSError:
                seen = set()  # unreadable file -> fall back to append-all-once
        pending = [e for e in events if (self._run_id, e.seq) not in seen]
        if not pending:
            return 0
        with path.open("a", encoding="utf-8") as handle:
            for event in pending:
                handle.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")
        return len(pending)

    def flush_json(self, path: Path) -> None:
        """Write the full trace as one structured report (atomic)."""
        atomic_write_json(
            path,
            {
                "run_id": self._run_id,
                "summary": self.summary(),
                "events": [e.to_dict() for e in self.events()],
            },
        )
