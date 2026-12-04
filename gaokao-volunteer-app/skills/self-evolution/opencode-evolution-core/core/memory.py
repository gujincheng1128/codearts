"""五层记忆系统 — 融合 hermes-agent + mirage-se-v2 + yun-unified"""
import json, sqlite3, time, hashlib
from pathlib import Path
from typing import Optional, Any
from dataclasses import dataclass, field
from datetime import datetime

_MEMORY_MAX_CHARS = 2200
_USER_MAX_CHARS = 1375


@dataclass
class MemoryEntry:
    id: str
    content: str
    role: str = "user"
    scene_type: str = "general"
    metadata: dict = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


class FiveLayerMemory:
    def __init__(self, base_path: str):
        self.base = Path(base_path) / "memory"
        self.base.mkdir(parents=True, exist_ok=True)
        self._init_l0()
        self._init_l1()
        self._init_l2()
        self._init_l3()
        self._init_l4()

    def _init_l0(self):
        self.memory_file = self.base / "MEMORY.md"
        self.user_file = self.base / "USER.md"
        if not self.memory_file.exists():
            self.memory_file.write_text("# MEMORY.md\n\n## 系统记忆\n\n", encoding="utf-8")
        if not self.user_file.exists():
            self.user_file.write_text("# USER.md\n\n## 用户画像\n\n", encoding="utf-8")

    def _init_l1(self):
        self.db_path = self.base / "sessions.db"
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT, role TEXT, content TEXT,
                scene_type TEXT, metadata TEXT
            )
        """)
        try:
            self.conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS sessions_fts USING fts5(
                    content, role, scene_type,
                    content='sessions', content_rowid='id'
                )
            """)
        except sqlite3.OperationalError:
            pass
        self.conn.commit()

    def _init_l2(self):
        self.skills_path = self.base / "skills"
        self.skills_path.mkdir(parents=True, exist_ok=True)
        for d in ["coding", "site_ops", "content"]:
            (self.skills_path / d).mkdir(parents=True, exist_ok=True)

    def _init_l3(self):
        (self.base / "vectors").mkdir(parents=True, exist_ok=True)

    def _init_l4(self):
        self.profile_file = self.base / "user_profile.json"
        if not self.profile_file.exists():
            default = {
                "language": "zh", "tone": "concise", "format": "markdown",
                "preferences": {}, "total_interactions": 0, "common_mistakes": []
            }
            self.profile_file.write_text(json.dumps(default, indent=2, ensure_ascii=False))

    def store(self, layer: str, content: Any, role: str = "user",
              scene_type: str = "general", metadata: dict = None) -> bool:
        meta = metadata or {}
        ts = datetime.now().isoformat()
        try:
            if layer == "L0":
                return self._store_l0(content, ts)
            elif layer == "L1":
                return self._store_l1(content, role, scene_type, meta, ts)
            elif layer == "L2":
                return self._store_l2(content, meta)
            elif layer == "L4":
                return self._store_l4(content)
            return False
        except Exception:
            return False

    def _store_l0(self, content: str, ts: str) -> bool:
        current = self.memory_file.read_text(encoding="utf-8")
        if len(current) < _MEMORY_MAX_CHARS:
            with open(self.memory_file, "a", encoding="utf-8") as f:
                f.write(f"\n## {ts}\n\n{content}\n")
            return True
        return False

    def _store_l1(self, content: str, role: str, scene_type: str,
                  meta: dict, ts: str) -> bool:
        self.conn.execute(
            "INSERT INTO sessions (timestamp, role, content, scene_type, metadata) VALUES (?,?,?,?,?)",
            (ts, role, content, scene_type, json.dumps(meta, ensure_ascii=False))
        )
        self.conn.commit()
        return True

    def _store_l2(self, content: dict, meta: dict) -> bool:
        import yaml
        name = meta.get("skill_name", f"skill_{int(time.time())}")
        domain = meta.get("domain", "coding")
        path = self.skills_path / domain / f"{name}.yaml"
        path.write_text(yaml.dump(content, allow_unicode=True), encoding="utf-8")
        return True

    def _store_l4(self, content: dict) -> bool:
        current = json.loads(self.profile_file.read_text(encoding="utf-8"))
        current.update(content)
        current["total_interactions"] = current.get("total_interactions", 0) + 1
        self.profile_file.write_text(json.dumps(current, indent=2, ensure_ascii=False))
        return True

    def retrieve(self, query: str, layer: str = "L1", limit: int = 5) -> list:
        if layer == "L1":
            cursor = self.conn.execute(
                "SELECT timestamp, role, content, scene_type, metadata FROM sessions "
                "WHERE content LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{query}%", limit)
            )
            return [
                {"timestamp": r[0], "role": r[1], "content": r[2],
                 "scene_type": r[3], "metadata": json.loads(r[4]) if r[4] else {}}
                for r in cursor.fetchall()
            ]
        return []

    def close(self):
        self.conn.close()
