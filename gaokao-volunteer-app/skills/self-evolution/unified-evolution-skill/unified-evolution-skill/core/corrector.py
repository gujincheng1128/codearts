"""
五大纠错方法引擎
"""
from typing import Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import logging

_log = logging.getLogger("SelfCorrectionEngine")


class CorrectionMethod(Enum):
    """纠错方法类型"""
    POST_MORTEM = "post_mortem"
    CROSS_VALIDATE = "cross_validate"
    CHALLENGE_ASSUMPTION = "challenge"
    FEEDBACK_LOOP = "feedback_loop"
    KNOWLEDGE_TRACE = "knowledge_trace"


@dataclass
class CorrectionResult:
    """纠错结果"""
    method: CorrectionMethod
    issues_found: List[str] = field(default_factory=list)
    improvements: List[str] = field(default_factory=list)
    confidence: float = 0.0
    perspectives: Dict[str, str] = field(default_factory=dict)


class SelfCorrectionEngine:
    """五大纠错方法引擎"""
    
    def __init__(self):
        self.correction_history: List[Dict] = []
    
    def correct(self, response: str, context: Dict = None, 
                method: CorrectionMethod = None) -> CorrectionResult:
        if method is None:
            method = self._select_method(response, context)
        
        method_map = {
            CorrectionMethod.POST_MORTEM: self._post_mortem,
            CorrectionMethod.CROSS_VALIDATE: self._cross_validate,
            CorrectionMethod.CHALLENGE_ASSUMPTION: self._challenge_assumption,
            CorrectionMethod.FEEDBACK_LOOP: self._feedback_loop,
            CorrectionMethod.KNOWLEDGE_TRACE: self._knowledge_trace,
        }
        
        result = method_map[method](response, context)
        self.correction_history.append({
            "method": method.value,
            "timestamp": datetime.now().isoformat(),
            "issues": len(result.issues_found),
        })
        return result
    
    def _select_method(self, response: str, context: Dict) -> CorrectionMethod:
        if context:
            if context.get("important_decision"):
                return CorrectionMethod.CROSS_VALIDATE
            if context.get("has_feedback"):
                return CorrectionMethod.FEEDBACK_LOOP
            if context.get("uncertain"):
                return CorrectionMethod.KNOWLEDGE_TRACE
        
        if "可能" in response or "应该" in response:
            return CorrectionMethod.CHALLENGE_ASSUMPTION
        
        return CorrectionMethod.POST_MORTEM
    
    def _post_mortem(self, response: str, context: Dict) -> CorrectionResult:
        issues = []
        improvements = []
        
        if not response or len(response) < 10:
            issues.append("响应过短或为空")
            improvements.append("提供更完整的回答")
        
        if "但是" in response and "因此" not in response:
            issues.append("可能存在逻辑断层")
            improvements.append("加强因果推理链")
        
        uncertainty_markers = ["可能", "大概", "也许", "应该"]
        uncertainty_count = sum(1 for m in uncertainty_markers if m in response)
        if uncertainty_count > 3:
            issues.append(f"不确定性表达过多({uncertainty_count}处)")
            improvements.append("提供更确定的结论或明确标注不确定性来源")
        
        if not issues:
            improvements.append("保持当前响应质量")
        
        confidence = max(0.1, 1.0 - len(issues) * 0.2)
        
        return CorrectionResult(
            method=CorrectionMethod.POST_MORTEM,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"analysis": "事后复盘完成"},
        )
    
    def _cross_validate(self, response: str, context: Dict) -> CorrectionResult:
        perspectives = {
            "user": self._user_perspective(response),
            "expert": self._expert_perspective(response),
            "critic": self._critic_perspective(response),
        }
        
        negative_count = sum(1 for v in perspectives.values() if "问题" in v or "不足" in v)
        issues = []
        improvements = []
        
        if negative_count >= 2:
            issues.append("多视角交叉验证发现问题")
            improvements.append("根据多视角反馈改进响应")
        
        confidence = 1.0 - negative_count * 0.25
        
        return CorrectionResult(
            method=CorrectionMethod.CROSS_VALIDATE,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives=perspectives,
        )
    
    def _user_perspective(self, response: str) -> str:
        if len(response) > 500:
            return "响应较长，可能影响阅读体验"
        if "例如" in response or "比如" in response:
            return "包含实例，易于理解"
        return "响应结构清晰"
    
    def _expert_perspective(self, response: str) -> str:
        technical_terms = ["算法", "架构", "优化", "性能", "安全"]
        term_count = sum(1 for t in technical_terms if t in response)
        return "技术深度足够" if term_count >= 2 else "可增加技术深度"
    
    def _critic_perspective(self, response: str) -> str:
        if "可能" in response and "但是" not in response:
            return "缺少对立观点分析"
        if "建议" in response:
            return "提供了可执行建议"
        return "批判性分析一般"
    
    def _challenge_assumption(self, response: str, context: Dict) -> CorrectionResult:
        assumption_markers = ["假设", "如果", "认为", "以为", "应该"]
        assumptions = [f"检测到假设标记: {m}" for m in assumption_markers if m in response]
        
        issues = [f"需要验证: {a}" for a in assumptions]
        improvements = ["提供假设验证依据或替代假设"] if assumptions else []
        confidence = 0.8 if not assumptions else 0.6
        
        return CorrectionResult(
            method=CorrectionMethod.CHALLENGE_ASSUMPTION,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"assumptions": assumptions},
        )
    
    def _feedback_loop(self, response: str, context: Dict) -> CorrectionResult:
        feedback = context.get("feedback", {}) if context else {}
        issues = []
        improvements = []
        
        if feedback.get("positive"):
            improvements.append("保持当前策略")
            confidence = 0.9
        elif feedback.get("negative"):
            issues.append("收到负面反馈")
            improvements.append("根据反馈调整策略")
            confidence = 0.5
        else:
            improvements.append("等待更多反馈数据")
            confidence = 0.7
        
        return CorrectionResult(
            method=CorrectionMethod.FEEDBACK_LOOP,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"feedback": str(feedback)},
        )
    
    def _knowledge_trace(self, response: str, context: Dict) -> CorrectionResult:
        source_markers = ["根据", "来源", "参考", "引用"]
        has_source = any(marker in response for marker in source_markers)
        
        issues = []
        improvements = []
        if not has_source:
            issues.append("缺少知识来源标注")
            improvements.append("添加信息来源或置信度标注")
        
        confidence_markers = {
            "高置信": ["确定", "肯定", "必然"],
            "中置信": ["可能", "通常", "一般"],
            "低置信": ["也许", "或许"],
        }
        sources = [f"{level}: {m}" for level, markers in confidence_markers.items() for m in markers if m in response]
        
        confidence = 0.8 if has_source else 0.6
        
        return CorrectionResult(
            method=CorrectionMethod.KNOWLEDGE_TRACE,
            issues_found=issues,
            improvements=improvements,
            confidence=confidence,
            perspectives={"sources": sources},
        )
    
    def get_correction_stats(self) -> Dict:
        if not self.correction_history:
            return {"total": 0}
        
        method_counts = {}
        for record in self.correction_history:
            method = record.get("method", "unknown")
            method_counts[method] = method_counts.get(method, 0) + 1
        
        return {"total": len(self.correction_history), "by_method": method_counts}
