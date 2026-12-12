"""FUSE stage: merge best practices into ONE unified execution plan (no result stitching).

v2.4 rewrite. The v2.x behaviour was "one step per surviving skill": it only
skipped a skill whose capabilities were *all* already claimed, so a set of
near-duplicate skills still produced a near-sequential plan. That is queueing,
not fusing -- and it silently discarded `report.redundancy_groups`, the one
structure COMPARE builds precisely to say "these skills are the same family".

Now:
  1. each redundancy group becomes ONE fusion unit (capabilities unioned, best
     ranked member as the representative);
  2. a unit that adds no new capability produces no step at all;
  3. `absorbed` / `skipped` are recorded so the reduction is auditable instead
     of invisible;
  4. step count == number of fusion units, which is the checkable proof that
     fusing happened.

Set `fuse.group_merge: false` to get the legacy one-skill-one-step plan back.
"""

from __future__ import annotations

from typing import Dict, List, Mapping

from .config import Config
from .types import CompareReport, FusionError, FusionPlan, FusionStep, SkillSpec
from .utils import content_hash, dedup

#: keep step details readable; the full capability set stays on the spec
_MAX_CAPS_SHOWN = 10


def _union_caps(by_name: Mapping[str, SkillSpec], names: List[str]) -> List[str]:
    """Capabilities of a whole fusion unit, as one sorted list."""
    merged: set = set()
    for name in names:
        spec = by_name.get(name)
        if spec is not None:
            merged.update(spec.capabilities)
    return sorted(merged)


def fuse(goal: str, report: CompareReport, config: Config) -> FusionPlan:
    """Produce a single deduplicated plan: redundant families collapse into one
    step each, complementary skills contribute only their unique capabilities.
    """
    ranked: List[str] = list(report.ranked)
    if not ranked:
        raise FusionError("nothing to fuse: no skills loaded")

    by_name = {s.name: s for s in report.specs}
    max_steps = int(config.get("max_steps", 50))
    group_merge = bool(config.get("fuse.group_merge", True))
    rank_pos = {name: i for i, name in enumerate(ranked)}

    claimed: set = set()
    steps: List[FusionStep] = []
    absorbed: List[str] = []
    skipped: List[str] = []
    clusters: List[List[str]] = []

    if group_merge:
        # ---- 1. redundancy groups -> one fusion unit each ----
        unit_of: Dict[str, str] = {}
        for group in report.redundancy_groups or []:
            members = [m for m in group if m in by_name and m not in unit_of]
            if len(members) < 2:
                continue
            members.sort(key=lambda m: rank_pos.get(m, len(ranked)))
            for member in members:
                unit_of[member] = members[0]
            clusters.append(members)
        clusters.sort(key=lambda g: rank_pos.get(g[0], len(ranked)))

        # ---- 2. units first, in coverage order ----
        order = 1
        for members in clusters:
            if order > max_steps:
                break
            unique = [c for c in _union_caps(by_name, members) if c not in claimed]
            if not unique:
                skipped.extend(members)
                continue
            claimed.update(unique)
            steps.append(
                FusionStep(
                    order=order,
                    action="primary-flow" if order == 1 else "fused-augment",
                    source=members[0],
                    detail="fused " + " + ".join(members)
                    + " | capabilities: " + ", ".join(unique[:_MAX_CAPS_SHOWN]),
                )
            )
            absorbed.extend(members[1:])
            order += 1

        # ---- 3. standalone skills (not part of any redundant family) ----
        for name in ranked:
            if order > max_steps:
                break
            if name in unit_of:
                continue
            spec = by_name.get(name)
            if spec is None:
                continue
            unique = sorted(c for c in spec.capabilities if c not in claimed)
            if not unique:
                skipped.append(name)
                continue
            claimed.update(unique)
            steps.append(
                FusionStep(
                    order=order,
                    action="primary-flow" if order == 1 else "augment",
                    source=name,
                    detail="capabilities: " + ", ".join(unique[:_MAX_CAPS_SHOWN]),
                )
            )
            order += 1
    else:
        # legacy path: every skill that adds a capability owns a step
        order = 1
        for name in ranked:
            spec = by_name.get(name)
            if spec is None:
                continue
            unique = sorted(c for c in spec.capabilities if c not in claimed)
            if not unique:
                skipped.append(name)
                continue
            claimed.update(unique)
            steps.append(
                FusionStep(
                    order=order,
                    action="primary-flow" if order == 1 else "augment",
                    source=name,
                    detail="core capabilities: " + ", ".join(unique[:_MAX_CAPS_SHOWN]),
                )
            )
            order += 1
            if order > max_steps:
                break

    raw_digest = goal + "|" + "|".join(f"{s.source}:{s.action}:{s.detail}" for s in steps)
    return FusionPlan(
        goal=goal,
        steps=steps,
        sources=dedup(ranked),
        dedup_saved=max(0, len(ranked) - len(steps)),
        digest=content_hash(raw_digest),
        absorbed=dedup(absorbed),
        skipped=dedup(skipped),
        clusters=clusters,
    )
