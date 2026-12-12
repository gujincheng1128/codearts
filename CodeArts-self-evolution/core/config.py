"""Configuration with defaults, JSON/YAML loading, validation, dotted access."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

from .types import ConfigError


def _finite_number(value: Any, label: str) -> float:
    """Coerce a config value to a finite float or raise ConfigError.

    v2.3.1: a bare `float(v) < 0` check lets NaN through (every NaN comparison
    is False). This is the single guard for all numeric config fields so NaN /
    Inf / bool / non-numeric strings fail fast with a consistent error type —
    instead of silently poisoning timeout, similarity weights or quota limits
    downstream (or leaking a raw ValueError from int(nan)).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{label} must be a finite number, got {value!r}")
    number = float(value)
    if not math.isfinite(number):
        raise ConfigError(f"{label} must be a finite number, got {value!r}")
    return number

DEFAULTS: Dict[str, Any] = {
    "version": "2.4.0",
    "overlap_redundant": 0.8,  # >= => redundant pair
    "overlap_distinct": 0.15,  # <= => distinct pair
    # v2.2.1: pairwise compare is O(n^2). At/above `prune_threshold` skills,
    # build an inverted index and only score pairs sharing >=1 capability
    # token; disjoint pairs are jaccard=0 (distinct) by definition, so results
    # are identical while large skill sets avoid the quadratic blowup. Set a
    # very large number to disable pruning.
    "compare": {"prune_threshold": 40},
    "max_steps": 50,
    "auto_trigger_threshold": 2,  # >=N skills requested => fuse automatically
    "release": {
        "clear_context": True,
        "archive_temp": True,
        "verify_zero_residue": True,
    },
    "capability": {
        "core_domains": [
            "frontend", "backend", "desktop", "scripting",
            "local_ai", "environment", "business", "ops", "permissions",
        ],
    },
    # (1) Unified skill contract: every skill must declare these fields.
    "contract": {
        "required_fields": ["inputs", "outputs", "tags", "resources", "excludes"],
        "mutex_enabled": True,
        "enforce": True,
        # v2.1: strict type/shape validation; off by default for legacy skills.
        "strict": False,
    },
    # (2) Mutex interception + timeout circuit breaker + degradation fallback.
    "guard": {
        "mutex_enabled": True,
        "timeout_seconds": 30,
        "circuit_threshold": 3,  # consecutive failures before OPEN
        "circuit_cooldown_seconds": 60,
        "fallback_enabled": True,
        "degrade_to": "local",  # fallback target when circuit OPEN
        # v2.1: timeout is a hard gate (BLOCKED) instead of advisory WARN.
        "timeout_strict": True,
    },
    # (3) Resource quota: gpu_memory(MB)/cpu(cores)/processes/handles.
    "quota": {
        "enabled": True,
        "limits": {
            "gpu_memory": 4096,
            "cpu": 8,
            "processes": 16,
            "handles": 256,
        },
    },
    # (4) Full-link logging/tracing for observability + traceability.
    "trace": {"enabled": True, "max_events": 500},
    # v2.1: hybrid semantic similarity (lexical + char n-gram + aliases).
    "semantic": {
        "enabled": True,
        "weight_lexical": 0.6,
        "weight_ngram": 0.4,
        # v2.4: BM25-style IDF-weighted overlap as a third, orthogonal signal.
        # 0.0 keeps every pre-v2.4 score identical; 0.2-0.3 is the useful range.
        "weight_sparse": 0.0,
        "bm25_k1": 1.2,
        "bm25_b": 0.75,
        # Weight capability agreement by how rare it is across ALL loaded skills
        # instead of only the pair being scored.
        "idf_corpus": False,
        "synonyms": {},
    },
    # v2.4: FUSE collapses each redundancy group into one fusion unit.
    "fuse": {"group_merge": True},
    # v2.4: evidence gate over EXECUTE results. Non-strict by default so an
    # existing caller still sees `done`; strict makes unverified runs PARTIAL.
    "gate": {
        "enabled": True,
        "strict": False,
        "min_evidence_chars": 1,
        "allow_partial": True,
        "evidence": [],
    },
    # v2.4: per-step retry budget (attempts=1 keeps runner call counts unchanged).
    "retry": {"attempts": 1, "base": 0.5, "cap": 30.0, "on": ["timeout", "error"]},
    # v2.1: shared runtime state file so quota/circuit survive across workers.
    "runtime": {"state_file": "runtime_state.json"},
    # Release layer: version delivery flow.
    "delivery": {
        "stages": ["package", "normalize", "test", "deploy", "archive"],
        "snapshot_dir": "snapshots",
        "keep_versions": 20,
        "deploy_required_tests": True,
    },
    "logging": {"min_level": "OK"},
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _load_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"config file not found: {path}")
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore

            data = yaml.safe_load(text)
        except ImportError:
            data = _parse_simple_yaml(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be a mapping: {path}")
    return data


def _parse_simple_yaml(text: str) -> Dict[str, Any]:
    """Fallback for `key: value` + 2-space nested maps. No lists."""
    root: Dict[str, Any] = {}
    stack: list = [(-1, root)]
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        if not stack:
            stack.append((-1, root))
        parent = stack[-1][1]
        if value == "":
            child: Dict[str, Any] = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = _coerce(value)
    return root


def _coerce(value: str) -> Any:
    low = value.lower()
    if low in ("true", "yes", "on"):
        return True
    if low in ("false", "no", "off"):
        return False
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value.strip('"\'')


class Config:
    """Config with defaults + dotted lookup."""

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        source = _load_file(path) if path is not None else (data or {})
        self._data = _deep_merge(DEFAULTS, source)
        self._validate()

    def _validate(self) -> None:
        # v2.3.1: every numeric field goes through _finite_number so NaN/Inf
        # cannot bypass a one-sided comparison and poison downstream math.
        for key in ("overlap_redundant", "overlap_distinct"):
            value = _finite_number(self.get(key), key)
            if not 0.0 <= value <= 1.0:
                raise ConfigError(f"{key} must be within [0,1], got {value!r}")
        if _finite_number(self.get("overlap_distinct"), "overlap_distinct") > _finite_number(
            self.get("overlap_redundant"), "overlap_redundant"
        ):
            raise ConfigError("overlap_distinct must not exceed overlap_redundant")
        if _finite_number(self.get("max_steps", 0), "max_steps") < 1:
            raise ConfigError("max_steps must be >= 1")
        _finite_number(self.get("auto_trigger_threshold", 2), "auto_trigger_threshold")
        # v2.0: resource quota limits must be non-negative finite numbers.
        limits = self.get("quota.limits", {})
        if isinstance(limits, dict):
            for key, value in limits.items():
                if _finite_number(value, f"quota.limits.{key}") < 0:
                    raise ConfigError(f"quota.limits.{key} must be >= 0, got {value!r}")
        if _finite_number(self.get("guard.circuit_threshold", 1), "guard.circuit_threshold") < 1:
            raise ConfigError("guard.circuit_threshold must be >= 1")
        _finite_number(self.get("guard.circuit_cooldown_seconds", 60), "guard.circuit_cooldown_seconds")
        if _finite_number(self.get("guard.timeout_seconds", 30), "guard.timeout_seconds") <= 0:
            raise ConfigError("guard.timeout_seconds must be > 0")
        # v2.1: semantic weights must be non-negative and normalizable.
        w_lex = _finite_number(self.get("semantic.weight_lexical", 0.6), "semantic.weight_lexical")
        w_ngram = _finite_number(self.get("semantic.weight_ngram", 0.4), "semantic.weight_ngram")
        if w_lex < 0 or w_ngram < 0 or (w_lex + w_ngram) <= 0:
            raise ConfigError("semantic weights must be non-negative with positive sum")
        # v2.4: the sparse (BM25) channel is optional but must stay well-formed.
        w_sparse = _finite_number(self.get("semantic.weight_sparse", 0.0), "semantic.weight_sparse")
        if w_sparse < 0:
            raise ConfigError("semantic.weight_sparse must be >= 0")
        if _finite_number(self.get("semantic.bm25_k1", 1.2), "semantic.bm25_k1") < 0:
            raise ConfigError("semantic.bm25_k1 must be >= 0")
        slope = _finite_number(self.get("semantic.bm25_b", 0.75), "semantic.bm25_b")
        if not 0.0 <= slope <= 1.0:
            raise ConfigError(f"semantic.bm25_b must be within [0,1], got {slope!r}")
        if _finite_number(self.get("gate.min_evidence_chars", 1), "gate.min_evidence_chars") < 0:
            raise ConfigError("gate.min_evidence_chars must be >= 0")
        if _finite_number(self.get("retry.attempts", 1), "retry.attempts") < 1:
            raise ConfigError("retry.attempts must be >= 1")
        if _finite_number(self.get("retry.base", 0.5), "retry.base") < 0:
            raise ConfigError("retry.base must be >= 0")
        if _finite_number(self.get("retry.cap", 30.0), "retry.cap") < 0:
            raise ConfigError("retry.cap must be >= 0")
        evidence = self.get("gate.evidence", [])
        if not isinstance(evidence, list) or any(not isinstance(r, dict) for r in evidence):
            raise ConfigError("gate.evidence must be a list of mappings")
        synonyms = self.get("semantic.synonyms", {})
        if synonyms is not None and not isinstance(synonyms, dict):
            raise ConfigError("semantic.synonyms must be a mapping")
        stages = self.get("delivery.stages", [])
        valid = {"package", "normalize", "test", "deploy", "archive"}
        if not isinstance(stages, list) or not stages or any(s not in valid for s in stages):
            raise ConfigError(f"delivery.stages must be a non-empty subset of {sorted(valid)}")

    def get(self, dotted: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def as_dict(self) -> Dict[str, Any]:
        return copy.deepcopy(self._data)

    @classmethod
    def load(cls, path: Path) -> "Config":
        return cls(path=path)
