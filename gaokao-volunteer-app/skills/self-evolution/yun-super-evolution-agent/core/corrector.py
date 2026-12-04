"""
corrector.py — 五大纠错引擎 (Five-Method Correction Engine)
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("yun_evolution.corrector")

# Method keys
REASONING_CORRECTION = "reasoning_correction"
KNOWLEDGE_CORRECTION = "knowledge_correction"
RESPONSE_CORRECTION = "response_correction"
INTENT_CORRECTION = "intent_correction"
MEMORY_CORRECTION = "memory_correction"

ALL_METHODS = [
    REASONING_CORRECTION, KNOWLEDGE_CORRECTION, RESPONSE_CORRECTION,
    INTENT_CORRECTION, MEMORY_CORRECTION,
]


@dataclass
class CorrectionResult:
    """Result of a correction attempt."""
    method: str = ""
    success: bool = False
    corrections: list = field(default_factory=list)
    original: str = ""
    corrected: str = ""
    score_delta: float = 0.0
    details: dict = field(default_factory=dict)


class CorrectorEngine:
    """Five-method correction engine for continuous improvement.

    Methods:
      - reasoning_correction: Fix chain-of-thought errors
      - knowledge_correction: Fix factual inaccuracies
      - response_correction: Fix quality issues in responses
      - intent_correction: Fix intent understanding
      - memory_correction: Fix memory inconsistencies
    """

    def __init__(self, config: dict):
        self.config = config.get("correction", {})
        self.enabled = self.config.get("enabled", True)
        self._methods = self.config.get("methods", {})
        self._stats: dict[str, dict] = {
            m: {"attempts": 0, "successes": 0, "score_delta_total": 0.0}
            for m in ALL_METHODS
        }

    def correct(self, method: str, content: str = "",
                context: dict = None) -> CorrectionResult:
        """Apply a correction method to content.

        Args:
            method: Correction method name (REASONING_CORRECTION, etc.).
            content: Content to correct.
            context: Additional context dict.

        Returns:
            CorrectionResult with corrections applied.
        """
        result = CorrectionResult(method=method)
        if not self.enabled or method not in self._methods:
            return result

        if not self._methods.get(method, {}).get("enabled", True):
            return result

        result.original = content[:200]

        correction_fn = getattr(self, f"_apply_{method}", None)
        if correction_fn:
            result = correction_fn(content, context or {})
            self._record_result(method, result)

        return result

    def correct_all(self, content: str, context: dict = None) -> list[CorrectionResult]:
        """Apply all enabled correction methods in sequence.

        Args:
            content: Content to correct.
            context: Optional context dict.

        Returns:
            List of CorrectionResults from all enabled methods.
        """
        if not self.enabled:
            return []

        results = []
        corrected = content
        for method in ALL_METHODS:
            if self._methods.get(method, {}).get("enabled", True) and corrected:
                result = self._apply_in_sequence(method, corrected, context or {})
                if result.success:
                    corrected = result.corrected
                results.append(result)
                self._record_result(method, result)

        return results

    def _apply_in_sequence(self, method: str, content: str,
                           context: dict) -> CorrectionResult:
        """Apply single correction from chain."""
        correction_fn = getattr(self, f"_apply_{method}", None)
        if not correction_fn:
            return CorrectionResult(method=method)
        return correction_fn(content, context)

    def _apply_reasoning_correction(self, content: str,
                                    context: dict) -> CorrectionResult:
        """Correct reasoning errors — fix logic chain, contradictions."""
        result = CorrectionResult(method=REASONING_CORRECTION)

        corrections = []
        corrected = content

        # Detect common reasoning errors
        logical_flaws = [
            ("因此", "所以", False),  # Causal chain check
            ("如果", "那么", False),
            ("因为", "所以", False),
            ("但是", "不过", False),
        ]

        # Check missing logic connectors in long content
        if len(content) > 100:
            has_causal = any(m[0] in content for m in logical_flaws)
            if not has_causal:
                corrections.append("Missing causal reasoning chain")
                corrected = corrected + (
                    "\n\n[Reasoning Chain]: The above analysis follows from: "
                )

        result.corrections = corrections
        result.success = len(corrections) > 0
        result.corrected = corrected if corrections else content
        result.score_delta = len(corrections) * 5
        result.details = {"flaws_found": len(corrections)}

        return result

    def _apply_knowledge_correction(self, content: str,
                                    context: dict) -> CorrectionResult:
        """Correct knowledge errors — flag unsupported claims."""
        result = CorrectionResult(method=KNOWLEDGE_CORRECTION)

        corrections = []
        corrected = content

        uncertainty_phrases = ["可能", "也许", "大概", "maybe", "perhaps"]
        citations_required = len(content) > 200

        if citations_required:
            has_citations = "[" in content or "(" in content or "参考" in content
            if not has_citations:
                corrections.append("Missing citations for factual claims")

        # Flag unsupported certainty
        uncertain_count = sum(1 for p in uncertainty_phrases if p in content)
        if uncertain_count > 2:
            corrections.append(f"High uncertainty ({uncertain_count} signals)")

        if corrections:
            corrected = corrected + (
                f"\n\n[Knowledge Note]: {'; '.join(corrections)}"
            )

        result.corrections = corrections
        result.success = len(corrections) > 0
        result.corrected = corrected if corrections else content
        result.score_delta = -5 * len(corrections)  # Negative - identified issues
        result.details = {"uncertain_count": uncertain_count}

        return result

    def _apply_response_correction(self, content: str,
                                   context: dict) -> CorrectionResult:
        """Correct response quality — relevance, completeness, structure."""
        result = CorrectionResult(method=RESPONSE_CORRECTION)

        corrections = []
        corrected = content

        # Structure check
        structural_issues = []
        lines = content.strip().split("\n")

        if len(lines) == 1 and len(content) > 50:
            structural_issues.append("No paragraph breaks")

        # Completeness check
        if content.endswith(("...", "etc", "等等", "...)")):
            structural_issues.append("Response appears truncated")
        if content.endswith("?"):
            structural_issues.append("Ends with question (incomplete response)")

        corrections.extend(structural_issues)

        if corrections:
            corrected = corrected + (
                f"\n\n[Response Note]: {'; '.join(corrections)}"
            )

        result.corrections = corrections
        result.success = len(corrections) > 0
        result.corrected = corrected if corrections else content
        result.score_delta = 3 * (5 - len(corrections))  # More issues = lower delta
        result.details = {
            "structural_issues": structural_issues,
            "line_count": len(lines),
        }

        return result

    def _apply_intent_correction(self, content: str,
                                 context: dict) -> CorrectionResult:
        """Correct intent understanding — verify alignment."""
        result = CorrectionResult(method=INTENT_CORRECTION)

        corrections = []
        corrected = content

        query = context.get("query", "")
        if query:
            # Check if response addresses the query's core intent
            query_keywords = set(query.lower().split()) - {
                "的", "了", "是", "在", "有", "和", "与", "或",
                "the", "a", "an", "is", "in", "of", "to", "for",
            }
            response_words = set(content.lower().split())
            overlap = query_keywords & response_words
            if len(overlap) < max(1, len(query_keywords) * 0.2):
                corrections.append("Weak keyword overlap with original query")

        result.corrections = corrections
        result.success = False  # Intent correction is diagnostic, not corrective
        result.corrected = content
        result.score_delta = -len(corrections) * 5
        result.details = {
            "keyword_overlap": len(overlap) if query else 0,
        }

        return result

    def _apply_memory_correction(self, content: str,
                                 context: dict) -> CorrectionResult:
        """Correct memory-related issues — consistency checks."""
        result = CorrectionResult(method=MEMORY_CORRECTION)

        corrections = []

        # Check for contradictory statements within the same content
        contradiction_pairs = [
            ("是", "不是"), ("是", "并非"), ("可以", "不能"),
            ("include", "exclude"), ("always", "never"),
        ]
        for pos, neg in contradiction_pairs:
            if pos in content and neg in content:
                corrections.append(f"Possible contradiction: '{pos}' vs '{neg}'")

        result.corrections = corrections
        result.success = False  # Diagnostic
        result.corrected = content
        result.score_delta = -len(corrections) * 8  # Contradictions are serious
        result.details = {"contradictions_found": len(corrections)}

        return result

    def _record_result(self, method: str, result: CorrectionResult):
        """Record correction stats."""
        if method not in self._stats:
            return
        self._stats[method]["attempts"] += 1
        if result.success:
            self._stats[method]["successes"] += 1
        self._stats[method]["score_delta_total"] += result.score_delta

    def get_stats(self) -> dict:
        """Get correction engine statistics."""
        summary = {}
        for method, stats in self._stats.items():
            attempts = stats["attempts"]
            success_rate = (
                round(stats["successes"] / max(1, attempts), 2)
                if attempts else 0.0
            )
            avg_delta = (
                round(stats["score_delta_total"] / max(1, attempts), 1)
                if attempts else 0.0
            )
            summary[method] = {
                "attempts": attempts,
                "successes": stats["successes"],
                "success_rate": success_rate,
                "avg_score_delta": avg_delta,
            }
        return summary
