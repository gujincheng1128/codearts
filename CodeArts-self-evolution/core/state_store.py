"""v2.2.1 cross-worker state: real OS file lock + in-lock read-modify-write.

Quota reservations and circuit-breaker state must be visible to more than one
process. The v2.1 implementation used a hand-rolled O_CREAT|O_EXCL `.lock` file
that (a) could be left stale by a crashed worker and (b) failed open after a
timeout, so two workers could both pass the quota check and overwrite each
other — the "cross worker shared" claim was only best-effort.

v2.2.1 replaces it with an advisory OS lock held for the whole critical section:
  * Windows: msvcrt.locking (LK_LOCK / LK_UNLCK) on byte 0
  * POSIX:   fcntl.flock (LOCK_EX / LOCK_UN)
The lock file is created once and left in place (no unlink race). A timeout now
raises StateError (fail-closed) instead of silently writing unlocked. `update()`
performs load->mutate->save entirely under the lock, so callers get a genuine
atomic compare-and-set. Pure stdlib, no shell out.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Optional

from .types import EngineError
from .utils import atomic_write_json, read_json

try:  # platform binding, chosen once at import
    import msvcrt  # type: ignore[import-not-found]

    _WINDOWS = True
except ImportError:  # pragma: no cover - non-Windows CI
    msvcrt = None  # type: ignore[assignment]
    _WINDOWS = False
    import fcntl  # type: ignore[import-not-found]


class StateError(EngineError):
    """Raised when the shared-state lock cannot be acquired in time."""


class StateStore:
    """Tiny JSON-backed state holder shared by engine components (atomic)."""

    def __init__(self, path: Path | str, lock_timeout_seconds: float = 2.0) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Dedicated lock file: stable path, never unlinked (avoids the
        # unlink/recreate race of the old O_EXCL approach).
        self._lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self._timeout = max(0.0, float(lock_timeout_seconds))

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Hold an exclusive OS lock until the context exits; fail-closed."""
        fd = os.open(str(self._lock_path), os.O_CREAT | os.O_RDWR, 0o644)
        acquired = False
        deadline = time.monotonic() + self._timeout
        try:
            # v2.3.1: seed the lock byte INSIDE try/finally. Previously fstat /
            # write sat before the try, so a failure here leaked `fd` forever.
            if _WINDOWS and os.fstat(fd).st_size == 0:
                # msvcrt.locking needs at least one byte; keep it non-empty
                # (never unlinked) so byte 0 is always lockable.
                os.write(fd, b"\x00")
                os.lseek(fd, 0, os.SEEK_SET)
            while not acquired:
                try:
                    if _WINDOWS:
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:  # pragma: no cover - POSIX only
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # type: ignore[attr-defined]
                    acquired = True
                except OSError:
                    if time.monotonic() >= deadline:
                        raise StateError(
                            f"shared-state lock timeout after {self._timeout:g}s: {self._lock_path}"
                        ) from None
                    time.sleep(0.01)
            yield None
        finally:
            if acquired:
                try:
                    if _WINDOWS:
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:  # pragma: no cover - POSIX only
                        fcntl.flock(fd, fcntl.LOCK_UN)  # type: ignore[attr-defined]
                except OSError:
                    pass  # best-effort unlock; OS releases fd on close anyway
            os.close(fd)

    def load(self, default: Any = None) -> Any:
        value = read_json(self.path, default)
        return value if isinstance(value, dict) else (default if default is not None else {})

    def save(self, payload: Dict[str, Any]) -> None:
        with self.locked():
            atomic_write_json(self.path, payload)

    def update(
        self,
        mutate: Callable[[Dict[str, Any]], Any],
        default: Any = None,
    ) -> Any:
        """Atomic read-modify-write: `mutate(data)` runs inside the OS lock.

        The whole load -> mutate -> save sequence is serialized across
        processes, so quota check+tally+persist cannot interleave.
        """
        with self.locked():
            data = self.load(default)
            if not isinstance(data, dict):
                data = {}
            result = mutate(data)
            atomic_write_json(self.path, data)
            return result
