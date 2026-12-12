"""OpenAI-compatible LLM client: free-tier-first routing, health probe, 429/5xx backoff.

No key -> no request. Stdlib-only (urllib). Provider list comes from config.

v1.1.0 adds what the old `probe()` could not answer. A single "Reply with exactly:
OK" round-trip tells you the endpoint is alive, nothing more -- it cannot say
whether the model accepts `tools`, sees images, streams, or how long a prompt it
survives. `probe_capabilities()` measures each of those, and (learned the hard
way on NVIDIA NIM) re-tests anything that failed with a rate-limit signature,
because a 429 looks exactly like "this model cannot do it" if you only look at
the status code. Reasoning models also spend the token budget on
`reasoning_content`, so tool/vision probes get a generous `max_tokens`.
"""

from __future__ import annotations

import json
import os
import ssl
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import Config
from .types import ConfigError, LLMError
from .utils import (
    atomic_write_json,
    classify_error,
    finite_float,
    filler_tokens,
    now,
    png_data_url,
    read_json,
    sanitize_text,
)

DEFAULT_PROVIDERS: List[Dict[str, Any]] = [
    {
        "name": "nvidia_nim",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "model": "meta/llama-3.1-70b-instruct",
        "env_key": "NVIDIA_API_KEY",
        "free_tier": True,
        "tier": "official",
    }
]

# A tool probe whose budget is too small returns an empty tool_calls list with
# finish_reason="length" -- indistinguishable from "no tool support" unless the
# budget is large enough for the reasoning preamble.
_TOOL_PROBE_MAX_TOKENS = 2048
_VISION_PROBE_MAX_TOKENS = 96
_CONTEXT_PROBE_MIN = 1024
# Order matters: chat is the gate, and a model that cannot answer a plain chat
# request has nothing left to measure.
_PROBE_ORDER = ("chat", "streaming", "tools", "vision", "context")


@dataclass
class ProviderHealth:
    name: str
    url: str
    ok: bool
    latency_ms: float = 0.0
    error: str = ""


@dataclass
class ChatResult:
    content: str
    provider: str
    model: str
    latency_ms: float = 0.0
    usage: Dict[str, Any] = field(default_factory=dict)
    # v1.1.0: an agent loop needs the call itself, not just its text.
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    finish_reason: str = ""


@dataclass
class CapabilityReport:
    provider: str
    model: str
    chat: bool = False
    streaming: bool = False
    tools: bool = False
    vision: bool = False
    context_tokens: int = 0
    ttft_ms: float = 0.0
    latency_ms: float = 0.0
    error: str = ""
    notes: Dict[str, str] = field(default_factory=dict)
    checked_at: str = ""
    cached: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "chat": self.chat,
            "streaming": self.streaming,
            "tools": self.tools,
            "vision": self.vision,
            "context_tokens": self.context_tokens,
            "ttft_ms": round(self.ttft_ms, 1),
            "latency_ms": round(self.latency_ms, 1),
            "error": self.error,
            "notes": self.notes,
            "checked_at": self.checked_at,
            "cached": self.cached,
        }


class LLMClient:
    def __init__(
        self,
        config: Config,
        env: Optional[Dict[str, str]] = None,
        cache_path: Optional[Path | str] = None,
    ):
        self.config = config
        self._env = dict(env) if env is not None else dict(os.environ)
        self._providers: List[Dict[str, Any]] = (
            list(config.get("llm.providers", [])) or DEFAULT_PROVIDERS
        )
        self.cache_path = Path(cache_path).expanduser() if cache_path else None
        self._rate_lock = threading.Lock()
        self._last_call = 0.0
        self._min_gap = finite_float(config.get("llm.min_gap_seconds", 0.3), 0.3, minimum=0.0)
        self._opener_obj: Optional[Any] = None

    def _key_for(self, provider: Dict[str, Any]) -> str:
        return self._env.get(provider.get("env_key", ""), "") or provider.get("key", "")

    def _guard_live(self, *, require_credits: bool = True) -> None:
        """SOP #8 preflight: block outbound calls until risk gates are acknowledged.

        - allow_live_llm=false disables all outbound traffic regardless of keys.
        - credits_confirmed=false (default) blocks credit-consuming chat calls;
          health probes still work so doctor/monitoring stay functional.
        """
        if not bool(self.config.get("safety.allow_live_llm", True)):
            raise ConfigError("live LLM disabled (safety.allow_live_llm=false)")
        if require_credits and not bool(self.config.get("safety.credits_confirmed", False)):
            raise ConfigError(
                "credits not confirmed: set safety.credits_confirmed=true to allow "
                "credit-consuming LLM calls"
            )

    def ranked(self) -> List[Dict[str, Any]]:
        """Free-tier first, then explicit rank, then definition order."""
        prefer = bool(self.config.get("llm.prefer_free_tier", True))
        providers = [p for p in self._providers if p.get("url") and self._key_for(p)]
        return sorted(
            providers,
            key=lambda p: (not (prefer and p.get("free_tier")), int(p.get("rank", 0))),
        )

    def all_providers(self) -> List[Dict[str, Any]]:
        """Every configured provider, key or no key (for reporting and lookup)."""
        return list(self._providers)

    # ------------------------------------------------------------------ #
    # transport
    # ------------------------------------------------------------------ #
    def _opener(self) -> Any:
        """Cached opener; bypass_proxy avoids a sandbox proxy that 502s POSTs."""
        if self._opener_obj is None:
            handlers: List[Any] = []
            if bool(self.config.get("llm.bypass_proxy", False)):
                handlers.append(urllib.request.ProxyHandler({}))
            handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
            self._opener_obj = urllib.request.build_opener(*handlers)
        return self._opener_obj

    def _throttle(self) -> None:
        """Global minimum gap between outbound calls (free tiers throttle hard)."""
        if self._min_gap <= 0:
            return
        with self._rate_lock:
            gap = time.perf_counter() - self._last_call
            if gap < self._min_gap:
                time.sleep(self._min_gap - gap)
            self._last_call = time.perf_counter()

    def _request(
        self,
        provider: Dict[str, Any],
        payload: Dict[str, Any],
        timeout: float,
        stream: bool = False,
    ) -> Tuple[int, bytes]:
        """One POST. Returns (status, raw body); raises LLMError on transport failure."""
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            str(provider["url"]),
            data=body,
            headers={
                "Authorization": f"Bearer {self._key_for(provider)}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream" if stream else "application/json",
            },
            method="POST",
        )
        self._throttle()
        try:
            with self._opener().open(request, timeout=timeout) as response:
                return int(response.status), response.read()
        except urllib.error.HTTPError as exc:
            raw = b""
            try:
                raw = exc.read()
            except Exception:  # noqa: BLE001 - body is best-effort diagnostics
                pass
            return int(exc.code), raw
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = str(getattr(exc, "reason", exc))
            raise LLMError(f"{classify_error(reason)}: {sanitize_text(reason)[:160]}") from exc

    @staticmethod
    def _parse(raw: bytes) -> Dict[str, Any]:
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    @staticmethod
    def _message(data: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]], str]:
        choice = (data.get("choices") or [{}])[0] if data.get("choices") else {}
        message = choice.get("message") or {}
        calls = message.get("tool_calls") or message.get("function_call") or []
        normalized: List[Dict[str, Any]] = []
        if isinstance(calls, dict):  # legacy function_call shape
            calls = [calls]
        for call in calls or []:
            if not isinstance(call, dict):
                continue
            fn = call.get("function") or {}
            normalized.append(
                {
                    "id": call.get("id", ""),
                    "name": fn.get("name", call.get("name", "")),
                    "arguments": fn.get("arguments", call.get("arguments", "")),
                }
            )
        return str(message.get("content") or ""), normalized, str(choice.get("finish_reason") or "")

    # ------------------------------------------------------------------ #
    # chat
    # ------------------------------------------------------------------ #
    def chat(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
    ) -> ChatResult:
        """Try providers in ranked order; exponential backoff on 429/5xx.

        `tools` switches the call into agent-loop mode; the returned
        `tool_calls` / `finish_reason` carry the decision back to the caller.
        """
        self._guard_live(require_credits=True)
        providers = self.ranked()
        if not providers:
            raise LLMError("no provider with a usable key; refusing to send request")
        timeout = timeout or float(self.config.get("llm.timeout", 30))
        max_retries = int(self.config.get("llm.max_retries", 3))
        base_backoff = float(self.config.get("llm.base_backoff", 1.0))
        errors: List[str] = []

        for provider in providers:
            for attempt in range(max_retries + 1):
                try:
                    return self._call(provider, messages, model, timeout, tools, tool_choice)
                except LLMError as exc:
                    text = str(exc)
                    code = text.split(":", 1)[0]
                    errors.append(f"{provider.get('name')}:{code}")
                    # A rate limit is transient; an explicit rejection is not.
                    if code in ("rate_limited", "unavailable") and attempt < max_retries:
                        time.sleep(min(8.0, base_backoff * (2 ** attempt)))
                        continue
                    break
                except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
                    errors.append(f"{provider.get('name')}:{sanitize_text(str(exc))[:80]}")
                    break
        raise LLMError("all providers failed: " + "; ".join(errors[-5:]))

    def _call(
        self,
        provider: Dict[str, Any],
        messages: List[Dict[str, Any]],
        model: Optional[str],
        timeout: float,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
    ) -> ChatResult:
        start = time.monotonic()
        payload: Dict[str, Any] = {
            "model": model or provider.get("model", "default"),
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": int(self.config.get("llm.max_tokens", _TOOL_PROBE_MAX_TOKENS)),
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice or "auto"
        status, raw = self._request(provider, payload, timeout)
        if status >= 400:
            raise LLMError(f"{classify_error(raw.decode('utf-8', errors='replace'))}: HTTP_{status}")
        data = self._parse(raw)
        content, calls, finish = self._message(data)
        if not content and not calls and not finish:
            raise LLMError(f"malformed_response: HTTP_{status}")
        return ChatResult(
            content=content,
            provider=str(provider.get("name", "unknown")),
            model=str(payload["model"]),
            latency_ms=(time.monotonic() - start) * 1000,
            usage=data.get("usage", {}) if isinstance(data.get("usage"), dict) else {},
            tool_calls=calls,
            finish_reason=finish,
        )

    # ------------------------------------------------------------------ #
    # health probe (cheap, unchanged semantics)
    # ------------------------------------------------------------------ #
    def probe(self, timeout: Optional[float] = None) -> List[ProviderHealth]:
        """One tiny request per configured provider; no key -> skip (no request).

        Health probes are exempt from credits_confirmed (monitoring must work when
        idle) but obey the master allow_live_llm switch.
        """
        self._guard_live(require_credits=False)
        timeout = timeout or float(self.config.get("llm.timeout", 30))
        results: List[ProviderHealth] = []
        for provider in self._providers:
            name = str(provider.get("name", "unknown"))
            url = str(provider.get("url", ""))
            key = self._key_for(provider)
            if not url or not key:
                results.append(ProviderHealth(name, url, False, error="no_url_or_key"))
                continue
            start = time.monotonic()
            try:
                status, raw = self._request(
                    provider,
                    {
                        "model": provider.get("model", "default"),
                        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                        "max_tokens": 10,
                        "temperature": 0,
                    },
                    timeout,
                )
                content, _, _ = self._message(self._parse(raw))
                results.append(
                    ProviderHealth(
                        name,
                        url,
                        status < 400 and bool(str(content).strip()),
                        (time.monotonic() - start) * 1000,
                        "" if status < 400 else f"HTTP_{status}",
                    )
                )
            except LLMError as exc:
                results.append(
                    ProviderHealth(name, url, False, (time.monotonic() - start) * 1000, str(exc)[:120])
                )
        return results

    # ------------------------------------------------------------------ #
    # capability probe
    # ------------------------------------------------------------------ #
    def _stream_probe(
        self, provider: Dict[str, Any], model: str, timeout: float
    ) -> Tuple[bool, float, str]:
        """First-token latency via SSE; a buffered answer is not a stream."""
        start = time.perf_counter()
        payload = {
            "model": model,
            "messages": [{"role": "user", "content": "Count from 1 to 5."}],
            "max_tokens": 32,
            "stream": True,
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            str(provider["url"]),
            data=body,
            headers={
                "Authorization": f"Bearer {self._key_for(provider)}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )
        self._throttle()
        try:
            with self._opener().open(request, timeout=timeout) as response:
                if int(response.status) >= 400:
                    return False, 0.0, f"HTTP_{response.status}"
                for line in response:
                    text = line.decode("utf-8", errors="replace").strip()
                    if not text.startswith("data:"):
                        continue
                    chunk = text[5:].strip()
                    if chunk == "[DONE]":
                        break
                    data = self._parse(chunk.encode("utf-8"))
                    choices = data.get("choices") or []
                    delta = (choices[0].get("delta") or {}) if choices else {}
                    if delta.get("content") or delta.get("reasoning_content"):
                        return True, (time.perf_counter() - start) * 1000, ""
                return False, (time.perf_counter() - start) * 1000, "no_delta_content"
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = str(getattr(exc, "reason", exc))
            return False, 0.0, f"{classify_error(reason)}: {sanitize_text(reason)[:120]}"

    def _tools_probe(
        self, provider: Dict[str, Any], model: str, timeout: float
    ) -> Tuple[bool, str]:
        """Ask for a forced tool call; accept either a tool_calls answer or a
        clean HTTP 200 (some endpoints route `tool_choice=required` poorly)."""
        schema = {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "city name"},
                "unit": {"type": "string", "enum": ["c", "f"]},
            },
            "required": ["city"],
        }
        messages = [{"role": "user", "content": "Weather in Paris in celsius? Call the tool."}]
        attempts = [
            {
                "model": model,
                "messages": messages,
                "max_tokens": _TOOL_PROBE_MAX_TOKENS,
                "temperature": 0,
                "tools": [{"type": "function", "function": {"name": "get_weather", "parameters": schema}}],
                "tool_choice": "required",
            },
            {
                "model": model,
                "messages": messages,
                "max_tokens": _TOOL_PROBE_MAX_TOKENS,
                "temperature": 0,
                "tools": [{"type": "function", "function": {"name": "get_weather", "parameters": schema}}],
                "tool_choice": "auto",
            },
        ]
        last = ""
        for payload in attempts:
            status, raw = self._request(provider, payload, timeout)
            text = raw.decode("utf-8", errors="replace")
            if status >= 400:
                category = classify_error(text)
                if category == "rate_limited":
                    time.sleep(min(8.0, float(self.config.get("llm.base_backoff", 1.0)) * 2))
                    status, raw = self._request(provider, payload, timeout)
                    text = raw.decode("utf-8", errors="replace")
                    if status >= 400:
                        last = f"rate_limited_retest: HTTP_{status}"
                        continue
                last = f"{category}: HTTP_{status}"
                if category in ("unsupported", "unauthorized", "context_exceeded"):
                    return False, last
                continue
            _, calls, finish = self._message(self._parse(raw))
            if calls:
                return True, ""
            if finish == "length":
                last = "budget_exhausted_before_tool_call"
                continue
            last = "accepted_but_no_tool_call"
            return True, last  # schema accepted == tool-capable endpoint
        return False, last

    def _vision_probe(
        self, provider: Dict[str, Any], model: str, timeout: float
    ) -> Tuple[bool, str]:
        image = png_data_url(8, 8, (255, 0, 0, 255))
        payload = {
            "model": model,
            "max_tokens": _VISION_PROBE_MAX_TOKENS,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "One word: what colour?"},
                        {"type": "image_url", "image_url": {"url": image}},
                    ],
                }
            ],
        }
        status, raw = self._request(provider, payload, timeout)
        text = raw.decode("utf-8", errors="replace")
        if status >= 400:
            category = classify_error(text)
            if category == "rate_limited":  # never record a 429 as "no vision"
                time.sleep(min(8.0, float(self.config.get("llm.base_backoff", 1.0)) * 2))
                status, raw = self._request(provider, payload, timeout)
                text = raw.decode("utf-8", errors="replace")
                if status >= 400:
                    return False, f"rate_limited_retest: HTTP_{status}"
            return False, f"{classify_error(text)}: HTTP_{status}"
        content, _, _ = self._message(self._parse(raw))
        return (True, "") if content.strip() else (False, "empty_answer")

    def _context_probe(
        self, provider: Dict[str, Any], model: str, timeout: float
    ) -> Tuple[int, str]:
        """Exponential search for the largest prompt that is not rejected.

        Model-name guessing is useless for a router that serves dozens of fine-tunes;
        this measures the endpoint actually configured. Bounded so the search costs
        at most `llm.context_probe_steps` requests.
        """
        ceiling = int(self.config.get("llm.context_probe_max_tokens", 131072))
        steps = max(1, int(self.config.get("llm.context_probe_steps", 6)))
        best = 0
        note = ""
        size = _CONTEXT_PROBE_MIN
        for _ in range(steps):
            if size > ceiling:
                break
            payload = {
                "model": model,
                "max_tokens": 8,
                "temperature": 0,
                "messages": [
                    {"role": "user", "content": filler_tokens(size) + "\nReply with exactly: OK"}
                ],
            }
            status, raw = self._request(provider, payload, timeout)
            text = raw.decode("utf-8", errors="replace")
            if status < 400:
                best = size
                size *= 4
                continue
            category = classify_error(text)
            if category == "rate_limited":
                time.sleep(min(8.0, float(self.config.get("llm.base_backoff", 1.0)) * 2))
                continue
            if category == "context_exceeded":
                note = f"rejected_at_{size}_tokens"
                break
            note = f"{category}: HTTP_{status}"
            break
        return best, note

    def probe_capabilities(
        self,
        provider: Optional[Dict[str, Any]] = None,
        model: Optional[str] = None,
        timeout: Optional[float] = None,
        use_cache: bool = True,
    ) -> CapabilityReport:
        """Measure chat / streaming / tools / vision / context for one provider.

        Costs several real requests, so it is cache-backed
        (`llm.probe_cache_ttl_seconds`) and exempt from the credits gate exactly
        like `probe()`: knowing what a provider can do must work while idle.
        """
        self._guard_live(require_credits=False)
        if provider is None:
            candidates = self.ranked() or self._providers
            if not candidates:
                raise ConfigError("no provider configured")
            target = candidates[0]
        else:
            target = provider
        name = str(target.get("name", "unknown"))
        model_name = str(model or target.get("model", "default"))
        if not target.get("url") or not self._key_for(target):
            return CapabilityReport(
                provider=name,
                model=model_name,
                error="no_url_or_key",
                checked_at=now().isoformat(),
            )

        if use_cache:
            cached = self._read_cache(name, model_name)
            if cached is not None:
                return cached

        timeout = timeout or float(self.config.get("llm.timeout", 30))
        report = CapabilityReport(provider=name, model=model_name, checked_at=now().isoformat())
        start = time.monotonic()
        try:
            status, raw = self._request(
                target,
                {
                    "model": model_name,
                    "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
                    "max_tokens": 16,
                    "temperature": 0,
                },
                timeout,
            )
            content, _, _ = self._message(self._parse(raw))
            report.chat = status < 400 and bool(content.strip())
            if not report.chat:
                report.error = f"{classify_error(raw.decode('utf-8', errors='replace'))}: HTTP_{status}"
                report.latency_ms = (time.monotonic() - start) * 1000
                self._write_cache(report)
                return report
        except LLMError as exc:
            report.error = str(exc)
            report.latency_ms = (time.monotonic() - start) * 1000
            self._write_cache(report)
            return report

        want = {
            str(item).lower()
            for item in self.config.get("llm.probe_capabilities", _PROBE_ORDER)
        }
        if "streaming" in want:
            report.streaming, report.ttft_ms, note = self._stream_probe(target, model_name, timeout)
            if note:
                report.notes["streaming"] = note
        if "tools" in want:
            report.tools, note = self._tools_probe(target, model_name, timeout)
            if note:
                report.notes["tools"] = note
        if "vision" in want:
            report.vision, note = self._vision_probe(target, model_name, timeout)
            if note:
                report.notes["vision"] = note
        if "context" in want:
            report.context_tokens, note = self._context_probe(target, model_name, timeout)
            if note:
                report.notes["context"] = note
        report.latency_ms = (time.monotonic() - start) * 1000
        report.checked_at = now().isoformat()
        self._write_cache(report)
        return report

    def probe_all(self, timeout: Optional[float] = None) -> List[Dict[str, Any]]:
        """Capability reports for every configured provider (cache-first)."""
        return [
            self.probe_capabilities(provider=p, timeout=timeout).to_dict()
            for p in self._providers
        ]

    # ------------------------------------------------------------------ #
    # probe cache
    # ------------------------------------------------------------------ #
    def cached_capabilities(self, provider: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Read a stored capability report without touching the network."""
        if self.cache_path is None:
            return None
        wanted = provider or ""
        data: Any = None
        try:
            data = read_json(self.cache_path, {})
        except (OSError, ValueError, UnicodeError):
            return None
        if not isinstance(data, dict):
            return None
        for key, entry in data.items():
            name = str(key).split("|", 1)[0]
            if wanted and name != wanted:
                continue
            if isinstance(entry, dict):
                return dict(entry)
        return None

    def _cache_ttl(self) -> float:
        return finite_float(self.config.get("llm.probe_cache_ttl_seconds", 86400), 86400.0, minimum=0.0)

    def _read_cache(self, provider: str, model: str) -> Optional[CapabilityReport]:
        if self.cache_path is None or self._cache_ttl() <= 0:
            return None
        # read_json deliberately propagates corruption, so guard it here: a
        # torn cache file must mean "probe again", never "doctor explodes".
        try:
            data = read_json(self.cache_path, {})
        except (OSError, ValueError, UnicodeError):
            return None
        if not isinstance(data, dict):
            return None
        entry = data.get(f"{provider}|{model}")
        if not isinstance(entry, dict):
            return None
        try:
            checked = datetime.fromisoformat(str(entry.get("checked_at", "")))
        except (TypeError, ValueError):
            return None
        age = (now() - checked).total_seconds()
        if age > self._cache_ttl():
            return None
        try:
            report = CapabilityReport(**{k: v for k, v in entry.items() if k in CapabilityReport.__annotations__})
        except TypeError:
            return None
        report.cached = True
        return report

    def _write_cache(self, report: CapabilityReport) -> None:
        if self.cache_path is None:
            return
        try:
            data = read_json(self.cache_path, {})
        except (OSError, ValueError, UnicodeError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        payload = report.to_dict()
        payload.pop("cached", None)
        data[f"{report.provider}|{report.model}"] = payload
        try:
            atomic_write_json(self.cache_path, data)
        except OSError:
            pass  # a cache is a cache: never fail a probe because it could not be stored
