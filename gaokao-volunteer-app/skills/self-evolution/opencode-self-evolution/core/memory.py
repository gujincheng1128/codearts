# -*- coding: utf-8 -*-
"""
五层记忆管理系统 (Five-Layer Memory Management)
==================================================

记忆层级:
- L0: 提示记忆 (MEMORY.md + USER.md) - 项目配置、用户偏好
- L1: 会话归档 (SQLite + FTS5 + WAL) - 历史对话、执行轨迹
- L2: 技能库 (skills/{domain}/*.yaml) - 所有技能文件
- L3: 向量检索 (TF-IDF/LanceDB) - 语义搜索、长记忆召回
- L4: 用户画像 (user_profile.json) - 偏好追踪、个性化服务

来源: mirage-se v2.3, yanzi-hermes-workflow v3.1, yun-unified v1.0
"""

import json
import os
import sqlite3
import hashlib
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from dataclasses import dataclass, field

logger = logging.getLogger('opencode.memory')


# ==================== 数据模型 ====================

@dataclass
class MemoryEntry:
    """记忆条目"""
    id: str
    content: str
    category: str  # experience / method / tool / concept / anti-pattern
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    access_count: int = 0
    relevance_score: float = 1.0


@dataclass
class UserProfile:
    """用户画像"""
    user_id: str
    name: str = ''
    preferences: Dict[str, Any] = field(default_factory=dict)
    skill_preferences: Dict[str, float] = field(default_factory=dict)
    interaction_count: int = 0
    last_interaction: Optional[datetime] = None


# ==================== 记忆管理器 ====================

class MemoryManager:
    """
    五层记忆管理系统
    
    支持:
    - 存储、检索、搜索记忆
    - 用户画像管理
    - 技能库管理
    - 会话归档
    """
    
    def __init__(self, base_dir: str = 'G:\\AiSoftware\\skilll\\opencode-self-evolution\\memory'):
        self.base_dir = base_dir
        self.memory_store = {}  # id -> MemoryEntry
        self.user_profiles = {}  # user_id -> UserProfile
        self.skill_store = {}  # skill_id -> skill_data
        self.session_store = {}  # session_id -> session_data
        
        # 初始化目录
        self._init_dirs()
        
        # 初始化 SQLite 数据库
        self.db_path = os.path.join(base_dir, 'memories.db')
        self._init_db()
    
    def _init_dirs(self):
        """初始化目录结构"""
        dirs = [
            'evolutions', 'reflections', 'dialogues',
            'skills', 'profiles', 'sessions'
        ]
        for d in dirs:
            dir_path = os.path.join(self.base_dir, d)
            if not os.path.exists(dir_path):
                os.makedirs(dir_path)
    
    def _init_db(self):
        """初始化 SQLite 数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 会话归档表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 技能表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS skills (
                skill_id TEXT PRIMARY KEY,
                skill_name TEXT,
                content TEXT,
                category TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 记忆索引表
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memories (
                memory_id TEXT PRIMARY KEY,
                category TEXT,
                content_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 创建全文搜索索引（FTS5需要content字段用于搜索）
        cursor.execute('''
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts 
            USING fts5(memory_id, category, content_hash)
        ''')
        
        conn.commit()
        conn.close()
    
    # ==================== L0: 提示记忆 ====================
    
    def load_prompt_memory(self, file_path: str) -> Dict[str, Any]:
        """加载提示记忆文件"""
        if not os.path.exists(file_path):
            return {}
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 解析 YAML/JSON 格式
            if file_path.endswith('.json'):
                return json.loads(content)
            elif file_path.endswith('.yaml') or file_path.endswith('.yml'):
                # 简化：返回原始内容
                return {'content': content}
            else:
                return {'content': content}
        except Exception as e:
            logger.error(f"加载提示记忆失败: {e}")
            return {}
    
    def store_memory(self, key: str, value: Any, category: str = 'concept') -> str:
        """
        存储记忆
        
        Args:
            key: 记忆键
            value: 记忆值
            category: 记忆类别
            
        Returns:
            记忆 ID
        """
        memory_id = hashlib.md5(f"{key}_{datetime.now().isoformat()}".encode()).hexdigest()[:16]
        
        content = json.dumps(value, ensure_ascii=False) if not isinstance(value, str) else value
        
        entry = MemoryEntry(
            id=memory_id,
            content=content,
            category=category,
            metadata={'key': key},
        )
        
        self.memory_store[memory_id] = entry
        
        # 存储到 SQLite
        self._save_to_db(memory_id, category, content)
        
        logger.debug(f"[Memory] 存储记忆: {key} (ID: {memory_id})")
        return memory_id
    
    def retrieve_memory(self, query: str, category: Optional[str] = None, limit: int = 10) -> List[MemoryEntry]:
        """
        检索记忆
        
        Args:
            query: 查询字符串
            category: 按类别过滤
            limit: 返回数量限制
            
        Returns:
            匹配的 MemoryEntry 列表
        """
        results = []
        
        for memory_id, entry in self.memory_store.items():
            if category and entry.category != category:
                continue
            
            # 简单文本匹配
            if query.lower() in entry.content.lower() or query.lower() in entry.category.lower():
                results.append(entry)
        
        # 按相关性排序
        results.sort(key=lambda x: x.relevance_score, reverse=True)
        
        return results[:limit]
    
    def search(self, query: str, category: Optional[str] = None, limit: int = 10) -> List[str]:
        """
        语义搜索（简化版）
        
        Args:
            query: 查询字符串
            category: 类别过滤
            limit: 返回数量
            
        Returns:
            记忆内容列表
        """
        entries = self.retrieve_memory(query, category, limit)
        return [e.content for e in entries]
    
    # ==================== L1: 会话归档 ====================
    
    def archive_session(self, session_id: str, content: str) -> bool:
        """归档会话"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO sessions 
                (session_id, content, created_at, updated_at) 
                VALUES (?, ?, ?, ?)
            ''', (session_id, content, datetime.now(), datetime.now()))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"归档会话失败: {e}")
            return False
        finally:
            conn.close()
    
    def get_session(self, session_id: str) -> Optional[str]:
        """获取会话"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT content FROM sessions WHERE session_id = ?', (session_id,))
        row = cursor.fetchone()
        
        conn.close()
        
        if row:
            return row[0]
        return None
    
    # ==================== L2: 技能库 ====================
    
    def add_skill(self, skill_id: str, skill_name: str, content: str, category: str = 'general') -> bool:
        """添加技能到库"""
        self.skill_store[skill_id] = {
            'skill_name': skill_name,
            'content': content,
            'category': category,
            'created_at': datetime.now(),
        }
        
        # 存储到 SQLite
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO skills 
                (skill_id, skill_name, content, category, created_at) 
                VALUES (?, ?, ?, ?, ?)
            ''', (skill_id, skill_name, content, category, datetime.now()))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"添加技能失败: {e}")
            return False
        finally:
            conn.close()
    
    def get_skill(self, skill_id: str) -> Optional[Dict[str, Any]]:
        """获取技能"""
        return self.skill_store.get(skill_id)
    
    def list_skills(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """列出所有技能"""
        if category:
            return [
                s for s in self.skill_store.values() 
                if s['category'] == category
            ]
        return list(self.skill_store.values())
    
    # ==================== L3: 向量检索 ====================
    
    def create_embedding(self, text: str) -> List[float]:
        """
        创建文本嵌入向量（简化版）
        
        实际应使用 TF-IDF 或 LanceDB
        这里使用简单的词频向量作为示例
        """
        # 简单的词频向量
        words = text.lower().split()
        unique_words = list(set(words))
        
        embedding = [0.0] * len(unique_words)
        for i, word in enumerate(unique_words):
            count = words.count(word)
            embedding[i] = count / len(words) if words else 0
        
        return embedding
    
    def cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """计算余弦相似度"""
        if len(vec1) != len(vec2):
            return 0.0
        
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = sum(a * a for a in vec1) ** 0.5
        norm2 = sum(b * b for b in vec2) ** 0.5
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot_product / (norm1 * norm2)
    
    def semantic_search(self, query: str, store: Dict[str, Any], top_k: int = 5) -> List[str]:
        """语义搜索"""
        query_embedding = self.create_embedding(query)
        
        similarities = []
        for key, value in store.items():
            value_embedding = self.create_embedding(str(value))
            similarity = self.cosine_similarity(query_embedding, value_embedding)
            similarities.append((key, similarity))
        
        similarities.sort(key=lambda x: x[1], reverse=True)
        
        return [item[0] for item in similarities[:top_k]]
    
    # ==================== L4: 用户画像 ====================
    
    def get_user_profile(self, user_id: str) -> Optional[UserProfile]:
        """获取用户画像"""
        return self.user_profiles.get(user_id)
    
    def update_user_profile(self, user_id: str, preferences: Dict[str, Any]) -> bool:
        """更新用户画像"""
        if user_id not in self.user_profiles:
            self.user_profiles[user_id] = UserProfile(
                user_id=user_id,
                last_interaction=datetime.now(),
                interaction_count=0,
            )
        
        profile = self.user_profiles[user_id]
        profile.preferences.update(preferences)
        profile.interaction_count += 1
        profile.last_interaction = datetime.now()
        
        logger.debug(f"[Memory] 更新用户画像: {user_id}")
        return True
    
    def save_user_profile(self, profile: UserProfile) -> bool:
        """持久化用户画像"""
        profile_path = os.path.join(self.base_dir, 'profiles', f"{profile.user_id}.json")
        
        data = {
            'user_id': profile.user_id,
            'name': profile.name,
            'preferences': profile.preferences,
            'skill_preferences': profile.skill_preferences,
            'interaction_count': profile.interaction_count,
            'last_interaction': profile.last_interaction.isoformat() if profile.last_interaction else None,
        }
        
        try:
            with open(profile_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"保存用户画像失败: {e}")
            return False
    
    # ==================== 存储操作 ====================
    
    def _save_to_db(self, memory_id: str, category: str, content: str):
        """保存到 SQLite"""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO memories 
                (memory_id, category, content_hash, created_at) 
                VALUES (?, ?, ?, ?)
            ''', (memory_id, category, content_hash, datetime.now()))
            
            cursor.execute('''
                INSERT INTO memories_fts 
                (memory_id, category, content_hash) 
                VALUES (?, ?, ?)
            ''', (memory_id, category, content_hash))
            
            conn.commit()
        except Exception as e:
            logger.error(f"保存记忆到数据库失败: {e}")
        finally:
            conn.close()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取记忆统计"""
        return {
            'total_memories': len(self.memory_store),
            'total_skills': len(self.skill_store),
            'total_user_profiles': len(self.user_profiles),
            'total_sessions': len(self.session_store),
        }
