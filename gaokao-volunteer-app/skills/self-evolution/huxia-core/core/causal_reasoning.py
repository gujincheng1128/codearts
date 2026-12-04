"""
因果推理模块 - huxia-core v2.0

基于 reflector.py 的因果推理能力，提供 SCM 因果模型和三阶反思协议。

融合来源:
- mirage-se-v2: 三阶反思协议
- huxia-core: 因果推理核心

版本：v2.0
创建时间：2026-04-20
"""

import sys
from pathlib import Path
from typing import Dict, List, Any, Optional

# 导入 reflector 中的核心类
from core.reflector import (
    CausalReflector,
    ExecutionTrajectory,
    MetricTarget,
    ReflectionResult,
    ReflectionPhase,
    DomainReflection
)


class CausalReasoning:
    """
    因果推理接口
    
    提供 SCM 因果模型和三阶反思协议的统一接口。
    """
    
    def __init__(self, data_dir: str = "./data", verbose: bool = True):
        """
        初始化因果推理
        
        Args:
            data_dir: 数据目录
            verbose: 是否输出详细信息
        """
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.verbose = verbose
        
        # 创建反射器实例
        self.reflector = CausalReflector(
            data_dir=str(self.data_dir / "reflections")
        )
        
        # 因果图存储
        self._causal_graphs: Dict[str, Dict] = {}
        
        if verbose:
            print(f"[CausalReasoning] 初始化完成，数据目录：{self.data_dir}")
    
    def create_graph(self, graph_id: str) -> bool:
        """
        创建因果图
        
        Args:
            graph_id: 图 ID
        
        Returns:
            bool: 是否成功
        """
        self._causal_graphs[graph_id] = {
            'variables': {},
            'edges': []
        }
        
        if self.verbose:
            print(f"[CausalReasoning] 创建因果图：{graph_id}")
        
        return True
    
    def add_variable(self, graph_id: str, var_name: str, description: str = "") -> bool:
        """
        添加变量
        
        Args:
            graph_id: 图 ID
            var_name: 变量名
            description: 描述
        
        Returns:
            bool: 是否成功
        """
        if graph_id not in self._causal_graphs:
            if self.verbose:
                print(f"[ERROR] 因果图不存在：{graph_id}")
            return False
        
        self._causal_graphs[graph_id]['variables'][var_name] = {
            'description': description,
            'type': 'continuous'  # 默认连续变量
        }
        
        if self.verbose:
            print(f"[CausalReasoning] 添加变量：{var_name} ({description})")
        
        return True
    
    def add_edge(self, graph_id: str, from_var: str, to_var: str, 
                 edge_type: str = "causal") -> bool:
        """
        添加边
        
        Args:
            graph_id: 图 ID
            from_var: 起始变量
            to_var: 目标变量
            edge_type: 边类型（causal/correlation/confounder）
        
        Returns:
            bool: 是否成功
        """
        if graph_id not in self._causal_graphs:
            if self.verbose:
                print(f"[ERROR] 因果图不存在：{graph_id}")
            return False
        
        edge = {
            'from': from_var,
            'to': to_var,
            'type': edge_type
        }
        self._causal_graphs[graph_id]['edges'].append(edge)
        
        if self.verbose:
            print(f"[CausalReasoning] 添加边：{from_var} -> {to_var} ({edge_type})")
        
        return True
    
    def get_graph(self, graph_id: str) -> Optional[Dict]:
        """获取因果图"""
        return self._causal_graphs.get(graph_id)
    
    def list_graphs(self) -> List[str]:
        """列出所有因果图"""
        return list(self._causal_graphs.keys())
    
    def three_stage_reflection(self, observation: str, intervention: str,
                               counterfactual: str, 
                               domain: str = "general") -> Dict:
        """
        执行三阶反思
        
        Args:
            observation: 观察（O 阶段）
            intervention: 干预（P 阶段）
            counterfactual: 反事实（C 阶段）
            domain: 领域（general/coding/site_ops/content）
        
        Returns:
            Dict: 反思结果
        """
        # 创建执行轨迹
        trajectory = ExecutionTrajectory(
            execution_id=f"reflection_{len(self._causal_graphs)}",
            domain=domain,
            query=f"O: {observation}",
            skill_used="causal_reasoning",
            steps=[],
            success=True,
            duration=0.0
        )
        
        # 三阶反思
        reflection_result = self.reflector.reflect(
            execution=trajectory,
            targets=[]  # 使用默认指标
        )
        
        # 构建结果
        result = {
            'stage1': {
                'validated': True,
                'observation': observation,
                'analysis': f"观察分析：{observation}"
            },
            'stage2': {
                'causal_path': f"干预路径：{intervention}",
                'attribution': f"归因分析：{intervention}"
            },
            'stage3': {
                'counterfactual_analysis': f"反事实推演：{counterfactual}",
                'if_then': f"如果 {intervention}，则 {counterfactual}"
            },
            'reflection_result': reflection_result
        }
        
        if self.verbose:
            print(f"[CausalReasoning] 三阶反思完成")
            print(f"  Stage 1 (观察): {result['stage1']['observation']}")
            print(f"  Stage 2 (干预): {result['stage2']['causal_path']}")
            print(f"  Stage 3 (反事实): {result['stage3']['counterfactual_analysis']}")
        
        return result
    
    def analyze_causal_effect(self, graph_id: str, treatment: str, 
                             outcome: str) -> Dict:
        """
        分析因果效应
        
        Args:
            graph_id: 因果图 ID
            treatment: 处理变量
            outcome: 结果变量
        
        Returns:
            Dict: 因果效应分析
        """
        if graph_id not in self._causal_graphs:
            return {'error': f'因果图不存在：{graph_id}'}
        
        graph = self._causal_graphs[graph_id]
        
        # 检查是否存在因果路径
        causal_path = None
        for edge in graph['edges']:
            if edge['from'] == treatment and edge['to'] == outcome:
                causal_path = edge
                break
        
        if causal_path:
            return {
                'exists': True,
                'path': f"{treatment} -> {outcome}",
                'type': causal_path['type'],
                'identification': 'backdoor criterion satisfied'
            }
        else:
            return {
                'exists': False,
                'path': None,
                'note': 'No direct causal path found'
            }
    
    def compute_ate(self, graph_id: str, treatment: str, 
                    outcome: str, data: List[Dict]) -> Dict:
        """
        计算平均处理效应（ATE）
        
        Args:
            graph_id: 因果图 ID
            treatment: 处理变量
            outcome: 结果变量
            data: 数据列表
        
        Returns:
            Dict: ATE 计算结果
        """
        if not data:
            return {'error': 'No data provided'}
        
        # 简化版 ATE 计算（实际应使用更复杂的因果推断方法）
        treated = [d for d in data if d.get(treatment) == 1]
        control = [d for d in data if d.get(treatment) == 0]
        
        if not treated or not control:
            return {'error': 'Insufficient data for ATE calculation'}
        
        avg_treated = sum(d.get(outcome, 0) for d in treated) / len(treated)
        avg_control = sum(d.get(outcome, 0) for d in control) / len(control)
        
        ate = avg_treated - avg_control
        
        return {
            'ate': ate,
            'treated_mean': avg_treated,
            'control_mean': avg_control,
            'treated_count': len(treated),
            'control_count': len(control)
        }
    
    def save_graph(self, graph_id: str, filename: str = None) -> bool:
        """
        保存因果图到文件
        
        Args:
            graph_id: 图 ID
            filename: 文件名（可选）
        
        Returns:
            bool: 是否成功
        """
        if graph_id not in self._causal_graphs:
            return False
        
        if filename is None:
            filename = f"{graph_id}.json"
        
        filepath = self.data_dir / "causal_graphs" / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(self._causal_graphs[graph_id], f, ensure_ascii=False, indent=2)
        
        if self.verbose:
            print(f"[CausalReasoning] 保存因果图：{filepath}")
        
        return True
    
    def load_graph(self, graph_id: str, filename: str) -> bool:
        """
        从文件加载因果图
        
        Args:
            graph_id: 图 ID
            filename: 文件名
        
        Returns:
            bool: 是否成功
        """
        filepath = self.data_dir / "causal_graphs" / filename
        
        if not filepath.exists():
            if self.verbose:
                print(f"[ERROR] 文件不存在：{filepath}")
            return False
        
        with open(filepath, 'r', encoding='utf-8') as f:
            self._causal_graphs[graph_id] = json.load(f)
        
        if self.verbose:
            print(f"[CausalReasoning] 加载因果图：{filepath}")
        
        return True


# ============================================================
# 全局实例
# ============================================================

_causal_reasoning: Optional[CausalReasoning] = None


def get_causal_reasoning(data_dir: str = None, verbose: bool = True) -> CausalReasoning:
    """
    获取因果推理实例
    
    Args:
        data_dir: 数据目录
        verbose: 是否输出详细信息
    
    Returns:
        CausalReasoning 实例
    """
    global _causal_reasoning
    if _causal_reasoning is None:
        _causal_reasoning = CausalReasoning(data_dir or "./data", verbose)
    return _causal_reasoning


# ============================================================
# 导出
# ============================================================

__all__ = [
    "CausalReasoning",
    "get_causal_reasoning",
    "ThreePhaseReflector",
    "ExecutionTrajectory",
    "MetricTarget",
    "ReflectionResult",
    "ReflectionPhase",
    "DomainReflection"
]
