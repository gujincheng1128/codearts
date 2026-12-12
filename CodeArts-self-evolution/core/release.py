"""RELEASE *layer* (v2.0): package -> normalize -> test -> deploy -> archive.

Naming note: this is the third closed-loop layer (version delivery). It is NOT
the same as `releaser.py`, which is the final *stage* of the dispatch layer and
drops in-memory handles/temp files. Both are intentionally separate modules.

Injected `test_runner` and `deployer` keep the core side-effect free by default.
Any failing stage marks BLOCKED; a failed deploy triggers rollback of the snapshot.
All actions emit full-link trace events.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .config import Config
from .types import (
    GateState,
    GateVerdict,
    Layer,
    ReleaseResult,
    ReleaseStage,
    ReleaseStepResult,
    RunState,
    RELEASE_ORDER,
)
from .utils import atomic_write_json, content_hash
from .trace import Tracer

TestRunner = Callable[[str], bool]  # scenario -> passed
Deployer = Callable[[Path, Path], bool]  # source, target -> ok


def _stage_names(config: Config) -> List[str]:
    return [str(s) for s in config.get("delivery.stages", [s.value for s in RELEASE_ORDER])]


def run_release(
    source: Path,
    workspace: Path,
    config: Config,
    tracer: Optional[Tracer] = None,
    test_runner: Optional[TestRunner] = None,
    deployer: Optional[Deployer] = None,
    target: Optional[Path] = None,
    gate: Optional[GateVerdict] = None,
) -> ReleaseResult:
    """Execute the version-delivery flow; never shells out; fully injectable.

    v2.4: `gate` carries the dispatch layer's evidence verdict. With
    `delivery.require_gate` on, DEPLOY refuses an unverified run, so "the tests I
    injected passed" cannot stand in for "the work produced evidence".
    """
    version = str(config.get("version", "0"))
    result = ReleaseResult(version=version, state=RunState.RUNNING)
    workspace.mkdir(parents=True, exist_ok=True)
    snapshot_dir = workspace / str(config.get("delivery.snapshot_dir", "snapshots"))
    snapshot = snapshot_dir / f"v{version}_{content_hash(str(source))[:8]}"
    created_snapshot = False
    # v2.3.1: rollback must only delete a target that THIS deployment created.
    # A pre-existing target may hold user data; deleting it on failure is data
    # loss. Snapshot existence before any deploy step decides ownership.
    deploy_to = target or (workspace / "installed")
    target_existed_before = deploy_to.exists()
    created_target = False

    def mark(stage: str, ok: bool, detail: str = "", artifact: str = "") -> None:
        result.stages.append(ReleaseStepResult(stage=stage, ok=ok, detail=detail, artifact=artifact))
        if tracer:
            tracer.emit(Layer.RELEASE.value, stage, ok, detail)

    try:
        for stage in _stage_names(config):
            if stage == ReleaseStage.PACKAGE.value:
                if not source.exists():
                    mark(stage, False, f"source missing: {source}")
                    raise RuntimeError(f"source missing: {source}")
                files = [p for p in source.rglob("*") if p.is_file()]
                artifact = str(len(files))
                mark(stage, True, f"packaged {len(files)} files", artifact)
                result.artifacts.append(artifact)

            elif stage == ReleaseStage.NORMALIZE.value:
                # normalization = skip volatile caches; count normalized files
                skip = {"__pycache__", ".pytest_cache", ".mypy_cache", ".workspace"}
                normalized = [
                    p for p in source.rglob("*")
                    if p.is_file() and not (set(p.parts) & skip)
                ]
                artifact = str(len(normalized))
                mark(stage, True, f"normalized {artifact} files (caches excluded)", artifact)

            elif stage == ReleaseStage.TEST.value:
                scenarios = ["import", "selfcheck", "pytest", "boundary"]
                if bool(config.get("delivery.deploy_required_tests", True)) and test_runner is None:
                    mark(stage, False, "test_runner required but not injected")
                    raise RuntimeError("test_runner required but not injected")
                passed = 0
                for scenario in scenarios:
                    ok = bool(test_runner(scenario)) if test_runner else True
                    passed += int(ok)
                    mark(stage, ok, f"scenario={scenario} passed={ok}")
                if passed != len(scenarios):
                    raise RuntimeError(f"tests failed: {passed}/{len(scenarios)} passed")

            elif stage == ReleaseStage.DEPLOY.value:
                if bool(config.get("delivery.require_gate", False)):
                    if gate is None:
                        mark(stage, False, "gate verdict required but not supplied")
                        raise RuntimeError("delivery.require_gate: no gate verdict supplied")
                    if gate.state is not GateState.VERIFIED:
                        mark(stage, False, f"gate={gate.state.value} ({gate.verified}/{gate.total})")
                        raise RuntimeError(f"deploy blocked by evidence gate: {gate.state.value}")
                if deployer is not None:
                    ok = bool(deployer(source, deploy_to))
                    # Own the target for rollback ONLY if it did not exist
                    # before deploy. Pre-existing data is never ours to remove.
                    created_target = (not target_existed_before) and deploy_to.exists()
                else:
                    # default: local copy, no external side effect, no shell out
                    if snapshot.exists():
                        shutil.copytree(snapshot, deploy_to, dirs_exist_ok=True)
                    else:
                        shutil.copytree(source, deploy_to, dirs_exist_ok=True)
                    ok = deploy_to.exists()
                    created_target = (not target_existed_before) and ok
                mark(stage, ok, f"deploy -> {deploy_to}", str(deploy_to))
                if not ok:
                    raise RuntimeError("deploy failed")
                result.artifacts.append(str(deploy_to))

            elif stage == ReleaseStage.ARCHIVE.value:
                snapshot.parent.mkdir(parents=True, exist_ok=True)
                if not snapshot.exists():
                    shutil.copytree(source, snapshot, dirs_exist_ok=True)
                    created_snapshot = True
                atomic_write_json(
                    snapshot / "release_receipt.json",
                    {"version": version, "stages": [s.to_dict() for s in result.stages], "source": str(source)},
                )
                result.snapshot = str(snapshot)
                mark(stage, True, f"archived -> {snapshot}", str(snapshot))

        result.state = RunState.DONE
    except Exception as exc:  # noqa: BLE001 - release boundary: record, rollback, report
        result.state = RunState.BLOCKED
        result.error = f"{type(exc).__name__}: {exc}"
        # rollback: remove newly created/attempted deploy target on failure
        rollback_target = target or (workspace / "installed")
        # Never remove a directory that existed before this deployment.
        if created_target and not target_existed_before:
            if rollback_target.exists():
                shutil.rmtree(rollback_target, ignore_errors=True)
            result.rolled_back = True
        if tracer:
            tracer.emit(Layer.RELEASE.value, "rollback", result.rolled_back, result.error)
    return result
