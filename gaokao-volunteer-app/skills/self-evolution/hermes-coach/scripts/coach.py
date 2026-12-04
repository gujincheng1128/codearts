"""
Hermes Coach - 对话教练核心模块

融合来源:
- dual-agent-evolution: 8维度质量评分、知识蒸馏引擎
- evolving-agent: 学习飞轮、多模型路由
- mirage-se-v2: 四层记忆系统、策略图谱
- llm-api-tester: API配置管理

功能:
- 对话分析：观察和分析与Hermes的对话内容与质量
- 8维度评估：对话深度、知识广度、新颖性、可信度、知识密度、多样性、可行动性、深度分析
- 知识蒸馏：从对话中提取有价值的知识点，分类存储
- 学习飞轮：经验沉淀 → 策略提取 → 优化建议 → 技能生成
"""

import json
import re
import logging
import hashlib
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field, asdict
from enum import Enum

_log = logging.getLogger("HermesCoach")


# ============================================================
# 数据结构
# ============================================================

class QualityGrade(Enum):
    """质量等级"""
    S = "S"   # 卓越 >= 90
    A = "A"   # 优秀 >= 75
    B = "B"   # 良好 >= 60
    C = "C"   # 一般 >= 40
    D = "D"   # 需改进 < 40


@dataclass
class QualityScores:
    """8维度质量评分"""
    depth_score: float = 0.0       # 对话深度 (权重 20%)
    breadth_score: float = 0.0     # 知识广度 (权重 15%)
    novelty_avg: float = 0.0       # 新颖性 (权重 15%)
    confidence_avg: float = 0.0     # 可信度 (权重 15%)
    density_score: float = 0.0     # 知识密度 (权重 10%)
    diversity_score: float = 0.0   # 多样性 (权重 5%)
    actionability_score: float = 0.0  # 可行动性 (权重 10%)
    depth_analysis_score: float = 0.0  # 深度分析 (权重 10%)
    
    @property
    def overall_score(self) -> float:
        """加权综合评分"""
        return (
            self.depth_score * 0.20 +
            self.breadth_score * 0.15 +
            self.novelty_avg * 0.15 +
            self.confidence_avg * 0.15 +
            self.density_score * 0.10 +
            self.diversity_score * 0.05 +
            self.actionability_score * 0.10 +
            self.depth_analysis_score * 0.10
        )
    
    @property
    def grade(self) -> str:
        """等级评定"""
        score = self.overall_score
        if score >= 90: return "S"
        if score >= 75: return "A"
        if score >= 60: return "B"
        if score >= 40: return "C"
        return "D"
    
    def to_dict(self) -> dict:
        return {
            "depth_score": round(self.depth_score, 1),
            "breadth_score": round(self.breadth_score, 1),
            "novelty_avg": round(self.novelty_avg, 1),
            "confidence_avg": round(self.confidence_avg, 1),
            "density_score": round(self.density_score, 1),
            "diversity_score": round(self.diversity_score, 1),
            "actionability_score": round(self.actionability_score, 1),
            "depth_analysis_score": round(self.depth_analysis_score, 1),
            "overall_score": round(self.overall_score, 1),
            "grade": self.grade
        }


@dataclass
class KnowledgeItem:
    """知识条目"""
    content: str
    category: str  # experience | method | tool | concept | anti-pattern
    source: str = "hermes"  # hermes | eryun | consensus
    novelty: float = 0.5
    confidence: float = 0.5
    applicability: float = 0.5
    tags: List[str] = field(default_factory=list)
    created_at: str = ""
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
    
    @property
    def quality_score(self) -> float:
        return self.novelty * 0.3 + self.confidence * 0.35 + self.applicability * 0.35
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AnalysisResult:
    """分析结果"""
    session_id: str
    quality_scores: QualityScores
    knowledge_items: List[KnowledgeItem] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    key_insights: List[str] = field(default_factory=list)
    analyzed_at: str = ""
    
    def __post_init__(self):
        if not self.analyzed_at:
            self.analyzed_at = datetime.now().isoformat()
    
    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "quality_scores": self.quality_scores.to_dict(),
            "knowledge_items": [k.to_dict() for k in self.knowledge_items],
            "suggestions": self.suggestions,
            "key_insights": self.key_insights,
            "analyzed_at": self.analyzed_at
        }


# ============================================================
# 知识分类器
# ============================================================

class KnowledgeClassifier:
    """知识分类器 - 基于关键词模式匹配"""
    
    PATTERNS = {
        "method": [
            r"(方法|步骤|流程|做法|实现|如何|怎么|步骤|流程|方案)",
            r"(首先|然后|接下来|最后|第一步|第二步)",
            r"(设计|实现|架构|框架|模式|pattern)",
        ],
        "experience": [
            r"(经验|实践|实战|实际|案例|例子|踩过|做过)",
            r"(总结|发现|体会|心得|教训)",
        ],
        "tool": [
            r"(工具|框架|库|SDK|API|包)",
            r"(使用|采用|依赖|安装|配置)",
        ],
        "concept": [
            r"(概念|定义|原理|本质|核心|基础)",
            r"(原来|意识到|有趣|关键|值得注意的是)",
        ],
        "anti-pattern": [
            r"(不要|避免|不应该|错误|坑|陷阱|反例)",
            r"(踩过.*坑|吃过.*亏|失败经验)",
        ],
    }
    
    @classmethod
    def classify(cls, text: str) -> str:
        """分类文本"""
        scores = {}
        for cat, patterns in cls.PATTERNS.items():
            score = 0
            for pat in patterns:
                if re.search(pat, text, re.IGNORECASE):
                    score += 1
            scores[cat] = score
        
        if not scores or max(scores.values()) == 0:
            return "concept"
        return max(scores, key=scores.get)


# ============================================================
# 评分引擎
# ============================================================

class ScoringEngine:
    """8维度评分引擎"""
    
    # 质量提升关键词
    QUALITY_BOOSTERS = [
        "具体", "详细", "实际", "案例", "例子", "数据",
        "验证过", "测试过", "生产环境", "实战", "经验",
        "代码", "实现", "方案", "步骤", "关键"
    ]
    
    # 新颖性指标
    NOVELTY_INDICATORS = [
        "新", "独特", "创新", "首次", "原创",
        "很少见", "非主流", "另辟蹊径",
    ]
    
    # 可行动性关键词
    ACTION_KEYWORDS = [
        "如何", "怎么做", "步骤", "方法", "实现",
        "可以", "应该", "建议", "推荐", "使用",
        "调用", "配置", "安装", "部署",
    ]
    
    @classmethod
    def score_novelty(cls, text: str) -> float:
        """评分新颖性 (0-100)"""
        score = 50  # 基础分
        for indicator in cls.NOVELTY_INDICATORS:
            if indicator in text:
                score += 8
        # 包含技术细节略微加分
        if re.search(r'\d+%|\d+\.\d+|v\d+|[A-Z]{2,}', text):
            score += 5
        return min(score, 100)
    
    @classmethod
    def score_confidence(cls, text: str) -> float:
        """评分可信度 (0-100)"""
        score = 50
        for booster in cls.QUALITY_BOOSTERS:
            if booster in text:
                score += 6
        
        # 不确定性表达降低分数
        uncertain = ["可能", "也许", "大概", "不确定", "猜测"]
        for word in uncertain:
            if word in text:
                score -= 5
        
        # 确定性表达加分
        certain = ["确认", "验证过", "测试过", "确定", "事实证明"]
        for word in certain:
            if word in text:
                score += 8
        
        return max(10, min(score, 100))
    
    @classmethod
    def score_actionability(cls, text: str) -> float:
        """评分可行动性 (0-100)"""
        score = 40
        matches = sum(1 for kw in cls.ACTION_KEYWORDS if kw in text)
        score += min(matches * 8, 40)
        return min(score, 100)
    
    @classmethod
    def score_depth(cls, messages: List[Dict]) -> float:
        """评分对话深度 (0-100)"""
        if not messages:
            return 20.0
        
        # 统计消息长度
        total_chars = sum(len(m.get("content", "")) for m in messages)
        msg_count = len(messages)
        avg_chars = total_chars / msg_count if msg_count > 0 else 0
        
        # 长度评分
        length_score = min(avg_chars / 30 * 60 + 20, 80)
        
        # 趋势加分（消息是否越来越长）
        trend_bonus = 0
        if msg_count >= 3:
            lengths = [len(m.get("content", "")) for m in messages]
            trend = (lengths[-1] - lengths[0]) / max(lengths[0], 1)
            trend_bonus = min(max(trend * 8, -10), 15)
        
        # 质量指标加分
        quality_indicators = ["具体", "例如", "代码", "数据", "实现", "方案", "关键", "经验"]
        longest = max(messages, key=lambda m: len(m.get("content", "")))
        quality_count = sum(1 for q in quality_indicators if q in longest.get("content", ""))
        quality_bonus = min(quality_count * 3, 12)
        
        return min(length_score + trend_bonus + quality_bonus, 100)
    
    @classmethod
    def score_breadth(cls, categories: Dict[str, int], total_items: int) -> float:
        """评分知识广度 (0-100)"""
        if not categories or total_items == 0:
            return 10.0
        
        # 分类覆盖率
        category_count = len(categories)
        coverage = min(category_count / 5, 1.0) * 50
        
        # 分布均匀度
        if category_count > 0:
            avg = total_items / category_count
            variance = sum((c - avg) ** 2 for c in categories.values()) / category_count
            evenness = max(0, 1 - (variance / (avg ** 2 + 0.001))) * 50
        else:
            evenness = 0
        
        return coverage + evenness
    
    @classmethod
    def score_diversity(cls, items: List[KnowledgeItem]) -> float:
        """评分多样性 (0-100)"""
        if not items:
            return 0
        
        # 标签多样性
        all_tags = []
        sources = set()
        categories = set()
        
        for item in items:
            all_tags.extend(item.tags)
            sources.add(item.source)
            categories.add(item.category)
        
        tag_score = min(len(set(all_tags)) / max(len(items) * 2, 1), 1) * 40
        source_score = min(len(sources) / 2, 1) * 30
        category_score = min(len(categories) / 5, 1) * 30
        
        return tag_score + source_score + category_score
    
    @classmethod
    def score_density(cls, items: List[KnowledgeItem], rounds: int) -> float:
        """评分知识密度 (0-100)"""
        if rounds <= 0:
            rounds = 1
        # 每轮>5条即满分
        return min((len(items) / rounds) * 20, 100)
    
    @classmethod
    def compute_all_scores(cls, messages: List[Dict], knowledge_items: List[KnowledgeItem]) -> QualityScores:
        """计算所有维度评分"""
        # 按来源分组
        hermes_msgs = [m for m in messages if m.get("role") == "hermes"]
        
        # 计算各维度
        depth = cls.score_depth(messages)
        
        # 知识项统计
        categories = {}
        for item in knowledge_items:
            categories[item.category] = categories.get(item.category, 0) + 1
        
        novelty_scores = [cls.score_novelty(item.content) for item in knowledge_items]
        confidence_scores = [cls.score_confidence(item.content) for item in knowledge_items]
        
        return QualityScores(
            depth_score=depth,
            breadth_score=cls.score_breadth(categories, len(knowledge_items)),
            novelty_avg=sum(novelty_scores) / max(len(novelty_scores), 1) if novelty_scores else 50,
            confidence_avg=sum(confidence_scores) / max(len(confidence_scores), 1) if confidence_scores else 50,
            density_score=cls.score_density(knowledge_items, len(hermes_msgs)),
            diversity_score=cls.score_diversity(knowledge_items),
            actionability_score=sum(cls.score_actionability(item.content) for item in knowledge_items) / max(len(knowledge_items), 1) if knowledge_items else 40,
            depth_analysis_score=depth * 0.8  # 深度分析与对话深度相关
        )


# ============================================================
# 知识蒸馏器
# ============================================================

class KnowledgeDistiller:
    """知识蒸馏器 - 从对话中提取知识"""
    
    CATEGORY_EMOJI = {
        "experience": "💡",
        "method": "🔧",
        "tool": "🛠️",
        "concept": "📝",
        "anti-pattern": "⚠️",
    }
    
    def __init__(self, min_quality: float = 20):
        self.min_quality = min_quality
    
    def distill(self, messages: List[Dict]) -> List[KnowledgeItem]:
        """从消息列表中蒸馏知识"""
        items = []
        
        for msg in messages:
            content = msg.get("content", "")
            role = msg.get("role", "unknown")
            
            # 短消息不提取
            if len(content) < 50:
                continue
            
            # 分段处理
            segments = self._split_segments(content)
            
            for segment in segments:
                if len(segment.strip()) < 30:
                    continue
                
                # 分类
                category = KnowledgeClassifier.classify(segment)
                
                # 评分
                novelty = ScoringEngine.score_novelty(segment) / 100
                confidence = ScoringEngine.score_confidence(segment) / 100
                applicability = ScoringEngine.score_actionability(segment) / 100
                
                item = KnowledgeItem(
                    content=segment.strip(),
                    category=category,
                    source=role,
                    novelty=novelty,
                    confidence=confidence,
                    applicability=applicability,
                    tags=self._extract_tags(segment)
                )
                
                # 过滤低质量
                if item.quality_score * 100 >= self.min_quality:
                    items.append(item)
        
        # 去重
        items = self._deduplicate(items)
        
        return items
    
    def _split_segments(self, text: str) -> List[str]:
        """拆分文本段落"""
        # 按换行+序号/符号拆分
        parts = re.split(r'\n(?=\d[\.\)]|\n[-*•]|\n#{1,3}\s)', text)
        
        # 如果拆分太少，按句子拆分
        if len(parts) <= 2 and len(text) > 300:
            sentences = re.split(r'[。！？\n](?=\s*[A-Z\u4e00-\u9fff【(「])', text)
            parts = [p.strip() for p in sentences if len(p.strip()) > 20]
        
        return [p.strip() for p in parts if p.strip()]
    
    def _extract_tags(self, text: str) -> List[str]:
        """提取标签"""
        tags = []
        patterns = [
            r'(Python|JavaScript|API|HTTP|JSON|SQL|数据库|缓存)',
            r'(Agent|LLM|模型|训练|推理|Prompt)',
            r'(安全|加密|认证|权限)',
            r'(性能|优化|并发|异步)',
            r'(错误|异常|重试|容错)',
            r'(MCP|Skill|工具|插件)',
        ]
        for pat in patterns:
            match = re.search(pat, text, re.IGNORECASE)
            if match:
                tags.append(match.group())
        return list(set(tags))[:8]
    
    def _deduplicate(self, items: List[KnowledgeItem], threshold: float = 0.85) -> List[KnowledgeItem]:
        """去重"""
        unique = []
        for item in items:
            is_dup = False
            for existing in unique:
                sim = self._text_similarity(item.content, existing.content)
                if sim >= threshold:
                    is_dup = True
                    # 保留分数更高的
                    if item.quality_score > existing.quality_score:
                        unique.remove(existing)
                        unique.append(item)
                    break
            if not is_dup:
                unique.append(item)
        return unique
    
    def _text_similarity(self, a: str, b: str) -> float:
        """文本相似度"""
        words_a = set(re.findall(r'[\u4e00-\u9fff\w]+', a.lower()))
        words_b = set(re.findall(r'[\u4e00-\u9fff\w]+', b.lower()))
        if not words_a or not words_b:
            return 0.0
        intersection = words_a & words_b
        union = words_a | words_b
        return len(intersection) / len(union)
    
    def format_knowledge_markdown(self, items: List[KnowledgeItem]) -> str:
        """格式化知识为Markdown"""
        if not items:
            return "_暂无知识条目_"
        
        # 按质量排序
        sorted_items = sorted(items, key=lambda x: x.quality_score, reverse=True)
        
        lines = []
        for item in sorted_items:
            emoji = self.CATEGORY_EMOJI.get(item.category, "📝")
            lines.append(f"{emoji} **[{item.category.upper()}]**")
            lines.append(f"\n{item.content}\n")
            lines.append(f"| 新颖性 | 可信度 | 可行动性 |")
            lines.append(f"|:------:|:------:|:--------:|")
            lines.append(f"| {item.novelty:.0%} | {item.confidence:.0%} | {item.applicability:.0%} |")
            lines.append("---")
        
        return "\n".join(lines)


# ============================================================
# 建议生成器
# ============================================================

class SuggestionGenerator:
    """优化建议生成器"""
    
    @classmethod
    def generate(cls, scores: QualityScores) -> List[str]:
        """基于评分生成建议"""
        suggestions = []
        
        if scores.depth_score < 50:
            suggestions.append("对话深度不足，建议增加轮次或优化开场Prompt")
        if scores.breadth_score < 40:
            suggestions.append("知识类型较单一，可尝试更多话题角度")
        if scores.novelty_avg < 40:
            suggestions.append("新颖度偏低，鼓励探索非标准答案")
        if scores.confidence_avg < 45:
            suggestions.append("可信度不足，可要求提供案例或验证信息")
        if scores.actionability_score < 35:
            suggestions.append("可行动性较弱，建议要求总结具体步骤")
        if scores.diversity_score < 30:
            suggestions.append("多样性不足，话题可能过于聚焦")
        if scores.density_score < 40:
            suggestions.append("知识密度偏低，每轮可产出更多知识点")
        
        if not suggestions:
            if scores.grade in ("S", "A"):
                suggestions.append("质量优秀，继续保持当前策略")
            else:
                suggestions.append("各项指标均衡，可通过增加轮次提升深度")
        
        return suggestions[:4]


# ============================================================
# 核心教练类
# ============================================================

class HermesCoach:
    """
    Hermes 对话教练
    
    用法:
        coach = HermesCoach()
        
        # 分析对话
        result = coach.analyze_dialogue(messages)
        print(f"评分: {result.quality_scores.overall_score}/100 ({result.quality_scores.grade})")
        
        # 提取知识
        knowledge = coach.distill_knowledge(messages)
        
        # 获取建议
        suggestions = coach.get_suggestions(session_id)
    """
    
    def __init__(self, base_dir: str = None):
        if base_dir is None:
            base_dir = Path(__file__).parent.parent / "memory"
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        
        # 组件初始化
        self.distiller = KnowledgeDistiller()
        self.scoring_engine = ScoringEngine()
        self.suggestion_gen = SuggestionGenerator()
        
        # 历史记录
        self.history_dir = self.base_dir / "history"
        self.history_dir.mkdir(exist_ok=True)
        
        _log.info(f"HermesCoach initialized at {self.base_dir}")
    
    def analyze_dialogue(self, messages: List[Dict], session_id: str = None) -> AnalysisResult:
        """
        分析对话质量
        
        Args:
            messages: 对话消息列表 [{"role": "hermes"|"eryun", "content": "..."}]
            session_id: 会话ID
            
        Returns:
            AnalysisResult: 分析结果
        """
        if not session_id:
            session_id = self._generate_session_id()
        
        # 蒸馏知识
        knowledge_items = self.distiller.distill(messages)
        
        # 计算评分
        quality_scores = self.scoring_engine.compute_all_scores(messages, knowledge_items)
        
        # 生成建议
        suggestions = self.suggestion_gen.generate(quality_scores)
        
        # 提取关键洞察
        insights = self._extract_insights(knowledge_items, quality_scores)
        
        # 构建结果（保存原始消息用于报告）
        result = AnalysisResult(
            session_id=session_id,
            quality_scores=quality_scores,
            knowledge_items=knowledge_items,
            suggestions=suggestions,
            key_insights=insights
        )
        # 临时保存原始消息引用
        result._original_messages = messages
        
        # 保存历史
        self._save_analysis(result)
        
        _log.info(f"[分析完成] session={session_id[:12]} score={quality_scores.overall_score:.1f} grade={quality_scores.grade}")
        
        return result
    
    def distill_knowledge(self, messages: List[Dict]) -> List[KnowledgeItem]:
        """蒸馏对话中的知识"""
        return self.distiller.distill(messages)
    
    def get_suggestions(self, session_id: str) -> List[str]:
        """获取历史会话的优化建议"""
        history_file = self.history_dir / f"{session_id}.json"
        if history_file.exists():
            with open(history_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get("suggestions", [])
        return []
    
    def get_history(self, limit: int = 10) -> List[Dict]:
        """获取历史分析记录"""
        files = sorted(self.history_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        
        history = []
        for f in files[:limit]:
            try:
                with open(f, 'r', encoding='utf-8') as fp:
                    history.append(json.load(fp))
            except:
                pass
        
        return history
    
    def format_report_markdown(self, result: AnalysisResult, messages: list = None) -> str:
        """格式化分析报告为Markdown（对话记录优先）"""
        scores = result.quality_scores
        grade_icons = {"S": "🏆", "A": "⭐", "B": "✅", "C": "🔶", "D": "❌"}
        
        lines = [
            "# 📊 Hermes 对话分析报告",
            "",
            f"**会话ID**: `{result.session_id[:16]}...`",
            f"**分析时间**: {result.analyzed_at[:19]}",
            "",
            "---",
            "",
            "## 📝 对话记录",
            "",
        ]
        
        # 如果提供了消息列表，先输出对话记录
        if messages:
            for i, msg in enumerate(messages, 1):
                role = msg.get("role", "unknown")
                content = msg.get("content", "")
                role_name = "👤 用户" if role == "eryun" else "🤖 Hermes"
                lines.append(f"**{i}. {role_name}**")
                lines.append(f"{content}")
                lines.append("")
            lines.append("---")
            lines.append("")
        
        # 然后输出评分总览
        lines.extend([
            f"## ⭐ 综合评分: **{scores.overall_score:.1f}/100** {grade_icons.get(scores.grade, '?')} ({scores.grade})",
            "",
            "| 评分维度 | 分数 | 权重 |",
            "|:---------|:----:|:----:|",
            f"| 对话深度 | {scores.depth_score:.1f} | 20% |",
            f"| 知识广度 | {scores.breadth_score:.1f} | 15% |",
            f"| 新颖性 | {scores.novelty_avg:.1f} | 15% |",
            f"| 可信度 | {scores.confidence_avg:.1f} | 15% |",
            f"| 知识密度 | {scores.density_score:.1f} | 10% |",
            f"| 多样性 | {scores.diversity_score:.1f} | 5% |",
            f"| 可行动性 | {scores.actionability_score:.1f} | 10% |",
            f"| 深度分析 | {scores.depth_analysis_score:.1f} | 10% |",
            "",
            "---",
            "",
        ])
        
        # 建议
        if result.suggestions:
            lines.append("## 💡 优化建议")
            lines.append("")
            for i, s in enumerate(result.suggestions, 1):
                lines.append(f"{i}. {s}")
            lines.append("")
            lines.append("---")
            lines.append("")
        
        # 关键洞察
        if result.key_insights:
            lines.append("## 🔑 关键洞察")
            lines.append("")
            for insight in result.key_insights:
                lines.append(f"- {insight}")
            lines.append("")
            lines.append("---")
            lines.append("")
        
        # 知识条目
        if result.knowledge_items:
            lines.append(f"## 📚 知识蒸馏 ({len(result.knowledge_items)} 条)")
            lines.append("")
            lines.append(self.distiller.format_knowledge_markdown(result.knowledge_items))
        
        return "\n".join(lines)
    
    # --- 内部方法 ---
    
    def _generate_session_id(self) -> str:
        """生成会话ID"""
        ts = datetime.now().strftime("%Y%m%d%H%M%S")
        suffix = hashlib.md5(str(ts).encode()).hexdigest()[:8]
        return f"coach_{ts}_{suffix}"
    
    def _save_analysis(self, result: AnalysisResult):
        """保存分析结果"""
        history_file = self.history_dir / f"{result.session_id}.json"
        with open(history_file, 'w', encoding='utf-8') as f:
            json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
    
    def _extract_insights(self, items: List[KnowledgeItem], scores: QualityScores) -> List[str]:
        """提取关键洞察"""
        insights = []
        
        # 高分知识
        high_quality = [i for i in items if i.quality_score >= 0.6]
        for item in high_quality[:3]:
            short = item.content[:60] + ("..." if len(item.content) > 60 else "")
            insights.append(f"[{item.category}] {short}")
        
        # 评分洞察
        if scores.novelty_avg >= 70:
            insights.append("✨ 这次对话产生了较多新颖观点")
        if scores.confidence_avg >= 70:
            insights.append("✅ 对话内容有较高的可信度")
        if scores.actionability_score >= 60:
            insights.append("🎯 知识具有较强的可执行性")
        
        return insights[:5]


# ============================================================
# 导出
# ============================================================

__all__ = [
    "HermesCoach",
    "QualityScores", 
    "QualityGrade",
    "KnowledgeItem",
    "AnalysisResult",
    "KnowledgeDistiller",
    "ScoringEngine",
    "SuggestionGenerator",
]


# ============================================================
# 快速测试
# ============================================================

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    
    # 构造模拟对话
    messages = [
        {
            "role": "eryun",
            "content": "Hermes，你在处理错误时有哪些最佳实践？"
        },
        {
            "role": "hermes", 
            "content": """
我在Hermes中采用分层错误处理策略：

1. **错误分类层**：根据异常类型、来源模块和严重程度进行打分，比简单的try-except精细很多。

2. **自适应重试层**：根据错误类型选择不同的重试策略：
   - 网络超时 → 指数退避
   - API限流 → 固定间隔等待

3. **降级保障层**：主路径不可用时自动切换备用方案。

关键经验：
- 错误日志要包含足够的上下文，但不要泄露敏感数据
- 重试一定要有上限，否则可能导致级联故障
- 最容易被忽略的是"部分成功"的处理

这套系统经过几十个版本的迭代，在生产环境中表现很稳定。
"""
        },
        {
            "role": "eryun",
            "content": "这个分层思路很有意思！"
        },
        {
            "role": "hermes",
            "content": """
补充一点具体实现：

我们定义了约15种错误类型，每种都有对应策略：

- `TRANSIENT`: 临时错误 → 自动重试，最多3次
- `RATE_LIMITED`: API限流 → 等待Retry-After时间
- `AUTH_FAILED`: 认证失败 → 不重试，立即通知用户
- `MODEL_OVERLOAD`: 模型过载 → 切换备用模型

一个反模式：重试时使用相同参数。更好的做法是每次重试稍微调整参数（降低temperature、缩短max_tokens），成功率会明显提高。

这是从几百次生产事故中总结的经验。
"""
        }
    ]
    
    print("=" * 50)
    print("  Hermes Coach 测试")
    print("=" * 50)
    
    coach = HermesCoach()
    result = coach.analyze_dialogue(messages)
    
    print(f"\n评分: {result.quality_scores.overall_score:.1f}/100 ({result.quality_scores.grade})")
    print(f"知识条目: {len(result.knowledge_items)}")
    
    print("\n质量详情:")
    for k, v in result.quality_scores.to_dict().items():
        print(f"  {k}: {v}")
    
    print("\n优化建议:")
    for s in result.suggestions:
        print(f"  • {s}")
    
    print("\n" + coach.format_report_markdown(result))
