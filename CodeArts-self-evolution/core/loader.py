"""LOAD stage: read-only skill discovery + normalized profile extraction.

No skill code is executed. A registry tracks loaded paths (idempotent) so the
RELEASE stage can prove everything was dropped.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Config
from .types import SkillSpec
from .utils import dedup, finite_float, tokens

_VERSION_RE = re.compile(r"^version:\s*[\"']?([\w.]+)", re.MULTILINE)
_TRIGGER_RE = re.compile(r"触发词[:：]\s*([^\n。]+)")


def _split_inline_list(value: str) -> List[str]:
    """Parse `a, b, c` / `[a, b]` / YAML block list items into clean strings."""
    value = value.strip()
    if value.startswith("[") and value.endswith("]"):
        value = value[1:-1]
    return [x.strip().strip("\"'") for x in re.split(r"[,，]", value) if x.strip()]


def _parse_frontmatter(text: str) -> Tuple[List[str], Dict[str, float]]:
    """Read contract declarations from the leading `---` YAML block (no exec).

    Supports both inline and indented forms, deliberately small:
        excludes: [alpha, beta]        resources: {cpu: 2, handles: 8}
        excludes:                      resources:
          - alpha                        cpu: 2
          - beta                         handles: 8
    Unknown keys are ignored. Malformed numeric values are dropped, never raise.
    """
    excludes: List[str] = []
    resources: Dict[str, float] = {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return excludes, resources
    mode = ""  # "", "excludes", "resources"
    for idx, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indented = bool(line[:1].isspace())
        stripped = line.strip()
        if not indented and ":" in stripped:
            key, _, value = stripped.partition(":")
            key = key.strip().lower()
            value = value.strip()
            if key == "excludes":
                mode = "excludes"
                if value:
                    excludes.extend(_split_inline_list(value))
                continue
            if key == "resources":
                mode = "resources"
                if value:
                    if value.startswith("{") and value.endswith("}"):
                        for pair in _split_inline_list(value[1:-1]):
                            if ":" in pair:
                                k, _, v = pair.partition(":")
                                number = finite_float(v.strip(), -1.0, minimum=0.0)
                                if number >= 0:
                                    resources[k.strip()] = number
                continue
            mode = ""
            continue
        if mode == "excludes" and stripped.startswith("-"):
            item = stripped.lstrip("- ").strip().strip("\"'")
            if item:
                excludes.append(item)
        elif mode == "resources" and ":" in stripped:
            k, _, v = stripped.partition(":")
            number = finite_float(v.strip(), -1.0, minimum=0.0)
            if number >= 0:
                resources[k.strip()] = number
    return dedup(excludes), resources


class SkillRegistry:
    """Tracks loaded skills within a run; supports full release."""

    def __init__(self) -> None:
        self._loaded: Dict[str, SkillSpec] = {}

    def put(self, spec: SkillSpec) -> None:
        self._loaded[spec.path] = spec

    def get(self, path: str) -> Optional[SkillSpec]:
        return self._loaded.get(path)

    def values(self) -> List[SkillSpec]:
        return list(self._loaded.values())

    def count(self) -> int:
        return len(self._loaded)

    def clear(self) -> int:
        """Drop all loaded specs; returns count released (idempotent)."""
        n = len(self._loaded)
        self._loaded.clear()
        return n


def parse_skill_md(path: Path) -> SkillSpec:
    """Parse a SKILL.md into a SkillSpec without executing anything."""
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    version_match = _VERSION_RE.search(text)
    version = version_match.group(1) if version_match else ""
    trigger_match = _TRIGGER_RE.search(text)
    triggers = [t.strip() for t in re.split(r"[,，、/]", trigger_match.group(1)) if t.strip()] if trigger_match else []
    # summary: first non-empty line after frontmatter close or first heading
    lines = text.splitlines()
    summary = ""
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("---") and not stripped.startswith("#") and not stripped.startswith("name:"):
            summary = stripped[:200]
            break
    # capability terms: prefer the first column of markdown tables (real capability
    # labels), fall back to heading words. Avoid skill name / description noise so
    # Jaccard reflects genuine overlap.
    header_words = {"能力", "说明", "模块", "capability", "module", "description", "name", "技能", "指标"}
    cap_terms: set = set()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and not set(stripped) <= set("|-: "):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if cells and cells[0] and cells[0].lower() not in header_words and not set(cells[0]) <= set("-: "):
                cap_terms.add(cells[0].lower())
    if not cap_terms:
        for line in lines:
            if line.startswith("#"):
                cap_terms.update(t for t in tokens(line.lstrip("# ")) if len(t) >= 2)
    caps = frozenset(cap_terms)
    excludes, resources = _parse_frontmatter(text)
    return SkillSpec(
        name=path.parent.name if path.name == "SKILL.md" else path.stem,
        path=str(path),
        version=version,
        summary=summary,
        capabilities=caps,
        triggers=triggers,
        exists=path.exists(),
        lines=len(lines),
        excludes=excludes,
        resources=resources,
    )


def load_paths(
    raw_paths: List[str],
    registry: SkillRegistry,
    config: Optional[Config] = None,
) -> List[SkillSpec]:
    """Resolve each path to a SKILL.md, parse, and register. Deduped, order-preserving."""
    specs: List[SkillSpec] = []
    seen_paths: set = set()
    seen_names: set = set()
    # v2.3 hardening: callers may pass CLI/JSON input with non-string entries.
    # Coerce only real strings; skip anything else instead of crashing on
    # .strip() (an int/None here used to raise AttributeError).
    if not isinstance(raw_paths, (list, tuple)):
        return specs
    cleaned = [p.strip() for p in raw_paths if isinstance(p, str) and p and p.strip()]
    for raw in dedup(cleaned):
        candidate = Path(raw).expanduser()
        skill_md = candidate if candidate.name == "SKILL.md" else candidate / "SKILL.md"
        spec = parse_skill_md(skill_md)
        path_key = str(skill_md.resolve()) if skill_md.exists() else str(skill_md)
        if path_key in seen_paths:
            continue
        # v2.3.1: comparer/fuser key everything by `spec.name`. Two distinct
        # paths sharing a name produce a self-comparison ("dup vs dup") and a
        # collapsed ranking (2 skills -> 1). Keep the first and skip later
        # duplicates so the fused plan stays coherent.
        if spec.name in seen_names:
            continue
        seen_paths.add(path_key)
        seen_names.add(spec.name)
        registry.put(spec)
        specs.append(spec)
    return specs


def should_auto_trigger(paths: List[str], config: Config) -> bool:
    """The 'auto' rule: >= threshold distinct skills requested => run fusion flow."""
    distinct = len(dedup([p.strip() for p in paths if isinstance(p, str) and p.strip()]))
    return distinct >= max(1, int(finite_float(config.get("auto_trigger_threshold", 2), 2.0)))
