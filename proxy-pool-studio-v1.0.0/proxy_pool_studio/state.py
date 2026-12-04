"""Shared run state for progress reporting (used by the GUI)."""

from __future__ import annotations

import threading


class RunState:
    """A thread-safe snapshot of where a run is.

    The CLI passes None everywhere; the GUI creates one and polls it.
    """

    # Stages
    IDLE = "idle"
    SCRAPING = "scraping"
    CHECKING = "checking"
    SAVING = "saving"
    DONE = "done"
    ERROR = "error"

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.stage = RunState.IDLE
            self.sources_total = 0
            self.sources_done = 0
            self.found = 0
            self.check_total = 0
            self.checked = 0
            self.working = 0
            self.saved = 0
            self.message = ""

    def set_stage(self, stage: str) -> None:
        with self._lock:
            self.stage = stage

    def set_sources(self, total: int) -> None:
        with self._lock:
            self.sources_total = total

    def source_done(self) -> None:
        with self._lock:
            self.sources_done += 1

    def add_found(self, count: int) -> None:
        with self._lock:
            self.found += count

    def start_checking(self, total: int) -> None:
        with self._lock:
            self.stage = RunState.CHECKING
            self.check_total = total

    def proxy_checked(self, working: bool) -> None:
        with self._lock:
            self.checked += 1
            if working:
                self.working += 1

    def set_check_progress(self, checked: int, working: int) -> None:
        """Overwrite cumulative counters (used by chunked verification)."""
        with self._lock:
            self.checked = checked
            self.working = working

    def finish(self, message: str, ok: bool = True) -> None:
        with self._lock:
            self.stage = RunState.DONE if ok else RunState.ERROR
            self.message = message

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "stage": self.stage,
                "sources_total": self.sources_total,
                "sources_done": self.sources_done,
                "found": self.found,
                "check_total": self.check_total,
                "checked": self.checked,
                "working": self.working,
                "saved": self.saved,
                "message": self.message,
            }
