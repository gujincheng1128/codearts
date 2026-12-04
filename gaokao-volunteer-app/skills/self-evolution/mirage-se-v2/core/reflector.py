"""
MIRAGE-SE V2: 三阶反思引擎
Layer 5: 元认知反思与归因

核心能力：
- 结果校验：对比执行结果与可度量目标
- 路径归因：通过策略图回溯关键决策点
- 因果反事实：基于SCM模型推演"若...则..."
"""

import json
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
import re


class ReflectionPhase(Enum):
    """反思三阶段"""
    RESULT_VALIDATION = "result_validation"      # 结果校验
    PATH_ATTRIBUTION = "path_attribution"        # 路径归因
    COUNTERFACTUAL = "counterfactual"            # 因果反事实


class DomainReflection(Enum):
    """三大场景反思协议"""
    CODING = "coding"
    SITE_OPS = "site_ops"
    CONTENT = "content"


@dataclass
class ExecutionResult:
    """执行结果"""
    success: bool
    output: Any
    duration: float
    error: Optional[str] = None
    metrics: Dict[str, float] = field(default_factory=dict)


@dataclass
class MetricTarget:
    """度量目标"""
    name: str
    operator: str  # "gte", "lte", "eq", "gt", "lt"
    value: float
    weight: float = 1.0
    
    def check(self, actual: float) -> Tuple[bool, float]:
        """检查是否达标"""
        passed = False
        if self.operator == "gte":
            passed = actual >= self.value
        elif self.operator == "lte":
            passed = actual <= self.value
        elif self.operator == "eq":
            passed = abs(actual - self.value) < 0.01
        elif self.operator == "gt":
            passed = actual > self.value
        elif self.operator == "lt":
            passed = actual < self.value
        
        satisfaction = 1.0 if passed else min(actual / self.value, 1.0) if self.value > 0 else 0
        return passed, satisfaction


@dataclass
class ReflectionReport:
    """反思报告"""
    task_id: str
    domain: str
    phase: ReflectionPhase
    timestamp: str
    
    result_validation: Dict[str, Any] = field(default_factory=dict)
    path_attribution: Dict[str, Any] = field(default_factory=dict)
    counterfactual: Dict[str, Any] = field(default_factory=dict)
    
    root_cause: Optional[str] = None
    corrective_action: Optional[str] = None
    new_hypothesis: Optional[str] = None
    
    def to_dict(self) -> Dict:
        result = asdict(self)
        result["phase"] = self.phase.value
        return result


class ThreePhaseReflector:
    """
    三阶反思引擎
    
    融合来源：
    - evolving-agent: 定期自省机制
    - mirage-se-v2: 三阶反思协议
    - 因果推理: SCM反事实推演
    """
    
    def __init__(self, memory_lake=None, strategy_graph=None):
        self.memory_lake = memory_lake
        self.strategy_graph = strategy_graph or {}
        
        self.domain_metrics = {
            DomainReflection.CODING.value: [
                MetricTarget("compile_success", "gte", 1.0, 0.3),
                MetricTarget("test_pass_rate", "gte", 0.9, 0.3),
                MetricTarget("execution_time", "lte", 10.0, 0.2),
                MetricTarget("error_rate", "lte", 0.0, 0.2),
            ],
            DomainReflection.SITE_OPS.value: [
                MetricTarget("uptime", "gte", 0.999, 0.25),
                MetricTarget("response_time_ms", "lte", 300, 0.25),
                MetricTarget("error_rate", "lte", 0.001, 0.25),
                MetricTarget("mttr_minutes", "lte", 2.0, 0.25),
            ],
            DomainReflection.CONTENT.value: [
                MetricTarget("word_count_accuracy", "gte", 0.9, 0.2),
                MetricTarget("key_point_coverage", "gte", 1.0, 0.25),
                MetricTarget("readability_score", "gte", 8.0, 0.25),
                MetricTarget("completion_rate", "gte", 0.75, 0.3),
            ],
        }
        
        self.causal_vars_templates = {
            DomainReflection.CODING.value: ["missing_import", "async_timing", "type_mismatch", "null_reference"],
            DomainReflection.SITE_OPS.value: ["cache_status", "server_load", "config_change", "deployment_version"],
            DomainReflection.CONTENT.value: ["topic_relevance", "structure_clarity", "writing_style", "seo_optimization"],
        }
    
    def reflect(self, task_id: str, domain: str, execution_result: ExecutionResult,
                execution_path: List[Dict], targets: List[MetricTarget] = None) -> ReflectionReport:
        """执行完整三阶反思"""
        report = ReflectionReport(
            task_id=task_id, domain=domain, phase=ReflectionPhase.RESULT_VALIDATION,
            timestamp=datetime.now().isoformat()
        )
        
        metrics = targets or self.domain_metrics.get(domain, [])
        report.result_validation = self._phase1_result_validation(execution_result, metrics)
        report.path_attribution = self._phase2_path_attribution(execution_path, report.result_validation)
        report.counterfactual = self._phase3_counterfactual(domain, execution_path, report.path_attribution)
        
        report.root_cause = self._infer_root_cause(report)
        report.corrective_action = self._generate_corrective_action(report)
        report.new_hypothesis = self._generate_hypothesis(report)
        
        return report
    
    def _phase1_result_validation(self, result: ExecutionResult, targets: List[MetricTarget]) -> Dict:
        validation = {"overall_success": result.success, "metrics_check": [], "weighted_satisfaction": 0.0, "failed_metrics": []}
        total_weight = weighted_score = 0
        
        for target in targets:
            actual = result.metrics.get(target.name, 0 if target.operator in ["gte", "gt"] else float('inf'))
            passed, satisfaction = target.check(actual)
            validation["metrics_check"].append({"metric": target.name, "target": f"{target.operator} {target.value}", "actual": actual, "passed": passed, "satisfaction": satisfaction})
            if not passed:
                validation["failed_metrics"].append(target.name)
            weighted_score += satisfaction * target.weight
            total_weight += target.weight
        
        if total_weight > 0:
            validation["weighted_satisfaction"] = weighted_score / total_weight
        return validation
    
    def _phase2_path_attribution(self, path: List[Dict], result_validation: Dict) -> Dict:
        attribution = {"key_decision_points": [], "successful_steps": [], "failed_steps": [], "critical_path": []}
        for i, step in enumerate(path):
            step_analysis = {"step_id": i, "action": step.get("action", "unknown"), "outcome": step.get("outcome", "unknown"), "confidence": step.get("confidence", 0.5)}
            if step.get("outcome") == "success":
                attribution["successful_steps"].append(step_analysis)
            elif step.get("outcome") == "failure":
                attribution["failed_steps"].append(step_analysis)
            if step.get("confidence", 1.0) < 0.7 or step.get("recovery_attempt", False):
                attribution["key_decision_points"].append(step_analysis)
            if step.get("critical", False) or step.get("outcome") == "failure":
                attribution["critical_path"].append(step_analysis)
        return attribution
    
    def _phase3_counterfactual(self, domain: str, path: List[Dict], attribution: Dict) -> Dict:
        counterfactual = {"interventions": [], "predicted_outcomes": [], "counterfactual_chains": []}
        causal_vars = self.causal_vars_templates.get(domain, [])
        for failed_step in attribution.get("failed_steps", []):
            action = failed_step.get("action", "")
            for var in causal_vars[:3]:
                counterfactual["interventions"].append({"action": action, "intervene_on": var, "counterfactual": f"若修改 {var}，{action} 结果是否会改变？", "confidence": 0.7})
        return counterfactual
    
    def _infer_root_cause(self, report: ReflectionReport) -> str:
        failed_metrics = report.result_validation.get("failed_metrics", [])
        if "compile_success" in failed_metrics or "error_rate" in failed_metrics:
            return "代码/配置层面存在错误，建议检查语法和依赖"
        elif "uptime" in failed_metrics or "response_time_ms" in failed_metrics:
            return "系统资源或配置问题，建议检查服务器状态"
        elif "readability_score" in failed_metrics or "completion_rate" in failed_metrics:
            return "内容质量不达标，建议优化结构和表达"
        return f"可能与以下因素相关: {', '.join(failed_metrics[:2])}" if failed_metrics else "无法定位明确根因"
    
    def _generate_corrective_action(self, report: ReflectionReport) -> str:
        corrections = {
            DomainReflection.CODING.value: {"syntax": "建议使用Linter自动修复", "dependency": "检查依赖版本", "logic": "增加防御性编程"},
            DomainReflection.SITE_OPS.value: {"performance": "增加缓存或扩容", "availability": "检查服务健康", "security": "审查最近变更"},
            DomainReflection.CONTENT.value: {"structure": "重写大纲", "style": "调整语气", "seo": "优化关键词"}
        }
        domain_corrections = corrections.get(report.domain, {})
        return domain_corrections.get(list(domain_corrections.keys())[0], "建议详细记录执行轨迹供下次参考")
    
    def _generate_hypothesis(self, report: ReflectionReport) -> str:
        return f"假设：在{report.domain}场景下执行任务时，{report.root_cause}更容易发生"
    
    def save_reflection(self, report: ReflectionReport, output_dir: str = "./evolution"):
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        file_path = output_path / f"reflection_{report.task_id}_{report.phase.value}.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
        return str(file_path)


__all__ = ["ThreePhaseReflector", "ReflectionPhase", "DomainReflection", "ExecutionResult", "MetricTarget", "ReflectionReport"]
