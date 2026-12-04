"""八维度质量评分引擎 — 修复原版 keyword 匹配问题"""
import re
from typing import Optional
from dataclasses import dataclass, field

_GRADE_MAP = {"S": "S", "A": "A", "B": "B", "C": "C", "D": "D"}


@dataclass
class Dimension:
    name: str
    score: float
    weight: float
    indicators: list = field(default_factory=list)


@dataclass
class QualityResult:
    score: float
    grade: str
    dimensions: dict
    strengths: list
    improvements: list

    @property
    def grade_emoji(self) -> str:
        return _GRADE_MAP.get(self.grade, "\u2753")


class QualityScorer:
    WEIGHTS = {
        "depth": 0.20, "breadth": 0.15, "novelty": 0.15,
        "credibility": 0.15, "density": 0.10, "diversity": 0.05,
        "actionability": 0.10, "analysis": 0.10,
    }
    KEYWORDS = {
        "depth": ["\u539f\u7406", "\u672c\u8d28", "\u5e95\u5c42", "\u673a\u5236",
                  "\u6838\u5fc3", "\u6df1\u5165", "\u6839\u672c", "\u67b6\u6784"],
        "novelty": ["\u521b\u65b0", "\u65b0\u65b9\u6cd5", "\u7a81\u7834",
                    "\u72ec\u7279", "\u539f\u521b"],
        "credibility": ["\u9a8c\u8bc1", "\u786e\u8ba4", "\u51c6\u786e",
                        "\u53ef\u9760", "\u6d4b\u8bd5\u901a\u8fc7"],
        "actionability": ["\u6b65\u9aa4", "\u65b9\u6cd5", "\u5b9e\u73b0",
                          "\u65b9\u6848", "\u5177\u4f53", "\u64cd\u4f5c"],
        "analysis": ["\u5206\u6790", "\u5bf9\u6bd4", "\u8bc4\u4f30",
                     "\u63a8\u5bfc", "\u8bba\u8bc1", "\u903b\u8f91"],
    }
    DEPTH_KEYWORDS = KEYWORDS["depth"]

    def evaluate(self, user_input: str, response: str,
                 context: dict = None) -> QualityResult:
        ctx = context or {}
        dims = {}
        strengths, improvements = [], []

        depth = self._eval_depth(response)
        dims["depth"] = Dimension("\u5bf9\u8bdd\u6df1\u5ea6", depth, 0.20)
        if depth >= 80:
            strengths.append("\u6df1\u5ea6\u5206\u6790\u5230\u4f4d")
        elif depth < 50:
            improvements.append("\u53ef\u6df1\u5165\u63a2\u8ba8\u539f\u7406")

        breadth = self._eval_breadth(response)
        dims["breadth"] = Dimension("\u77e5\u8bc6\u5e7f\u5ea6", breadth, 0.15)

        novelty = self._eval_keywords(response, "novelty", base=40, inc=10)
        dims["novelty"] = Dimension("\u65b0\u9896\u6027", novelty, 0.15)
        if novelty >= 70:
            strengths.append("\u6709\u521b\u65b0\u89c1\u89e3")

        credibility = self._eval_credibility(response)
        dims["credibility"] = Dimension("\u53ef\u4fe1\u5ea6", credibility, 0.15)
        if credibility >= 80:
            strengths.append("\u4fe1\u606f\u53ef\u9760")

        density = self._eval_density(response)
        dims["density"] = Dimension("\u77e5\u8bc6\u5bc6\u5ea6", density, 0.10)

        diversity = self._eval_diversity(response)
        dims["diversity"] = Dimension("\u591a\u6837\u6027", diversity, 0.05)

        actionability = self._eval_keywords(response, "actionability", base=40, inc=8)
        if re.search(r"\d+[\.\u3001]", response):
            actionability = min(100, actionability + 15)
        dims["actionability"] = Dimension("\u53ef\u884c\u52a8\u6027", actionability, 0.10)
        if actionability >= 70:
            strengths.append("\u5177\u4f53\u53ef\u6267\u884c")

        analysis = self._eval_keywords(response, "analysis", base=40, inc=10)
        dims["analysis"] = Dimension("\u6df1\u5ea6\u5206\u6790", analysis, 0.10)
        if analysis >= 70:
            strengths.append("\u5206\u6790\u6df1\u5165")

        total = sum(d.score * d.weight for d in dims.values())
        grade = self._grade(total)
        return QualityResult(round(total, 1), grade, dims, strengths, improvements)

    def _eval_depth(self, text: str) -> float:
        s = 50.0
        n = len(text)
        if n > 500:
            s += 15
        elif n > 300:
            s += 10
        elif n > 150:
            s += 5
        for kw in self.DEPTH_KEYWORDS:
            if kw in text:
                s += 5
        if text.count("\n\n") >= 3:
            s += 10
        return min(100, s)

    def _eval_breadth(self, text: str) -> float:
        domains = ["\u6280\u672f", "\u4e1a\u52a1", "\u8bbe\u8ba1",
                   "\u8fd0\u7ef4", "\u5b89\u5168", "\u6027\u80fd"]
        covered = sum(1 for d in domains if d in text)
        return min(100, 50.0 + covered * 8)

    def _eval_keywords(self, text: str, group: str, base: float = 40,
                       inc: float = 10) -> float:
        s = base
        for kw in self.KEYWORDS.get(group, []):
            if kw in text:
                s += inc
        return min(100, s)

    def _eval_credibility(self, text: str) -> float:
        s = 50.0
        for m in ["\u786e\u8ba4", "\u9a8c\u8bc1", "\u6d4b\u8bd5",
                  "\u8bc1\u660e", "\u51c6\u786e"]:
            if m in text:
                s += 8
        for m in ["\u53ef\u80fd", "\u4e5f\u8bb8", "\u5927\u6982", "\u731c\u6d4b"]:
            if m in text:
                s -= 5
        return max(0, min(100, s))

    def _eval_density(self, text: str) -> float:
        pts = text.count("\n-") + text.count("\n*") + text.count("\u3002")
        if pts >= 10:
            return 90
        elif pts >= 7:
            return 75
        elif pts >= 5:
            return 60
        elif pts >= 3:
            return 45
        return 30

    def _eval_diversity(self, text: str) -> float:
        s = 50.0
        if "\u53c2\u8003" in text or "\u6765\u6e90" in text:
            s += 20
        if "\u5bf9\u6bd4" in text or "vs" in text.lower():
            s += 15
        return min(100, s)

    @staticmethod
    def _grade(score: float) -> str:
        if score >= 90:
            return "S"
        elif score >= 75:
            return "A"
        elif score >= 60:
            return "B"
        elif score >= 40:
            return "C"
        return "D"
