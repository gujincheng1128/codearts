"""Configuration with defaults, YAML/JSON loading, validation and dotted access.

YAML is optional: if PyYAML is unavailable we fall back to a small JSON-file
loader. This keeps the core stdlib-only without giving up config files.
"""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any, Dict, Optional

from .types import ConfigError

# Stages LLMClient.probe_capabilities knows how to run, in the order it runs them.
_PROBE_STAGES = ("chat", "streaming", "tools", "vision", "context")

DEFAULTS: Dict[str, Any] = {
    "version": "1.1.0",
    "deposit_threshold": 60,
    "trigger_threshold": 40,
    "high_priority_threshold": 60,
    "urgent_threshold": 80,
    "cooling_hours": 6,
    "max_rounds": 10,
    "max_tool_calls": 50,
    "max_runtime_seconds": 3600,
    "gate_exit_codes": {"done": 0, "done_with_risk": 10, "continue": 20, "blocked": 30},
    "trigger_weights": {
        "error": 30,
        "gap": 30,
        "perf": 25,
        "stale": 15,
        "reuse": 10,
    },
    "main_signal_boost": 0.35,
    "score_grade": {"S": 90, "A": 75, "B": 60, "C": 40},
    "dedup_jaccard": 0.85,
    "reuse_match": 0.3,
    "reviewer_weight": 0.4,
    "heuristic_weight": 0.6,
    "quality_threshold": 40,
    "gepa": {
        "population_size": 10,
        "mutation_rate": 0.3,
        "crossover_rate": 0.5,
        "max_generations": 20,
        "convergence_threshold": 0.05,
        "approval_rate": 0.8,
        "elite_fraction": 0.2,
    },
    "memory": {
        "hot_capacity": 100,
        "warm_ttl_days": 7,
        "cold_min_importance": 6,
        "decay_days": 30,
        "decay_min_access": 2,
        "decay_min_success_rate": 0.5,
        "frozen_char_limit": 2200,
        "user_char_limit": 1375,
        # COLD retrieval: FTS5 shadow index + hashed-vector index + fusion weights.
        "cold_scan_limit": 500,
        "vector_enabled": True,
        "vector_dim": 256,
        "weight_lexical": 0.5,
        "weight_vector": 0.3,
        "weight_tfidf": 0.2,
        "min_vector_score": 0.2,
    },
    "constitution": {
        "protected_paths": ["/etc", "/proc", "/sys"],
        "banned_commands": [
            "rm -rf /",
            "mkfs",
            "diskpart",
            "shutdown",
            "format c:",
        ],
        "max_risk_level": "high",
        "require_approval_for": ["medium", "high"],
    },
    "llm": {
        "prefer_free_tier": True,
        "timeout": 30,
        "max_retries": 3,
        "base_backoff": 1.0,
        "providers": [],
        "max_tokens": 2048,
        "bypass_proxy": False,
        "min_gap_seconds": 0.0,
        "probe_capabilities": ["chat", "streaming", "tools", "vision", "context"],
        "probe_cache_ttl_seconds": 86400,
        "context_probe_max_tokens": 131072,
        "context_probe_steps": 6,
    },
    "tools": {
        "allow_dangerous": False,
        "max_rounds": 4,
        "output_char_limit": 8000,
    },
    "errors": {
        "limits": {"timeout": 3, "not_found": 3, "permission": 1, "syntax": 3, "network": 5, "unknown": 2},
        "base_backoff": 1.0,
        "max_backoff": 16.0,
        "circuit_breaker": 3,
    },
    "retention": {"trajectory_days": 30, "skill_versions": 20, "max_trajectory_lines": 10000},
    # SOP #8: hard gates for high-risk / credit-consuming actions. Default deny.
    "safety": {
        "credits_confirmed": False,  # must be explicitly true before live LLM calls
        "allow_live_llm": True,  # feature switch; false disables all outbound LLM entirely
        "preflight_required": True,  # fail fast on missing config/env, no silent degrade
    },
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
            # Minimal YAML subset: top-level scalars and 2-space nested maps.
            data = _parse_simple_yaml(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ConfigError(f"config root must be a mapping: {path}")
    return data


def _parse_simple_yaml(text: str) -> Dict[str, Any]:
    """Fallback parser for `key: value` + 2-space indented maps. No lists."""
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
    """Immutable-by-convention config with dotted lookup."""

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        source = _load_file(path) if path is not None else (data or {})
        self._data = _deep_merge(DEFAULTS, source)
        self._validate()

    def _validate(self) -> None:
        for key in ("deposit_threshold", "trigger_threshold", "max_rounds", "quality_threshold"):
            value = self.get(key)
            if not isinstance(value, (int, float)) or value < 0:
                raise ConfigError(f"{key} must be a non-negative number, got {value!r}")
        if self.get("trigger_threshold") > self.get("deposit_threshold"):
            raise ConfigError("trigger_threshold must not exceed deposit_threshold")
        weights = self.get("trigger_weights")
        if not isinstance(weights, dict):
            raise ConfigError("trigger_weights must be a mapping")
        total = sum(float(v) for v in weights.values())
        if total <= 0:
            raise ConfigError("trigger_weights must sum to a positive value")
        for key in (
            "memory.cold_scan_limit",
            "memory.vector_dim",
            "llm.max_tokens",
            "llm.probe_cache_ttl_seconds",
            "llm.context_probe_max_tokens",
            "llm.context_probe_steps",
            "tools.max_rounds",
            "tools.output_char_limit",
        ):
            self._require_number(key, minimum=1)
        for key in (
            "memory.weight_lexical",
            "memory.weight_vector",
            "memory.weight_tfidf",
            "memory.min_vector_score",
            "llm.min_gap_seconds",
        ):
            self._require_number(key, minimum=0)
        # A cosine floor above 1 would reject every memory, including exact matches.
        self._require_number("memory.min_vector_score", minimum=0, maximum=1)
        if self._retrieval_weight_total() <= 0:
            raise ConfigError("memory retrieval weights must sum to a positive value")
        probes = self.get("llm.probe_capabilities")
        if isinstance(probes, str):
            # The stdlib YAML fallback parses flow lists as raw strings; normalize
            # once at load time so every downstream reader sees a list.
            probes = [stage.strip("[] \"'") for stage in probes.split(",") if stage.strip("[] \"'")]
            self._data["llm"]["probe_capabilities"] = probes
        if not isinstance(probes, list) or not all(isinstance(stage, str) for stage in probes):
            raise ConfigError("llm.probe_capabilities must be a list of strings")
        unknown = [stage for stage in probes if stage not in _PROBE_STAGES]
        if unknown:
            raise ConfigError(f"llm.probe_capabilities has unknown stage(s): {unknown}")

    def _require_number(self, dotted: str, minimum: float, maximum: Optional[float] = None) -> None:
        value = self.get(dotted)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ConfigError(f"{dotted} must be a finite number, got {value!r}")
        if float(value) < minimum:
            raise ConfigError(f"{dotted} must be >= {minimum}, got {value!r}")
        if maximum is not None and float(value) > maximum:
            raise ConfigError(f"{dotted} must be <= {maximum}, got {value!r}")

    def _retrieval_weight_total(self) -> float:
        return sum(
            float(self.get(key, 0) or 0)
            for key in ("memory.weight_lexical", "memory.weight_vector", "memory.weight_tfidf")
        )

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
