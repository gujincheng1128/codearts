"""
MIRAGE-SE V2 核心模块
融合多个来源最佳实践
"""

from .memory_lake import MemoryLake, MemoryLayer, Domain, MemoryEntry, StrategyNode, StrategyEdge
from .skill_manager import SkillManager, Skill, SkillParameter
from .learning_flywheel import LearningFlywheel, LearningQueue, AutoStrategyExtractor, LearningEvent
from .reflector import ThreePhaseReflector as Reflector, ReflectionReport as ReflectionResult
from .validator import ConstitutionalValidator as ConstitutionValidator, SecurityRule as ConstitutionalRule, ValidationResult
from .neuro_symbolic import NeuroSymbolicEngine
from .agent_core import MIRAGESEAgent

__all__ = [
    # 记忆系统
    "MemoryLake",
    "MemoryLayer",
    "Domain",
    "MemoryEntry",
    "StrategyNode",
    "StrategyEdge",
    
    # 技能管理
    "SkillManager",
    "Skill",
    "SkillParameter",
    
    # 学习飞轮
    "LearningFlywheel",
    "LearningQueue",
    "AutoStrategyExtractor",
    "LearningEvent",
    
    # 反思引擎
    "Reflector",
    "ReflectionResult",
    
    # 宪法验证
    "ConstitutionValidator",
    "ConstitutionalRule",
    "ValidationResult",
    
    # 神经符号推理
    "NeuroSymbolicEngine",
    
    # 主Agent
    "MIRAGESEAgent",
]
