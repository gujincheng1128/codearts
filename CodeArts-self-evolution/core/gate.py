"""Evidence gate: separate "the plan ran" from "the plan is verifiably done".

Before v2.4 the dispatch pipeline set RunState.DONE as soon as EXECUTE returned,
because EXECUTE itself never judged the runner output. This module is the missing
verdict layer: it folds per-step evidence into one of four states, so RELEASE /
promotion can be gated on proof instead of on the absence of an exception.

States
  verified    every step returned usable, non-trivial evidence
  partial     some steps verified, others failed or timed out
  unverified  nothing contradicts the run, but no step carries checkable evidence
  failed      no step produced evidence at all
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .config import Config
from .types import GateState, GateVerdict, StepResult

# Distinct exit codes so a caller (CI, scripts, the CLI) can branch on the
# difference between "unproven" and "proven wrong".
_EXIT = {
    GateState.VERIFIED: 0,
    GateState.FAILED: 1,
    GateState.PARTIAL: 2,
    GateState.UNVERIFIED: 3,
}


def _requirements(config: Config) -> Dict[str, Any]:
    return {
        "min_chars": int(config.get("gate.min_evidence_chars", 1) or 1),
        # Optional declarative checks: [{"order": 1, "contains": "diff --git"}]
        "evidence": config.get("gate.evidence", []) or [],
        "strict": bool(config.get("gate.strict", False)),
        # A degraded-but-continuing run may still promote when it is honest about
        # the missing steps; keep this opt-in.
        "allow_partial": bool(config.get("gate.allow_partial", True)),
    }


def _missing_markers(rule: Dict[str, Any], result: StepResult) -> bool:
    """True when `rule` targets this step and its required marker is absent."""
    if "order" in rule and int(rule["order"]) != result.order:
        return False
    needle = str(rule.get("contains", ""))
    if not needle:
        return False
    return needle not in (result.output or "")


def evaluate(
    results: List[StepResult],
    config: Optional[Config] = None,
    total_steps: Optional[int] = None,
) -> GateVerdict:
    """Judge executed steps and return a four-state verdict."""
    cfg = config or Config()
    rules = _requirements(cfg)
    total = int(total_steps if total_steps is not None else len(results))
    if not results:
        return GateVerdict(
            state=GateState.UNVERIFIED,
            total=total,
            verified=0,
            exit_code=_EXIT[GateState.UNVERIFIED],
            reasons=["no step results to gate"],
            strict=rules["strict"],
        )

    reasons: List[str] = []
    verified = 0
    for res in results:
        if not res.ok:
            reasons.append(f"step {res.order}: {res.kind or 'failed'} - {res.reason or 'no reason'}")
            continue
        body = (res.output or "").strip()
        if len(body) < rules["min_chars"]:
            reasons.append(f"step {res.order}: evidence thinner than {rules['min_chars']} chars")
            continue
        rules_for_step = [
            rule
            for rule in rules["evidence"]
            if isinstance(rule, dict) and rule.get("optional") is not True
        ]
        absent = [rule for rule in rules_for_step if _missing_markers(rule, res)]
        if absent:
            reasons.append(
                f"step {res.order}: missing evidence "
                + ", ".join(str(r.get("contains", "?")) for r in absent[:3])
            )
            continue
        verified += 1

    if verified == 0:
        state = GateState.FAILED if all(not r.ok for r in results) else GateState.UNVERIFIED
    elif verified == len(results) and verified == total:
        state = GateState.VERIFIED
    else:
        state = GateState.PARTIAL

    return GateVerdict(
        state=state,
        total=total,
        verified=verified,
        exit_code=_EXIT[state],
        reasons=reasons,
        strict=rules["strict"],
    )


def blocks_promotion(verdict: GateVerdict, config: Optional[Config] = None) -> bool:
    """True when a run must not be promoted/released as complete."""
    cfg = config or Config()
    if not bool(cfg.get("gate.enabled", True)):
        return False
    if verdict.state is GateState.VERIFIED:
        return False
    if not verdict.strict:
        return False
    if verdict.state is GateState.PARTIAL and bool(cfg.get("gate.allow_partial", True)):
        return False
    return True
