"""
八维度质量评分系统
"""
from typing import Dict, List
from dataclasses import dataclass, field
from datetime import datetime
import logging

_log = logging.getLogger("EightDimensionScorer")


@dataclass
class DimensionScore:
    """维度评分"""
    name: str
    score: float
    weight: float
    description: str
    details: List[str] = field(default_factory=list)


@dataclass
class QualityReport:
    """质量报告"""
    total_score: float
    dimension_scores: Dict[str, DimensionScore]
    grade: str
    suggestions: List[str]
    timestamp: str = ""
    
    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now().isoformat()


class EightDimensionScorer:
    """八维度质量评分系统"""
    
    DIMENSIONS = {
        "dialogue_depth": {"name": "对话深度", "weight": 0.20, "desc": "问题层次、追问深度"},
        "knowledge_breadth": {"name": "知识广度", "weight": 0.15, "desc": "跨领域覆盖率"},
        "novelty": {"name": "新颖性", "weight": 0.15, "desc": "原创观点 vs 模板"},
        "credibility": {"name": "可信度", "weight": 0.15, "desc": "来源标注、置信度校准"},
        "knowledge_density": {"name": "知识密度", "weight": 0.10, "desc": "单位输出知识点数"},
        "diversity": {"name": "多样性", "weight": 0.05, "desc": "表达方式变化率"},
        "actionability": {"name": "可行动性", "weight": 0.10, "desc": "可执行建议比例"},
        "deep_analysis": {"name": "深度分析", "weight": 0.10, "desc": "因果链完整性"},
    }
    
    def __init__(self):
        self.score_history: List[QualityReport] = []
    
    def score(self, response: str, context: Dict = None) -> QualityReport:
        dimension_scores = {}
        
        for dim_key, dim_config in self.DIMENSIONS.items():
            score, details = getattr(self, f"_score_{dim_key}")(response)
            dimension_scores[dim_key] = DimensionScore(
                name=dim_config["name"],
                score=score,
                weight=dim_config["weight"],
                description=dim_config["desc"],
                details=details,
            )
        
        total_score = sum(ds.score * ds.weight for ds in dimension_scores.values())
        grade = self._determine_grade(total_score)
        suggestions = self._generate_suggestions(dimension_scores)
        
        report = QualityReport(
            total_score=total_score,
            dimension_scores=dimension_scores,
            grade=grade,
            suggestions=suggestions,
        )
        self.score_history.append(report)
        return report
    
    def _score_dialogue_depth(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        question_count = response.count("？") + response.count("?")
        if question_count >= 3:
            score += 20
            details.append(f"包含{question_count}个追问")
        
        if "首先" in response and "其次" in response:
            score += 15
            details.append("具有层次结构")
        
        if "根本原因" in response or "底层逻辑" in response:
            score += 15
            details.append("包含深度分析")
        
        return min(100, score), details
    
    def _score_knowledge_breadth(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        domains = {
            "技术": ["代码", "算法", "架构", "系统", "数据"],
            "商业": ["市场", "用户", "产品", "运营", "增长"],
            "设计": ["体验", "界面", "交互", "视觉", "原型"],
            "管理": ["团队", "流程", "目标", "协作", "迭代"],
        }
        
        covered = sum(1 for kw_list in domains.values() if any(kw in response for kw in kw_list))
        score += covered * 12.5
        details.extend([f"涉及{d}领域" for d, kw_list in domains.items() if any(kw in response for kw in kw_list)])
        
        return min(100, score), details
    
    def _score_novelty(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        template_phrases = ["综上所述", "总而言之", "希望对你有帮助", "这是一个很好的问题"]
        template_count = sum(1 for p in template_phrases if p in response)
        score -= template_count * 10
        
        if template_count == 0:
            details.append("无明显模板化表达")
        
        original_markers = ["我的理解是", "我认为", "从我的经验", "不同于常规"]
        original_count = sum(1 for m in original_markers if m in response)
        score += original_count * 15
        
        if original_count > 0:
            details.append(f"包含{original_count}处原创观点")
        
        return min(100, max(0, score)), details
    
    def _score_credibility(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        source_markers = ["根据", "来源", "参考", "引用", "官方文档"]
        if any(m in response for m in source_markers):
            score += 25
            details.append("包含来源标注")
        
        confidence_markers = {"高": ["确定", "肯定", "必然"], "中": ["可能", "通常", "一般"], "低": ["也许", "或许"]}
        for level, markers in confidence_markers.items():
            if any(m in response for m in markers):
                details.append(f"置信度表达: {level}")
                score += 10
                break
        
        return min(100, score), details
    
    def _score_knowledge_density(self, response: str) -> tuple:
        details = []
        knowledge_markers = ["概念", "原理", "方法", "技术", "工具", "框架", "模式", "策略", "最佳实践"]
        knowledge_count = sum(1 for m in knowledge_markers if m in response)
        
        char_count = len(response)
        density = knowledge_count / (char_count / 100) if char_count > 0 else 0
        score = min(100, density * 20)
        
        if knowledge_count > 0:
            details.append(f"包含{knowledge_count}个知识点标记")
        
        return score, details
    
    def _score_diversity(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        formats = {"列表": ["1.", "2.", "-", "•"], "代码": ["```", "代码"], "引用": [">", "引用"], "强调": ["**", "__"]}
        used = sum(1 for markers in formats.values() if any(m in response for m in markers))
        score += used * 12.5
        details.extend([f"使用{fmt}格式" for fmt, markers in formats.items() if any(m in response for m in markers)])
        
        return min(100, score), details
    
    def _score_actionability(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        action_markers = ["建议", "可以", "尝试", "步骤", "方法", "首先", "然后", "最后", "执行", "操作"]
        action_count = sum(1 for m in action_markers if m in response)
        score += min(30, action_count * 5)
        
        if action_count > 0:
            details.append(f"包含{action_count}个可执行标记")
        
        if "步骤" in response or "第一步" in response:
            score += 20
            details.append("包含具体步骤")
        
        return min(100, score), details
    
    def _score_deep_analysis(self, response: str) -> tuple:
        score = 50.0
        details = []
        
        causal_markers = ["因为", "所以", "导致", "原因", "结果", "影响"]
        causal_count = sum(1 for m in causal_markers if m in response)
        score += min(25, causal_count * 5)
        
        if causal_count > 0:
            details.append(f"包含{causal_count}个因果链标记")
        
        deep_markers = ["根本原因", "底层逻辑", "核心问题", "关键因素"]
        deep_count = sum(1 for m in deep_markers if m in response)
        score += deep_count * 10
        
        if deep_count > 0:
            details.append(f"包含{deep_count}处深度分析")
        
        return min(100, score), details
    
    def _determine_grade(self, score: float) -> str:
        if score >= 90:
            return "S"
        elif score >= 80:
            return "A"
        elif score >= 70:
            return "B"
        elif score >= 60:
            return "C"
        return "D"
    
    def _generate_suggestions(self, dimension_scores: Dict[str, DimensionScore]) -> List[str]:
        suggestions = [f"提升「{ds.name}」: {ds.description}" for ds in dimension_scores.values() if ds.score < 60]
        return suggestions if suggestions else ["整体表现良好，继续保持"]
    
    def get_stats(self) -> Dict:
        if not self.score_history:
            return {"total": 0}
        
        scores = [r.total_score for r in self.score_history]
        grades = {}
        for report in self.score_history:
            grades[report.grade] = grades.get(report.grade, 0) + 1
        
        return {
            "total": len(self.score_history),
            "average_score": sum(scores) / len(scores),
            "max_score": max(scores),
            "min_score": min(scores),
            "grade_distribution": grades,
        }
