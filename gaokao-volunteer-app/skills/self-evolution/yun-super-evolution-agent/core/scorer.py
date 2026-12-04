"""
scorer.py — 八维度质量评分 (Eight-Dimension Quality Scorer)
"""

import math
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("yun_evolution.scorer")

# Dimension keys
DIALOGUE_DEPTH = "dialogue_depth"
KNOWLEDGE_BREADTH = "knowledge_breadth"
NOVELTY = "novelty"
CREDIBILITY = "credibility"
KNOWLEDGE_DENSITY = "knowledge_density"
DIVERSITY = "diversity"
ACTIONABILITY = "actionability"
DEEP_ANALYSIS = "deep_analysis"

ALL_DIMENSIONS = [
    DIALOGUE_DEPTH, KNOWLEDGE_BREADTH, NOVELTY, CREDIBILITY,
    KNOWLEDGE_DENSITY, DIVERSITY, ACTIONABILITY, DEEP_ANALYSIS,
]

GRADE_THRESHOLDS = {"S": 90, "A": 75, "B": 60, "C": 40, "D": 0}
QUALITY_GRADES = ["S", "A", "B", "C", "D"]


@dataclass
class DimensionScore:
    """Score for a single dimension."""
    name: str
    score: float = 0.0
    weight: float = 0.0
    evidence: str = ""
    details: dict = field(default_factory=dict)


@dataclass
class ScoreResult:
    """Overall scoring result."""
    total_score: float = 0.0
    grade: str = "D"
    dimensions: dict = field(default_factory=dict)
    suggestions: list = field(default_factory=list)


def get_grade(score: float) -> str:
    """Convert numeric score to letter grade."""
    for grade, threshold in GRADE_THRESHOLDS.items():
        if score >= threshold:
            return grade
    return "D"


class Scorer:
    """Eight-dimension quality scorer with configurable weights.

    Dimensions:
      - dialogue_depth: message length, analysis depth (20%)
      - knowledge_breadth: category coverage (15%)
      - novelty: innovation indicators, technical depth (15%)
      - credibility: certainty expressions, verification (15%)
      - knowledge_density: knowledge points per length (10%)
      - diversity: multi-angle analysis (5%)
      - actionability: concrete steps, implementation (10%)
      - deep_analysis: logic clarity, causal reasoning (10%)
    """

    def __init__(self, config: dict):
        self.config = config.get("scoring", {})
        self.enabled = self.config.get("enabled", True)
        self._dimensions = self._load_dimensions()

    def _load_dimensions(self) -> dict:
        """Load dimension config with weights and thresholds."""
        dims = {}
        raw = self.config.get("dimensions", {})
        for key in ALL_DIMENSIONS:
            info = raw.get(key, {})
            dims[key] = {
                "weight": info.get("weight", _default_weight(key)),
                "threshold": info.get("threshold", 90),
                "description": info.get("description", ""),
            }
        return dims

    def evaluate(self, content: str = "", error: Optional[str] = None,
                 token_consumption: int = 0, **kwargs) -> ScoreResult:
        """Score content across all dimensions.

        Args:
            content: Response content to evaluate.
            error: Error message if execution failed.
            token_consumption: Token count for size estimates.

        Returns:
            ScoreResult with total score, grade, and per-dimension scores.
        """
        result = ScoreResult()

        if error:
            result.total_score = 0
            result.grade = "D"
            result.suggestions = [f"Execution error: {error}"]
            return result

        if not content:
            result.total_score = 0
            result.grade = "D"
            return result

        scores = {}
        total_weight = 0
        weighted_sum = 0

        for dim_key, dim_cfg in self._dimensions.items():
            method = getattr(self, f"_score_{dim_key}", self._score_default)
            dim_result = method(content, token_consumption, kwargs)
            scores[dim_key] = dim_result

            weight = dim_cfg["weight"]
            total_weight += weight
            weighted_sum += dim_result.score * weight

        result.total_score = round(weighted_sum / total_weight, 2) if total_weight > 0 else 0
        result.grade = get_grade(result.total_score)
        result.dimensions = {
            k: {
                "score": v.score,
                "weight": v.weight,
                "evidence": v.evidence,
            }
            for k, v in scores.items()
        }

        # Generate suggestions for low-scoring dimensions
        for dim_key, dim_score in scores.items():
            if dim_score.score < 60 and dim_score.evidence:
                result.suggestions.append(
                    f"[{dim_key}] {dim_score.evidence}"
                )

        logger.debug(
            f"Score: {result.total_score}, grade={result.grade}, "
            f"dims={ {k: v['score'] for k, v in result.dimensions.items()} }"
        )
        return result

    def _score_dialogue_depth(self, content: str, tokens: int,
                              extra: dict) -> DimensionScore:
        """Score dialogue depth based on length and analysis structure."""
        lines = content.count("\n") + 1
        words = len(content.split())
        has_structure = any(
            marker in content
            for marker in ["1.", "2.", "3.", "- ", "•", "步骤", "第一", "第二"]
        )

        # Base score from content length
        length_factor = min(1.0, words / 200)
        structure_bonus = 20 if has_structure else 0
        score = min(100, length_factor * 80 + structure_bonus)

        evidence_parts = []
        if words < 50:
            evidence_parts.append("content too short")
        if not has_structure:
            evidence_parts.append("lacks structural analysis")
        if lines < 3:
            evidence_parts.append("few paragraphs")

        return DimensionScore(
            name=DIALOGUE_DEPTH,
            score=round(score, 1),
            weight=self._dimensions[DIALOGUE_DEPTH]["weight"],
            evidence="; ".join(evidence_parts) if evidence_parts else "adequate depth",
        )

    def _score_knowledge_breadth(self, content: str, tokens: int,
                                 extra: dict) -> DimensionScore:
        """Score knowledge breadth by category coverage."""
        categories = extra.get("categories", [])
        if not categories:
            # Estimate: look for domain keywords
            domain_keywords = [
                "技术", "方法", "工具", "概念", "经验",
                "theory", "method", "tool", "concept",
                "分析", "实现", "方案", "对比",
            ]
            categories = [kw for kw in domain_keywords if kw in content]

        total_categories = len(extra.get("all_categories", domain_keywords)) or 20
        score = min(100, (len(categories) / max(1, total_categories)) * 100)

        return DimensionScore(
            name=KNOWLEDGE_BREADTH,
            score=round(score, 1),
            weight=self._dimensions[KNOWLEDGE_BREADTH]["weight"],
            evidence=f"covers {len(categories)}/{total_categories} categories" if categories else "no categories detected",
        )

    def _score_novelty(self, content: str, tokens: int,
                       extra: dict) -> DimensionScore:
        """Score novelty based on innovation indicators."""
        novelty_signals = [
            "创新", "新方案", "改进", "优化", "最佳实践",
            "innovative", "novel", "improved", "best practice",
            "对比传统", "相比之前",
        ]
        signal_count = sum(1 for s in novelty_signals if s in content)

        technical_depth = extra.get("technical_depth", 0)
        score = min(100, signal_count * 15 + technical_depth * 10)

        evidence = ""
        if signal_count > 0:
            evidence = f"{signal_count} innovation signals detected"
        else:
            evidence = "no innovation signals"

        return DimensionScore(
            name=NOVELTY,
            score=round(score, 1),
            weight=self._dimensions[NOVELTY]["weight"],
            evidence=evidence,
        )

    def _score_credibility(self, content: str, tokens: int,
                           extra: dict) -> DimensionScore:
        """Score credibility by certainty expression and verification."""
        certainty_words = [
            "确定", "明确", "验证", "证明", "测试通过",
            "certain", "verified", "confirmed", "tested", "proven",
            "文档", "参考", "文档链接", "documentation",
        ]
        vague_words = [
            "可能", "也许", "或许", "大概",
            "maybe", "perhaps", "possibly", "might",
        ]
        certain_count = sum(1 for w in certainty_words if w in content)
        vague_count = sum(1 for w in vague_words if w in content)

        base = 50
        certain_bonus = min(40, certain_count * 10)
        vague_penalty = min(40, vague_count * 15)
        score = max(0, min(100, base + certain_bonus - vague_penalty))

        return DimensionScore(
            name=CREDIBILITY,
            score=round(score, 1),
            weight=self._dimensions[CREDIBILITY]["weight"],
            evidence=f"{certain_count} certain, {vague_count} vague expressions",
        )

    def _score_knowledge_density(self, content: str, tokens: int,
                                 extra: dict) -> DimensionScore:
        """Score knowledge density (knowledge points / content length)."""
        knowledge_markers = [
            ":", "：", "是", "指", "定义", "称为",
            "is", "refers to", "defined as", "means",
        ]
        # Estimate knowledge points as content segments
        knowledge_points = extra.get("knowledge_points", 0)
        if not knowledge_points:
            knowledge_points = sum(1 for m in knowledge_markers if m in content)
            knowledge_points = max(1, content.count("\n") * knowledge_points)

        density = knowledge_points / max(1, len(content))
        # Score: 0-100 based on density
        score = min(100, density * 500)

        return DimensionScore(
            name=KNOWLEDGE_DENSITY,
            score=round(score, 1),
            weight=self._dimensions[KNOWLEDGE_DENSITY]["weight"],
            evidence=f"density={density:.4f}" if density > 0 else "low density",
        )

    def _score_diversity(self, content: str, tokens: int,
                         extra: dict) -> DimensionScore:
        """Score diversity of perspectives and approaches."""
        perspective_markers = [
            "从另一个", "另一方面", "除此之外", "对比",
            "on the other hand", "alternatively", "moreover",
            "from the perspective", "角度", "层面",
        ]
        approach_count = sum(1 for m in perspective_markers if m in content)
        score = min(100, approach_count * 20)

        return DimensionScore(
            name=DIVERSITY,
            score=round(score, 1),
            weight=self._dimensions[DIVERSITY]["weight"],
            evidence=f"{approach_count} perspectives detected" if approach_count else "single perspective",
        )

    def _score_actionability(self, content: str, tokens: int,
                             extra: dict) -> DimensionScore:
        """Score actionability — concrete steps and implementation guidance."""
        action_markers = [
            "步骤", "实现", "方法", "配置", "安装",
            "step", "implement", "method", "setup",
            "1.", "2.", "3.", "- [ ]",
        ]
        has_steps = any(m in content for m in action_markers)
        step_count = sum(1 for m in action_markers if m in content)

        score = 0
        if has_steps:
            score = min(100, 40 + step_count * 8)
        evidence = f"{step_count} action markers" if step_count else "no actionable content"

        return DimensionScore(
            name=ACTIONABILITY,
            score=round(score, 1),
            weight=self._dimensions[ACTIONABILITY]["weight"],
            evidence=evidence,
        )

    def _score_deep_analysis(self, content: str, tokens: int,
                             extra: dict) -> DimensionScore:
        """Score depth of analysis — logic chain and causal reasoning."""
        logic_markers = [
            "因为", "所以", "因此", "导致", "原因是",
            "because", "therefore", "thus", "lead to", "result in",
            "如果", "那么", "当", "when", "if",
        ]
        causal_count = sum(1 for m in logic_markers if m in content)
        chain_length = min(5, causal_count)
        score = min(100, chain_length * 20)

        return DimensionScore(
            name=DEEP_ANALYSIS,
            score=round(score, 1),
            weight=self._dimensions[DEEP_ANALYSIS]["weight"],
            evidence=f"{causal_count} causal links" if causal_count else "no deep analysis",
        )

    def _score_default(self, content: str, tokens: int,
                       extra: dict) -> DimensionScore:
        """Fallback scorer for unknown dimensions."""
        return DimensionScore(
            name="unknown",
            score=50.0,
            weight=0.0,
            evidence="default scorer",
        )

    def get_stats(self) -> dict:
        """Return current scoring configuration."""
        return {
            "enabled": self.enabled,
            "dimensions": {
                k: v["weight"] for k, v in self._dimensions.items()
            },
        }


def _default_weight(dim_key: str) -> float:
    """Default weight for a dimension key."""
    weights = {
        DIALOGUE_DEPTH: 0.20,
        KNOWLEDGE_BREADTH: 0.15,
        NOVELTY: 0.15,
        CREDIBILITY: 0.15,
        KNOWLEDGE_DENSITY: 0.10,
        DIVERSITY: 0.05,
        ACTIONABILITY: 0.10,
        DEEP_ANALYSIS: 0.10,
    }
    return weights.get(dim_key, 0.05)
