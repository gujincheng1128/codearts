"""
七层记忆系统 - 融合优化版

L0 会话记忆: 瞬时
L1 HOT: 内存缓存
L2 WARM: 每日笔记 (7天)
L3 COLD: 长期记忆 MEMORY.md
L4 SOUL: 身份价值观 SOUL.md
L5 语义记忆: SQLite+FTS5
L6 技能库: 结构化工作流
L7 元记忆: 进化日志
"""
import json
import sqlite3
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from contextlib import contextmanager
from functools import lru_cache

_log = logging.getLogger("UnifiedMemory")


@dataclass
class MemoryEntry:
    """记忆条目"""
    id: str
    content: str
    metadata: Dict = field(default_factory=dict)
    timestamp: str = ""
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


class FileMemory:
    """文件级记忆系统 L0-L4"""
    
    def __init__(self, base_path: Path):
        self.base_path = base_path
        self.warm_path = base_path / "memory"
        self.cold_file = base_path / "MEMORY.md"
        self.soul_file = base_path / "SOUL.md"
        self.warm_path.mkdir(parents=True, exist_ok=True)
        self._hot_cache: List[Dict] = []
    
    def add_hot(self, content: str, metadata: Dict = None) -> str:
        memory_id = f"hot_{datetime.now().strftime('%H%M%S')}_{len(self._hot_cache)}"
        self._hot_cache.append({
            "id": memory_id,
            "content": content,
            "metadata": metadata or {},
            "timestamp": datetime.now().isoformat(),
        })
        return memory_id
    
    def get_hot(self, query: str = None, limit: int = 10) -> List[Dict]:
        cache = self._hot_cache
        if query is None:
            return cache[-limit:]
        results = [m for m in reversed(cache) if query.lower() in m["content"].lower()]
        return results[:limit]
    
    def clear_hot(self):
        self._hot_cache.clear()
    
    def add_warm(self, content: str, date: str = None) -> str:
        date = date or datetime.now().strftime("%Y-%m-%d")
        warm_file = self.warm_path / f"{date}.md"
        timestamp = datetime.now().strftime("%H:%M")
        entry = f"\n### {timestamp}\n{content}\n"
        warm_file.write_text(entry, encoding="utf-8")
        return str(warm_file)
    
    def get_warm(self, days: int = 7) -> Dict[str, str]:
        memories = {}
        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            warm_file = self.warm_path / f"{date}.md"
            if warm_file.exists():
                memories[date] = warm_file.read_text(encoding="utf-8")
        return memories
    
    def search_warm(self, query: str, days: int = 30) -> List[Dict]:
        results = []
        query_lower = query.lower()
        for i in range(days):
            date = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            warm_file = self.warm_path / f"{date}.md"
            if warm_file.exists() and query_lower in warm_file.read_text(encoding="utf-8").lower():
                results.append({"date": date, "file": str(warm_file)})
        return results
    
    def add_cold(self, content: str, section: str = None) -> bool:
        if not self.cold_file.exists():
            self.cold_file.write_text("# MEMORY.md - 长期记忆\n\n", encoding="utf-8")
        existing = self.cold_file.read_text(encoding="utf-8")
        if content.strip() in existing:
            return False
        new_content = f"\n## {section}\n{content}\n" if section else f"\n{content}\n"
        with open(self.cold_file, "a", encoding="utf-8") as f:
            f.write(new_content)
        return True
    
    def get_cold(self) -> str:
        return self.cold_file.read_text(encoding="utf-8") if self.cold_file.exists() else ""
    
    def search_cold(self, query: str) -> List[Dict]:
        if not self.cold_file.exists():
            return []
        content = self.cold_file.read_text(encoding="utf-8")
        lines = content.split("\n")
        results, current_section = [], "Root"
        query_lower = query.lower()
        for i, line in enumerate(lines):
            if line.startswith("## "):
                current_section = line[3:].strip()
            if query_lower in line.lower():
                start, end = max(0, i - 2), min(len(lines), i + 3)
                results.append({
                    "section": current_section,
                    "line_number": i + 1,
                    "context": "\n".join(lines[start:end]),
                })
        return results
    
    def get_soul(self) -> str:
        return self.soul_file.read_text(encoding="utf-8") if self.soul_file.exists() else ""
    
    def update_soul(self, content: str) -> bool:
        self.soul_file.write_text(content, encoding="utf-8")
        return True
    
    def consolidate(self):
        important = [m for m in self._hot_cache if m.get("metadata", {}).get("important", False)]
        if not important:
            return
        date = datetime.now().strftime("%Y-%m-%d")
        warm_file = self.warm_path / f"{date}.md"
        with open(warm_file, "a", encoding="utf-8") as f:
            f.write("\n## 会话总结\n")
            for m in important:
                f.write(f"- {m['content']}\n")


class SemanticMemory:
    """SQLite + FTS5 语义记忆层 L5"""
    
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def _init_db(self):
        with self._conn() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    metadata TEXT,
                    score REAL DEFAULT 1.0,
                    category TEXT DEFAULT 'general',
                    tags TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            try:
                cursor.execute("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts 
                    USING fts5(content, content=memories, content_rowid=id)
                """)
                for trigger in ["ai", "ad", "au"]:
                    cursor.execute(self._get_trigger_sql(trigger))
            except sqlite3.OperationalError:
                pass
            conn.commit()
    
    def _get_trigger_sql(self, trigger_type: str) -> str:
        if trigger_type == "ai":
            return """
                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                    INSERT INTO memories_fts(rowid, content) VALUES (new.id, new.content);
                END
            """
        elif trigger_type == "ad":
            return """
                CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, content) VALUES ('delete', old.id, old.content);
                END
            """
        else:
            return """
                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, content) VALUES ('delete', old.id, old.content);
                    INSERT INTO memories_fts(rowid, content) VALUES (new.id, new.content);
                END
            """
    
    def add(self, content: str, metadata: Dict = None, score: float = 1.0,
            category: str = "general", tags: List[str] = None) -> int:
        now = datetime.now().isoformat()
        with self._conn() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO memories (content, metadata, score, category, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (content, json.dumps(metadata or {}, ensure_ascii=False), score,
                  category, ",".join(tags or []), now, now))
            conn.commit()
            return cursor.lastrowid
    
    def search(self, query: str, top_k: int = 10, category: str = None) -> List[Dict]:
        with self._conn() as conn:
            sql = """
                SELECT m.id, m.content, m.metadata, m.score, m.category, m.tags, m.created_at
                FROM memories m
                JOIN memories_fts f ON m.id = f.rowid
                WHERE memories_fts MATCH ?
            """
            params = [query]
            if category:
                sql += " AND m.category = ?"
                params.append(category)
            sql += " ORDER BY rank LIMIT ?"
            params.append(top_k)
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_dict(row) for row in rows]
    
    def _row_to_dict(self, row) -> Dict:
        try:
            meta = json.loads(row["metadata"])
        except:
            meta = {}
        return {
            "id": row["id"],
            "content": row["content"],
            "metadata": meta,
            "score": row["score"],
            "category": row["category"],
            "tags": row["tags"].split(",") if row["tags"] else [],
            "created_at": row["created_at"],
        }
    
    def get_by_id(self, entry_id: int) -> Optional[Dict]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM memories WHERE id = ?", (entry_id,)).fetchone()
            return self._row_to_dict(row) if row else None
    
    def delete(self, entry_id: int) -> bool:
        with self._conn() as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (entry_id,))
            conn.commit()
            return True
    
    def get_stats(self) -> Dict:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            by_category = conn.execute(
                "SELECT category, COUNT(*) FROM memories GROUP BY category"
            ).fetchall()
            return {"total": total, "by_category": dict(by_category)}


class SkillLibrary:
    """技能库 L6"""
    
    def __init__(self, base_path: Path):
        self.base_path = base_path / "skills"
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    def store(self, skill_data: Dict) -> str:
        skill_id = skill_data.get("id", f"skill_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        skill_data["stored_at"] = datetime.now().isoformat()
        skill_file = self.base_path / f"{skill_id}.json"
        skill_file.write_text(json.dumps(skill_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return skill_id
    
    def get(self, skill_id: str) -> Optional[Dict]:
        skill_file = self.base_path / f"{skill_id}.json"
        if skill_file.exists():
            return json.loads(skill_file.read_text(encoding="utf-8"))
        return None
    
    def list_all(self) -> List[Dict]:
        return [json.loads(f.read_text(encoding="utf-8")) for f in self.base_path.glob("*.json")]


class MetaMemory:
    """元记忆 L7 - 进化日志"""
    
    def __init__(self, log_dir: Path):
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
    
    def log_evolution(self, entry: Dict):
        log_file = self.log_dir / f"{datetime.now().strftime('%Y-%m-%d')}.json"
        entry["logged_at"] = datetime.now().isoformat()
        logs = []
        if log_file.exists():
            logs = json.loads(log_file.read_text(encoding="utf-8"))
        logs.append(entry)
        log_file.write_text(json.dumps(logs, ensure_ascii=False, indent=2), encoding="utf-8")
    
    def get_evolution_log(self, date: str = None) -> List[Dict]:
        date = date or datetime.now().strftime("%Y-%m-%d")
        log_file = self.log_dir / f"{date}.json"
        if log_file.exists():
            return json.loads(log_file.read_text(encoding="utf-8"))
        return []


class UnifiedMemory:
    """统一记忆系统 - 七层记忆架构"""
    
    def __init__(self, base_path: str = None):
        from config import get_config
        config = get_config(base_path)
        self.base_path = config.memory_dir
        
        self.file_memory = FileMemory(self.base_path)
        self.semantic_memory = SemanticMemory(config.db_path)
        self.skill_library = SkillLibrary(self.base_path)
        self.meta_memory = MetaMemory(self.base_path / "evolution_logs")
        
        _log.info(f"UnifiedMemory 初始化完成: {self.base_path}")
    
    def add_hot(self, content: str, metadata: Dict = None) -> str:
        return self.file_memory.add_hot(content, metadata)
    
    def get_hot(self, query: str = None, limit: int = 10) -> List[Dict]:
        return self.file_memory.get_hot(query, limit)
    
    def add_warm(self, content: str, date: str = None) -> str:
        return self.file_memory.add_warm(content, date)
    
    def get_warm(self, days: int = 7) -> Dict[str, str]:
        return self.file_memory.get_warm(days)
    
    def search_warm(self, query: str, days: int = 30) -> List[Dict]:
        return self.file_memory.search_warm(query, days)
    
    def add_cold(self, content: str, section: str = None) -> bool:
        return self.file_memory.add_cold(content, section)
    
    def get_cold(self) -> str:
        return self.file_memory.get_cold()
    
    def search_cold(self, query: str) -> List[Dict]:
        return self.file_memory.search_cold(query)
    
    def get_soul(self) -> str:
        return self.file_memory.get_soul()
    
    def update_soul(self, content: str) -> bool:
        return self.file_memory.update_soul(content)
    
    def add_semantic(self, content: str, metadata: Dict = None, score: float = 1.0,
                     category: str = "general", tags: List[str] = None) -> int:
        return self.semantic_memory.add(content, metadata, score, category, tags)
    
    def search_semantic(self, query: str, top_k: int = 10, category: str = None) -> List[Dict]:
        return self.semantic_memory.search(query, top_k, category)
    
    def store_skill(self, skill_data: Dict) -> str:
        return self.skill_library.store(skill_data)
    
    def get_skill(self, skill_id: str) -> Optional[Dict]:
        return self.skill_library.get(skill_id)
    
    def log_evolution(self, entry: Dict):
        self.meta_memory.log_evolution(entry)
    
    def get_evolution_log(self, date: str = None) -> List[Dict]:
        return self.meta_memory.get_evolution_log(date)
    
    def consolidate(self):
        self.file_memory.consolidate()
        self.file_memory.clear_hot()
    
    def get_stats(self) -> Dict:
        return {
            "hot_count": len(self.file_memory._hot_cache),
            "warm_files": len(list(self.file_memory.warm_path.glob("*.md"))),
            "cold_exists": self.file_memory.cold_file.exists(),
            "soul_exists": self.file_memory.soul_file.exists(),
            "semantic_count": self.semantic_memory.get_stats()["total"],
            "skills_count": len(self.skill_library.list_all()),
        }


_memory_instance: Optional[UnifiedMemory] = None

def get_memory(base_path: str = None) -> UnifiedMemory:
    global _memory_instance
    if _memory_instance is None:
        _memory_instance = UnifiedMemory(base_path)
    return _memory_instance
