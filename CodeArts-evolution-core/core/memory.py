"""Thread-safe four-layer memory with DCP dream consolidation and 3-D decay.

Layers (behaviour differs, not just names):
- FROZEN: append-only, char-capped, never auto-evicted.
- HOT: working set, capacity-capped, RLock protected.
- WARM: TTL + access based, feeds dream consolidation.
- COLD: long-term, importance gated, SQLite FTS5 (LIKE fallback) + vector index.
- DREAM: relation edges only (no body text).

v1.1.0 retrieval fix. `cold_fts` used to be created inside `search_cold` and
never written to, so the FTS branch matched zero rows *without raising* -- the
LIKE fallback below it therefore never ran either, and COLD recall was silently
empty on every machine that has FTS5 (i.e. all of them). Now the index is
populated on promotion, rebuilt by `reindex_cold()`, and every search path ends
with a bounded scan fallback so "no match" means genuinely no match.
"""

from __future__ import annotations

import sqlite3
import threading
from collections import OrderedDict
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .config import Config
from .retriever import VectorIndex
from .types import MemoryError, MemoryItem, MemoryLayer, now
from .utils import atomic_write_json, finite_float, jaccard, read_json, sanitize_text, tfidf_similarity, tokenize


def _bag(text: str) -> str:
    """Space-joined token stream -- what the FTS5 index actually stores.

    FTS5's unicode61 tokenizer treats a run of Chinese characters as ONE token,
    so indexing raw Chinese text makes single-character queries unmatchable.
    Storing `tokenize()` output (per-character CJK + lowercase words) turns the
    shadow table into a real inverted index for mixed-language memories.
    """
    return " ".join(t for t in tokenize(text) if t)


def _fts_query(tokens: Sequence[str]) -> str:
    """Quote every token so no user-derived term can inject FTS5 syntax."""
    return " OR ".join('"{0}"'.format(str(token).replace('"', '""')) for token in tokens)


class Memory:
    def __init__(self, workspace: Path, config: Config):
        self.workspace = workspace
        self.config = config
        self.root = workspace / "memory"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._frozen: "OrderedDict[str, str]" = OrderedDict()
        self._hot: "OrderedDict[str, MemoryItem]" = OrderedDict()
        self._dream: Dict[str, List[str]] = {}
        self._db_path = self.root / "cold.sqlite3"
        self._init_db()
        self._load_frozen()
        self._vectors = VectorIndex(
            self.root / "vectors.json",
            dim=int(self.config.get("memory.vector_dim", 256)),
        )
        if bool(self.config.get("memory.vector_enabled", True)):
            self._vectors.load()

    # ------------------------------------------------------------------ #
    # SQLite COLD layer
    # ------------------------------------------------------------------ #
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_db(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS cold (
                        key TEXT PRIMARY KEY, content TEXT NOT NULL,
                        importance REAL DEFAULT 5, created_at TEXT NOT NULL
                    )"""
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_cold_key ON cold(key)")
                self._ensure_fts(conn)
        except sqlite3.Error as exc:
            raise MemoryError(f"failed to init cold memory: {exc}") from exc

    @staticmethod
    def _ensure_fts(conn: sqlite3.Connection) -> bool:
        """Create the token-stream shadow table; False when FTS5 is absent."""
        try:
            conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS cold_fts USING fts5(key UNINDEXED, toks)")
            return True
        except sqlite3.OperationalError:
            return False

    @staticmethod
    def _has_fts(conn: sqlite3.Connection) -> bool:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cold_fts'"
        ).fetchone()
        return row is not None

    def _index_row(self, conn: sqlite3.Connection, key: str, content: str) -> None:
        """Keep the FTS shadow row in step with a cold row (idempotent)."""
        if not self._has_fts(conn):
            return
        conn.execute("DELETE FROM cold_fts WHERE key = ?", (key,))
        conn.execute("INSERT INTO cold_fts(key, toks) VALUES(?, ?)", (key, _bag(content)))

    def _load_frozen(self) -> None:
        path = self.root / "frozen.json"
        data = read_json(path, {})
        if isinstance(data, dict):
            for key, value in data.items():
                self._frozen[str(key)] = str(value)

    def _save_frozen(self) -> None:
        atomic_write_json(self.root / "frozen.json", dict(self._frozen))

    # ------------------------------------------------------------------ #
    # FROZEN / HOT
    # ------------------------------------------------------------------ #
    def freeze(self, key: str, content: str) -> None:
        """Write immediately; effective on next session (Hermes frozen snapshot)."""
        limit = int(self.config.get("memory.frozen_char_limit", 2200))
        with self._lock:
            self._frozen[key] = sanitize_text(content)[:limit]
            self._frozen.move_to_end(key)
            self._save_frozen()

    def get_frozen(self) -> str:
        with self._lock:
            return "\n".join(f"{k}: {v}" for k, v in self._frozen.items())

    def put_hot(self, item: MemoryItem) -> None:
        with self._lock:
            capacity = int(self.config.get("memory.hot_capacity", 100))
            self._hot[item.key] = item
            self._hot.move_to_end(item.key)
            while len(self._hot) > capacity:
                self._hot.popitem(last=False)

    def get_hot(self, key: str) -> Optional[MemoryItem]:
        with self._lock:
            item = self._hot.get(key)
            if item is not None:
                item.access_count += 1
                item.accessed_at = now()
                self._hot.move_to_end(key)
            return item

    # ------------------------------------------------------------------ #
    # WARM / COLD
    # ------------------------------------------------------------------ #
    def put_warm(self, item: MemoryItem) -> None:
        with self._lock:
            path = self.root / "warm.json"
            data = read_json(path, {})
            if not isinstance(data, dict):
                data = {}
            payload = item.__dict__.copy()
            for field in ("created_at", "accessed_at"):
                payload[field] = getattr(item, field).isoformat()
            payload["layer"] = MemoryLayer.WARM.value
            data[item.key] = payload
            atomic_write_json(path, data)

    def load_warm(self) -> List[MemoryItem]:
        data = read_json(self.root / "warm.json", {})
        items: List[MemoryItem] = []
        if not isinstance(data, dict):
            return items
        for key, payload in data.items():
            try:
                clean = dict(payload)
                clean["key"] = key
                for field in ("created_at", "accessed_at"):
                    from datetime import datetime

                    clean[field] = datetime.fromisoformat(str(clean[field]))
                items.append(MemoryItem(**clean))
            except (TypeError, ValueError):
                continue  # skip one corrupt row, never poison the whole layer
        return items

    def promote(self, item: MemoryItem) -> bool:
        """WARM -> COLD promotion. Gate: importance >= cold_min_importance."""
        minimum = float(self.config.get("memory.cold_min_importance", 6))
        if item.importance < minimum:
            return False
        content = sanitize_text(item.content)
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO cold(key, content, importance, created_at) VALUES(?,?,?,?)",
                (item.key, content, item.importance, item.created_at.isoformat()),
            )
            self._index_row(conn, item.key, content)
        with self._lock:
            if bool(self.config.get("memory.vector_enabled", True)):
                self._vectors.add(item.key, content)
                self._vectors.save()
        return True

    def reindex_cold(self) -> Dict[str, int]:
        """Rebuild the FTS + vector indexes from the COLD table.

        Needed once for databases written before v1.1.0 (their shadow table is
        empty) and after any external write to cold.sqlite3.
        """
        indexed = 0
        with self._connect() as conn:
            self._ensure_fts(conn)
            if self._has_fts(conn):
                conn.execute("DELETE FROM cold_fts")
            rows = conn.execute("SELECT key, content FROM cold").fetchall()
            for key, content in rows:
                if self._has_fts(conn):
                    self._index_row(conn, key, content)
                indexed += 1
        with self._lock:
            self._vectors.rebuild((key, content) for key, content in rows)
            self._vectors.save()
        return {"cold": len(rows), "fts": indexed, "vectors": len(self._vectors)}

    def _scan_rows(
        self,
        conn: sqlite3.Connection,
        tokens: Sequence[str],
        limit: int,
        min_hits: int = 1,
    ) -> List[Tuple[str, str]]:
        """LIKE scan over COLD: the no-FTS5 path, and the safety net when the
        index is stale. Bounded by `memory.cold_scan_limit`.

        `min_hits` matters because the tokenizer emits one entry per Chinese
        character, so a single 的/在 in a nonsense query would otherwise match
        every row in the table. Requiring agreement on more than one token turns
        the scan into a weak-recall net instead of a noise generator.
        """
        if not tokens:
            return []
        hits = " + ".join("(content LIKE ?)" for _ in tokens)
        where = " OR ".join("content LIKE ?" for _ in tokens)
        params = tuple(f"%{t}%" for t in tokens) + tuple(f"%{t}%" for t in tokens) + (max(1, min_hits), limit)
        return conn.execute(
            f"SELECT key, content FROM cold WHERE ({where}) AND ({hits}) >= ? LIMIT ?", params
        ).fetchall()

    def _scan_min_hits(self, tokens: Sequence[str]) -> int:
        """How many query tokens a scanned row must agree on to be recalled."""
        return min(2, len(tokens))

    def _index_behind(self, conn: sqlite3.Connection) -> bool:
        """True when COLD holds rows the FTS shadow table has never seen."""
        if not self._has_fts(conn):
            return True
        cold = conn.execute("SELECT COUNT(*) FROM cold").fetchone()[0]
        indexed = conn.execute("SELECT COUNT(*) FROM cold_fts").fetchone()[0]
        return indexed < cold

    def search_cold(self, query: str, limit: int = 5) -> List[Tuple[str, str, float]]:
        """FTS5 over the token stream, LIKE fallback, bounded scan as last resort.

        Returns (key, content, jaccard) sorted by score. Never throws on no match.

        The scan is not only the no-FTS5 path: when the shadow table is behind
        (a row written straight into `cold.sqlite3`, or a pre-v1.1.0 database),
        an FTS MATCH that finds *something* still misses the unindexed rows, so
        both result sets are merged rather than treated as either/or.
        """
        tokens = [t for t in tokenize(query) if t]
        if not tokens or limit <= 0:
            return []
        fetch = max(limit * 4, limit)
        scan = int(self.config.get("memory.cold_scan_limit", 500))
        rows: List[Tuple[str, str]] = []
        try:
            with self._connect() as conn:
                stale = True
                if self._ensure_fts(conn):
                    stale = self._index_behind(conn)
                    try:
                        rows = conn.execute(
                            "SELECT c.key, c.content FROM cold_fts f "
                            "JOIN cold c ON c.key = f.key WHERE cold_fts MATCH ? LIMIT ?",
                            (_fts_query(tokens), fetch),
                        ).fetchall()
                    except sqlite3.OperationalError:
                        rows = []
                if not rows or stale:
                    seen = {key for key, _ in rows}
                    rows.extend(
                        (key, content)
                        for key, content in self._scan_rows(
                            conn, tokens, min(fetch, scan), self._scan_min_hits(tokens)
                        )
                        if key not in seen
                    )
        except sqlite3.Error as exc:
            raise MemoryError(f"cold search failed: {exc}") from exc
        query_tokens = set(tokens)
        min_hits = self._scan_min_hits(tokens)
        scored = []
        for key, content in rows:
            row_tokens = set(tokenize(content))
            # "No match" must mean genuinely no match. A one-character overlap
            # (的 / 在 / a shared ascii letter) is not evidence the memory is
            # about this query, so both the FTS and the scan path answer to the
            # same agreement requirement instead of only the scan.
            if len(query_tokens & row_tokens) < min_hits:
                continue
            scored.append((key, content, jaccard(query_tokens, row_tokens)))
        scored.sort(key=lambda row: (-row[2], row[0]))
        return [(key, content, round(score, 6)) for key, content, score in scored[:limit]]

    def search_hybrid(self, query: str, limit: int = 5) -> List[Tuple[str, str, float]]:
        """Fuse lexical recall with vector recall, then re-rank on both signals.

        Jaccard is a bag-of-characters overlap, so it cannot separate a memory
        about migrating C-drive data from one about generic backup strategy when
        they share a few characters. The hashed embedder adds character bigrams
        and word adjacency; TF-IDF re-scores the merged candidate pair-wise.
        """
        tokens = [t for t in tokenize(query) if t]
        if not tokens or limit <= 0:
            return []
        wide = max(limit * 3, 10)
        lexical = self.search_cold(query, limit=wide)
        floor = finite_float(self.config.get("memory.min_vector_score", 0.2), 0.2, minimum=0.0)
        with self._lock:
            raw_vectors = self._vectors.search(query, limit=wide) if len(self._vectors) else []
        # Cosine top-k always returns its best `limit` rows, however weak: without
        # a floor a nonsense query still "finds" three memories. On the measured
        # corpus a genuine topic match scores >=0.40 and noise sits near 0.05.
        vector_hits = [(key, score) for key, score in raw_vectors if score >= floor]
        w_lex = float(self.config.get("memory.weight_lexical", 0.5))
        w_vec = float(self.config.get("memory.weight_vector", 0.3))
        w_tfidf = float(self.config.get("memory.weight_tfidf", 0.2))
        total = w_lex + w_vec + w_tfidf
        if total <= 0:
            return lexical[:limit]

        merged: Dict[str, Dict[str, Any]] = {}
        for key, content, score in lexical:
            merged[key] = {"content": content, "lex": score}
        vector_scores = {key: max(0.0, score) for key, score in vector_hits}
        missing = [key for key in vector_scores if key not in merged]
        if missing:
            try:
                with self._connect() as conn:
                    marks = ",".join("?" for _ in missing)
                    for key, content in conn.execute(
                        f"SELECT key, content FROM cold WHERE key IN ({marks})", tuple(missing)
                    ).fetchall():
                        merged.setdefault(key, {"content": content, "lex": 0.0})
            except sqlite3.Error as exc:
                raise MemoryError(f"hybrid recall failed: {exc}") from exc

        query_tokens = set(tokens)
        results: List[Tuple[str, str, float]] = []
        for key, entry in merged.items():
            content = str(entry.get("content", ""))
            lex = entry.get("lex", 0.0) or jaccard(query_tokens, set(tokenize(content)))
            score = (
                w_lex * float(lex)
                + w_vec * vector_scores.get(key, 0.0)
                + w_tfidf * tfidf_similarity(query, content)
            ) / total
            results.append((key, content, round(min(1.0, score), 6)))
        results.sort(key=lambda row: (-row[2], row[0]))
        return results[:limit]

    # ------------------------------------------------------------------ #
    # DCP dream consolidation (REPLAY -> FILTER -> LINK -> COMPRESS -> SURFACE)
    # ------------------------------------------------------------------ #
    def dream_consolidate(self) -> Dict[str, object]:
        items = self.load_warm()
        replayed = len(items)

        # FILTER: score = importance(0-10) * (1 + emotion/5); <3 drop, >=7 keep
        kept: List[MemoryItem] = []
        discarded = 0
        for item in items:
            score = item.importance * (1.0 + item.emotion / 5.0)
            if score < 3.0:
                discarded += 1
            elif score >= 7.0:
                kept.append(item)
                self.promote(item)

        # LINK: build relation edges via token overlap (no body text in DREAM)
        with self._lock:
            self._dream.clear()
            for i, left in enumerate(kept):
                left_tokens = set(tokenize(left.content))
                for right in kept[i + 1 :]:
                    if jaccard(left_tokens, tokenize(right.content)) >= 0.3:
                        self._dream.setdefault(left.key, []).append(right.key)
                        self._dream.setdefault(right.key, []).append(left.key)
            atomic_write_json(self.root / "dream.json", self._dream)

        # COMPRESS: remove promoted items from WARM beyond TTL
        ttl_days = int(self.config.get("memory.warm_ttl_days", 7))
        cutoff = now() - timedelta(days=ttl_days)
        remaining = [
            item
            for item in items
            if item not in kept or item.accessed_at >= cutoff
        ]
        atomic_write_json(
            self.root / "warm.json",
            {item.key: item.__dict__ for item in remaining},
        )

        # SURFACE: next-session preload list
        surface = sorted(
            (item.key for item in kept),
            key=lambda key: len(self._dream.get(key, [])),
            reverse=True,
        )[:10]
        return {
            "replayed": replayed,
            "kept": len(kept),
            "discarded": discarded,
            "edges": sum(len(v) for v in self._dream.values()) // 2,
            "surface": surface,
        }

    # ------------------------------------------------------------------ #
    # 3-D decay (huxia-core): days / access count / success rate
    # ------------------------------------------------------------------ #
    def decay(self) -> Dict[str, Any]:
        days = int(self.config.get("memory.decay_days", 30))
        min_access = int(self.config.get("memory.decay_min_access", 2))
        min_success = float(self.config.get("memory.decay_min_success_rate", 0.5))
        cutoff = now() - timedelta(days=days)
        items = self.load_warm()
        decayed: List[MemoryItem] = []
        reasons: Dict[str, int] = {}
        for item in items:
            reason = ""
            if item.accessed_at < cutoff:
                reason = "long_unaccessed"
            elif item.access_count < min_access:
                reason = "low_frequency"
            elif item.success_rate < min_success:
                reason = "low_success_rate"
            if reason:
                item.decayed = True
                item.decay_reason = reason
                reasons[reason] = reasons.get(reason, 0) + 1
            decayed.append(item)
        atomic_write_json(
            self.root / "warm.json",
            {item.key: item.__dict__ for item in decayed},
        )
        return {"total": len(decayed), "by_reason": reasons}

    def update_success_rate(self, key: str, success: bool) -> None:
        with self._lock:
            item = self._hot.get(key)
            if item is None:
                return
            total = max(1, item.access_count)
            item.success_rate = (item.success_rate * (total - 1) + (1.0 if success else 0.0)) / total

    def stats(self) -> Dict[str, int]:
        with self._lock:
            with self._connect() as conn:
                cold = conn.execute("SELECT COUNT(*) FROM cold").fetchone()[0]
                fts = (
                    conn.execute("SELECT COUNT(*) FROM cold_fts").fetchone()[0]
                    if self._has_fts(conn)
                    else 0
                )
            return {
                "frozen": len(self._frozen),
                "hot": len(self._hot),
                "warm": len(self.load_warm()),
                "cold": cold,
                "cold_indexed": fts,
                "vectors": len(self._vectors),
                "dream_edges": sum(len(v) for v in self._dream.values()) // 2,
            }
