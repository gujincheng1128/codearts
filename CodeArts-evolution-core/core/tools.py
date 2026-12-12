"""Tool registry: turn Python callables into OpenAI tool schemas, then run them safely.

Why this exists: `LLMClient` could send a `tools` array but nothing in the kernel
could *produce* one, so an agent loop had to hand-write JSON Schema per tool and
keep it in sync with the Python signature by hand. huxia-core derives the schema
from `inspect` + type hints; this is the same idea, kept stdlib-only.

Execution contract: a tool failure is a `ToolResult(success=False)`, never an
exception escaping into the agent loop -- a raised error mid-loop is what makes
models hallucinate that the tool "must have worked".
"""

from __future__ import annotations

import inspect
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, get_type_hints

from .config import Config
from .types import ToolResult
from .utils import sanitize_text

_JSON_TYPES: Dict[str, str] = {
    "str": "string",
    "int": "integer",
    "float": "number",
    "bool": "boolean",
    "list": "array",
    "sequence": "array",
    "dict": "object",
    "tuple": "array",
    "set": "array",
}


def _json_type(hint: Any) -> str:
    """Best-effort mapping from a Python annotation to a JSON Schema type."""
    if hint is None or hint is inspect.Signature.empty:
        return "string"
    name = getattr(hint, "__name__", None) or str(hint)
    lowered = str(name).lower()
    for token, json_type in (("bool", "boolean"), ("int", "integer"), ("float", "number")):
        if lowered.startswith(token):
            return json_type
    origin = getattr(hint, "__origin__", None)
    if origin is not None:
        mapped = _JSON_TYPES.get(getattr(origin, "__name__", str(origin)).lower())
        if mapped:
            return mapped
    for key in ("list", "dict", "sequence", "tuple", "set"):
        if key in lowered:
            return _JSON_TYPES[key]
    return _JSON_TYPES.get(lowered, "string")


def _description(fn: Callable[..., Any], override: str = "") -> str:
    if override:
        return override.strip()
    doc = inspect.getdoc(fn) or ""
    return doc.strip().splitlines()[0].strip() if doc else fn.__name__


def schema_from_callable(
    fn: Callable[..., Any],
    name: str = "",
    description: str = "",
) -> Dict[str, Any]:
    """Derive an OpenAI `tools[]` entry from a function signature and hints."""
    try:
        hints = get_type_hints(fn)
    except Exception:  # noqa: BLE001 - forward refs / exotic annotations must not break registration
        hints = {}
    try:
        params = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):  # pragma: no cover - builtins without signatures
        params = []

    properties: Dict[str, Any] = {}
    required: List[str] = []
    for param in params:
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD) or param.name == "self":
            continue
        entry: Dict[str, Any] = {"type": _json_type(hints.get(param.name))}
        if param.default is not inspect.Signature.empty:
            entry["default"] = param.default if isinstance(
                param.default, (str, int, float, bool, list, dict, type(None))
            ) else str(param.default)
        else:
            required.append(param.name)
        properties[param.name] = entry

    return {
        "type": "function",
        "function": {
            "name": name or fn.__name__,
            "description": description or _description(fn),
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


@dataclass
class Tool:
    name: str
    fn: Callable[..., Any]
    schema: Dict[str, Any]
    dangerous: bool = False
    tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "dangerous": self.dangerous,
            "tags": self.tags,
            "description": self.schema["function"]["description"],
            "parameters": sorted(self.schema["function"]["parameters"]["properties"]),
            "required": self.schema["function"]["parameters"]["required"],
        }


class ToolRegistry:
    """Name -> Tool, with argument validation and error-capturing execution."""

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self._tools: Dict[str, Tool] = {}

    def register(
        self,
        fn: Optional[Callable[..., Any]] = None,
        *,
        name: str = "",
        description: str = "",
        dangerous: bool = False,
        tags: Optional[Sequence[str]] = None,
    ) -> Any:
        """Register directly or as a decorator."""

        def _add(target: Callable[..., Any]) -> Callable[..., Any]:
            tool_name = name or target.__name__
            self._tools[tool_name] = Tool(
                name=tool_name,
                fn=target,
                schema=schema_from_callable(target, tool_name, description),
                dangerous=dangerous,
                tags=list(tags or []),
            )
            return target

        return _add(fn) if fn is not None else _add

    def unregister(self, name: str) -> bool:
        return self._tools.pop(name, None) is not None

    def names(self) -> List[str]:
        return sorted(self._tools)

    def specs(self, allowed: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        """Tool schemas to hand the model; `allowed` filters unapproved dangerous tools."""
        selected: List[Tool] = list(self._tools.values())
        if allowed is not None:
            keep = set(allowed)
            selected = [tool for tool in selected if tool.name in keep]
        if not bool(self.config.get("tools.allow_dangerous", False)):
            selected = [tool for tool in selected if not tool.dangerous]
        return [tool.schema for tool in sorted(selected, key=lambda t: t.name)]

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def execute(
        self,
        name: str,
        arguments: Any = None,
        *,
        approved: bool = False,
        timeout_note: float = 0.0,
    ) -> ToolResult:
        """Run one tool. Never raises: bad names, bad JSON and tool errors all
        come back as a structured `ToolResult` the model can read and correct."""
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(False, error=f"unknown_tool: {name}")
        if tool.dangerous and not approved:
            return ToolResult(False, error=f"needs_approval: {name}")
        if isinstance(arguments, str):
            try:
                kwargs = json.loads(arguments or "{}")
            except ValueError as exc:
                return ToolResult(False, error=f"bad_arguments_json: {exc}")
        elif isinstance(arguments, dict):
            kwargs = dict(arguments)
        elif arguments is None:
            kwargs = {}
        else:
            return ToolResult(False, error=f"bad_arguments_type: {type(arguments).__name__}")
        if not isinstance(kwargs, dict):
            return ToolResult(False, error="bad_arguments: expected an object")

        required = tool.schema["function"]["parameters"].get("required") or []
        missing = [key for key in required if key not in kwargs]
        if missing:
            return ToolResult(False, error=f"missing_arguments: {', '.join(missing)}")
        allowed = set(tool.schema["function"]["parameters"].get("properties") or {})
        unknown = [key for key in kwargs if key not in allowed]
        if unknown:
            return ToolResult(False, error=f"unexpected_arguments: {', '.join(sorted(unknown))}")

        start = time.monotonic()
        try:
            data = tool.fn(**kwargs)
        except TypeError as exc:  # signature mismatch, e.g. a renamed parameter
            return ToolResult(
                False, error=f"argument_mismatch: {sanitize_text(str(exc))[:200]}",
                elapsed_ms=(time.monotonic() - start) * 1000,
            )
        except Exception as exc:  # noqa: BLE001 - tool errors are data, not crashes
            return ToolResult(
                False, error=f"{type(exc).__name__}: {sanitize_text(str(exc))[:200]}",
                elapsed_ms=(time.monotonic() - start) * 1000,
            )
        return ToolResult(
            True,
            data=data if isinstance(data, (dict, list, int, float, bool)) or data is None else str(data),
            elapsed_ms=(time.monotonic() - start) * 1000,
        )

    def run_loop(
        self,
        llm: Any,
        messages: List[Dict[str, Any]],
        max_rounds: Optional[int] = None,
        *,
        approved: bool = False,
    ) -> Dict[str, Any]:
        """One chat round-trip per tool call; appends tool results to `messages`.

        The loop stops when the model answers without requesting a tool, so a
        runaway `tool_choice` setting cannot spend unbounded credits.
        """
        rounds = int(max_rounds if max_rounds is not None else self.config.get("tools.max_rounds", 4))
        cap = int(self.config.get("tools.output_char_limit", 8000))
        specs = self.specs()
        trace: List[Dict[str, Any]] = []
        for _ in range(max(1, rounds)):
            result = llm.chat(messages, tools=specs)
            if not result.tool_calls:
                messages.append({"role": "assistant", "content": result.content})
                return {"answer": result.content, "rounds": len(trace) + 1, "calls": trace}
            messages.append(
                {"role": "assistant", "content": result.content, "tool_calls": result.tool_calls}
            )
            for call in result.tool_calls:
                outcome = self.execute(call.get("name", ""), call.get("arguments") or "{}", approved=approved)
                payload = json.dumps(
                    {"success": outcome.success, "data": outcome.data, "error": outcome.error},
                    ensure_ascii=False,
                    default=str,
                )
                messages.append(
                    {"role": "tool", "tool_call_id": call.get("id", ""), "content": payload[:cap]}
                )
                trace.append({"name": call.get("name", ""), "success": outcome.success})
        return {"answer": "", "rounds": len(trace), "calls": trace, "error": "max_rounds_exceeded"}

    def stats(self) -> Dict[str, int]:
        return {
            "total": len(self._tools),
            "dangerous": sum(1 for tool in self._tools.values() if tool.dangerous),
        }
