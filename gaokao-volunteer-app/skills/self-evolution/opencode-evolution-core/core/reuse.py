"""复用引擎 — 三级匹配 + 成功率加权"""
import re
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ReuseRule:
    id: str
    pattern: str
    template: str
    scene_type: str
    keywords: list
    use_count: int = 0
    success_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def success_rate(self) -> float:
        if self.use_count == 0:
            return 1.0
        return self.success_count / self.use_count


@dataclass
class ReuseMatch:
    is_matched: bool
    match_score: float
    rule: Optional[ReuseRule]
    matched_keywords: list = field(default_factory=list)


class ReuseEngine:
    def __init__(self, min_score: float = 0.6):
        self._rules: dict[str, ReuseRule] = {}
        self._keyword_index: dict[str, list] = {}
        self._min_score = min_score

    def add(self, rule: ReuseRule):
        self._rules[rule.id] = rule
        for kw in rule.keywords:
            self._keyword_index.setdefault(kw, []).append(rule.id)

    def best_match(self, instruction: str, scene_type: str = None,
                   keywords: list = None) -> ReuseMatch:
        candidates = []

        if keywords:
            for kw in keywords:
                for rid in self._keyword_index.get(kw, []):
                    r = self._rules.get(rid)
                    if r and (not scene_type or r.scene_type == scene_type):
                        candidates.append((0.5, r))

        for r in self._rules.values():
            if scene_type and r.scene_type != scene_type:
                continue
            try:
                if re.search(r.pattern, instruction, re.IGNORECASE):
                    candidates.append((0.8, r))
            except re.error:
                pass

        seen, best_rule, best_score = set(), None, 0.0
        for score, rule in candidates:
            if rule.id in seen:
                continue
            seen.add(rule.id)
            combined = score * (0.5 + 0.5 * rule.success_rate)
            if combined > best_score:
                best_score = combined
                best_rule = rule

        if best_rule and best_score >= self._min_score:
            best_rule.use_count += 1
            matched = [kw for kw in best_rule.keywords if kw in instruction.lower()]
            return ReuseMatch(True, best_score, best_rule, matched)

        return ReuseMatch(False, 0.0, None)

    def mark_success(self, rule_id: str, success: bool = True):
        r = self._rules.get(rule_id)
        if r and success:
            r.success_count += 1

    def get_stats(self) -> dict:
        if not self._rules:
            return {"total_rules": 0, "avg_success_rate": 0.0}
        total_use = sum(r.use_count for r in self._rules.values())
        total_ok = sum(r.success_count for r in self._rules.values())
        top = sorted(self._rules.values(), key=lambda r: r.use_count, reverse=True)[:5]
        return {
            "total_rules": len(self._rules),
            "total_uses": total_use,
            "avg_success_rate": round(total_ok / max(total_use, 1), 3),
            "top_rules": [{"id": r.id, "use_count": r.use_count,
                           "success_rate": round(r.success_rate, 3)} for r in top],
        }
