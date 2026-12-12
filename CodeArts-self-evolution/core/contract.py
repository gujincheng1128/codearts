"""Unified skill contract (v2.0): validate inputs/outputs/tags/resources/excludes.

Mutex interception: if skill A declares B in `excludes` (or vice versa), the two
cannot be co-loaded in one fused run. Detection is symmetric and order-free.
"""

from __future__ import annotations

from typing import Dict, List

from .config import Config
from .types import ContractCheck, SkillContract, SkillSpec
from .utils import dedup


def contract_from_spec(spec: SkillSpec) -> SkillContract:
    """Derive a best-effort contract from a parsed SKILL.md (no execution).

    v2.2.1: `excludes` / `resources` come from the SKILL.md frontmatter, so
    mutex interception and quota reservation now work on the automatic path
    instead of only when a caller hand-builds a SkillContract. Legacy specs
    (no declarations) still yield empty lists/dicts and stay valid.
    """
    excludes = [name for name in dedup(spec.excludes) if name and name != spec.name]
    resources = {
        str(k): float(v)
        for k, v in dict(spec.resources).items()
        if isinstance(v, (int, float)) and float(v) >= 0
    }
    return SkillContract(
        name=spec.name,
        tags=sorted(spec.capabilities),
        resources=resources,
        excludes=excludes,
        version=spec.version,
    )


def validate(contracts: List[SkillContract], config: Config) -> ContractCheck:
    """Check required fields / strict shapes and scan symmetric mutex conflicts."""
    if not config.get("contract.enforce", True):
        return ContractCheck(ok=True)
    required = [str(f) for f in config.get("contract.required_fields", [])]
    strict = bool(config.get("contract.strict", False))
    missing: Dict[str, List[str]] = {}
    invalid: Dict[str, List[str]] = {}
    for c in contracts:
        # Legacy mode: only flag truly absent attributes (dataclass always has them).
        absent = [f for f in required if not hasattr(c, f)]
        if absent:
            missing[c.name] = absent
        if not strict:
            continue
        problems: List[str] = []
        if not getattr(c, "name", ""):
            problems.append("name:empty")
        for field in ("inputs", "outputs", "tags", "excludes"):
            value = getattr(c, field, None)
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                problems.append(f"{field}:expected list[str]")
            elif field in required and not value:
                problems.append(f"{field}:empty")
        resources = getattr(c, "resources", None)
        if not isinstance(resources, dict) or not all(
            isinstance(k, str) and isinstance(v, (int, float)) and float(v) >= 0
            for k, v in (resources.items() if isinstance(resources, dict) else [])
        ):
            problems.append("resources:expected dict[str,>=0]")
        elif field_in(required, "resources") and not resources:
            problems.append("resources:empty")
        if problems:
            invalid[c.name] = problems

    mutex_conflicts: List[List[str]] = []
    if config.get("contract.mutex_enabled", True):
        names = {c.name for c in contracts}
        seen: set = set()
        for c in contracts:
            for other in c.excludes:
                if other not in names or other == c.name:
                    continue
                pair = tuple(sorted((c.name, other)))
                # symmetric: either direction declared counts
                if pair not in seen and (
                    other in c.excludes
                    or any(x.name == other and c.name in x.excludes for x in contracts)
                ):
                    seen.add(pair)
                    mutex_conflicts.append(list(pair))
    ok = not missing and not invalid and not mutex_conflicts
    return ContractCheck(
        ok=ok,
        missing=missing,
        mutex_conflicts=mutex_conflicts,
        invalid=invalid,
    )


def field_in(required: List[str], name: str) -> bool:
    return name in required


def resolve_mutex(
    contracts: List[SkillContract],
    ranked: List[str],
    config: Config,
) -> tuple[List[str], List[str]]:
    """v2.1: intercept mutex pairs by dropping the lower-ranked skill.

    Returns `(kept_ranking, dropped)`. With fallback disabled the caller should
    block instead of calling this helper.
    """
    if not config.get("contract.mutex_enabled", True):
        return list(ranked), []
    check = validate(contracts, config)
    dropped: set = set()
    for pair in check.mutex_conflicts:
        keep = next((name for name in ranked if name in pair), pair[0])
        dropped.update(name for name in pair if name != keep)
    kept = [name for name in ranked if name not in dropped]
    return kept, sorted(dropped)


def register_contracts(
    specs: List[SkillSpec],
    registry: Dict[str, SkillContract],
    config: Config,
) -> List[SkillContract]:
    """Build contracts from specs and register them (upsert, idempotent)."""
    out: List[SkillContract] = []
    for spec in specs:
        contract = contract_from_spec(spec)
        registry[contract.name] = contract
        out.append(contract)
    return out


def check_pair_mutex(a: SkillContract, b: SkillContract) -> bool:
    """True when the two skills are mutually exclusive."""
    return b.name in a.excludes or a.name in b.excludes


def all_tags(contracts: List[SkillContract]) -> List[str]:
    tags: List[str] = []
    for c in contracts:
        tags.extend(c.tags)
    return dedup(tags)
