"""
Hermes 去重引擎 - 融合到 workspace 8步框架
基于 hermes.py Deposit 层的去重机制
"""
import hashlib
import json
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field


@dataclass
class KnowledgeEntry:
    """知识条目"""
    id: str
    content: str
    scene_type: str
    intent: str
    keywords: List[str]
    use_count: int = 1
    success_count: int = 0
    last_used: datetime = None
    similarity_threshold: float = 0.85
    created_at: datetime = field(default_factory=datetime.now)


@dataclass
class DeduplicationResult:
    """去重结果"""
    is_deduplicated: bool
    entry_id: Optional[str]
    similarity: float
    action: str  # "created" | "updated" | "skipped"


class DeduplicationEngine:
    """
    去重引擎
    
    核心逻辑：
    1. 内容哈希 → 快速判断完全重复
    2. 向量相似度 → 判断语义重复
    3. 更新计数 → 跟踪使用频率
    """
    
    def __init__(self, knowledge_base: Dict[str, KnowledgeEntry] = None):
        self.knowledge_base = knowledge_base or {}
        self._hash_index: Dict[str, str] = {}  # hash -> entry_id
        self._similarity_threshold = 0.85
        
    def _compute_hash(self, content: str, scene_type: str) -> str:
        """计算内容哈希"""
        combined = f"{scene_type}:{content}"
        return hashlib.sha256(combined.encode()).hexdigest()[:16]
    
    def _compute_similarity(self, text1: str, text2: str) -> float:
        """
        计算文本相似度
        简化版本：使用 Jaccard 相似度
        实际应用可替换为向量相似度
        """
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
            
        intersection = words1 & words2
        union = words1 | words2
        
        return len(intersection) / len(union)
    
    def check_duplicate(
        self, 
        content: str, 
        scene_type: str,
        intent: str = None
    ) -> DeduplicationResult:
        """
        检查是否重复
        
        Returns:
            DeduplicationResult: 包含去重信息和操作建议
        """
        # 1. 快速哈希检查
        content_hash = self._compute_hash(content, scene_type)
        
        if content_hash in self._hash_index:
            entry_id = self._hash_index[content_hash]
            entry = self.knowledge_base.get(entry_id)
            
            if entry:
                # 完全匹配，更新计数
                entry.use_count += 1
                entry.last_used = datetime.now()
                
                return DeduplicationResult(
                    is_deduplicated=True,
                    entry_id=entry_id,
                    similarity=1.0,
                    action="updated"
                )
        
        # 2. 语义相似度检查
        best_match = None
        best_similarity = 0.0
        
        for entry_id, entry in self.knowledge_base.items():
            if entry.scene_type != scene_type:
                continue
                
            similarity = self._compute_similarity(content, entry.content)
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = entry
        
        # 3. 判断是否达到阈值
        if best_match and best_similarity >= self._similarity_threshold:
            # 语义重复，更新计数
            best_match.use_count += 1
            best_match.last_used = datetime.now()
            
            return DeduplicationResult(
                is_deduplicated=True,
                entry_id=best_match.id,
                similarity=best_similarity,
                action="updated"
            )
        
        # 4. 无重复，创建新条目
        new_entry = KnowledgeEntry(
            id=content_hash,
            content=content,
            scene_type=scene_type,
            intent=intent or "",
            keywords=self._extract_keywords(content),
            last_used=datetime.now()
        )
        
        self.knowledge_base[new_entry.id] = new_entry
        self._hash_index[content_hash] = new_entry.id
        
        return DeduplicationResult(
            is_deduplicated=False,
            entry_id=new_entry.id,
            similarity=1.0,
            action="created"
        )
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词（简化版）"""
        # 实际应用可用 NLP 工具
        words = text.lower().split()
        # 过滤停用词
        stopwords = {"的", "是", "在", "了", "和", "与", "或", "这", "那"}
        return [w for w in words if w not in stopwords and len(w) > 1][:10]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取去重统计"""
        total = len(self.knowledge_base)
        deduplicated = sum(1 for e in self.knowledge_base.values() if e.use_count > 1)
        
        return {
            "total_entries": total,
            "deduplicated_entries": deduplicated,
            "deduplication_rate": deduplicated / max(total, 1),
            "total_use_count": sum(e.use_count for e in self.knowledge_base.values())
        }


# 全局实例
_dedup_engine: Optional[DeduplicationEngine] = None


def get_dedup_engine() -> DeduplicationEngine:
    """获取全局去重引擎实例"""
    global _dedup_engine
    if _dedup_engine is None:
        _dedup_engine = DeduplicationEngine()
    return _dedup_engine


# 便捷函数
def check_duplicate(content: str, scene_type: str) -> DeduplicationResult:
    """检查是否重复"""
    return get_dedup_engine().check_duplicate(content, scene_type)
