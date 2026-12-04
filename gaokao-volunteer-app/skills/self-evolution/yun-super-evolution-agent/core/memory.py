"""
memory.py — 七层记忆系统 (Seven-Layer Memory System)
"""

import json
import time
import os
import sqlite3
import hashlib
import logging
from dataclasses import dataclass, field
from typing import Optional, Any
from collections import deque

logger = logging.getLogger("yun_evolution.memory")

SIMILARITY_MEMORIES: dict[str, list["MemoryItem"]] = {}


@dataclass
class MemoryItem:
    """A single memory entry."""
    text: str
    level: str  # frozen | hot | warm | cold
    similarity: float = 0.0
    source: str = "auto"
    timestamp: float = 0.0
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()

    @property
    def key(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "text": self.text[:100],
            "level": self.level,
            "similarity": self.similarity,
            "source": self.source,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


class MemoryLayer:
    """Represents one of the seven memory layers (L0–L6)."""

    def __init__(self, name: str, config: dict, base_path: str):
        self.name = name
        self.enabled = config.get("enabled", True)
        self.base_path = base_path
        self.items: list[MemoryItem] = []

    def store(self, item: MemoryItem) -> bool:
        if not self.enabled:
            return False
        self.items.append(item)
        return True

    def recall(self, query: str, top_k: int = 5) -> list[MemoryItem]:
        if not self.enabled:
            return []
        scored = [(self._similarity(query, i.text), i) for i in self.items]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for score, item in scored[:top_k] if score > 0.1]

    def _similarity(self, q1: str, q2: str) -> float:
        """Simple Jaccard+TF-like similarity for in-memory recall."""
        s1, s2 = set(q1.lower().split()), set(q2.lower().split())
        if not s1 or not s2:
            return 0.0
        return len(s1 & s2) / len(s1 | s2)


class MemorySystem:
    """Seven-layer memory system.

    L0: Frozen system prompt memory (MEMORY.md, USER.md)
    L1: Session archive (SQLite + FTS5)
    L2: Skill repository (skills/{domain}/*.yaml)
    L3: Vector retrieval (TF-IDF / LanceDB)
    L4: User profile (user_profile.json)
    L5: Working memory (working_memory.json)
    L6: Meta memory (meta_memory.json)
    """

    def __init__(self, config: dict, skills_dir: str = "skills"):
        self.config = config.get("memory", {})
        self.enabled = self.config.get("enabled", True)
        self.base_path = self.config.get("base_path", "./data/memory")
        self.skills_dir = skills_dir

        self.layers: dict[str, MemoryLayer] = {}
        self._init_layers()
        self._working_memory: deque = deque(maxlen=self.config.get("L5", {}).get("max_items", 100))

    def _init_layers(self):
        """Initialize all seven memory layers from config."""
        layer_configs = [
            ("L0", "frozen"),
            ("L1", "archive"),
            ("L2", "skills"),
            ("L3", "vector"),
            ("L4", "profile"),
            ("L5", "working"),
            ("L6", "meta"),
        ]
        for layer_key, layer_name in layer_configs:
            cfg = self.config.get(layer_key, {})
            if cfg.get("enabled", True):
                self.layers[layer_key] = MemoryLayer(
                    name=layer_name,
                    config=cfg,
                    base_path=self.base_path,
                )

    def remember(self, text: str, level: str = "warm",
                 source: str = "auto", metadata: dict = None) -> bool:
        """Store a memory at the appropriate level.

        Args:
            text: Memory content to store.
            level: Target level (frozen / hot / warm / cold).
            source: Source identifier.
            metadata: Optional metadata dict.

        Returns:
            True if stored successfully.
        """
        if not self.enabled or not text:
            return False

        item = MemoryItem(
            text=text,
            level=level,
            source=source,
            metadata=metadata or {},
        )

        # L5: Always in working memory (most recent)
        if "L5" in self.layers:
            self._working_memory.appendleft(item.to_dict())
            self._save_working_memory()

        # L1, L3: For warm/hot memories
        if level in ("warm", "hot"):
            if "L1" in self.layers:
                self._save_archive(item)
            if "L3" in self.layers:
                self._save_vector(item)

        # L4: Update profile for relevant metadata
        if metadata and "L4" in self.layers:
            self._update_profile(item)

        logger.debug(f"Remembered: level={level}, text={text[:60]}...")
        return True

    def recall(self, query: str, top_k: int = 5) -> list[MemoryItem]:
        """Search across all layers for matching memories.

        Args:
            query: Search query string.
            top_k: Max results.

        Returns:
            Sorted list of MemoryItem matches, highest similarity first.
        """
        if not self.enabled or not query:
            return []

        results: list[MemoryItem] = []

        # L5: Working memory first (fastest)
        if "L5" in self.layers:
            for entry in self._working_memory:
                item = MemoryItem(
                    text=entry.get("text", ""),
                    level="warm",
                    metadata=entry.get("metadata", {}),
                    timestamp=entry.get("timestamp", 0),
                )
                item.similarity = MemorySystem._jaccard(query, item.text)
                results.append(item)

        # L4: User profile
        if "L4" in self.layers:
            profile = self._load_profile()
            for key, val in profile.items():
                item = MemoryItem(
                    text=f"{key}: {val}",
                    level="frozen",
                    source="profile",
                )
                item.similarity = MemorySystem._jaccard(query, f"{key} {val}")
                results.append(item)

        # L1: Archive DB
        if "L1" in self.layers:
            archive_results = self._search_archive(query)
            for text, sim, ts in archive_results:
                item = MemoryItem(
                    text=text, level="cold",
                    similarity=sim, timestamp=ts,
                )
                results.append(item)

        # Sort and deduplicate
        seen_keys = set()
        deduped = []
        for item in sorted(results, key=lambda x: x.similarity, reverse=True):
            k = item.key
            if k not in seen_keys:
                seen_keys.add(k)
                deduped.append(item)

        return deduped[:top_k]

    def get_stats(self) -> dict:
        """Get memory system statistics."""
        return {
            "enabled": self.enabled,
            "layers": {
                k: {
                    "enabled": v.enabled,
                    "items": len(v.items) + (
                        len(self._working_memory) if k == "L5" else 0
                    ),
                }
                for k, v in self.layers.items()
            },
            "working_memory_size": len(self._working_memory),
        }

    # ---- Private persistence methods ----

    def _get_db_path(self) -> str:
        cfg = self.config.get("L1", {})
        return cfg.get("db_path", os.path.join(self.base_path, "sessions.db"))

    def _save_archive(self, item: MemoryItem):
        """Store in SQLite archive."""
        db_path = self._get_db_path()
        try:
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            conn = sqlite3.connect(db_path)
            conn.execute(
                """CREATE TABLE IF NOT EXISTS sessions (
                    key TEXT PRIMARY KEY, text TEXT, level TEXT,
                    source TEXT, timestamp REAL, metadata TEXT
                )"""
            )
            conn.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?)",
                (item.key, item.text, item.level, item.source,
                 item.timestamp, json.dumps(item.metadata, ensure_ascii=False)),
            )
            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning(f"Archive save failed: {e}")

    def _search_archive(self, query: str) -> list[tuple[str, float, float]]:
        """Search SQLite archive with basic keyword matching."""
        results = []
        db_path = self._get_db_path()
        if not os.path.exists(db_path):
            return results
        try:
            conn = sqlite3.connect(db_path)
            rows = conn.execute(
                "SELECT text, timestamp FROM sessions ORDER BY timestamp DESC LIMIT 50"
            ).fetchall()
            conn.close()
            for text, ts in rows:
                sim = MemorySystem._jaccard(query, text)
                if sim > 0.1:
                    results.append((text, sim, ts))
        except Exception:
            pass
        return results

    def _save_vector(self, item: MemoryItem):
        """Store in vector DB. Currently a no-op for LanceDB setup."""
        pass

    def _load_profile(self) -> dict:
        """Load user profile from JSON."""
        path = self.config.get("L4", {}).get(
            "profile_file",
            os.path.join(self.base_path, "user_profile.json"),
        )
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _update_profile(self, item: MemoryItem):
        """Update user profile from stored memory."""
        path = self.config.get("L4", {}).get(
            "profile_file",
            os.path.join(self.base_path, "user_profile.json"),
        )
        try:
            profile = self._load_profile()
            meta = item.metadata or {}
            if "intent" in meta:
                intents = profile.setdefault("intents", [])
                if meta["intent"] not in intents:
                    intents.append(meta["intent"])
            if "quality_score" in meta:
                scores = profile.setdefault("quality_scores", [])
                scores.append(meta["quality_score"])
                scores[:] = scores[-50:]  # Keep last 50
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Profile update failed: {e}")

    def _save_working_memory(self):
        """Persist working memory to disk."""
        path = self.config.get("L5", {}).get(
            "working_memory_file",
            os.path.join(self.base_path, "working_memory.json"),
        )
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(list(self._working_memory), f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.warning(f"Working memory save failed: {e}")

    @staticmethod
    def _jaccard(a: str, b: str) -> float:
        """Jaccard similarity between two strings."""
        tokens_a = set(a.lower().split())
        tokens_b = set(b.lower().split())
        if not tokens_a or not tokens_b:
            return 0.0
        return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
