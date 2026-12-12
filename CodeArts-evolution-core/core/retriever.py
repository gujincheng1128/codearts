"""Offline retrieval: hashed feature embedder + persistent cosine index.

Stdlib only, no numpy, no model download, no network. huxia-core ships a TF-IDF
embedder and a simple vector store, but its production path needs numpy; this is
the dependency-free equivalent -- and it is what yun-evo-core's COLD layer was
missing (it could only re-score a candidate set with bag-of-chars Jaccard, which
cannot tell "迁移数据到G盘" from "数据备份策略" beyond shared characters).

Two deliberate choices:

* **Feature hashing** instead of a vocabulary. A persisted vocabulary must be
  rebuilt whenever new terms appear; a hashed vector is stable, fixed-width, and
  a new term simply occupies a bucket. Collisions cost a little precision and no
  availability.
* **Char bigrams + word bigrams** alongside unigrams. Unigrams alone make the
  score order-insensitive; bigrams are what lets "验收门控" and "门控验收" be
  distinguished at all.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

_CJK = re.compile("[\\u4e00-\\u9fff]")
_WORD = re.compile(r"[a-zA-Z0-9_]+")


def _features(text: str) -> List[str]:
    """Unigrams (CJK char + ascii word) plus local bigrams over both streams."""
    if not text:
        return []
    lowered = text.lower()
    cjk = _CJK.findall(lowered)
    words = _WORD.findall(lowered)
    feats: List[str] = [f"c:{ch}" for ch in cjk] + [f"w:{w}" for w in words]
    feats += [f"cc:{a}{b}" for a, b in zip(cjk, cjk[1:])]
    feats += [f"ww:{a}_{b}" for a, b in zip(words, words[1:])]
    return feats


def embed(text: str, dim: int = 256) -> List[float]:
    """Hashing-trick embedding, L2-normalised so dot == cosine.

    Sign bits stop different features from piling onto the same bucket and
    inflating a similarity that has no real overlap.
    """
    size = max(16, int(dim))
    vec = [0.0] * size
    for feature in _features(text):
        digest = hashlib.md5(feature.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % size
        vec[bucket] += 1.0 if digest[4] & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]


def cosine(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    return max(-1.0, min(1.0, sum(a * b for a, b in zip(vec_a, vec_b))))


class VectorIndex:
    """JSON-persisted key -> unit vector store with cosine top-k lookup."""

    def __init__(self, path: Optional[Path] = None, dim: int = 256):
        self.path = path
        self.dim = max(16, int(dim))
        self.vectors: Dict[str, List[float]] = {}

    def __len__(self) -> int:
        return len(self.vectors)

    def add(self, key: str, text: str) -> None:
        self.vectors[str(key)] = embed(text, self.dim)

    def remove(self, key: str) -> None:
        self.vectors.pop(str(key), None)

    def search(self, text: str, limit: int = 5) -> List[Tuple[str, float]]:
        """Brute-force cosine: honest for a few thousand memories, no false recall."""
        if not self.vectors or limit <= 0:
            return []
        query = embed(text, self.dim)
        scored = [(key, cosine(query, vec)) for key, vec in self.vectors.items()]
        scored.sort(key=lambda item: (-item[1], item[0]))
        return [(key, round(score, 6)) for key, score in scored[:limit]]

    def save(self) -> bool:
        if self.path is None:
            return False
        payload = {"dim": self.dim, "vectors": self.vectors}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False)
        tmp.replace(self.path)
        return True

    def load(self) -> int:
        """Load a persisted index; a corrupt or mismatched file means empty, not an error."""
        if self.path is None or not self.path.exists():
            return 0
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError, UnicodeError):
            self.vectors = {}
            return 0
        if not isinstance(payload, dict):
            self.vectors = {}
            return 0
        stored_dim = payload.get("dim")
        vectors = payload.get("vectors")
        if not isinstance(vectors, dict):
            self.vectors = {}
            return 0
        if stored_dim != self.dim:
            # A different width means a different embedder generation; mixing
            # generations would silently produce meaningless scores.
            self.vectors = {}
            return 0
        self.vectors = {
            str(key): [float(v) for v in value]
            for key, value in vectors.items()
            if isinstance(value, list) and len(value) == self.dim
        }
        return len(self.vectors)

    def rebuild(self, items: Iterable[Tuple[str, str]]) -> int:
        """Rebuild from (key, text) pairs; returns the indexed count."""
        self.vectors = {}
        count = 0
        for key, text in items:
            self.add(key, text)
            count += 1
        return count
