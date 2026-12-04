"""
Hermes 八维度质量评分引擎 - 融合 hermes-workflow SKILL.md
基于八维度评分体系，比原4维度更全面

维度权重：
- 对话深度 20% - 消息长度、趋势加分、质量指标
- 知识广度 15% - 分类覆盖率、分布均匀度
- 新颖性 15% - 创新指标、技术细节
- 可信度 15% - 质量提升词、确定性表达
- 知识密度 10% - 每轮产出知识点数量
- 多样性 5% - 标签、来源、分类多样性
- 可行动性 10% - 具体步骤、实现方案
- 深度分析 10% - 深度分析与对话深度关联
"""
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
import re


@dataclass
class QualityDimension:
    """质量维度"""
    name: str
    score: float  # 0-100
    weight: float
    indicators: List[str] = field(default_factory=list)


@dataclass
class QualityResultV2:
    """质量评估结果 V2"""
    score: float  # 0-100
    grade: str  # S/A/B/C/D
    dimensions: Dict[str, QualityDimension]
    strengths: List[str]
    improvements: List[str]
    
    @property
    def grade_emoji(self) -> str:
        """等级表情"""
        grades = {"S": "🏆", "A": "🟢", "B": "🟡", "C": "🟠", "D": "🔴"}
        return grades.get(self.grade, "❓")


class QualityScorerV2:
    """
    八维度质量评分引擎
    
    等级评定：
    - S: ≥ 90 卓越
    - A: ≥ 75 优秀
    - B: ≥ 60 良好
    - C: ≥ 40 一般
    - D: < 40 需改进
    """
    
    def __init__(self):
        self._dimension_weights = {
            "depth": 0.20,        # 对话深度
            "breadth": 0.15,      # 知识广度
            "novelty": 0.15,      # 新颖性
            "credibility": 0.15,  # 可信度
            "density": 0.10,      # 知识密度
            "diversity": 0.05,    # 多样性
            "actionability": 0.10, # 可行动性
            "analysis": 0.10      # 深度分析
        }
        
        # 指标关键词
        self._quality_keywords = {
            "novelty": ["创新", "新方法", "新思路", "突破", "首次", "原创", "独特"],
            "credibility": ["验证", "确认", "准确", "正确", "可靠", "测试通过"],
            "actionability": ["步骤", "方法", "实现", "方案", "具体", "操作", "执行"],
            "depth": ["原理", "本质", "底层", "机制", "核心", "深入", "根本"],
            "analysis": ["分析", "对比", "评估", "推导", "论证", "逻辑", "因果"]
        }
    
    def evaluate(
        self,
        user_input: str,
        response: str,
        context: Dict[str, Any] = None
    ) -> QualityResultV2:
        """
        八维度质量评估
        
        Args:
            user_input: 用户输入
            response: AI响应
            context: 额外上下文（对话轮数、历史等）
        
        Returns:
            QualityResultV2: 质量评估结果
        """
        context = context or {}
        dimensions: Dict[str, QualityDimension] = {}
        strengths: List[str] = []
        improvements: List[str] = []
        
        # 1. 对话深度 (20%)
        depth_score = self._evaluate_depth(response, context)
        dimensions["depth"] = QualityDimension(
            name="对话深度",
            score=depth_score,
            weight=0.20,
            indicators=self._get_indicators(response, "depth")
        )
        if depth_score >= 80:
            strengths.append("深度分析到位，触及本质")
        elif depth_score < 50:
            improvements.append("可深入探讨底层原理")
        
        # 2. 知识广度 (15%)
        breadth_score = self._evaluate_breadth(response, context)
        dimensions["breadth"] = QualityDimension(
            name="知识广度",
            score=breadth_score,
            weight=0.15,
            indicators=["多领域覆盖" if breadth_score > 60 else "领域集中"]
        )
        if breadth_score >= 70:
            strengths.append("知识面广，跨领域关联")
        
        # 3. 新颖性 (15%)
        novelty_score = self._evaluate_novelty(response)
        dimensions["novelty"] = QualityDimension(
            name="新颖性",
            score=novelty_score,
            weight=0.15,
            indicators=self._get_indicators(response, "novelty")
        )
        if novelty_score >= 70:
            strengths.append("有创新见解")
        elif novelty_score < 40:
            improvements.append("可增加创新视角")
        
        # 4. 可信度 (15%)
        credibility_score = self._evaluate_credibility(response)
        dimensions["credibility"] = QualityDimension(
            name="可信度",
            score=credibility_score,
            weight=0.15,
            indicators=self._get_indicators(response, "credibility")
        )
        if credibility_score >= 80:
            strengths.append("信息可靠，有验证支撑")
        elif credibility_score < 50:
            improvements.append("建议增加验证依据")
        
        # 5. 知识密度 (10%)
        density_score = self._evaluate_density(response)
        dimensions["density"] = QualityDimension(
            name="知识密度",
            score=density_score,
            weight=0.10,
            indicators=[f"知识点约{int(density_score/10)}个"]
        )
        if density_score >= 70:
            strengths.append("信息密度高")
        
        # 6. 多样性 (5%)
        diversity_score = self._evaluate_diversity(response, context)
        dimensions["diversity"] = QualityDimension(
            name="多样性",
            score=diversity_score,
            weight=0.05,
            indicators=["多角度分析" if diversity_score > 60 else "单一视角"]
        )
        
        # 7. 可行动性 (10%)
        actionability_score = self._evaluate_actionability(response)
        dimensions["actionability"] = QualityDimension(
            name="可行动性",
            score=actionability_score,
            weight=0.10,
            indicators=self._get_indicators(response, "actionability")
        )
        if actionability_score >= 70:
            strengths.append("具体可执行")
        elif actionability_score < 40:
            improvements.append("建议增加具体操作步骤")
        
        # 8. 深度分析 (10%)
        analysis_score = self._evaluate_analysis(response)
        dimensions["analysis"] = QualityDimension(
            name="深度分析",
            score=analysis_score,
            weight=0.10,
            indicators=self._get_indicators(response, "analysis")
        )
        if analysis_score >= 70:
            strengths.append("分析深入，逻辑清晰")
        
        # 计算总分
        total_score = sum(
            dim.score * dim.weight
            for dim in dimensions.values()
        )
        
        # 确定等级
        grade = self._calculate_grade(total_score)
        
        return QualityResultV2(
            score=round(total_score, 1),
            grade=grade,
            dimensions=dimensions,
            strengths=strengths,
            improvements=improvements
        )
    
    def _evaluate_depth(self, response: str, context: Dict) -> float:
        """评估对话深度"""
        score = 50.0
        
        # 长度加分
        if len(response) > 500:
            score += 15
        elif len(response) > 300:
            score += 10
        elif len(response) > 150:
            score += 5
        
        # 深度关键词
        depth_keywords = ["原理", "本质", "底层", "机制", "核心", "深入", "根本", "架构"]
        for kw in depth_keywords:
            if kw in response:
                score += 5
        
        # 多段落结构化
        if response.count("\n\n") >= 3:
            score += 10
        
        return min(100, score)
    
    def _evaluate_breadth(self, response: str, context: Dict) -> float:
        """评估知识广度"""
        score = 50.0
        
        # 多领域关键词
        domains = ["技术", "业务", "设计", "运维", "安全", "性能", "数据", "算法"]
        covered = sum(1 for d in domains if d in response)
        score += covered * 5
        
        return min(100, score)
    
    def _evaluate_novelty(self, response: str) -> float:
        """评估新颖性"""
        score = 40.0
        
        novelty_keywords = self._quality_keywords["novelty"]
        for kw in novelty_keywords:
            if kw in response:
                score += 10
        
        return min(100, score)
    
    def _evaluate_credibility(self, response: str) -> float:
        """评估可信度"""
        score = 50.0
        
        # 确定性表达
        certainty_markers = ["确认", "验证", "测试", "证明", "准确"]
        for m in certainty_markers:
            if m in response:
                score += 8
        
        # 不确定性降分
        uncertain_markers = ["可能", "也许", "大概", "猜测"]
        uncertain_count = sum(1 for m in uncertain_markers if m in response)
        score -= uncertain_count * 5
        
        return max(0, min(100, score))
    
    def _evaluate_density(self, response: str) -> float:
        """评估知识密度"""
        # 简化：按段落/要点数量估算
        points = response.count("\n-") + response.count("\n*") + response.count("。")
        
        if points >= 10:
            return 90
        elif points >= 7:
            return 75
        elif points >= 5:
            return 60
        elif points >= 3:
            return 45
        else:
            return 30
    
    def _evaluate_diversity(self, response: str, context: Dict) -> float:
        """评估多样性"""
        score = 50.0
        
        # 检查是否引用多来源
        if "参考" in response or "来源" in response:
            score += 20
        
        # 检查是否对比多方案
        if "对比" in response or "vs" in response.lower():
            score += 15
        
        return min(100, score)
    
    def _evaluate_actionability(self, response: str) -> float:
        """评估可行动性"""
        score = 40.0
        
        # 行动关键词
        action_keywords = self._quality_keywords["actionability"]
        for kw in action_keywords:
            if kw in response:
                score += 8
        
        # 检查是否有步骤编号
        if re.search(r'\d+[\.、]', response):
            score += 15
        
        return min(100, score)
    
    def _evaluate_analysis(self, response: str) -> float:
        """评估深度分析"""
        score = 40.0
        
        # 分析关键词
        analysis_keywords = self._quality_keywords["analysis"]
        for kw in analysis_keywords:
            if kw in response:
                score += 10
        
        return min(100, score)
    
    def _get_indicators(self, response: str, dimension: str) -> List[str]:
        """获取维度指标"""
        keywords = self._quality_keywords.get(dimension, [])
        found = [kw for kw in keywords if kw in response]
        return found[:3] if found else ["一般"]
    
    def _calculate_grade(self, score: float) -> str:
        """计算等级"""
        if score >= 90:
            return "S"
        elif score >= 75:
            return "A"
        elif score >= 60:
            return "B"
        elif score >= 40:
            return "C"
        else:
            return "D"


# 全局实例
_quality_scorer_v2: Optional[QualityScorerV2] = None


def get_quality_scorer_v2() -> QualityScorerV2:
    """获取全局质量评分器实例 V2"""
    global _quality_scorer_v2
    if _quality_scorer_v2 is None:
        _quality_scorer_v2 = QualityScorerV2()
    return _quality_scorer_v2


def evaluate_quality_v2(user_input: str, response: str) -> QualityResultV2:
    """八维度质量评估"""
    return get_quality_scorer_v2().evaluate(user_input, response)
