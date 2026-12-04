# -*- coding: utf-8 -*-
"""
OpenCode 超级融合技能体系 v2.0 - Core Modules
==============================================

核心模块包：六层闭环 · 三层飞轮 · 八维评分 · 宪法安全 · 五层记忆

融合来源：20+ 自进化技能体系
版本: 2.0.0
"""

from .workflow import WorkflowEngine
from .evolution import EvolutionEngine
from .memory import MemoryManager
from .scoring import ScoringEngine
from .constitution import ConstitutionGuard
from .tools import ToolsRegistry

__all__ = [
    'WorkflowEngine',
    'EvolutionEngine',
    'MemoryManager',
    'ScoringEngine',
    'ConstitutionGuard',
    'ToolsRegistry',
]

__version__ = '2.0.0'
