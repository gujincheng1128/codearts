# 向量检索引擎 - huxia-core v2.0
"""
huxia-core 向量检索引擎 - 融合 evolving-agent 向量存储

融合来源:
- evolving-agent: SimpleVectorStore + VectorRetriever
- huxia-core: 需要增强的语义搜索能力

核心能力:
- 向量存储：支持内存/持久化
- 语义搜索：余弦相似度检索
- 批量操作：批量添加/搜索
- 记忆管理：分类记忆存储
- 上下文拼接：检索并格式化上下文

版本：v2.0
创建时间：2026-04-20
"""

import json
import time
import hashlib
import math
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from pathlib import Path
from collections import defaultdict
import numpy as np


@dataclass
class VectorEntry:
    """向量条目"""
    id: str
    vector: List[float]
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'vector': self.vector,
            'text': self.text,
            'metadata': self.metadata,
            'created_at': self.created_at,
            'updated_at': self.updated_at
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'VectorEntry':
        return cls(
            id=data['id'],
            vector=data['vector'],
            text=data['text'],
            metadata=data.get('metadata', {}),
            created_at=data.get('created_at', time.time()),
            updated_at=data.get('updated_at', time.time())
        )


@dataclass
class SearchResult:
    """搜索结果"""
    id: str
    text: str
    score: float
    metadata: Dict[str, Any]
    rank: int = 0  # 排名位置
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'text': self.text,
            'score': self.score,
            'metadata': self.metadata,
            'rank': self.rank
        }


class SimpleVectorStore:
    """
    简单向量存储 - 基于内存，支持持久化
    使用余弦相似度进行语义搜索
    
    特性:
    - 内存存储 + JSON 持久化
    - 支持自定义向量维度
    - 支持元数据过滤
    - 自动去重
    """
    
    def __init__(self, data_dir: str = "./data/vectors", dim: int = 384):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.data_dir / "vectors.json"
        self.dim = dim  # 向量维度
        
        self.vectors: Dict[str, VectorEntry] = {}
        self._load()
    
    def _generate_id(self, text: str, metadata: Dict = None) -> str:
        """生成唯一 ID"""
        # 结合文本和元数据生成 ID
        content = text + json.dumps(metadata or {}, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()[:16]
    
    def _cosine_similarity(self, v1: List[float], v2: List[float]) -> float:
        """计算余弦相似度"""
        if len(v1) != len(v2):
            raise ValueError(f"向量维度不匹配：{len(v1)} vs {len(v2)}")
        
        dot = sum(a * b for a, b in zip(v1, v2))
        norm1 = math.sqrt(sum(a * a for a in v1))
        norm2 = math.sqrt(sum(a * a for a in v2))
        
        if norm1 < 1e-8 or norm2 < 1e-8:
            return 0.0
        
        return dot / (norm1 * norm2)
    
    def _euclidean_distance(self, v1: List[float], v2: List[float]) -> float:
        """计算欧氏距离"""
        if len(v1) != len(v2):
            raise ValueError(f"向量维度不匹配：{len(v1)} vs {len(v2)}")
        
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(v1, v2)))
    
    def _dot_product(self, v1: List[float], v2: List[float]) -> float:
        """计算点积"""
        if len(v1) != len(v2):
            raise ValueError(f"向量维度不匹配：{len(v1)} vs {len(v2)}")
        
        return sum(a * b for a, b in zip(v1, v2))
    
    def _load(self):
        """加载持久化数据"""
        if not self.index_file.exists():
            print(f"向量存储目录为空，将创建新索引：{self.index_file}")
            return
        
        try:
            with open(self.index_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            count = 0
            for item in data.get('vectors', []):
                entry = VectorEntry.from_dict(item)
                self.vectors[entry.id] = entry
                count += 1
            
            print(f"已加载 {count} 个向量条目")
        
        except Exception as e:
            print(f"加载向量数据失败：{e}")
            # 如果加载失败，清空并重新开始
            self.vectors.clear()
    
    def _save(self):
        """保存到持久化"""
        data = {
            'vectors': [
                v.to_dict()
                for v in self.vectors.values()
            ],
            'stats': {
                'count': len(self.vectors),
                'dim': self.dim,
                'last_updated': time.time()
            }
        }
        
        with open(self.index_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def add(self, text: str, metadata: Dict[str, Any] = None, 
            vector: List[float] = None, entry_id: str = None) -> str:
        """
        添加向量
        
        Args:
            text: 文本内容
            metadata: 元数据
            vector: 向量（如果为 None，使用简单向量化）
            entry_id: 自定义 ID（如果为 None，自动生成）
        
        Returns:
            条目 ID
        """
        if entry_id is None:
            entry_id = self._generate_id(text, metadata)
        
        # 检查是否已存在
        if entry_id in self.vectors:
            # 更新现有条目
            existing = self.vectors[entry_id]
            existing.text = text
            existing.metadata = metadata or {}
            if vector is not None:
                existing.vector = vector
            existing.updated_at = time.time()
            self._save()
            return entry_id
        
        # 生成向量
        if vector is None:
            vector = self._text_to_vector(text)
        
        # 验证维度
        if len(vector) != self.dim:
            raise ValueError(f"向量维度错误：期望 {self.dim}, 实际 {len(vector)}")
        
        # 创建条目
        entry = VectorEntry(
            id=entry_id,
            vector=vector,
            text=text,
            metadata=metadata or {},
            created_at=time.time(),
            updated_at=time.time()
        )
        
        self.vectors[entry_id] = entry
        self._save()
        
        return entry_id
    
    def add_batch(self, texts: List[str], metadatas: List[Dict] = None,
                  vectors: List[List[float]] = None) -> List[str]:
        """
        批量添加向量
        
        Args:
            texts: 文本列表
            metadatas: 元数据列表
            vectors: 向量列表
        
        Returns:
            条目 ID 列表
        """
        ids = []
        
        for i, text in enumerate(texts):
            metadata = metadatas[i] if metadatas and i < len(metadatas) else {}
            vector = vectors[i] if vectors and i < len(vectors) else None
            
            entry_id = self.add(text, metadata, vector)
            ids.append(entry_id)
        
        return ids
    
    def search(self, query: str, top_k: int = 5, threshold: float = 0.0,
               vector: List[float] = None,
               filter_fn=None) -> List[SearchResult]:
        """
        语义搜索
        
        Args:
            query: 查询文本
            top_k: 返回数量
            threshold: 相似度阈值
            vector: 自定义查询向量
            filter_fn: 过滤函数，接收 (entry, score) 返回 bool
        
        Returns:
            搜索结果列表
        """
        query_vector = vector if vector else self._text_to_vector(query)
        
        results = []
        for entry in self.vectors.values():
            score = self._cosine_similarity(query_vector, entry.vector)
            
            if score >= threshold:
                # 应用过滤函数
                if filter_fn is None or filter_fn(entry, score):
                    results.append(SearchResult(
                        id=entry.id,
                        text=entry.text,
                        score=score,
                        metadata=entry.metadata
                    ))
        
        # 按相似度排序
        results.sort(key=lambda x: x.score, reverse=True)
        
        # 添加排名
        for i, result in enumerate(results):
            result.rank = i + 1
        
        return results[:top_k]
    
    def search_by_vector(self, query_vector: List[float], top_k: int = 5,
                         threshold: float = 0.0,
                         filter_fn=None) -> List[SearchResult]:
        """
        向量搜索（直接使用向量查询）
        
        Args:
            query_vector: 查询向量
            top_k: 返回数量
            threshold: 相似度阈值
            filter_fn: 过滤函数
        
        Returns:
            搜索结果列表
        """
        return self.search("", top_k, threshold, query_vector, filter_fn)
    
    def get(self, entry_id: str) -> Optional[VectorEntry]:
        """获取条目"""
        return self.vectors.get(entry_id)
    
    def get_batch(self, entry_ids: List[str]) -> List[VectorEntry]:
        """批量获取条目"""
        return [self.vectors[entry_id] for entry_id in entry_ids 
                if entry_id in self.vectors]
    
    def update(self, entry_id: str, text: str = None, metadata: Dict = None,
               vector: List[float] = None) -> bool:
        """更新条目"""
        if entry_id not in self.vectors:
            return False
        
        entry = self.vectors[entry_id]
        
        if text is not None:
            entry.text = text
        if metadata is not None:
            entry.metadata = metadata
        if vector is not None:
            if len(vector) != self.dim:
                raise ValueError(f"向量维度错误：期望 {self.dim}, 实际 {len(vector)}")
            entry.vector = vector
        
        entry.updated_at = time.time()
        self._save()
        return True
    
    def delete(self, entry_id: str) -> bool:
        """删除条目"""
        if entry_id in self.vectors:
            del self.vectors[entry_id]
            self._save()
            return True
        return False
    
    def delete_batch(self, entry_ids: List[str]) -> int:
        """批量删除"""
        count = 0
        for entry_id in entry_ids:
            if entry_id in self.vectors:
                del self.vectors[entry_id]
                count += 1
        
        if count > 0:
            self._save()
        return count
    
    def clear(self):
        """清空所有"""
        self.vectors.clear()
        self._save()
    
    def count(self) -> int:
        """条目数量"""
        return len(self.vectors)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        # 按元数据统计
        category_counts = defaultdict(int)
        for entry in self.vectors.values():
            category = entry.metadata.get('category', 'uncategorized')
            category_counts[category] += 1
        
        return {
            'count': len(self.vectors),
            'dim': self.dim,
            'data_dir': str(self.data_dir),
            'index_file': str(self.index_file),
            'category_counts': dict(category_counts)
        }
    
    def _text_to_vector(self, text: str) -> List[float]:
        """
        简单文本向量化（基于词频 + 哈希）
        
        注意：这是简化实现，实际应用中应使用专业的嵌入模型
        如：OpenAI text-embedding-ada-002, Cohere, BGE 等
        """
        # 简单分词
        words = text.lower().split()
        
        # 生成向量
        vector = [0.0] * self.dim
        
        for i, word in enumerate(words):
            # 使用哈希映射到维度
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            dim_idx = h % self.dim
            
            # TF 权重
            tf = words.count(word) / len(words)
            vector[dim_idx] += tf
        
        # L2 归一化
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 1e-8:
            vector = [v / norm for v in vector]
        
        return vector
    
    def set_embedding_model(self, model_func):
        """
        设置自定义嵌入模型
        
        Args:
            model_func: 嵌入函数，接收 text 返回 vector
        """
        self._embedding_model = model_func
    
    def embed(self, text: str) -> List[float]:
        """使用嵌入模型生成向量"""
        if hasattr(self, '_embedding_model') and self._embedding_model:
            return self._embedding_model(text)
        else:
            return self._text_to_vector(text)


class VectorRetriever:
    """
    向量检索器 - 集成向量存储和检索能力
    
    核心功能:
    1. 文档索引：批量索引文档
    2. 语义检索：基于语义搜索
    3. 上下文拼接：格式化检索结果
    4. 记忆管理：分类记忆存储
    5. 混合检索：支持关键词 + 向量混合
    """
    
    def __init__(self, data_dir: str = "./data/vectors", 
                 dim: int = 384,
                 embedding_api_key: str = None,
                 embedding_model: str = None):
        self.store = SimpleVectorStore(data_dir, dim)
        self.embedding_api_key = embedding_api_key
        self.embedding_model = embedding_model
    
    def index(self, texts: List[str], metadatas: List[Dict] = None,
              vectors: List[List[float]] = None) -> List[str]:
        """
        索引文档
        
        Args:
            texts: 文本列表
            metadatas: 元数据列表
            vectors: 预计算的向量列表
        
        Returns:
            条目 ID 列表
        """
        return self.store.add_batch(texts, metadatas, vectors)
    
    def retrieve(self, query: str, top_k: int = 3, threshold: float = 0.0) -> List[Dict]:
        """
        检索相关文档
        
        Args:
            query: 查询文本
            top_k: 返回数量
            threshold: 相似度阈值
        
        Returns:
            搜索结果列表
        """
        results = self.store.search(query, top_k, threshold)
        return [r.to_dict() for r in results]
    
    def retrieve_by_vector(self, query_vector: List[float], top_k: int = 3,
                          threshold: float = 0.0) -> List[Dict]:
        """
        向量检索
        
        Args:
            query_vector: 查询向量
            top_k: 返回数量
            threshold: 相似度阈值
        
        Returns:
            搜索结果列表
        """
        results = self.store.search_by_vector(query_vector, top_k, threshold)
        return [r.to_dict() for r in results]
    
    def retrieve_with_context(self, query: str, context_key: str = 'source',
                             top_k: int = 3, separator: str = "\n\n") -> str:
        """
        检索并拼接上下文
        
        Args:
            query: 查询文本
            context_key: 元数据中的上下文键
            top_k: 返回数量
            separator: 分隔符
        
        Returns:
            拼接的上下文文本
        """
        results = self.retrieve(query, top_k=top_k)
        
        if not results:
            return ""
        
        context_parts = []
        for r in results:
            source = r['metadata'].get(context_key, 'unknown')
            score = r['score']
            text = r['text']
            context_parts.append(f"[{source} | 相似度：{score:.3f}] {text}")
        
        return separator.join(context_parts)
    
    def add_memory(self, content: str, memory_type: str = 'general',
                   **kwargs) -> str:
        """
        添加记忆
        
        Args:
            content: 记忆内容
            memory_type: 记忆类型（general/conversation/learning/expertise）
            **kwargs: 其他元数据
        
        Returns:
            条目 ID
        """
        metadata = {
            'type': memory_type,
            'category': memory_type,
            **kwargs
        }
        return self.store.add(content, metadata)
    
    def search_memory(self, query: str, memory_type: str = None,
                     top_k: int = 3) -> List[Dict]:
        """
        搜索记忆
        
        Args:
            query: 查询文本
            memory_type: 记忆类型（None 表示搜索所有）
            top_k: 返回数量
        
        Returns:
            搜索结果列表
        """
        # 定义过滤函数
        def filter_fn(entry, score):
            if memory_type is None:
                return True
            return entry.metadata.get('type') == memory_type
        
        results = self.store.search(query, top_k=top_k * 2, filter_fn=filter_fn)
        
        if memory_type:
            results = [r for r in results if r.metadata.get('type') == memory_type]
            results = results[:top_k]
        
        return [
            {
                'id': r.id,
                'text': r.text,
                'score': r.score,
                'type': r.metadata.get('type'),
                'metadata': r.metadata
            }
            for r in results
        ]
    
    def get_memory(self, memory_id: str) -> Optional[Dict]:
        """获取记忆"""
        entry = self.store.get(memory_id)
        if entry:
            return {
                'id': entry.id,
                'text': entry.text,
                'metadata': entry.metadata,
                'created_at': entry.created_at
            }
        return None
    
    def delete_memory(self, memory_id: str) -> bool:
        """删除记忆"""
        return self.store.delete(memory_id)
    
    def list_memories(self, memory_type: str = None) -> List[Dict]:
        """
        列出所有记忆
        
        Args:
            memory_type: 记忆类型（None 表示列出所有）
        """
        memories = []
        for entry in self.store.vectors.values():
            if memory_type is None or entry.metadata.get('type') == memory_type:
                memories.append({
                    'id': entry.id,
                    'text': entry.text[:100] + '...' if len(entry.text) > 100 else entry.text,
                    'type': entry.metadata.get('type'),
                    'created_at': entry.created_at
                })
        return memories
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        return self.store.get_stats()


def create_vector_retriever(data_dir: str = "./data/vectors",
                           dim: int = 384) -> VectorRetriever:
    """
    创建向量检索器
    
    Args:
        data_dir: 数据存储目录
        dim: 向量维度
    
    Returns:
        VectorRetriever 实例
    """
    return VectorRetriever(data_dir=data_dir, dim=dim)


# ========== 全局实例 ==========

_retriever: Optional[VectorRetriever] = None


def get_vector_retriever(data_dir: str = None, dim: int = 384) -> VectorRetriever:
    """
    获取全局向量检索器实例
    
    Args:
        data_dir: 数据存储目录（首次初始化时指定）
        dim: 向量维度
    """
    global _retriever
    if _retriever is None:
        if data_dir:
            _retriever = create_vector_retriever(data_dir, dim)
        else:
            _retriever = create_vector_retriever()
    return _retriever


# ========== 工具装饰器 ==========

def vector_index(name: str = None, category: str = 'general'):
    """
    向量索引装饰器 - 自动索引文档到向量存储
    
    Args:
        name: 索引名称
        category: 分类
    
    Example:
        @vector_index(category="learning")
        def get_learning_materials():
            return [
                "Python 编程基础",
                "机器学习入门",
                "深度学习实践"
            ]
    """
    def decorator(func):
        index_name = name or func.__name__
        
        def wrapper(*args, **kwargs):
            # 获取文档列表
            documents = func(*args, **kwargs)
            
            # 自动索引
            retriever = get_vector_retriever()
            if isinstance(documents, list):
                retriever.index(documents, [{'category': category} for _ in documents])
            elif isinstance(documents, str):
                retriever.index([documents], [{'category': category}])
            
            return documents
        
        return wrapper
    
    return decorator


# ========== 导出 ==========
__all__ = [
    "VectorEntry",
    "SearchResult",
    "SimpleVectorStore",
    "VectorRetriever",
    "create_vector_retriever",
    "get_vector_retriever",
    "vector_index"
]
