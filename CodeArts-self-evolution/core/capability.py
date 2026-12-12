"""Capability-system builder: LEARN -> INVENTORY -> GAP -> OPTIMIZE -> INTEGRATE.

Turns a loaded skill set into a structured capability framework, so the engine
not only fuses tasks but also consolidates its own technical system.
"""

from __future__ import annotations

from typing import List

from .config import Config
from .types import CapabilityProfile, CompareReport, SkillSpec


def build_profile(report: CompareReport, config: Config) -> CapabilityProfile:
    """Derive the five-step capability profile from skills + comparison."""
    specs: List[SkillSpec] = report.specs
    domains = [str(d) for d in config.get("capability.core_domains", [])]
    all_caps = set()
    for spec in specs:
        all_caps |= set(spec.capabilities)

    # LEARN: capability tokens worth internalizing (top-ranked skills first)
    learn: List[str] = []
    by_name = {s.name: s for s in specs}
    for name in report.ranked:
        ranked_spec = by_name.get(name)
        if ranked_spec:
            learn.extend(sorted(c for c in ranked_spec.capabilities if c not in learn)[:8])

    # INVENTORY: what we already have, as "name@version" with module boundary
    inventory = [f"{s.name}@{s.version or 'x'} ({s.lines}L)" for s in specs]

    # GAP: core domains not covered by any capability token
    gap = [d for d in domains if d not in all_caps and not any(d in c for c in all_caps)]

    # OPTIMIZE: redundancy groups + low-coverage skills to trim
    optimize: List[str] = [f"merge redundant set: {', '.join(g)}" for g in report.redundancy_groups]
    ranked_tail = report.ranked[-2:] if len(report.ranked) > 2 else []
    optimize.extend(f"review low-coverage skill: {n}" for n in ranked_tail)

    # INTEGRATE: cross-domain unified statements
    integrate = [
        f"unified flow across {len(report.ranked)} skills -> {len(report.redundancy_groups)} redundancy groups removed",
        "one execution plan; skills loaded on demand and released at task end",
    ]

    return CapabilityProfile(
        learn=learn[:40],
        inventory=inventory,
        gap=gap,
        optimize=optimize,
        integrate=integrate,
    )
