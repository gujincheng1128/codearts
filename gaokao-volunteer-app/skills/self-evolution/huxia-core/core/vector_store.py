# 向量检索引擎 - huxia-core v2.0
"""
huxia-core 向量检索引擎 - 融合 evolving-agent 向量存储 + 多后端支持

融合来源:
- evolving-agent: SimpleVectorStore + VectorRetriever
- 增强功能：TF-IDF、BM25、多种相似度算法

核心能力:
- 向量存储：内存/文件持久化
- 语义搜索：余弦相似度/欧氏距离/点积
- 文本向量化：TF-IDF/BM25/自定义嵌入
- 记忆检索：按类型过滤 + 上下文拼接

版本：v2.0
创建时间：2026-04-20
"""

import json
import time
import hashlib
import math
import re
from typing import Dict, List, Any, Optional, Tuple, Callable
from dataclasses import dataclass, field
from pathlib import Path
from collections import defaultdict
from abc import ABC, abstractmethod


# ========== 数据类 ==========

@dataclass
class VectorEntry:
    """向量条目"""
    id: str
    vector: List[float]
    text: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'vector': self.vector,
            'text': self.text,
            'metadata': self.metadata,
            'created_at': self.created_at
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'VectorEntry':
        return cls(
            id=data['id'],
            vector=data['vector'],
            text=data['text'],
            metadata=data.get('metadata', {}),
            created_at=data.get('created_at', time.time())
        )


@dataclass
class SearchResult:
    """搜索结果"""
    id: str
    text: str
    score: float
    metadata: Dict[str, Any]
    rank: int = 0
    
    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'text': self.text,
            'score': round(self.score, 4),
            'metadata': self.metadata,
            'rank': self.rank
        }


# ========== 向量化器接口 ==========

class EmbeddingModel(ABC):
    """嵌入模型接口"""
    
    @abstractmethod
    def embed(self, text: str) -> List[float]:
        """将文本转换为向量"""
        pass
    
    @abstractmethod
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入"""
        pass
    
    @property
    @abstractmethod
    def dimension(self) -> int:
        """向量维度"""
        pass


class SimpleTFIDFEmbedder(EmbeddingModel):
    """
    简单 TF-IDF 嵌入器
    
    特点:
    - 无外部依赖
    - 基于词频统计
    - 适合中小规模数据
    """
    
    def __init__(self, dim: int = 384, min_df: int = 1, max_df: float = 0.95):
        self.dim = dim
        self.min_df = min_df
        self.max_df = max_df
        self.vocabulary: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.doc_count = 0
        self.doc_freq: Dict[str, int] = defaultdict(int)
    
    def fit(self, documents: List[str]):
        """拟合语料库"""
        self.doc_count = len(documents)
        
        # 构建词汇表和文档频率
        for doc in documents:
            words = set(self._tokenize(doc))
            for word in words:
                self.doc_freq[word] += 1
        
        # 计算 IDF
        for word, freq in self.doc_freq.items():
            if freq >= self.min_df and freq / self.doc_count <= self.max_df:
                # IDF = log(N / df)
                self.idf[word] = math.log(self.doc_count / freq)
                self.vocabulary[word] = len(self.vocabulary)
    
    def transform(self, text: str) -> List[float]:
        """转换文本为向量"""
        vector = [0.0] * self.dim
        words = self._tokenize(text)
        
        # 计算词频
        word_freq = defaultdict(int)
        for word in words:
            word_freq[word] += 1
        
        # TF-IDF 加权
        for word, freq in word_freq.items():
            if word in self.vocabulary:
                idx = self.vocabulary[word] % self.dim
                tf = freq / len(words) if words else 0
                idf = self.idf.get(word, 0)
                vector[idx] = tf * idf
        
        # L2 归一化
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        
        return vector
    
    def embed(self, text: str) -> List[float]:
        """嵌入单个文本"""
        if not self.vocabulary:
            # 未拟合时返回零向量
            return [0.0] * self.dim
        return self.transform(text)
    
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入"""
        return [self.embed(text) for text in texts]
    
    @property
    def dimension(self) -> int:
        return self.dim
    
    def _tokenize(self, text: str) -> List[str]:
        """简单分词"""
        text = text.lower()
        # 中英文分词
        words = re.findall(r'[\w]+', text)
        return words


class BM25Embedder(EmbeddingModel):
    """
    BM25 嵌入器
    
    特点:
    - 改进的 TF-IDF
    - 考虑文档长度归一化
    - 更适合信息检索
    """
    
    def __init__(self, dim: int = 384, k1: float = 1.5, b: float = 0.75):
        self.dim = dim
        self.k1 = k1  # 词频饱和参数
        self.b = b    # 长度归一化参数
        self.vocabulary: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.doc_lengths: List[int] = []
        self.avg_doc_length = 0
        self.doc_count = 0
        self.doc_freq: Dict[str, int] = defaultdict(int)
    
    def fit(self, documents: List[str]):
        """拟合语料库"""
        self.doc_count = len(documents)
        self.doc_lengths = []
        
        # 计算文档长度和词频
        for doc in documents:
            words = self._tokenize(doc)
            self.doc_lengths.append(len(words))
            unique_words = set(words)
            for word in unique_words:
                self.doc_freq[word] += 1
        
        # 平均文档长度
        self.avg_doc_length = sum(self.doc_lengths) / len(self.doc_lengths) if self.doc_lengths else 1
        
        # 计算 IDF（BM25 版本）
        for word, freq in self.doc_freq.items():
            self.idf[word] = math.log((self.doc_count - freq + 0.5) / (freq + 0.5) + 1)
            self.vocabulary[word] = len(self.vocabulary)
    
    def transform(self, text: str) -> List[float]:
        """转换文本为向量"""
        vector = [0.0] * self.dim
        words = self._tokenize(text)
        doc_length = len(words) if words else 1
        
        # 计算词频
        word_freq = defaultdict(int)
        for word in words:
            word_freq[word] += 1
        
        # BM25 评分
        for word, freq in word_freq.items():
            if word in self.vocabulary:
                idx = self.vocabulary[word] % self.dim
                
                # TF 部分：(k1 + 1) * tf / (k1 * (1 - b + b * dl/avgdl) + tf)
                tf_score = ((self.k1 + 1) * freq) / (self.k1 * (1 - self.b + self.b * doc_length / self.avg_doc_length) + freq)
                
                # IDF 部分
                idf_score = self.idf.get(word, 0)
                
                vector[idx] = tf_score * idf_score
        
        # L2 归一化
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        
        return vector
    
    def embed(self, text: str) -> List[float]:
        """嵌入单个文本"""
        if not self.vocabulary:
            return [0.0] * self.dim
        return self.transform(text)
    
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入"""
        return [self.embed(text) for text in texts]
    
    @property
    def dimension(self) -> int:
        return self.dim
    
    def _tokenize(self, text: str) -> List[str]:
        """简单分词"""
        text = text.lower()
        words = re.findall(r'[\w]+', text)
        return words


class OpenAIEmbedder(EmbeddingModel):
    """
    OpenAI 嵌入 API 接口
    
    需要：pip install openai
    """
    
    def __init__(self, api_key: str, model: str = "text-embedding-ada-002"):
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key)
            self._model = model
        except ImportError:
            raise ImportError("请安装 openai: pip install openai")
    
    def embed(self, text: str) -> List[float]:
        """嵌入文本"""
        response = self.client.embeddings.create(
            model=self._model,
            input=text
        )
        return response.data[0].embedding
    
    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量嵌入（分批次）"""
        all_embeddings = []
        batch_size = 100  # OpenAI API 限制
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            response = self.client.embeddings.create(
                model=self._model,
                input=batch
            )
            all_embeddings.extend([d.embedding for d in response.data])
        
        return all_embeddings
    
    @property
    def dimension(self) -> int:
        # text-embedding-ada-002 返回 1536 维向量
        return 1536 if self._model == "text-embedding-ada-002" else 3072


# ========== 相似度计算 ==========

class SimilarityMetric:
    """相似度计算工具"""
    
    @staticmethod
    def cosine_similarity(v1: List[float], v2: List[float]) -> float:
        """余弦相似度"""
        if len(v1) != len(v2):
            raise ValueError("向量维度不一致")
        
        dot = sum(a * b for a, b in zip(v1, v2))
        norm1 = math.sqrt(sum(a * a for a in v1))
        norm2 = math.sqrt(sum(a * a for a in v2))
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return dot / (norm1 * norm2)
    
    @staticmethod
    def euclidean_distance(v1: List[float], v2: List[float]) -> float:
        """欧氏距离（转换为相似度：1 / (1 + distance)）"""
        if len(v1) != len(v2):
            raise ValueError("向量维度不一致")
        
        distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(v1, v2)))
        return 1.0 / (1.0 + distance)
    
    @staticmethod
    def dot_product(v1: List[float], v2: List[float]) -> float:
        """点积"""
        if len(v1) != len(v2):
            raise ValueError("向量维度不一致")
        
        return sum(a * b for a, b in zip(v1, v2))
    
    @staticmethod
    def jaccard_similarity(set1: set, set2: set) -> float:
        """Jaccard 相似度（基于词集合）"""
        if not set1 or not set2:
            return 0.0
        
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        return intersection / union if union > 0 else 0.0


# ========== 向量存储 ==========

class SimpleVectorStore:
    """
    简单向量存储 - 基于内存，支持持久化
    
    特点:
    - 内存存储（快速）
    - JSON 持久化（可靠）
    - 支持多种相似度算法
    - 支持元数据过滤
    """
    
    def __init__(
        self,
        data_dir: str = "./data/vectors",
        embedding_model: EmbeddingModel = None,
        similarity_metric: str = "cosine"
    ):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.index_file = self.data_dir / "vectors.json"
        
        # 嵌入模型
        self.embedding_model = embedding_model or SimpleTFIDFEmbedder()
        
        # 相似度算法
        self.similarity_metric = similarity_metric
        self._similarity_func = self._get_similarity_func(similarity_metric)
        
        # 向量索引
        self.vectors: Dict[str, VectorEntry] = {}
        
        # 加载持久化数据
        self._load()
    
    def _get_similarity_func(self, metric: str) -> Callable:
        """获取相似度函数"""
        if metric == "cosine":
            return SimilarityMetric.cosine_similarity
        elif metric == "euclidean":
            return SimilarityMetric.euclidean_distance
        elif metric == "dot":
            return SimilarityMetric.dot_product
        else:
            return SimilarityMetric.cosine_similarity
    
    def _generate_id(self, text: str, metadata: Dict = None) -> str:
        """生成唯一 ID"""
        content = text + json.dumps(metadata or {}, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()[:16]
    
    def _load(self):
        """加载持久化数据"""
        if not self.index_file.exists():
            return
        
        try:
            with open(self.index_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            for item in data.get('vectors', []):
                self.vectors[item['id']] = VectorEntry.from_dict(item)
            
            print(f"加载 {len(self.vectors)} 个向量条目")
        
        except Exception as e:
            print(f"加载向量数据失败：{e}")
    
    def _save(self):
        """保存到持久化"""
        data = {
            'vectors': [v.to_dict() for v in self.vectors.values()],
            'metadata': {
                'count': len(self.vectors),
                'updated_at': time.time()
            }
        }
        
        with open(self.index_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def add(
        self,
        text: str,
        metadata: Dict[str, Any] = None,
        vector: List[float] = None
    ) -> str:
        """
        添加向量
        
        Args:
            text: 文本内容
            metadata: 元数据
            vector: 预计算的向量（可选）
        
        Returns:
            条目 ID
        """
        entry_id = self._generate_id(text, metadata)
        
        if entry_id in self.vectors:
            return entry_id  # 已存在
        
        # 生成向量
        if vector is None:
            vector = self.embedding_model.embed(text)
        
        entry = VectorEntry(
            id=entry_id,
            vector=vector,
            text=text,
            metadata=metadata or {},
            created_at=time.time()
        )
        
        self.vectors[entry_id] = entry
        self._save()
        
        return entry_id
    
    def add_batch(
        self,
        texts: List[str],
        metadatas: List[Dict] = None,
        vectors: List[List[float]] = None
    ) -> List[str]:
        """批量添加"""
        ids = []
        
        for i, text in enumerate(texts):
            metadata = metadatas[i] if metadatas and i < len(metadatas) else None
            vector = vectors[i] if vectors and i < len(vectors) else None
            entry_id = self.add(text, metadata, vector)
            ids.append(entry_id)
        
        return ids
    
    def search(
        self,
        query: str,
        top_k: int = 5,
        threshold: float = 0.0,
        filter_fn: Callable[[Dict], bool] = None
    ) -> List[SearchResult]:
        """
        语义搜索
        
        Args:
            query: 查询文本
            top_k: 返回数量
            threshold: 相似度阈值
            filter_fn: 元数据过滤函数
        
        Returns:
            搜索结果列表
        """
        # 生成查询向量
        query_vector = self.embedding_model.embed(query)
        
        results = []
        for entry in self.vectors.values():
            # 元数据过滤
            if filter_fn and not filter_fn(entry.metadata):
                continue
            
            # 计算相似度
            score = self._similarity_func(query_vector, entry.vector)
            
            if score >= threshold:
                results.append(SearchResult(
                    id=entry.id,
                    text=entry.text,
                    score=score,
                    metadata=entry.metadata
                ))
        
        # 按相似度排序
        results.sort(key=lambda x: x.score, reverse=True)
        
        # 限制数量
        return results[:top_k]
    
    def search_by_vector(
        self,
        query_vector: List[float],
        top_k: int = 5,
        threshold: float = 0.0,
        filter_fn: Callable[[Dict], bool] = None
    ) -> List[SearchResult]:
        """
        基于向量搜索
        
        Args:
            query_vector: 查询向量
            top_k: 返回数量
            threshold: 相似度阈值
            filter_fn: 元数据过滤函数
        """
        results = []
        for entry in self.vectors.values():
            # 元数据过滤
            if filter_fn and not filter_fn(entry.metadata):
                continue
            
            # 计算相似度
            score = self._similarity_func(query_vector, entry.vector)
            
            if score >= threshold:
                results.append(SearchResult(
                    id=entry.id,
                    text=entry.text,
                    score=score,
                    metadata=entry.metadata
                ))
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]
    
    def get(self, entry_id: str) -> Optional[VectorEntry]:
        """获取条目"""
        return self.vectors.get(entry_id)
    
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
        return {
            'count': len(self.vectors),
            'data_dir': str(self.data_dir),
            'embedding_model': type(self.embedding_model).__name__,
            'similarity_metric': self.similarity_metric
        }
    
    def reindex(self):
        """重新索引（使用当前嵌入模型重新计算所有向量）"""
        texts = [entry.text for entry in self.vectors.values()]
        vectors = self.embedding_model.embed_batch(texts)
        
        for entry, vector in zip(self.vectors.values(), vectors):
            entry.vector = vector
        
        self._save()


# ========== 向量检索器 ==========

class VectorRetriever:
    """
    向量检索器 - 高级检索接口
    
    特点:
    - 文档索引
    - 语义检索
    - 记忆管理
    - 上下文拼接
    """
    
    def __init__(
        self,
        data_dir: str = "./data/vectors",
        embedding_model: EmbeddingModel = None,
        similarity_metric: str = "cosine"
    ):
        self.store = SimpleVectorStore(
            data_dir=data_dir,
            embedding_model=embedding_model,
            similarity_metric=similarity_metric
        )
    
    def index(
        self,
        texts: List[str],
        metadatas: List[Dict] = None
    ) -> List[str]:
        """索引文档"""
        return self.store.add_batch(texts, metadatas)
    
    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        filter_fn: Callable[[Dict], bool] = None
    ) -> List[Dict]:
        """检索相关文档"""
        results = self.store.search(query, top_k=top_k, filter_fn=filter_fn)
        
        return [
            {
                'id': r.id,
                'text': r.text,
                'score': r.score,
                'metadata': r.metadata,
                'rank': i + 1
            }
            for i, r in enumerate(results)
        ]
    
    def retrieve_with_context(
        self,
        query: str,
        context_key: str = 'source',
        context_template: str = "[{source}] {text}",
        top_k: int = 3
    ) -> str:
        """
        检索并拼接上下文
        
        Args:
            query: 查询文本
            context_key: 上下文键名（从 metadata 中获取）
            context_template: 上下文模板
            top_k: 返回数量
        
        Returns:
            拼接的上下文字符串
        """
        results = self.retrieve(query, top_k=top_k)
        
        if not results:
            return ""
        
        context_parts = []
        for r in results:
            source = r['metadata'].get(context_key, 'unknown')
            text = r['text']
            context_parts.append(context_template.format(source=source, text=text))
        
        return "\n\n".join(context_parts)
    
    def add_memory(
        self,
        content: str,
        memory_type: str = 'general',
        **kwargs
    ) -> str:
        """
        添加记忆
        
        Args:
            content: 记忆内容
            memory_type: 记忆类型（general/strategy/experience/knowledge）
            **kwargs: 其他元数据
        
        Returns:
            记忆 ID
        """
        metadata = {
            'type': memory_type,
            **kwargs
        }
        return self.store.add(content, metadata)
    
    def search_memory(
        self,
        query: str,
        memory_type: str = None,
        top_k: int = 3
    ) -> List[Dict]:
        """
        搜索记忆
        
        Args:
            query: 查询文本
            memory_type: 记忆类型（None 表示搜索所有）
            top_k: 返回数量
        
        Returns:
            记忆列表
        """
        # 获取更多以便过滤
        results = self.store.search(query, top_k=top_k * 2)
        
        # 按类型过滤
        if memory_type:
            results = [r for r in results if r.metadata.get('type') == memory_type]
            results = results[:top_k]
        
        return [
            {
                'id': r.id,
                'text': r.text,
                'score': r.score,
                'type': r.metadata.get('type'),
                'metadata': r.metadata,
                'rank': i + 1
            }
            for i, r in enumerate(results)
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
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        stats = self.store.get_stats()
        
        # 按类型统计
        type_counts = defaultdict(int)
        for entry in self.store.vectors.values():
            mem_type = entry.metadata.get('type', 'unknown')
            type_counts[mem_type] += 1
        
        stats['by_type'] = dict(type_counts)
        
        return stats


# ========== 快速接口 ==========

def create_vector_retriever(
    data_dir: str = "./data/vectors",
    embedding_model: str = "tfidf",
    similarity_metric: str = "cosine"
) -> VectorRetriever:
    """
    创建向量检索器
    
    Args:
        data_dir: 数据目录
        embedding_model: 嵌入模型（tfidf/bm25/openai）
        similarity_metric: 相似度算法（cosine/euclidean/dot）
    
    Returns:
        VectorRetriever 实例
    """
    # 选择嵌入模型
    if embedding_model == "bm25":
        model = BM25Embedder()
    elif embedding_model == "openai":
        # 需要配置 API key
        import os
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("请设置 OPENAI_API_KEY 环境变量")
        model = OpenAIEmbedder(api_key)
    else:  # tfidf
        model = SimpleTFIDFEmbedder()
    
    return VectorRetriever(
        data_dir=data_dir,
        embedding_model=model,
        similarity_metric=similarity_metric
    )


def quick_search(query: str, texts: List[str], top_k: int = 3) -> List[Dict]:
    """
    快速搜索（无需初始化）
    
    Args:
        query: 查询文本
        texts: 待搜索的文本列表
        top_k: 返回数量
    
    Returns:
        搜索结果
    """
    # 创建临时存储
    store = SimpleVectorStore()
    
    # 索引文本
    store.add_batch(texts)
    
    # 搜索
    results = store.search(query, top_k=top_k)
    
    return [r.to_dict() for r in results]


# ========== 导出 ==========
__all__ = [
    # 数据类
    "VectorEntry",
    "SearchResult",
    
    # 嵌入模型
    "EmbeddingModel",
    "SimpleTFIDFEmbedder",
    "BM25Embedder",
    "OpenAIEmbedder",
    
    # 相似度
    "SimilarityMetric",
    
    # 存储和检索
    "SimpleVectorStore",
    "VectorRetriever",
    
    # 快速接口
    "create_vector_retriever",
    "quick_search"
]
