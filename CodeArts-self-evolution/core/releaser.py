"""DISPATCH layer's RELEASE *stage*: drop loaded skills + temp context, verify zero residue.

Naming note: this module (singular `releaser`) handles per-run resource cleanup
inside the five-stage dispatch pipeline. It is distinct from `release.py`,
which implements the RELEASE *layer* (version delivery: package/normalize/test/
deploy/archive). Same word, different layer — kept as separate modules on purpose.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from .config import Config
from .types import ReleaseError
from .loader import SkillRegistry
from .utils import atomic_write_json


def release(
    registry: SkillRegistry,
    workspace: Path,
    config: Config,
    temp_paths: List[Path] | None = None,
) -> Dict[str, Any]:
    """Release all loaded skill handles and temp context. Idempotent; returns a receipt."""
    n = registry.count()
    cleared = registry.clear()
    moved: List[str] = []
    if config.get("release.archive_temp", True):
        archive = workspace / ".released"
        for tmp in temp_paths or []:
            if tmp.exists():
                target = archive / tmp.name
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp.replace(target)
                moved.append(str(target))
    residue = 0
    if config.get("release.verify_zero_residue", True):
        residue = registry.count()
    if residue:
        raise ReleaseError(f"release incomplete: {residue} skills still loaded")
    receipt = {
        "released": cleared,
        "loaded_before": n,
        "temp_archived": moved,
        "residue": residue,
        "ok": True,
    }
    if config.get("release.clear_context", True):
        atomic_write_json(workspace / "release_receipt.json", receipt)
    return receipt
