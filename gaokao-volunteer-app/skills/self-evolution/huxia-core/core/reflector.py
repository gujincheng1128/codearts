# 融合版因果反思引擎 - huxia-core v2.0
"""
huxia-core 因果反思引擎 - 融合 mirage-se-v2 三阶反思协议 + SCM 因果模型

融合来源:
- mirage-se-v2: ThreePhaseReflector (三阶反思协议 + 场景化指标)
- huxia-core: CausalReflector (因果链构建)
- evolving-agent: 策略更新机制

三阶反思协议:
1. 结果校验 - 对比执行结果与可度量目标
2. 路径归因 - 通过策略图回溯关键决策点
3. 因果反事实 - 基于 SCM 模型推演"若...则..."

版本：v2.0
创建时间：2026-04-20
"""

import json
import time
import uuid
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path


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
    GENERAL = "general"


@dataclass
class ExecutionTrajectory:
    """执行轨迹"""
    execution_id: str
    domain: str
    query: str
    skill_used: str
    steps: List[Dict]
    success: bool
    duration: float
    errors: List[str] = field(default_factory=list)
    goals: Dict = field(default_factory=dict)
    tools_used: List[str] = field(default_factory=list)
    output: str = ""
    metrics: Dict[str, float] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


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
        
        # 计算满意度
        if passed:
            satisfaction = 1.0
        elif self.value > 0:
            satisfaction = min(actual / self.value, 1.0) if self.operator in ["gte", "gt"] else max(0, 1 - (actual - self.value) / self.value)
        else:
            satisfaction = 0.0
        
        return passed, satisfaction


@dataclass
class ReflectionResult:
    """反思结果"""
    execution_id: str
    domain: str
    timestamp: float
    
    # 第一阶：结果校验
    result_validation: Dict[str, Any] = field(default_factory=dict)
    
    # 第二阶：路径归因
    path_attribution: Dict[str, Any] = field(default_factory=dict)
    
    # 第三阶：因果反事实
    counterfactual: Dict[str, Any] = field(default_factory=dict)
    
    # 综合结论
    root_cause: Optional[str] = None
    corrective_action: Optional[str] = None
    new_hypothesis: Optional[str] = None
    suggestions: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            'execution_id': self.execution_id,
            'domain': self.domain,
            'timestamp': self.timestamp,
            'result_validation': self.result_validation,
            'path_attribution': self.path_attribution,
            'counterfactual': self.counterfactual,
            'root_cause': self.root_cause,
            'corrective_action': self.corrective_action,
            'new_hypothesis': self.new_hypothesis,
            'suggestions': self.suggestions
        }


class CausalReflector:
    """
    因果反思引擎 - 三阶反思协议 + SCM 因果模型
    
    实现:
    1. 结果校验 - 对比执行结果与可度量目标
    2. 路径归因 - 通过策略图回溯关键决策点
    3. 因果反事实 - 基于 SCM 模型推演"若...则..."
    """
    
    def __init__(self, memory_lake=None, strategy_graph=None, data_dir: str = "./data/reflection"):
        self.memory_lake = memory_lake
        self.strategy_graph = strategy_graph
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        self.reflection_history: List[ReflectionResult] = []
        self.reflections_path = self.data_dir / "reflections.json"
        self._load_reflections()
        
        # 场景化指标配置 (mirage-se-v2)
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
            DomainReflection.GENERAL.value: [
                MetricTarget("success_rate", "gte", 0.9, 0.4),
                MetricTarget("time_efficiency", "gte", 0.8, 0.3),
                MetricTarget("quality_score", "gte", 0.8, 0.3),
            ],
        }
        
        # 因果变量模板 (mirage-se-v2)
        self.causal_vars_templates = {
            DomainReflection.CODING.value: [
                "missing_import", "async_timing", "type_mismatch", "null_reference", 
                "logic_error", "boundary_condition", "resource_leak"
            ],
            DomainReflection.SITE_OPS.value: [
                "cache_status", "server_load", "config_change", "deployment_version",
                "network_latency", "database_lock", "disk_space"
            ],
            DomainReflection.CONTENT.value: [
                "topic_relevance", "structure_clarity", "writing_style", "seo_optimization",
                "fact_accuracy", "tone_consistency", "formatting"
            ],
            DomainReflection.GENERAL.value: [
                "input_quality", "context_clarity", "tool_selection", "parameter_tuning"
            ],
        }
        
        # 修复建议模板
        self.corrections = {
            DomainReflection.CODING.value: {
                "syntax": "建议使用 Linter 自动修复语法错误",
                "dependency": "检查依赖版本兼容性",
                "logic": "增加防御性编程和边界检查",
                "async": "添加适当的 await 和错误处理",
                "null": "添加空值检查和默认值"
            },
            DomainReflection.SITE_OPS.value: {
                "performance": "增加缓存或扩容服务器资源",
                "availability": "检查服务健康状态和监控告警",
                "security": "审查最近的配置变更和访问日志",
                "database": "优化查询和增加索引"
            },
            DomainReflection.CONTENT.value: {
                "structure": "重写大纲，优化段落结构",
                "style": "调整语气和用词风格",
                "seo": "优化关键词密度和内链结构",
                "fact": "核实事实准确性，添加引用来源"
            },
            DomainReflection.GENERAL.value: {
                "general": "建议详细记录执行轨迹供下次参考"
            }
        }
    
    def _load_reflections(self):
        """加载历史反思记录"""
        if self.reflections_path.exists():
            try:
                data = json.loads(self.reflections_path.read_text(encoding='utf-8'))
                # 简化：只加载统计信息，不加载完整记录
            except Exception as e:
                print(f"加载反思记录失败：{e}")
    
    def _save_reflection(self, result: ReflectionResult):
        """保存反思记录"""
        try:
            if self.reflections_path.exists():
                data = json.loads(self.reflections_path.read_text(encoding='utf-8'))
            else:
                data = {'reflections': []}
            
            data['reflections'].append(result.to_dict())
            
            # 限制保存数量
            if len(data['reflections']) > 1000:
                data['reflections'] = data['reflections'][-1000:]
            
            self.reflections_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding='utf-8'
            )
        except Exception as e:
            print(f"保存反思记录失败：{e}")
    
    def reflect(
        self,
        execution: ExecutionTrajectory,
        targets: List[MetricTarget] = None
    ) -> ReflectionResult:
        """执行完整三阶反思"""
        
        # 第一阶：结果校验
        result_validation = self._phase1_result_validation(execution, targets)
        
        # 第二阶：路径归因
        path_attribution = self._phase2_path_attribution(execution, result_validation)
        
        # 第三阶：因果反事实
        counterfactual = self._phase3_counterfactual(
            execution.domain, execution.steps, path_attribution
        )
        
        # 推断根因
        root_cause = self._infer_root_cause(result_validation, path_attribution)
        
        # 生成修复建议
        corrective_action = self._generate_corrective_action(
            execution.domain, root_cause
        )
        
        # 生成新假设
        new_hypothesis = self._generate_hypothesis(execution.domain, root_cause)
        
        # 生成改进建议
        suggestions = self._generate_suggestions(
            result_validation, path_attribution, counterfactual
        )
        
        result = ReflectionResult(
            execution_id=execution.execution_id,
            domain=execution.domain,
            timestamp=time.time(),
            result_validation=result_validation,
            path_attribution=path_attribution,
            counterfactual=counterfactual,
            root_cause=root_cause,
            corrective_action=corrective_action,
            new_hypothesis=new_hypothesis,
            suggestions=suggestions
        )
        
        # 保存到记忆
        self.reflection_history.append(result)
        self._save_reflection(result)
        
        return result
    
    def _phase1_result_validation(
        self,
        execution: ExecutionTrajectory,
        targets: List[MetricTarget] = None
    ) -> Dict[str, Any]:
        """
        第一阶：结果校验
        对比执行结果与可度量目标
        """
        validation = {
            "overall_success": execution.success,
            "metrics_check": [],
            "weighted_satisfaction": 0.0,
            "failed_metrics": []
        }
        
        # 获取指标配置
        metrics = targets or self.domain_metrics.get(execution.domain, [])
        if not metrics:
            # 通用指标
            metrics = self.domain_metrics[DomainReflection.GENERAL.value]
        
        # 检查每个指标
        total_weight = 0
        weighted_score = 0
        
        for target in metrics:
            # 获取实际值
            actual = execution.metrics.get(target.name, 0 if target.operator in ["gte", "gt"] else float('inf'))
            
            # 如果 metrics 中没有，尝试从执行结果推断
            if target.name in ["compile_success", "test_pass_rate"]:
                if execution.domain == DomainReflection.CODING.value:
                    actual = 1.0 if execution.success and len(execution.errors) == 0 else 0.0
            
            # 检查是否达标
            passed, satisfaction = target.check(actual)
            
            validation["metrics_check"].append({
                "metric": target.name,
                "target": f"{target.operator} {target.value}",
                "actual": actual,
                "passed": passed,
                "satisfaction": round(satisfaction, 3)
            })
            
            if not passed:
                validation["failed_metrics"].append(target.name)
            
            weighted_score += satisfaction * target.weight
            total_weight += target.weight
        
        # 计算加权满意度
        if total_weight > 0:
            validation["weighted_satisfaction"] = round(weighted_score / total_weight, 3)
        
        return validation
    
    def _phase2_path_attribution(
        self,
        execution: ExecutionTrajectory,
        result_validation: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        第二阶：路径归因
        通过策略图回溯关键决策点
        """
        attribution = {
            "key_decision_points": [],
            "successful_steps": [],
            "failed_steps": [],
            "critical_path": [],
            "confidence_analysis": []
        }
        
        failed_metrics = result_validation.get("failed_metrics", [])
        
        for i, step in enumerate(execution.steps):
            step_analysis = {
                "step_id": i,
                "action": step.get("action", "unknown"),
                "tool": step.get("tool", "none"),
                "outcome": step.get("outcome", "unknown"),
                "confidence": step.get("confidence", 0.5),
                "duration": step.get("duration", 0)
            }
            
            # 分类步骤
            if step.get("outcome") == "success":
                attribution["successful_steps"].append(step_analysis)
            elif step.get("outcome") == "failure":
                attribution["failed_steps"].append(step_analysis)
            
            # 识别关键决策点（低置信度或恢复尝试）
            if step.get("confidence", 1.0) < 0.7 or step.get("recovery_attempt", False):
                attribution["key_decision_points"].append(step_analysis)
            
            # 识别关键路径（失败步骤或标记为关键的步骤）
            if step.get("critical", False) or step.get("outcome") == "failure":
                attribution["critical_path"].append(step_analysis)
            
            # 置信度分析
            attribution["confidence_analysis"].append({
                "step_id": i,
                "action": step.get("action"),
                "confidence": step.get("confidence", 0.5)
            })
        
        # 计算平均置信度
        confidences = [s.get("confidence", 0.5) for s in execution.steps]
        if confidences:
            attribution["avg_confidence"] = round(sum(confidences) / len(confidences), 3)
        
        return attribution
    
    def _phase3_counterfactual(
        self,
        domain: str,
        steps: List[Dict],
        attribution: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        第三阶：因果反事实
        基于 SCM 模型推演"若...则..."
        """
        counterfactual = {
            "interventions": [],
            "predicted_outcomes": [],
            "counterfactual_chains": []
        }
        
        # 获取因果变量模板
        causal_vars = self.causal_vars_templates.get(domain, [])
        
        # 针对失败步骤生成反事实推演
        failed_steps = attribution.get("failed_steps", [])
        
        for failed_step in failed_steps[:3]:  # 最多处理前 3 个失败步骤
            action = failed_step.get("action", "")
            
            # 为每个因果变量生成干预假设
            for var in causal_vars[:3]:  # 最多处理前 3 个变量
                intervention = {
                    "action": action,
                    "intervene_on": var,
                    "counterfactual": f"若修改 {var}，{action} 结果是否会改变？",
                    "confidence": 0.7,
                    "expected_impact": "medium"
                }
                counterfactual["interventions"].append(intervention)
                
                # 预测结果
                predicted_outcome = {
                    "intervention": var,
                    "predicted_success_probability": 0.75,
                    "confidence_interval": [0.6, 0.9]
                }
                counterfactual["predicted_outcomes"].append(predicted_outcome)
        
        # 构建反事实链
        for i, step in enumerate(failed_steps[:2]):
            chain = {
                "chain_id": i,
                "current_cause": step.get("action", "unknown"),
                "alternative_action": f"使用不同的 {step.get('tool', '工具')}",
                "expected_result": "可能避免失败",
                "confidence": 0.65
            }
            counterfactual["counterfactual_chains"].append(chain)
        
        return counterfactual
    
    def _infer_root_cause(
        self,
        result_validation: Dict[str, Any],
        path_attribution: Dict[str, Any]
    ) -> str:
        """推断根因"""
        failed_metrics = result_validation.get("failed_metrics", [])
        failed_steps = path_attribution.get("failed_steps", [])
        
        # 基于失败指标推断
        if "compile_success" in failed_metrics or "error_rate" in failed_metrics:
            return "代码/配置层面存在错误，建议检查语法和依赖"
        elif "test_pass_rate" in failed_metrics:
            return "单元测试未通过，可能存在逻辑错误或边界条件未处理"
        elif "uptime" in failed_metrics or "response_time_ms" in failed_metrics:
            return "系统资源或配置问题，建议检查服务器状态"
        elif "readability_score" in failed_metrics or "completion_rate" in failed_metrics:
            return "内容质量不达标，建议优化结构和表达"
        elif "execution_time" in failed_metrics:
            return "性能问题，可能需要优化算法或增加资源"
        
        # 基于失败步骤推断
        if failed_steps:
            last_failure = failed_steps[-1]
            return f"关键步骤 '{last_failure.get('action', 'unknown')}' 执行失败"
        
        return f"可能与以下因素相关：{', '.join(failed_metrics[:3])}" if failed_metrics else "无法定位明确根因"
    
    def _generate_corrective_action(self, domain: str, root_cause: str) -> str:
        """生成修复建议"""
        domain_corrections = self.corrections.get(domain, self.corrections[DomainReflection.GENERAL.value])
        
        # 根据根因关键词匹配修复建议
        if "语法" in root_cause or "syntax" in root_cause.lower():
            return domain_corrections.get("syntax", "建议使用 Linter 自动修复")
        elif "依赖" in root_cause or "dependency" in root_cause.lower():
            return domain_corrections.get("dependency", "检查依赖版本兼容性")
        elif "逻辑" in root_cause or "logic" in root_cause.lower():
            return domain_corrections.get("logic", "增加防御性编程和边界检查")
        elif "性能" in root_cause or "performance" in root_cause.lower():
            return domain_corrections.get("performance", "增加缓存或扩容服务器资源")
        elif "空值" in root_cause or "null" in root_cause.lower():
            return domain_corrections.get("null", "添加空值检查和默认值")
        elif "异步" in root_cause or "async" in root_cause.lower():
            return domain_corrections.get("async", "添加适当的 await 和错误处理")
        else:
            return domain_corrections.get("general", "建议详细记录执行轨迹供下次参考")
    
    def _generate_hypothesis(self, domain: str, root_cause: str) -> str:
        """生成新假设"""
        return f"假设：在{domain}场景下执行任务时，{root_cause}更容易发生，需要在下次执行前特别关注"
    
    def _generate_suggestions(
        self,
        result_validation: Dict[str, Any],
        path_attribution: Dict[str, Any],
        counterfactual: Dict[str, Any]
    ) -> List[str]:
        """生成改进建议"""
        suggestions = []
        
        # 基于失败指标
        failed_metrics = result_validation.get("failed_metrics", [])
        if failed_metrics:
            suggestions.append(f"重点关注以下指标：{', '.join(failed_metrics[:3])}")
        
        # 基于低置信度步骤
        low_confidence_steps = [
            s for s in path_attribution.get("key_decision_points", [])
            if s.get("confidence", 1.0) < 0.7
        ]
        if low_confidence_steps:
            suggestions.append(f"有 {len(low_confidence_steps)} 个步骤置信度较低，建议增加验证")
        
        # 基于反事实分析
        interventions = counterfactual.get("interventions", [])
        if interventions:
            suggestions.append(f"可尝试 {len(interventions)} 种改进方案，建议优先测试高置信度的干预")
        
        # 通用建议
        if not suggestions:
            suggestions.append("执行表现良好，继续保持当前的策略和方法")
        
        return suggestions
    
    def save_reflection(self, result: ReflectionResult, output_dir: str = None) -> str:
        """保存反思报告到文件"""
        output_path = Path(output_dir) if output_dir else self.data_dir
        output_path.mkdir(parents=True, exist_ok=True)
        
        file_path = output_path / f"reflection_{result.execution_id}.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(result.to_dict(), f, ensure_ascii=False, indent=2)
        
        return str(file_path)
    
    def get_reflection_stats(self) -> Dict[str, Any]:
        """获取反思统计"""
        if not self.reflections_path.exists():
            return {"total": 0}
        
        try:
            data = json.loads(self.reflections_path.read_text(encoding='utf-8'))
            reflections = data.get('reflections', [])
            
            by_domain = {}
            for r in reflections:
                domain = r.get('domain', 'unknown')
                if domain not in by_domain:
                    by_domain[domain] = {"count": 0, "success_rate": 0}
                by_domain[domain]["count"] += 1
            
            for domain in by_domain:
                domain_reflections = [r for r in reflections if r.get('domain') == domain]
                successes = sum(1 for r in domain_reflections if r.get('result_validation', {}).get('overall_success', False))
                by_domain[domain]["success_rate"] = successes / len(domain_reflections) if domain_reflections else 0
            
            return {
                "total": len(reflections),
                "by_domain": by_domain,
                "recent": reflections[-10:] if len(reflections) > 10 else reflections
            }
        except Exception as e:
            return {"error": str(e)}


# ========== 快速接口 ==========

def quick_reflect(
    execution_id: str = None,
    domain: str = "general",
    success: bool = True,
    steps: List[Dict] = None,
    metrics: Dict[str, float] = None,
    errors: List[str] = None,
    duration: float = 0
) -> ReflectionResult:
    """快速反思接口"""
    reflector = CausalReflector()
    
    execution = ExecutionTrajectory(
        execution_id=execution_id or str(uuid.uuid4()),
        domain=domain,
        query="快速反思",
        skill_used="quick_reflect",
        steps=steps or [],
        success=success,
        duration=duration,
        errors=errors or [],
        metrics=metrics or {}
    )
    
    return reflector.reflect(execution)


# ========== 导出 ==========
__all__ = [
    "CausalReflector",
    "ExecutionTrajectory",
    "ReflectionResult",
    "MetricTarget",
    "ReflectionPhase",
    "DomainReflection",
    "quick_reflect"
]
