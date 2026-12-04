"""知识蒸馏引擎 — 五分类 + 质量过滤 + 去重"""
import re, hashlib
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class KnowledgePiece:
    id: str
    content: str
    category: str
    category_emoji: str
    source: str
    quality_score: float
    keywords: list
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    use_count: int = 0


@dataclass
class DistillResult:
    total: int
    filtered: int
    stored: int
    pieces: list


class KnowledgeDistiller:
    CATEGORIES = {
        "experience": ("\U0001f4a1", ["经验", "实践", "实战", "案例", "教训", "总结", "心得"]),
        "method": ("\U0001f527", ["方法", "步骤", "流程", "实现", "方案", "做法", "技巧"]),
        "tool": ("\U0001f6e0\ufe0f", ["工具", "框架", "库", "SDK", "API", "配置", "插件"]),
        "concept": ("\U0001f4dd", ["概念", "定义", "原理", "本质", "核心", "基础", "理论"]),
        "anti-pattern": ("\u26a0\ufe0f", ["不要", "避免", "错误", "坑", "陷阱", "注意", "禁止"]),
    }
    MIN_LEN = 50
    MIN_QUALITY = 20

    def __init__(self):
        self._knowledge: dict[str, KnowledgePiece] = {}
        self._hash_index: dict[str, str] = {}

    def distill(self, messages: list, source: str = "conversation",
                dedup_engine=None) -> DistillResult:
        all_pieces = []
        for msg in messages:
            content = msg.get("content", "")
            all_pieces.extend(self._extract(content, source))

        total = len(all_pieces)
        filtered = [p for p in all_pieces if p.quality_score >= self.MIN_QUALITY]
        stored = 0

        for piece in filtered:
            if dedup_engine:
                dr = dedup_engine.check(piece.content)
                if dr.is_duplicate:
                    continue
            h = hashlib.md5(piece.content.encode()).hexdigest()[:12]
            if h not in self._hash_index:
                self._knowledge[piece.id] = piece
                self._hash_index[h] = piece.id
                stored += 1
            else:
                eid = self._hash_index[h]
                if eid in self._knowledge:
                    self._knowledge[eid].use_count += 1

        return DistillResult(total, len(filtered), stored, filtered)

    def _extract(self, content: str, source: str) -> list:
        pieces = []
        for para in re.split(r"\n\n+", content):
            para = para.strip()
            if len(para) < self.MIN_LEN:
                continue
            cat = self._classify(para)
            if not cat:
                continue
            quality = self._quality(para)
            keywords = self._keywords(para)
            hid = hashlib.md5(para.encode()).hexdigest()[:12]
            pieces.append(KnowledgePiece(
                id=f"{cat[:3]}_{hid}",
                content=para, category=cat,
                category_emoji=self.CATEGORIES[cat][0],
                source=source, quality_score=quality,
                keywords=keywords,
            ))
        return pieces

    def _classify(self, text: str) -> Optional[str]:
        for cat in ["anti-pattern", "experience", "method", "tool", "concept"]:
            for kw in self.CATEGORIES[cat][1]:
                if kw in text:
                    return cat
        return None

    @staticmethod
    def _quality(text: str) -> float:
        s = 50.0
        n = len(text)
        if n > 200:
            s += 15
        elif n > 100:
            s += 10
        if text.count("\n") >= 3:
            s += 10
        if "```" in text or "：" in text or ":" in text:
            s += 10
        if re.search(r"\d+", text):
            s += 5
        return min(100, s)

    @staticmethod
    def _keywords(text: str) -> list:
        stop = {"这是", "那是", "一个", "这个", "那个", "可以", "需要", "应该"}
        words = re.findall(r"[\u4e00-\u9fa5]{2,}", text)
        words = [w for w in words if w not in stop]
        return list(dict.fromkeys(words))[:10]

    def get_stats(self) -> dict:
        cats = {}
        for p in self._knowledge.values():
            cats[p.category] = cats.get(p.category, 0) + 1
        avg_q = sum(p.quality_score for p in self._knowledge.values()) / max(len(self._knowledge), 1)
        return {
            "total": len(self._knowledge),
            "by_category": cats,
            "avg_quality": round(avg_q, 1),
        }
