"""Resource quota + timeout circuit breaker + degradation fallback (v2.0/v2.2.1).

All state is instance-local (no module globals). Acquire/release is idempotent
by rid. Circuit breaker: CLOSED -> (N consecutive fails) -> OPEN -> (cooldown)
-> HALF_OPEN.

v2.2.1: when a `StateStore` is supplied, every mutation runs inside the store's
OS lock via `update()` — the check, tally and persist happen in one critical
section, so two workers can no longer both pass a quota check and overwrite
each other. Reads refresh from the shared file to observe other workers.
"""

from __future__ import annotations

import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, TypeVar

from .config import Config
from .state_store import StateStore
from .types import CircuitOpenError, QuotaError, QuotaReservation
from .utils import content_hash, finite_float

T = TypeVar("T")


def _res_from_row(rid: str, row: Dict[str, Any]) -> QuotaReservation:
    resources = row.get("resources", {}) if isinstance(row, dict) else {}
    return QuotaReservation(
        owner=str(row.get("owner", "")) if isinstance(row, dict) else "",
        resources={str(k): finite_float(v, 0.0, minimum=0.0) for k, v in resources.items()},
        rid=rid,
    )


class ResourceLedger:
    """Tracks reserved resources against configured limits; cross-process safe.

    With `state_path`, usage and live reservations persist and are mutated
    atomically so every worker observes the same accounting.
    """

    def __init__(self, config: Config, state_path: Path | str | None = None) -> None:
        self._limits: Dict[str, float] = {
            str(k): finite_float(v, 0.0, minimum=0.0)
            for k, v in dict(config.get("quota.limits", {})).items()
        }
        self._enabled = bool(config.get("quota.enabled", True))
        self._used: Dict[str, float] = {k: 0.0 for k in self._limits}
        self._res: Dict[str, QuotaReservation] = {}
        self._lock = threading.RLock()
        self._store = StateStore(state_path) if state_path is not None else None
        if self._store is not None:
            self._restore()

    # --------------------------------------------------------------- persistence
    def _restore(self) -> None:
        """Refresh in-memory mirror from the shared file (call under lock/store)."""
        if self._store is not None:
            self._sync_from(self._store.load({}))

    def _sync_from(self, data: Dict[str, Any]) -> None:
        """Rebuild the in-memory mirror from one shared-state snapshot.

        Single source of truth for both `_restore()` and the in-lock `update()`
        path, so usage/reservation parsing cannot drift between them.
        Non-finite or negative stored values degrade to 0 rather than poisoning
        the ledger (defensive against corrupt state written by older workers).
        """
        usage = data.get("usage", {}) if isinstance(data, dict) else {}
        self._used = {k: 0.0 for k in self._limits}
        if isinstance(usage, dict):
            for key, value in usage.items():
                if key in self._used:
                    self._used[str(key)] = finite_float(value, 0.0, minimum=0.0)
        reservations = data.get("reservations", {}) if isinstance(data, dict) else {}
        self._res = {}
        if isinstance(reservations, dict):
            for rid, row in reservations.items():
                if isinstance(row, dict) and isinstance(row.get("resources"), dict):
                    self._res[str(rid)] = _res_from_row(str(rid), row)

    # ---------------------------------------------------------------------- API
    def acquire(self, owner: str, resources: Dict[str, float]) -> QuotaReservation:
        """Reserve atomically; raise QuotaError if any limit would be exceeded."""
        rid = content_hash(f"{owner}:{time.time_ns()}")
        amounts = self._validate_amounts(resources)  # always finite + non-negative
        res = QuotaReservation(owner=owner, resources=dict(amounts), rid=rid)

        if self._store is None:
            with self._lock:
                self._check_limits(amounts)
                for key, value in amounts.items():
                    if key in self._used:
                        self._used[key] += value
                self._res[rid] = res
            return res

        def mutate(data: Dict[str, Any]) -> QuotaReservation:
            self._sync_from(data)
            self._check_limits(amounts)  # against cross-process-fresh self._used
            usage = dict(data.get("usage", {}) or {})
            reservations = dict(data.get("reservations", {}) or {})
            for key, value in amounts.items():
                if key in self._limits:
                    usage[key] = finite_float(usage.get(key, 0.0), 0.0, minimum=0.0) + value
            reservations[rid] = res.to_dict()
            data["usage"] = usage
            data["reservations"] = reservations
            self._sync_from(data)
            return res

        return self._store.update(mutate, {})

    @staticmethod
    def _validate_amounts(resources: Dict[str, float]) -> Dict[str, float]:
        """Normalize every requested amount to a finite, non-negative float.

        Runs unconditionally (even when quota is disabled) so a NaN/Inf can
        never reach the accounting path: `float('nan')` fails every limit
        comparison and would otherwise poison `usage` permanently.
        """
        clean: Dict[str, float] = {}
        for key, amount in dict(resources or {}).items():
            try:
                value = float(amount)
            except (TypeError, ValueError, OverflowError):
                raise QuotaError(f"invalid resource amount: {key}={amount!r}") from None
            if not math.isfinite(value):
                raise QuotaError(f"non-finite resource request: {key}={amount!r}")
            if value < 0:
                raise QuotaError(f"negative resource request: {key}={amount}")
            clean[str(key)] = value
        return clean

    def _check_limits(self, amounts: Dict[str, float]) -> None:
        """Enforce configured caps; no-op when quota enforcement is disabled."""
        if not self._enabled:
            return
        for key, value in amounts.items():
            limit = self._limits.get(key)
            if limit is None:
                continue  # untracked dimension -> no cap
            if self._used.get(key, 0.0) + value > limit + 1e-9:
                raise QuotaError(
                    f"quota exceeded: {key} used={self._used.get(key, 0.0):g} "
                    f"req={value:g} limit={limit:g}"
                )

    def release(self, rid: str) -> bool:
        """Release by id; idempotent (False if unknown), cross-process atomic."""
        if self._store is None:
            with self._lock:
                return self._release_local(rid)

        def mutate(data: Dict[str, Any]) -> bool:
            reservations = dict(data.get("reservations", {}) or {})
            row = reservations.pop(rid, None)
            if row is None:
                return False
            usage = dict(data.get("usage", {}) or {})
            for key, amount in (row.get("resources", {}) or {}).items():
                if key in self._limits:
                    usage[key] = max(
                        0.0,
                        finite_float(usage.get(key, 0.0), 0.0, minimum=0.0)
                        - finite_float(amount, 0.0, minimum=0.0),
                    )
            data["usage"] = usage
            data["reservations"] = reservations
            self._sync_from(data)
            return True

        return bool(self._store.update(mutate, {}))

    def _release_local(self, rid: str) -> bool:
        res = self._res.pop(rid, None)
        if res is None:
            return False
        for key, amount in res.resources.items():
            if key in self._used:
                self._used[key] = max(0.0, self._used[key] - finite_float(amount, 0.0, minimum=0.0))
        return True

    def usage(self) -> Dict[str, float]:
        with self._lock:
            if self._store is not None:
                self._restore()
            return dict(self._used)

    def active(self) -> int:
        with self._lock:
            if self._store is not None:
                self._restore()
            return len(self._res)

    def limits(self) -> Dict[str, float]:
        return dict(self._limits)


class CircuitBreaker:
    """Consecutive-failure breaker with timed half-open recovery (atomic)."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

    def __init__(self, config: Config, state_path: Path | str | None = None) -> None:
        self._threshold = max(1, int(finite_float(config.get("guard.circuit_threshold", 3), 3.0)))
        self._cooldown = finite_float(config.get("guard.circuit_cooldown_seconds", 60), 60.0, minimum=0.0)
        self._state = self.CLOSED
        self._fails = 0
        self._opened_at = 0.0
        self._lock = threading.RLock()
        self._store = StateStore(state_path) if state_path is not None else None
        if self._store is not None:
            self._restore()

    def _restore(self) -> None:
        """Refresh from shared state; ignore corrupt/non-finite persisted values."""
        if self._store is None:
            return
        data = self._store.load({})
        if not isinstance(data, dict):
            return
        if data.get("state") in (self.CLOSED, self.OPEN, self.HALF_OPEN):
            self._state = str(data["state"])
        self._fails = max(0, int(finite_float(data.get("consecutive_failures", 0), 0.0, minimum=0.0)))
        self._opened_at = finite_float(data.get("opened_at", 0.0), 0.0, minimum=0.0)

    @staticmethod
    def _sync_from(data: Dict[str, Any], state: str, fails: int, opened_at: float) -> None:
        data["state"] = state
        data["consecutive_failures"] = fails
        data["opened_at"] = opened_at

    def _maybe_half_open(self) -> None:
        if self._state == self.OPEN and time.time() - self._opened_at >= self._cooldown:
            self._state = self.HALF_OPEN

    def _refresh(self) -> None:
        """Single path for 'observe current state': reload (if shared) + age it."""
        if self._store is not None:
            self._restore()
        self._maybe_half_open()

    @property
    def state(self) -> str:
        with self._lock:
            self._refresh()
            return self._state

    def before_call(self) -> None:
        with self._lock:
            self._refresh()
            if self._state == self.OPEN:
                raise CircuitOpenError("circuit OPEN: call blocked (degrade/fallback required)")

    def _write(self, state: str, fails: int, opened_at: float) -> None:
        self._state, self._fails, self._opened_at = state, fails, opened_at
        if self._store is not None:
            self._store.update(lambda d: self._sync_from(d, state, fails, opened_at), {})

    def record_success(self) -> None:
        with self._lock:
            self._write(self.CLOSED, 0, 0.0)

    def record_failure(self) -> str:
        with self._lock:
            if self._store is not None:
                self._restore()
            if self._state == self.HALF_OPEN:
                self._write(self.OPEN, self._fails, time.time())
                return self._state
            fails = self._fails + 1
            state = self.OPEN if fails >= self._threshold else self.CLOSED
            opened_at = time.time() if state == self.OPEN else 0.0
            self._write(state, fails, opened_at)
            return state

    def snapshot(self) -> Dict[str, Any]:
        return {"state": self.state, "consecutive_failures": self._fails}


class TimeoutGuard:
    """Wall-clock timeout watchdog (advisory: cooperative runner needed)."""

    def __init__(self, config: Config) -> None:
        # v2.3.1: a nan timeout silently disabled result(); guard at the sink.
        self._seconds = finite_float(config.get("guard.timeout_seconds", 30), 30.0, minimum=0.0)
        if self._seconds <= 0:
            self._seconds = 30.0

    @property
    def seconds(self) -> float:
        return self._seconds

    def expired(self, started: float) -> bool:
        return (time.monotonic() - started) > self._seconds

    def run_limited(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Caller-side hard timeout via a non-blocking future.

        The worker thread may continue after timeout (Python cannot kill a
        thread safely); the caller never blocks past the budget. Inject a
        cooperative runner for true cancellation of long side effects.
        """
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            future = pool.submit(fn, *args, **kwargs)
            try:
                return future.result(timeout=self._seconds)
            except FutureTimeout:
                future.cancel()
                raise TimeoutError(f"timeout after {self._seconds:g}s") from None
        finally:
            pool.shutdown(wait=False)


class CancellationToken:
    """v2.2.1: cooperative cancellation for long-running injected runners.

    Python cannot safely kill a thread, so `TimeoutGuard.run_limited` can only
    stop waiting on the caller side. A runner that accepts this token can check
    `is_cancelled()` at safe points and return early, achieving real coop
    cancellation without forced thread termination. No side effects, no globals.
    """

    def __init__(self) -> None:
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def is_cancelled(self) -> bool:
        return self._cancelled.is_set()

    def check(self) -> None:
        """Raise TimeoutError if cancellation was requested; call at safe points."""
        if self._cancelled.is_set():
            raise TimeoutError("cancelled by CancellationToken")


def run_cancellable(
    fn: Callable[[str, CancellationToken], str],
    detail: str,
    token: CancellationToken,
) -> str:
    """Adapter: make a token-aware runner usable where a plain Runner is expected.

    Usage::

        token = CancellationToken()
        # inside the worker: token.check() at each safe point
        out = run_cancellable(my_runner, step_detail, token)
        # on timeout / abort: token.cancel()
    """
    return fn(detail, token)


def fallback(target: Any, config: Config, reason: str = "") -> Any:
    """Degradation fallback switch: return the configured target when enabled."""
    if not config.get("guard.fallback_enabled", True):
        raise CircuitOpenError(f"fallback disabled (reason: {reason})")
    return target
