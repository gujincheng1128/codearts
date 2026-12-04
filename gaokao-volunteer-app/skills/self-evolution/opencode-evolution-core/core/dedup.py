"""去重引擎 — 修复原版 hash 重复插入 bug"""
import hashlib
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class DedupResult:
    is_duplicate: bool
    entry_id: Optional[str]
    similarity: float
    action: str  # created | updated | skipped


class DeduplicationEngine:
    def __init__(self, threshold: float = 0.85):
        self._entries: dict[str, dict] = {}
        self._hash_index: dict[str, str] = {}
        self._threshold = threshold

    def check(self, content: str, scene_type: str = "general",
              intent: str = "") -> DedupResult:
        content_hash = self._hash(content, scene_type)

        if content_hash in self._hash_index:
            eid = self._hash_index[content_hash]
            if eid in self._entries:
                self._entries[eid]["use_count"] += 1
                self._entries[eid]["last_used"] = datetime.now().isoformat()
                return DedupResult(True, eid, 1.0, "updated")

        best_id, best_sim = None, 0.0
        for eid, entry in self._entries.items():
            if entry.get("scene_type") != scene_type:
                continue
            sim = self._jaccard(content, entry["content"])
            if sim > best_sim:
                best_sim = sim
                best_id = eid

        if best_id and best_sim >= self._threshold:
            self._entries[best_id]["use_count"] += 1
            self._entries[best_id]["last_used"] = datetime.now().isoformat()
            return DedupResult(True, best_id, best_sim, "updated")

        new_id = content_hash
        self._entries[new_id] = {
            "id": new_id, "content": content, "scene_type": scene_type,
            "intent": intent, "use_count": 1, "keywords": self._extract(content),
            "created_at": datetime.now().isoformat(),
            "last_used": datetime.now().isoformat(),
        }
        self._hash_index[content_hash] = new_id
        return DedupResult(False, new_id, 1.0, "created")

    @staticmethod
    def _hash(content: str, scene_type: str) -> str:
        raw = f"{scene_type}:{content}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    @staticmethod
    def _jaccard(t1: str, t2: str) -> float:
        w1 = set(t1.lower().split())
        w2 = set(t2.lower().split())
        if not w1 or not w2:
            return 0.0
        return len(w1 & w2) / len(w1 | w2)

    @staticmethod
    def _extract(text: str) -> list:
        stop = {"的", "是", "在", "了", "和", "与", "或", "这", "那", "一个", "可以", "需要"}
        words = [w for w in text.lower().split() if w not in stop and len(w) > 1]
        return list(dict.fromkeys(words))[:10]

    def get_stats(self) -> dict:
        total = len(self._entries)
        deduped = sum(1 for e in self._entries.values() if e["use_count"] > 1)
        return {
            "total_entries": total,
            "deduplicated_entries": deduped,
            "dedup_rate": round(deduped / max(total, 1), 3),
        }
