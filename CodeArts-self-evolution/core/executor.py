"""EXECUTE stage: run the single fused plan via an injected runner; resumable."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from .config import Config
from .types import FusionPlan, StepResult
from .utils import atomic_write_json, backoff_delay, classify_output, finite_float, read_json

Runner = Callable[[str], str]  # step detail -> output; host injects, core never shells out


def execute_plan(
    plan: FusionPlan,
    runner: Runner,
    workspace: Path,
    config: Config,
    resume: bool = True,
    sleep: Callable[[float], None] = time.sleep,
) -> List[StepResult]:
    """Execute steps in order; persist progress for resume.

    v2.4: a step is only trusted when its output looks like evidence. The runner
    hands back a bare string, so previously *any* return value -- including the
    pipeline's own "TIMEOUT: degraded" notice or a traceback -- was written into
    the `done` map and reported as success. A resume then skipped exactly the
    steps that had failed, which turns checkpointing into silent data loss.

    Now: output is classified (`ok` / `empty` / `timeout` / `error` / `failed`),
    transient kinds are retried with exponential backoff, and only verified steps
    are checkpointed. `retry.attempts` defaults to 1, so the number of runner
    calls for a healthy plan is unchanged.
    """
    state_path = workspace / "fusion_state.json"
    saved: Dict[str, object] = read_json(state_path, {"done": {}}) or {"done": {}}
    saved_digest = saved.get("plan_digest", "")
    # A legacy state file has no digest: only trust it when the current plan
    # also has no digest; otherwise reset to avoid replaying stale markers.
    digest_matches = saved_digest == plan.digest
    raw_done = saved.get("done", {})
    done: Dict[str, object] = (
        dict(raw_done) if (resume and digest_matches and isinstance(raw_done, dict)) else {}
    )

    attempts = max(1, int(finite_float(config.get("retry.attempts", 1), 1.0, minimum=1.0)))
    base = finite_float(config.get("retry.base", 0.5), 0.5, minimum=0.0)
    cap = finite_float(config.get("retry.cap", 30.0), 30.0, minimum=0.0)
    retry_on: Sequence[str] = config.get("retry.on", ("timeout", "error")) or ("timeout", "error")
    retryable = {str(kind).lower() for kind in retry_on}

    results: List[StepResult] = []
    for step in plan.steps:
        key = str(step.order)
        if resume and digest_matches and key in done:
            results.append(
                StepResult(
                    order=step.order,
                    ok=True,
                    output=str(done[key]),
                    kind="ok",
                    reason="resumed from checkpoint",
                    attempts=1,
                )
            )
            continue

        used = 0
        output = ""
        kind, reason = "error", "step never ran"
        while used < attempts:
            used += 1
            try:
                output = runner(step.detail)
            except Exception as exc:  # noqa: BLE001 - recorded, then re-raised below
                output, kind, reason = f"{type(exc).__name__}: {exc}", "error", str(exc)
                if used >= attempts:
                    raise
                sleep(backoff_delay(used + 1, base, cap))
                continue
            kind, reason = classify_output(output)
            if kind not in retryable or used >= attempts:
                break
            sleep(backoff_delay(used + 1, base, cap))

        ok = kind == "ok"
        results.append(
            StepResult(order=step.order, ok=ok, output=output, kind=kind, reason=reason, attempts=used)
        )
        if ok:
            # Only verified work becomes a checkpoint; a failed step must re-run.
            done[key] = output
            atomic_write_json(state_path, {"plan_digest": plan.digest, "done": done})
    return results


def failed_steps(results: List[StepResult]) -> List[StepResult]:
    """Steps that did not produce trustworthy evidence."""
    return [r for r in results if not r.ok]
