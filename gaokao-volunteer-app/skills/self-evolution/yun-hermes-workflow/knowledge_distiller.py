"""
Hermes 知识蒸馏引擎 - 融合 hermes-workflow SKILL.md
从对话中自动提取、分类、去重、存储知识

知识分类：
- experience (💡) - 经验、实践、实战、案例、教训
- method (🔧) - 方法、步骤、流程、实现、方案
- tool (🛠️) - 工具、框架、库、SDK、API、配置
- concept (📝) - 概念、定义、原理、本质、核心
- anti-pattern (⚠️) - 不要、避免、错误、坑、陷阱

蒸馏流程：
原始消息 → 段落拆分 → 分类 → 评分 → 质量过滤 → 去重 → 存储
"""
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
import re
import hashlib


@dataclass
class KnowledgePiece:
    """知识点"""
    id: str
    content: str
    category: str  # experience, method, tool, concept, anti-pattern
    category_emoji: str
    source: str  # 来源
    quality_score: float  # 0-100
    keywords: List[str]
    created_at: datetime = field(default_factory=datetime.now)
    use_count: int = 0


@dataclass
class DistillationResult:
    """蒸馏结果"""
    total_pieces: int
    filtered_pieces: int
    deduplicated: int
    stored: int
    pieces: List[KnowledgePiece]


class KnowledgeDistiller:
    """
    知识蒸馏引擎
    
    从对话中提取有价值的知识，分类存储
    """
    
    def __init__(self):
        # 分类关键词映射
        self._category_keywords = {
            "experience": ["经验", "实践", "实战", "案例", "教训", "总结", "心得", "体会"],
            "method": ["方法", "步骤", "流程", "实现", "方案", "做法", "技巧", "策略"],
            "tool": ["工具", "框架", "库", "SDK", "API", "配置", "插件", "扩展"],
            "concept": ["概念", "定义", "原理", "本质", "核心", "基础", "理论", "理解"],
            "anti-pattern": ["不要", "避免", "错误", "坑", "陷阱", "注意", "禁止", "切记"]
        }
        
        self._category_emojis = {
            "experience": "💡",
            "method": "🔧",
            "tool": "🛠️",
            "concept": "📝",
            "anti-pattern": "⚠️"
        }
        
        # 存储的知识库
        self._knowledge_base: Dict[str, KnowledgePiece] = {}
        self._content_hashes: Dict[str, str] = {}  # hash -> id
        
        # 配置
        self._min_content_length = 50
        self._min_quality_score = 20
        self._dedup_threshold = 0.85
    
    def distill(
        self,
        messages: List[Dict[str, str]],
        source: str = "conversation"
    ) -> DistillationResult:
        """
        从消息列表中蒸馏知识
        
        Args:
            messages: 消息列表，每条包含 role 和 content
            source: 知识来源标识
        
        Returns:
            DistillationResult: 蒸馏结果
        """
        all_pieces: List[KnowledgePiece] = []
        
        # 1. 提取所有知识点
        for msg in messages:
            content = msg.get("content", "")
            pieces = self._extract_pieces(content, source)
            all_pieces.extend(pieces)
        
        total = len(all_pieces)
        
        # 2. 质量过滤
        filtered = [p for p in all_pieces if p.quality_score >= self._min_quality_score]
        
        # 3. 去重
        deduplicated, duplicate_count = self._deduplicate(filtered)
        
        # 4. 存储
        stored_count = 0
        for piece in deduplicated:
            if piece.id not in self._knowledge_base:
                self._knowledge_base[piece.id] = piece
                stored_count += 1
        
        return DistillationResult(
            total_pieces=total,
            filtered_pieces=len(filtered),
            deduplicated=duplicate_count,
            stored=stored_count,
            pieces=deduplicated
        )
    
    def _extract_pieces(self, content: str, source: str) -> List[KnowledgePiece]:
        """从内容中提取知识点"""
        pieces: List[KnowledgePiece] = []
        
        # 按段落分割
        paragraphs = re.split(r'\n\n+', content)
        
        for para in paragraphs:
            para = para.strip()
            
            # 跳过太短的内容
            if len(para) < self._min_content_length:
                continue
            
            # 分类
            category = self._classify(para)
            if not category:
                continue
            
            # 计算质量分
            quality_score = self._calculate_quality(para)
            
            # 提取关键词
            keywords = self._extract_keywords(para)
            
            # 生成ID
            content_hash = hashlib.md5(para.encode()).hexdigest()[:12]
            piece_id = f"{category[:3]}_{content_hash}"
            
            piece = KnowledgePiece(
                id=piece_id,
                content=para,
                category=category,
                category_emoji=self._category_emojis[category],
                source=source,
                quality_score=quality_score,
                keywords=keywords
            )
            
            pieces.append(piece)
        
        return pieces
    
    def _classify(self, text: str) -> Optional[str]:
        """分类知识点"""
        text_lower = text.lower()
        
        # 按优先级检查（anti-pattern 优先）
        for category in ["anti-pattern", "experience", "method", "tool", "concept"]:
            keywords = self._category_keywords[category]
            for kw in keywords:
                if kw in text_lower:
                    return category
        
        return None
    
    def _calculate_quality(self, text: str) -> float:
        """计算质量分"""
        score = 50.0
        
        # 长度加分
        if len(text) > 200:
            score += 15
        elif len(text) > 100:
            score += 10
        
        # 结构化加分
        if text.count("\n") >= 3:
            score += 10
        
        # 代码/数据加分
        if "```" in text or "：" in text or ":" in text:
            score += 10
        
        # 具体数字加分
        if re.search(r'\d+', text):
            score += 5
        
        return min(100, score)
    
    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        # 简化：提取中文词汇
        words = re.findall(r'[\u4e00-\u9fa5]{2,}', text)
        
        # 过滤停用词
        stopwords = {"这是", "那是", "一个", "这个", "那个", "可以", "需要", "应该"}
        words = [w for w in words if w not in stopwords]
        
        # 去重并返回前10
        return list(dict.fromkeys(words))[:10]
    
    def _deduplicate(self, pieces: List[KnowledgePiece]) -> Tuple[List[KnowledgePiece], int]:
        """去重"""
        unique_pieces: List[KnowledgePiece] = []
        duplicate_count = 0
        
        for piece in pieces:
            content_hash = hashlib.md5(piece.content.encode()).hexdigest()[:12]
            
            # 检查是否已存在
            if content_hash in self._content_hashes:
                # 更新已有条目的使用计数
                existing_id = self._content_hashes[content_hash]
                if existing_id in self._knowledge_base:
                    self._knowledge_base[existing_id].use_count += 1
                duplicate_count += 1
                continue
            
            # 新条目
            self._content_hashes[content_hash] = piece.id
            unique_pieces.append(piece)
        
        return unique_pieces, duplicate_count
    
    def get_by_category(self, category: str) -> List[KnowledgePiece]:
        """按分类获取知识"""
        return [p for p in self._knowledge_base.values() if p.category == category]
    
    def search(self, query: str, limit: int = 10) -> List[KnowledgePiece]:
        """搜索知识"""
        query_lower = query.lower()
        results: List[Tuple[float, KnowledgePiece]] = []
        
        for piece in self._knowledge_base.values():
            # 简单匹配：检查关键词
            score = sum(1 for kw in piece.keywords if kw in query_lower)
            if score > 0:
                results.append((score, piece))
        
        # 排序并返回
        results.sort(key=lambda x: x[0], reverse=True)
        return [p for _, p in results[:limit]]
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计"""
        categories: Dict[str, int] = {}
        for piece in self._knowledge_base.values():
            categories[piece.category] = categories.get(piece.category, 0) + 1
        
        avg_quality = sum(p.quality_score for p in self._knowledge_base.values()) / max(len(self._knowledge_base), 1)
        
        return {
            "total_knowledge": len(self._knowledge_base),
            "by_category": categories,
            "avg_quality": round(avg_quality, 1),
            "top_used": sorted(
                self._knowledge_base.values(),
                key=lambda p: p.use_count,
                reverse=True
            )[:5]
        }


# 全局实例
_distiller: Optional[KnowledgeDistiller] = None


def get_distiller() -> KnowledgeDistiller:
    """获取全局蒸馏器实例"""
    global _distiller
    if _distiller is None:
        _distiller = KnowledgeDistiller()
    return _distiller


def distill_knowledge(messages: List[Dict[str, str]], source: str = "conversation") -> DistillationResult:
    """蒸馏知识"""
    return get_distiller().distill(messages, source)
