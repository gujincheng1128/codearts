"""
Hermes 复用引擎 - 融合到 workspace 8步框架
基于 hermes.py Reuse 层的复用匹配机制
"""
from datetime import datetime
from typing import Optional, Dict, Any, List, Callable
from dataclasses import dataclass, field
import re


@dataclass
class ReuseRule:
    """复用规则"""
    id: str
    pattern: str  # 匹配模式
    execute_logic: str  # 执行逻辑/响应模板
    scene_type: str  # 适用场景
    keywords: List[str]  # 关键词
    
    # 统计
    use_count: int = 0
    success_count: int = 0
    last_used: datetime = None
    created_at: datetime = field(default_factory=datetime.now)
    
    @property
    def success_rate(self) -> float:
        """成功率"""
        return self.success_count / max(self.use_count, 1)


@dataclass
class ReuseMatch:
    """复用匹配结果"""
    is_matched: bool
    match_score: float
    rule: Optional[ReuseRule]
    matched_keywords: List[str] = field(default_factory=list)


class ReuseEngine:
    """
    复用引擎
    
    核心功能：
    1. 模式匹配 → 正则/关键词匹配
    2. 相似度计算 → 找最佳匹配
    3. 成功率跟踪 → 优先推荐高成功率规则
    """
    
    def __init__(self):
        self.rules: Dict[str, ReuseRule] = {}
        self._keyword_index: Dict[str, List[str]] = {}  # keyword -> rule_ids
        self._min_match_score = 0.6
        
    def add_rule(self, rule: ReuseRule) -> None:
        """添加复用规则"""
        self.rules[rule.id] = rule
        
        # 建立关键词索引
        for kw in rule.keywords:
            if kw not in self._keyword_index:
                self._keyword_index[kw] = []
            self._keyword_index[kw].append(rule.id)
    
    def find_best_match(
        self,
        instruction: str,
        scene_type: str = None,
        keywords: List[str] = None
    ) -> ReuseMatch:
        """
        找最佳匹配规则
        
        Args:
            instruction: 用户输入/指令
            scene_type: 场景类型（可选过滤）
            keywords: 提取的关键词（可选）
        
        Returns:
            ReuseMatch: 匹配结果
        """
        candidates: List[tuple] = []  # (score, rule)
        
        # 1. 关键词匹配
        if keywords:
            for kw in keywords:
                if kw in self._keyword_index:
                    for rule_id in self._keyword_index[kw]:
                        rule = self.rules.get(rule_id)
                        if rule:
                            # 场景过滤
                            if scene_type and rule.scene_type != scene_type:
                                continue
                            candidates.append((0.5, rule))
        
        # 2. 正则模式匹配
        for rule in self.rules.values():
            if scene_type and rule.scene_type != scene_type:
                continue
                
            try:
                if re.search(rule.pattern, instruction, re.IGNORECASE):
                    candidates.append((0.8, rule))
            except re.error:
                # 正则无效，跳过
                pass
        
        # 3. 文本相似度匹配（简化版）
        instruction_lower = instruction.lower()
        for rule in self.rules.values():
            if scene_type and rule.scene_type != scene_type:
                continue
                
            # 计算词重叠
            rule_words = set(rule.keywords)
            instr_words = set(instruction_lower.split())
            
            if rule_words and instr_words:
                overlap = len(rule_words & instr_words)
                total = len(rule_words | instr_words)
                similarity = overlap / max(total, 1)
                
                if similarity > 0.3:
                    candidates.append((similarity, rule))
        
        # 4. 去重并选择最佳
        seen_rules = set()
        best_match = None
        best_score = 0.0
        
        for score, rule in candidates:
            if rule.id in seen_rules:
                continue
            seen_rules.add(rule.id)
            
            # 综合评分 = 匹配分 * 成功率
            combined_score = score * (0.5 + 0.5 * rule.success_rate)
            
            if combined_score > best_score:
                best_score = combined_score
                best_match = rule
        
        # 5. 返回结果
        if best_match and best_score >= self._min_match_score:
            # 更新使用计数
            best_match.use_count += 1
            best_match.last_used = datetime.now()
            
            return ReuseMatch(
                is_matched=True,
                match_score=best_score,
                rule=best_match,
                matched_keywords=self._get_matched_keywords(instruction, best_match)
            )
        
        return ReuseMatch(
            is_matched=False,
            match_score=0.0,
            rule=None
        )
    
    def _get_matched_keywords(self, instruction: str, rule: ReuseRule) -> List[str]:
        """获取匹配的关键词"""
        instruction_lower = instruction.lower()
        return [kw for kw in rule.keywords if kw in instruction_lower]
    
    def mark_success(self, rule_id: str, success: bool = True) -> None:
        """标记规则执行成功/失败"""
        rule = self.rules.get(rule_id)
        if rule:
            if success:
                rule.success_count += 1
    
    def get_stats(self) -> Dict[str, Any]:
        """获取复用统计"""
        if not self.rules:
            return {
                "total_rules": 0,
                "avg_success_rate": 0.0,
                "top_rules": []
            }
        
        total_uses = sum(r.use_count for r in self.rules.values())
        total_successes = sum(r.success_count for r in self.rules.values())
        
        # Top 规则
        sorted_rules = sorted(
            self.rules.values(),
            key=lambda r: r.use_count * r.success_rate,
            reverse=True
        )[:5]
        
        return {
            "total_rules": len(self.rules),
            "total_uses": total_uses,
            "total_successes": total_successes,
            "avg_success_rate": total_successes / max(total_uses, 1),
            "top_rules": [
                {
                    "id": r.id,
                    "pattern": r.pattern[:50],
                    "use_count": r.use_count,
                    "success_rate": f"{r.success_rate:.1%}"
                }
                for r in sorted_rules
            ]
        }


# 全局实例
_reuse_engine: Optional[ReuseEngine] = None


def get_reuse_engine() -> ReuseEngine:
    """获取全局复用引擎实例"""
    global _reuse_engine
    if _reuse_engine is None:
        _reuse_engine = ReuseEngine()
    return _reuse_engine


# 便捷函数
def find_reuse(instruction: str, scene_type: str = None) -> ReuseMatch:
    """查找可复用规则"""
    return get_reuse_engine().find_best_match(instruction, scene_type)
