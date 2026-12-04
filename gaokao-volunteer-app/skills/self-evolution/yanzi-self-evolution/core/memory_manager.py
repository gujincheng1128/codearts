"""
燕子记忆管理器 - 五层记忆系统实现
融合 Hermes + MIRAGE-SE 记忆架构

五层架构:
  L0 冻结系统提示 (MEMORY.md / USER.md)
  L1 会话归档     (SQLite + FTS5 全文检索)
  L2 技能库记忆    (SKILL.md 标准化)
  L3 向量检索     (TF-IDF 轻量 / LanceDB 可选)
  L4 用户画像     (偏好/风格/习惯持久化)

数据来源:
- Hermes Agent: 五层记忆系统 + 会话归档
- MIRAGE-SE: 渐进式加载 + 向量检索
- 胡霞核心: L0-L7 记忆分层理念
"""

import json
import hashlib
import re
import math
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict


# ==================== 数据类 ====================

@dataclass
class MemoryEntry:
    """记忆条目"""
    id: str
    layer: str          # L0-L4
    content: str
    importance: float   # 0.0-1.0
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    access_count: int = 0
    last_access: str = ""


@dataclass
class MemoryQueryResult:
    """记忆查询结果"""
    entries: List[MemoryEntry]
    total_count: int
    search_time_ms: float
    relevance_scores: List[float]


# ==================== 核心引擎 ====================

class MemoryManager:
    """
    五层记忆管理器
    
    核心职责:
    1. 管理五层记忆系统的读写、检索、巩固
    2. 跨层记忆迁移 (HOT→WARM→COLD)
    3. 记忆重要性评估与遗忘管理
    4. 上下文窗口优化与压缩
    """
    
    # 记忆层常量
    L0_FREEZE = "L0_freeze"         # 冻结系统提示
    L1_SESSION = "L1_session"       # 会话归档
    L2_SKILL = "L2_skill"           # 技能库记忆
    L3_VECTOR = "L3_vector"         # 向量检索
    L4_PROFILE = "L4_profile"       # 用户画像
    
    # 记忆容量限制
    L0_MAX_CHARS = 2200             # MEMORY.md 上限
    L1_MAX_SESSIONS = 1000          # 会话历史上限
    L4_MAX_ENTRIES = 200            # 用户画像条目上限
    
    def __init__(
        self,
        memory_dir: str = None,
        state_db: str = None,
        config: Dict = None
    ):
        """
        初始化记忆管理器
        
        Args:
            memory_dir: 记忆目录
            state_db: SQLite 数据库路径
            config: 配置参数
        """
        base_dir = Path(memory_dir) if memory_dir else Path(__file__).parent.parent / "memory"
        base_dir.mkdir(parents=True, exist_ok=True)
        
        self.base_dir = base_dir
        self.db_path = Path(state_db) if state_db else Path(__file__).parent.parent / "state.db"
        self.config = config or {}
        
        # 记忆索引: layer -> {id: MemoryEntry}
        self._memory_index: Dict[str, Dict[str, MemoryEntry]] = {
            self.L0_FREEZE: {},
            self.L1_SESSION: {},
            self.L2_SKILL: {},
            self.L3_VECTOR: {},
            self.L4_PROFILE: {}
        }
        
        # TF-IDF 索引 (L3 轻量向量)
        self._tfidf_index: Dict[str, Dict[str, float]] = {}
        self._doc_freq: Dict[str, int] = defaultdict(int)
        self._corpus_size = 0
        
        # 访问统计 (用于遗忘管理)
        self._access_stats: Dict[str, int] = defaultdict(int)
        
        # 初始化
        self._init_dirs()
        self._init_sqlite()
        self._load_memory_index()
    
    def _init_dirs(self):
        """初始化记忆目录结构"""
        (self.base_dir / "L1_session").mkdir(exist_ok=True)
        (self.base_dir / "L2_skill").mkdir(exist_ok=True)
        (self.base_dir / "L4_profile").mkdir(exist_ok=True)
        (self.base_dir / "temp").mkdir(exist_ok=True)
    
    def _init_sqlite(self):
        """初始化 SQLite 数据库"""
        import sqlite3
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        
        # 会话历史表
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                timestamp TEXT,
                messages TEXT,
                tokens_used INTEGER DEFAULT 0,
                tools_called TEXT,
                summary TEXT
            )
        """)
        
        # FTS5 全文索引
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS sessions_fts 
            USING fts5(messages, content=sessions, content_rowid=id)
        """)
        
        # 触发器: 同步 FTS5
        self.conn.execute("""
            CREATE TRIGGER IF NOT EXISTS sessions_ai 
            AFTER INSERT ON sessions 
            BEGIN
                INSERT INTO sessions_fts(rowid, messages) 
                VALUES (new.id, new.messages);
            END
        """)
        
        self.conn.execute("""
            CREATE TRIGGER IF NOT EXISTS sessions_ad 
            AFTER DELETE ON sessions 
            BEGIN
                INSERT INTO sessions_fts(sessions_fts, rowid, messages) 
                VALUES ('delete', old.id, old.messages);
            END
        """)
        
        self.conn.commit()
    
    def _load_memory_index(self):
        """加载已有记忆索引"""
        for layer_name in self._memory_index:
            layer_dir = self.base_dir / layer_name
            if layer_dir.exists():
                for file in layer_dir.glob("*.json"):
                    try:
                        with open(file, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                            entry = MemoryEntry(
                                id=data['id'],
                                layer=layer_name,
                                content=data['content'],
                                importance=data.get('importance', 0.5),
                                tags=data.get('tags', []),
                                metadata=data.get('metadata', {}),
                                created_at=data.get('created_at', ''),
                                updated_at=data.get('updated_at', ''),
                                access_count=data.get('access_count', 0),
                                last_access=data.get('last_access', '')
                            )
                            self._memory_index[layer_name][entry.id] = entry
                            self._build_tfidf(entry)
                    except Exception:
                        continue
    
    # ==================== L0: 冻结系统提示 ====================

    def load_freeze_memory(self) -> Dict[str, str]:
        """
        加载冻结记忆 (MEMORY.md + USER.md)
        
        Returns:
            {file: content}
        """
        result = {}
        for filename in ["MEMORY.md", "USER.md"]:
            filepath = self.base_dir / filename
            if filepath.exists():
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                    result[filename] = content
                    # 注册到 L0
                    self.store_memory(
                        layer=self.L0_FREEZE,
                        content=content,
                        importance=1.0,
                        tags=[filename.replace('.md', '')],
                        metadata={"source": "freeze", "immutable": True}
                    )
        return result
    
    def update_freeze_memory(
        self,
        filename: str,
        content: str,
        enforce_limit: bool = True
    ) -> bool:
        """
        更新冻结记忆 (带长度限制)
        
        Args:
            filename: 文件名 (MEMORY.md / USER.md)
            content: 新内容
            enforce_limit: 是否强制截断
            
        Returns:
            是否成功
        """
        max_chars = self.L0_MAX_CHARS if filename == "MEMORY.md" else 1375
        
        if enforce_limit and len(content) > max_chars:
            # 智能截断: 保留头部重要信息
            content = self._smart_truncate(content, max_chars)
        
        filepath = self.base_dir / filename
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        
        # 更新 L0 索引
        self.store_memory(
            layer=self.L0_FREEZE,
            content=content,
            importance=1.0,
            tags=[filename.replace('.md', '')],
            metadata={"source": "freeze", "immutable": True}
        )
        
        return True
    
    def _smart_truncate(self, content: str, max_chars: int) -> str:
        """
        智能截断: 优先保留头部信息, 按段落切割
        
        Args:
            content: 原文内容
            max_chars: 最大字符数
            
        Returns:
            截断后的内容
        """
        if len(content) <= max_chars:
            return content
        
        # 尝试在段落边界截断
        lines = content.split('\n')
        result_lines = []
        current_len = 0
        
        for line in lines:
            if current_len + len(line) + 1 <= max_chars:
                result_lines.append(line)
                current_len += len(line) + 1
            else:
                # 在最后一个完整段落处截断
                break
        
        result = '\n'.join(result_lines)
        if len(result) > max_chars:
            result = result[:max_chars].rsplit(' ', 1)[0] + '...'
        
        return result + f"\n\n[注: 内容已截断至 {max_chars} 字符]"
    
    # ==================== L1: 会话归档 ====================

    def store_session(
        self,
        messages: str,
        summary: str = "",
        tokens_used: int = 0,
        tools_called: List[str] = None
    ) -> str:
        """
        存储会话到 L1 层
        
        Args:
            messages: 会话消息内容
            summary: 会话摘要
            tokens_used: 使用的 Token 数
            tools_called: 调用的工具列表
            
        Returns:
            session_id
        """
        session_id = self._generate_id("sess")
        timestamp = datetime.now().isoformat()
        
        self.conn.execute(
            """INSERT INTO sessions 
               (id, timestamp, messages, tokens_used, tools_called, summary) 
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                timestamp,
                messages,
                tokens_used,
                json.dumps(tools_called or [], ensure_ascii=False),
                summary
            )
        )
        self.conn.commit()
        
        # 清理过期会话
        self._prune_old_sessions()
        
        return session_id
    
    def search_sessions(
        self,
        query: str,
        limit: int = 5,
        min_similarity: float = 0.3
    ) -> List[Dict]:
        """
        全文搜索会话历史
        
        Args:
            query: 搜索查询
            limit: 返回数量
            min_similarity: 最低相似度
            
        Returns:
            搜索结果列表
        """
        cursor = self.conn.execute(
            "SELECT id, timestamp, messages, summary, tokens_used FROM sessions_fts WHERE sessions_fts MATCH ?",
            (query,)
        )
        
        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row["id"],
                "timestamp": row["timestamp"],
                "messages": row["messages"],
                "summary": row["summary"],
                "tokens_used": row["tokens_used"]
            })
        
        return results[:limit]
    
    def get_recent_sessions(self, count: int = 10) -> List[Dict]:
        """获取最近 N 个会话"""
        cursor = self.conn.execute(
            """SELECT id, timestamp, summary, tokens_used 
               FROM sessions 
               ORDER BY timestamp DESC 
               LIMIT ?""",
            (count,)
        )
        
        return [dict(row) for row in cursor.fetchall()]
    
    def _prune_old_sessions(self):
        """清理过期会话"""
        max_sessions = self.L1_MAX_SESSIONS
        cursor = self.conn.execute("SELECT COUNT(*) as cnt FROM sessions")
        count = cursor.fetchone()["cnt"]
        
        if count > max_sessions:
            to_delete = count - max_sessions
            self.conn.execute(
                """DELETE FROM sessions 
                   WHERE id IN (
                       SELECT id FROM sessions 
                       ORDER BY timestamp ASC 
                       LIMIT ?
                   )""",
                (to_delete,)
            )
            self.conn.execute("DELETE FROM sessions_fts WHERE rowid IN (SELECT rowid FROM sessions LIMIT ?)", (to_delete,))
            self.conn.commit()
    
    # ==================== L2: 技能库记忆 ====================

    def register_skill_memory(
        self,
        skill_name: str,
        skill_content: str,
        category: str = "general",
        tags: List[str] = None
    ) -> str:
        """
        注册技能记忆
        
        Args:
            skill_name: 技能名称
            skill_content: 技能内容
            category: 类别
            tags: 标签
            
        Returns:
            skill_id
        """
        skill_id = self._generate_id("skill")
        
        entry = MemoryEntry(
            id=skill_id,
            layer=self.L2_SKILL,
            content=skill_content,
            importance=0.8,
            tags=tags or [skill_name, category],
            metadata={
                "skill_name": skill_name,
                "category": category,
                "source": "registration"
            }
        )
        
        self._memory_index[self.L2_SKILL][skill_id] = entry
        self._save_skill_entry(skill_id, entry)
        self._build_tfidf(entry)
        
        return skill_id
    
    def find_skill(
        self,
        keyword: str,
        match_type: str = "keyword"
    ) -> Optional[MemoryEntry]:
        """
        查找技能
        
        Args:
            keyword: 关键词
            match_type: 匹配类型 (keyword/pattern/semantic)
            
        Returns:
            匹配的技能或 None
        """
        if match_type == "keyword":
            return self._keyword_match(keyword)
        elif match_type == "pattern":
            return self._pattern_match(keyword)
        elif match_type == "semantic":
            return self._semantic_match(keyword)
        return None
    
    def _keyword_match(self, keyword: str) -> Optional[MemoryEntry]:
        """关键词匹配"""
        keyword_lower = keyword.lower()
        best_match = None
        best_score = 0.0
        
        for entry in self._memory_index[self.L2_SKILL].values():
            score = 0.0
            # 技能名匹配
            if keyword_lower in entry.content.lower():
                score += 0.6
            # 标签匹配
            for tag in entry.tags:
                if keyword_lower in tag.lower():
                    score += 0.3
            # 元数据匹配
            if "skill_name" in entry.metadata:
                if keyword_lower in entry.metadata["skill_name"].lower():
                    score += 0.7
            
            if score > best_score:
                best_score = score
                best_match = entry
        
        return best_match if best_score > 0.5 else None
    
    def _pattern_match(self, keyword: str) -> Optional[MemoryEntry]:
        """模式匹配 (支持正则)"""
        try:
            pattern = re.compile(keyword, re.IGNORECASE)
            for entry in self._memory_index[self.L2_SKILL].values():
                if pattern.search(entry.content):
                    return entry
        except re.error:
            pass
        return None
    
    def _semantic_match(self, keyword: str) -> Optional[MemoryEntry]:
        """语义匹配 (TF-IDF)"""
        scores = self._tfidf_query(keyword)
        if scores:
            best_id = max(scores, key=scores.get)
            return self._memory_index[self.L2_SKILL].get(best_id)
        return None
    
    def _save_skill_entry(self, skill_id: str, entry: MemoryEntry):
        """保存技能条目到文件"""
        filepath = self.base_dir / self.L2_SKILL / f"{skill_id}.json"
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump({
                'id': entry.id,
                'layer': entry.layer,
                'content': entry.content,
                'importance': entry.importance,
                'tags': entry.tags,
                'metadata': entry.metadata,
                'created_at': entry.created_at,
                'updated_at': entry.updated_at,
                'access_count': entry.access_count,
                'last_access': entry.last_access
            }, f, ensure_ascii=False, indent=2)
    
    # ==================== L3: 向量检索 (TF-IDF) ====================

    def _build_tfidf(self, entry: MemoryEntry):
        """构建 TF-IDF 索引"""
        tokens = self._tokenize(entry.content)
        doc_id = entry.id
        self._tfidf_index[doc_id] = {}
        
        for token, count in tokens.items():
            tf = count / len(tokens) if tokens else 0
            idf = math.log(self._corpus_size / (self._doc_freq.get(token, 1) + 1)) + 1
            self._tfidf_index[doc_id][token] = tf * idf
            self._doc_freq[token] = self._doc_freq.get(token, 0) + 1
        
        self._corpus_size += 1
    
    def _tokenize(self, text: str) -> Dict[str, int]:
        """
        分词 (中文 + 英文混合)
        
        Args:
            text: 文本内容
            
        Returns:
            {token: count}
        """
        # 简单分词: 中文按字符, 英文按单词
        tokens = defaultdict(int)
        
        # 提取中文
        chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
        for char in chinese_chars:
            tokens[char] += 1
        
        # 提取英文单词
        english_words = re.findall(r'[a-zA-Z]+', text)
        for word in english_words:
            tokens[word.lower()] += 1
        
        return dict(tokens)
    
    def _tfidf_query(self, query: str) -> Dict[str, float]:
        """
        TF-IDF 查询
        
        Args:
            query: 查询文本
            
        Returns:
            {doc_id: score}
        """
        query_tokens = self._tokenize(query)
        scores = {}
        
        for doc_id, doc_vec in self._tfidf_index.items():
            score = 0.0
            for token, weight in query_tokens.items():
                if token in doc_vec:
                    score += weight * doc_vec[token]
            if score > 0:
                scores[doc_id] = score
        
        return scores
    
    def query(
        self,
        query: str,
        layer: str = None,
        limit: int = 5,
        min_score: float = 0.3
    ) -> MemoryQueryResult:
        """
        跨层记忆查询
        
        Args:
            query: 查询文本
            layer: 指定层 (None 则搜索所有层)
            limit: 返回数量
            min_score: 最低分数
            
        Returns:
            查询结果
        """
        import time
        start_time = time.time()
        
        scores = self._tfidf_query(query)
        entries = []
        relevance_scores = []
        
        for doc_id, score in scores.items():
            if score < min_score:
                continue
            
            # 查找对应条目
            for layer_name, layer_index in self._memory_index.items():
                if layer and layer_name != layer:
                    continue
                if doc_id in layer_index:
                    entry = layer_index[doc_id]
                    entries.append(entry)
                    relevance_scores.append(score)
                    break
        
        # 按分数排序
        sorted_indices = sorted(range(len(relevance_scores)), 
                              key=lambda i: relevance_scores[i], reverse=True)
        entries = [entries[i] for i in sorted_indices[:limit]]
        relevance_scores = [relevance_scores[i] for i in sorted_indices[:limit]]
        
        search_time = (time.time() - start_time) * 1000
        
        return MemoryQueryResult(
            entries=entries,
            total_count=len(entries),
            search_time_ms=search_time,
            relevance_scores=relevance_scores
        )
    
    # ==================== L4: 用户画像 ====================

    def load_user_profile(self) -> Dict:
        """加载用户画像"""
        profile_file = self.base_dir / "L4_profile" / "user_profile.json"
        if profile_file.exists():
            with open(profile_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def update_user_profile(self, updates: Dict):
        """
        更新用户画像
        
        Args:
            updates: 更新字段
        """
        profile = self.load_user_profile()
        profile.update(updates)
        
        # 保存到 L4
        profile_file = self.base_dir / "L4_profile" / "user_profile.json"
        with open(profile_file, 'w', encoding='utf-8') as f:
            json.dump(profile, f, ensure_ascii=False, indent=2)
        
        # 更新 L0 冻结记忆
        self.store_memory(
            layer=self.L4_PROFILE,
            content=json.dumps(profile, ensure_ascii=False),
            importance=0.9,
            tags=["user_profile"],
            metadata={"source": "profile_update"}
        )
    
    # ==================== 通用记忆操作 ====================

    def store_memory(
        self,
        layer: str,
        content: str,
        importance: float = 0.5,
        tags: List[str] = None,
        metadata: Dict[str, Any] = None
    ) -> str:
        """
        存储记忆到指定层
        
        Args:
            layer: 记忆层 (L0-L4)
            content: 内容
            importance: 重要性 (0-1)
            tags: 标签
            metadata: 元数据
            
        Returns:
            memory_id
        """
        if layer not in self._memory_index:
            raise ValueError(f"Unknown layer: {layer}")
        
        memory_id = self._generate_id("mem")
        
        entry = MemoryEntry(
            id=memory_id,
            layer=layer,
            content=content,
            importance=importance,
            tags=tags or [],
            metadata=metadata or {}
        )
        
        self._memory_index[layer][memory_id] = entry
        self._build_tfidf(entry)
        
        if layer != self.L0_FREEZE:
            self._save_memory_entry(memory_id, entry)
        
        return memory_id
    
    def recall(
        self,
        query: str,
        layers: List[str] = None,
        limit: int = 10,
        min_similarity: float = 0.3
    ) -> List[MemoryEntry]:
        """
        批量检索记忆
        
        Args:
            query: 查询文本
            layers: 搜索的层 (None 则搜索所有)
            limit: 返回数量
            min_similarity: 最低相似度
            
        Returns:
            记忆条目列表
        """
        result = self.query(
            query=query,
            layer=None,
            limit=limit,
            min_score=min_similarity
        )
        
        if layers:
            result.entries = [
                e for e in result.entries 
                if e.layer in layers
            ]
        
        return result.entries
    
    def delete_memory(self, memory_id: str) -> bool:
        """删除记忆"""
        for layer_name, layer_index in self._memory_index.items():
            if memory_id in layer_index:
                del layer_index[memory_id]
                # 从文件删除
                filepath = self.base_dir / layer_name / f"{memory_id}.json"
                if filepath.exists():
                    filepath.unlink()
                return True
        return False
    
    def consolidate(self):
        """
        记忆巩固: 将 HOT→WARM→COLD 迁移
        
        流程:
        1. 将高频访问的 WARM 记忆提升到 COLD
        2. 将低频访问的 HOT 记忆降级或删除
        3. 压缩 COLD 记忆
        """
        print("[MemoryManager] 开始记忆巩固...")
        
        # 1. 分析访问统计
        active_entries = [
            e for e in self._memory_index[self.L1_SESSION].values()
            if e.access_count > 0
        ]
        
        # 2. 高频 WARM → COLD
        for entry in active_entries[:10]:  # 最多处理 10 个
            entry.layer = self.L3_VECTOR
            self._memory_index[self.L3_VECTOR][entry.id] = entry
            del self._memory_index[self.L1_SESSION][entry.id]
            print(f"  ✓ 巩固记忆: {entry.id[:20]}...")
        
        # 3. 低频 HOT → 删除或归档
        low_access = [
            e for e in self._memory_index[self.L1_SESSION].values()
            if e.access_count == 0
        ]
        for entry in low_access[:5]:
            del self._memory_index[self.L1_SESSION][entry.id]
            print(f"  - 移除低访问记忆: {entry.id[:20]}...")
        
        print(f"[MemoryManager] 巩固完成. 活跃: {len(active_entries)}, 低访问: {len(low_access)}")
    
    def get_stats(self) -> Dict:
        """获取记忆系统统计"""
        stats = {}
        for layer_name, layer_index in self._memory_index.items():
            stats[layer_name] = {
                "count": len(layer_index),
                "total_size": sum(len(e.content) for e in layer_index.values())
            }
        
        stats["corpus_size"] = self._corpus_size
        stats["unique_tokens"] = len(self._doc_freq)
        
        # 数据库统计
        cursor = self.conn.execute("SELECT COUNT(*) as cnt FROM sessions")
        stats["total_sessions"] = cursor.fetchone()["cnt"]
        
        return stats
    
    # ==================== 辅助方法 ====================

    def _generate_id(self, prefix: str = "id") -> str:
        """生成唯一 ID"""
        ts = datetime.now().strftime('%Y%m%d%H%M%S')
        suffix = hashlib.md5(str(time.time()).encode()).hexdigest()[:6]
        return f"{prefix}_{ts}_{suffix}"
    
    def _save_memory_entry(self, memory_id: str, entry: MemoryEntry):
        """保存记忆条目到文件"""
        filepath = self.base_dir / entry.layer / f"{memory_id}.json"
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump({
                'id': entry.id,
                'layer': entry.layer,
                'content': entry.content,
                'importance': entry.importance,
                'tags': entry.tags,
                'metadata': entry.metadata,
                'created_at': entry.created_at,
                'updated_at': entry.updated_at,
                'access_count': entry.access_count,
                'last_access': entry.last_access
            }, f, ensure_ascii=False, indent=2)
    
    def __del__(self):
        """清理资源"""
        try:
            if hasattr(self, 'conn'):
                self.conn.close()
        except Exception:
            pass
