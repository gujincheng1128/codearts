"""
MIRAGE-SE V2: Agent 核心引擎
整合八层架构的主入口
"""

from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime
import json, re

from .memory_lake import MemoryLake, Domain
from .reflector import ThreePhaseReflector, ExecutionResult
from .validator import ConstitutionalValidator
from .neuro_symbolic import NeuroSymbolicEngine, ReasoningMode


@dataclass
class TaskContext:
    task_id: str
    domain: str
    input: str


class MIRAGESEAgent:
    """MIRAGE-SE V2 核心Agent"""
    
    def __init__(self, base_path: str = "./mirage-se-v2"):
        self.base_path = base_path
        self.memory_lake = MemoryLake(f"{base_path}/memory")
        self.reflector = ThreePhaseReflector()
        self.validator = ConstitutionalValidator()
        self.neuro_symbolic = NeuroSymbolicEngine()
    
    def execute(self, task: str, domain: str = "coding", context: Dict = None) -> Dict:
        """执行任务"""
        task_id = f"task_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # L8: 安全验证
        safety = self.validator.validate(task, domain)
        if not safety.passed:
            return {"success": False, "error": f"安全验证失败: {safety.triggered_rules}"}
        
        # L3: 推理
        mode = ReasoningMode.HEURISTIC if len(task) < 100 else ReasoningMode.SYMBOLIC
        reasoning = self.neuro_symbolic.reason(task, domain, mode)
        
        # L2: 记忆检索
        memories = self.memory_lake.retrieve_l2(task, domain, top_k=3)
        
        # L5: 反思
        exec_result = ExecutionResult(success=reasoning.verified, output=reasoning.candidate, duration=1.0, metrics={})
        reflection = self.reflector.reflect(task_id, domain, exec_result, [{"action": "main", "outcome": "success" if reasoning.verified else "failure"}])
        
        # 沉淀
        self.memory_lake.sediment_trajectory({"task_id": task_id, "domain": domain, "key_steps": []}, domain)
        
        return {
            "success": reasoning.verified,
            "output": reasoning.candidate,
            "intent": self._parse_intent(task, domain),
            "memories": [m["content"][:50] for m in memories],
            "reflection": reflection.to_dict()
        }
    
    def _parse_intent(self, task: str, domain: str) -> Dict:
        patterns = {"debug": r"错误|bug|修复", "build": r"编译|运行", "check": r"检查|巡检", "write": r"写|创作"}
        return {"domain": domain, "intents": {k: bool(re.search(p, task)) for k, p in patterns.items()}}
    
    def reflect(self) -> Dict:
        return {"reflections": self.reflector.load_recent_reflections(limit=5)}
    
    def stats(self) -> Dict:
        return {"strategy_nodes": len(self.memory_lake.strategy_graph.get("nodes", {})), "edges": len(self.memory_lake.strategy_graph.get("edges", []))}


__all__ = ["MIRAGESEAgent", "TaskContext", "Domain"]
