"""Pure helpers: atomic IO, hashing, dedup, similarity, logging."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, TextIO, Tuple

from .types import EngineError

_CJK_RANGE = "|[\\u4e00-\\u9fff]"
_WORD = re.compile(r"[a-zA-Z0-9_]+" + _CJK_RANGE + "{2,}")
_SENSITIVE = re.compile(r"\b(?:sk|nvapi)-[A-Za-z0-9_-]{12,}\b|\bBearer\s+[A-Za-z0-9._-]{12,}")
# Shape-based failure markers (see `classify_output`): a real traceback header, an
# exception class at line start, or the engine's own degradation prefix.
_TRACEBACK = re.compile(r"Traceback \(most recent call last\)")
_ERROR_HEAD = re.compile(r"^\s*[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Fatal)\b", re.MULTILINE)
_TIMEOUT = re.compile(r"^\s*(?:TIMEOUT|timed?\s*out)\b", re.IGNORECASE | re.MULTILINE)
_FAILURE = re.compile(r"^\s*(?:FAIL(?:ED)?|FATAL)\b", re.IGNORECASE | re.MULTILINE)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def atomic_write_json(path: Path, payload: Any) -> None:
    """Write via temp file + os.replace so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, str(path))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json(path: Path, default: Any = None) -> Any:
    """Read JSON, returning `default` for missing / unreadable / corrupt files.

    v2.3 hardening: a torn or externally-corrupted runtime state file used to
    raise JSONDecodeError and crash the whole dispatch. Runtime state is
    best-effort by nature, so degrade to `default` instead of propagating.
    """
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError, UnicodeError):
        # OSError: locked/removed mid-read; ValueError: JSONDecodeError;
        # UnicodeError: bad bytes. All mean "no trustworthy state" -> default.
        return default


def finite_float(value: Any, default: float = 0.0, *, minimum: float | None = None) -> float:
    """Coerce to a finite float or return `default` (reject NaN / +/-Inf).

    Centralizes the numeric guard used by quota/contract/loader/config so a
    single `float("nan")` can never pass a limit check and poison accounting.
    `minimum`, when given, clamps values below it to `default`.
    """
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(result):
        return default
    if minimum is not None and result < minimum:
        return default
    return result


def tokens(text: str) -> List[str]:
    """Extract capability tokens (ASCII words + CJK runs) from text."""
    return [m.group(0).lower() for m in _WORD.finditer(text or "")]


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    set_a, set_b = set(a), set(b)
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)


def ngrams(text: str, n: int = 2) -> List[str]:
    """Character n-grams;中文/英文混排都能捕捉词面之外的近似信号。"""
    value = (text or "").lower()
    if len(value) < n:
        return [value] if value else []
    return [value[i : i + n] for i in range(len(value) - n + 1)]


def dice(a: Iterable[str], b: Iterable[str]) -> float:
    """Dice coefficient over token multisets; robust for short capability labels."""
    set_a, set_b = set(a), set(b)
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    return 2.0 * len(set_a & set_b) / (len(set_a) + len(set_b))


def hybrid_similarity(
    a: Iterable[str],
    b: Iterable[str],
    config: Any = None,
    idf: Optional[Dict[str, float]] = None,
) -> float:
    """v2.1: lexical Jaccard + char n-gram Dice + optional alias expansion.

    v2.4 adds a third, orthogonal signal: BM25-style IDF-weighted sparse
    overlap (`semantic.weight_sparse`, default 0.0 so every pre-v2.4 score and
    test is bit-identical). Pass the corpus-wide `idf` map from `corpus_idf` to
    down-weight capabilities every skill declares; with `idf=None` the pair
    itself forms a 2-document corpus.

    `config` is duck-typed (Config or dict-like with `.get`). When semantic is
    disabled this degrades to the original Jaccard score, preserving v1/v2
    behaviour and tests.
    """
    set_a, set_b = set(a), set(b)
    if config is None or not bool(_cfg_get(config, "semantic.enabled", True)):
        return jaccard(set_a, set_b)

    synonyms = _cfg_get(config, "semantic.synonyms", {}) or {}
    if isinstance(synonyms, dict) and synonyms:
        # Bidirectional: "alpha -> 甲" also means "甲 -> alpha", so either
        # side of the comparison is normalised into the same canonical set.
        reverse: Dict[str, List[str]] = {}
        for canonical, aliases in synonyms.items():
            for alias in aliases or []:
                reverse.setdefault(str(alias).lower(), []).append(str(canonical).lower())

        def expand(items: set) -> set:
            out = set(items)
            for token in list(items):
                for alias in synonyms.get(token, []) or []:
                    out.add(str(alias).lower())
                for canonical in reverse.get(token, []) or []:
                    out.add(canonical)
            return out

        set_a, set_b = expand(set_a), expand(set_b)

    lexical = jaccard(set_a, set_b)
    if lexical >= 1.0:
        return 1.0
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0

    # v2.3.1: duck-typed configs may bypass Config._validate; guard here too
    # so a NaN weight can never turn overlap into nan (verdict corruption).
    w_lex = finite_float(_cfg_get(config, "semantic.weight_lexical", 0.6), 0.6, minimum=0.0)
    w_ngram = finite_float(_cfg_get(config, "semantic.weight_ngram", 0.4), 0.4, minimum=0.0)
    w_sparse = finite_float(_cfg_get(config, "semantic.weight_sparse", 0.0), 0.0, minimum=0.0)
    total = w_lex + w_ngram + w_sparse
    if total <= 0:
        return lexical

    joined_a = " ".join(sorted(set_a))
    joined_b = " ".join(sorted(set_b))
    ngram_score = 0.5 * dice(ngrams(joined_a, 2), ngrams(joined_b, 2))
    ngram_score += 0.5 * dice(ngrams(joined_a, 3), ngrams(joined_b, 3))
    sparse_score = sparse_similarity(set_a, set_b, idf=idf, config=config)
    return round((w_lex * lexical + w_ngram * ngram_score + w_sparse * sparse_score) / total, 6)


def corpus_idf(docs: Sequence[Iterable[str]], *, min_docs: int = 2) -> Dict[str, float]:
    """Inverse document frequency over a set of capability token sets.

    v2.4: pairwise compare cannot tell "both skills do 搜索" from "both skills do
    the one rare thing only they share". Corpus IDF makes the rare agreement
    worth more than the boilerplate agreement.
    """
    texts = [set(d) for d in docs if d]
    n = max(min_docs, len(texts))
    df: Dict[str, int] = {}
    for text in texts:
        for term in text:
            df[term] = df.get(term, 0) + 1
    return {
        term: math.log(1.0 + (n - count + 0.5) / (count + 0.5)) for term, count in df.items()
    }


def sparse_similarity(
    a: Iterable[str],
    b: Iterable[str],
    idf: Optional[Dict[str, float]] = None,
    config: Any = None,
) -> float:
    """Symmetric, length-normalised BM25 overlap in [0, 1] (stdlib only).

    Capability sets are binary (a skill either declares a capability or not), so
    term frequency is fixed at 1 and the signal comes from IDF weighting plus
    document-length normalisation: a short skill that matches a long one is
    credited more than two long skills sharing the same count of terms.
    """
    set_a, set_b = set(a), set(b)
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0

    k1 = finite_float(_cfg_get(config, "semantic.bm25_k1", 1.2), 1.2, minimum=0.0)
    slope = finite_float(_cfg_get(config, "semantic.bm25_b", 0.75), 0.75, minimum=0.0)
    slope = min(1.0, slope)
    weights = idf if idf else corpus_idf([set_a, set_b], min_docs=2)
    avg_len = (len(set_a) + len(set_b)) / 2.0 or 1.0

    def direction(query: set, doc: set) -> float:
        norm = k1 * (1.0 - slope + slope * len(doc) / avg_len)
        mass = sum(max(0.0, weights.get(term, 0.0)) for term in query)
        if mass <= 0:
            # Every query term is unseen in the corpus: fall back to plain
            # coverage so a brand-new capability pair still scores > 0.
            hits = sum(1 for term in query if term in doc)
            return hits / len(query)
        score = 0.0
        for term in query:
            if term in doc:
                weight = max(0.0, weights.get(term, 0.0))
                score += weight * (k1 + 1.0) / (1.0 + norm)
        return min(1.0, score / mass)

    return round((direction(set_a, set_b) + direction(set_b, set_a)) / 2.0, 6)


def first_line(text: str, limit: int = 200) -> str:
    body = (text or "").strip()
    head = body.splitlines()[0] if body else ""
    return head[:limit]


def classify_output(text: str) -> Tuple[str, str]:
    """Map a runner's free-text return to (kind, reason).

    v2.4: a runner only hands back a string, so "ok=True for anything returned"
    recorded tracebacks and degradation notices as verified work — and the resume
    marker then skipped them. Error detection is shape-based (Traceback header,
    an `XxxError` at line start) rather than keyword-based, so ordinary output
    mentioning "error handling" is not a failure.
    """
    body = (text or "").strip()
    if not body:
        return "empty", "runner returned no output"
    if _TIMEOUT.search(body):
        return "timeout", first_line(body)
    if _TRACEBACK.search(body) or _ERROR_HEAD.search(body):
        return "error", first_line(body)
    if _FAILURE.search(body):
        return "failed", first_line(body)
    return "ok", ""


def backoff_delay(attempt: int, base: float = 0.5, cap: float = 30.0) -> float:
    """Exponential backoff; `attempt` is 1-based (delay before retry 2 = base)."""
    power = max(0, int(attempt) - 1)
    return min(finite_float(cap, 30.0, minimum=0.0), finite_float(base, 0.5, minimum=0.0) * (2**power))


def retry(
    fn: Callable[[], Any],
    *,
    attempts: int = 1,
    base: float = 0.5,
    cap: float = 30.0,
    retry_on: Sequence[str] = ("timeout", "error"),
    classify: Optional[Callable[[Any], Tuple[str, str]]] = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Tuple[Any, int, str]:
    """Call `fn` up to `attempts` times; return (value, attempts_used, kind).

    `kind` is the verdict of `classify` (defaults to `classify_output`) over the
    last value, so callers can distinguish "exhausted retries" from "succeeded".
    Exceptions raised by `fn` count as an "error" attempt and are re-raised once
    the budget is spent — never swallowed.
    """
    tries = max(1, int(attempts))
    judge = classify or classify_output
    allowed = {str(k).lower() for k in retry_on}
    last_kind, last_value = "ok", None
    for used in range(1, tries + 1):
        try:
            last_value = fn()
            last_kind, _ = judge(last_value)
        except Exception as exc:  # noqa: BLE001 - re-raised below when exhausted
            last_value, last_kind = f"{type(exc).__name__}: {exc}", "error"
            if used >= tries:
                raise
        if last_kind not in allowed:
            return last_value, used, last_kind
        if used < tries:
            sleep(backoff_delay(used + 1, base, cap))
    return last_value, tries, last_kind


def _cfg_get(config: Any, dotted: str, default: Any = None) -> Any:
    """Read dotted config from Config-like or plain dict without importing Config."""
    node: Any = config
    if hasattr(config, "get") and not isinstance(config, dict):
        return config.get(dotted, default)
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def dedup(items: Sequence[str]) -> List[str]:
    """Order-preserving dedup."""
    seen = set()
    out: List[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def sanitize(text: str) -> str:
    return _SENSITIVE.sub("***", text)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise EngineError(message)


class Logger:
    """OK/INFO/WARN/FAIL tiers; stderr by default, auto-redacted."""

    _RANK = {"OK": 0, "INFO": 1, "WARN": 2, "FAIL": 3}

    def __init__(self, stream: TextIO | None = None, min_level: str = "OK") -> None:
        import sys

        self._stream: TextIO = stream if stream is not None else sys.stderr
        self._min = self._RANK.get(min_level.upper(), 0)

    def emit(self, level: str, message: str) -> None:
        if self._RANK.get(level, 1) >= self._min:
            print(f"[{level}] {sanitize(message)}", file=self._stream, flush=True)

    def ok(self, message: str) -> None:
        self.emit("OK", message)

    def info(self, message: str) -> None:
        self.emit("INFO", message)

    def warn(self, message: str) -> None:
        self.emit("WARN", message)

    def fail(self, message: str) -> None:
        self.emit("FAIL", message)
