#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
云自进化闭环工作流 - 技能入口 (yun-hermes-workflow)
标准化接口

版本: 3.0.0
作者: 云 (yun)
创建: 2026-05-09

融合来源:
- xiaoxue-hermes-workflow (六层闭环)
- yanzi-hermes-workflow (六层闭环)
- TREA-hermes-unified (V3.0.0规范)
- hermes.py (minimax核心实现)
"""
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime

# 导入核心引擎（如果可用）
try:
    from hermes_v3 import HermesV3, HermesResult, EvolutionResult
    CORE_ENGINE_AVAILABLE = True
except ImportError:
    CORE_ENGINE_AVAILABLE = False


# ============== 标准化数据结构 ==============

@dataclass
class SkillResponse:
    """技能响应 - 标准化输出"""
    content: str
    success: bool = True
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 1.0


@dataclass
class SkillInfo:
    """技能信息"""
    name: str = "yun-hermes-workflow"
    version: str = "3.0.0"
    description: str = "云自进化闭环工作流引擎"
    author: str = "云 (yun)"
    created_at: str = "2026-05-09"
    maintainer: str = "云"
    triggers: List[str] = field(default_factory=lambda: [
        "闭环", "沉淀", "复用", "反思", "优化",
        "知识管理", "经验积累", "质量评估", "进化", "学习",
        "Hermes"
    ])


@dataclass
class ExecutionContext:
    """执行上下文"""
    user_input: str
    scene_type: str = "general"
    history: List[Dict] = field(default_factory=list)
    preferences: Dict[str, Any] = field(default_factory=dict)


# ============== 技能类 ==============

class YunHermesSkill:
    """
    云自进化闭环技能
    
    功能：
    - 六层闭环执行
    - 八维度质量评分
    - 触发检测与演化
    - 知识蒸馏与去重
    """
    
    def __init__(self):
        self._info = SkillInfo()
        self._engine = HermesV3() if CORE_ENGINE_AVAILABLE else None
        self._interaction_count = 0
    
    def get_info(self) -> SkillInfo:
        """获取技能信息"""
        return self._info
    
    def can_handle(self, user_input: str) -> float:
        """
        判断是否能处理该输入
        
        Returns:
            float: 0-1 置信度
        """
        triggers = self._info.triggers
        match_count = sum(1 for t in triggers if t in user_input)
        return min(match_count / max(len(triggers), 1), 1.0)
    
    def execute(self, context: ExecutionContext) -> SkillResponse:
        """
        执行技能
        
        Args:
            context: 执行上下文
        
        Returns:
            SkillResponse: 标准化响应
        """
        self._interaction_count += 1
        
        try:
            if self._engine:
                # 使用核心引擎执行六层闭环
                result = self._engine.run(
                    user_input=context.user_input,
                    scene_type=context.scene_type,
                    context={
                        "history": context.history,
                        "preferences": context.preferences
                    }
                )
                
                return SkillResponse(
                    content=result.response,
                    success=result.success,
                    metadata={
                        "quality_score": result.quality.score,
                        "quality_grade": result.quality.grade,
                        "used_reuse": result.reuse_match.is_matched,
                        "is_deduplicated": result.dedup.is_deduplicated,
                        "scene_type": context.scene_type,
                        "source": "yun-hermes-v3"
                    },
                    confidence=result.quality.score / 100.0
                )
            else:
                # 降级模式
                return SkillResponse(
                    content=f"[云] 已接收任务: {context.user_input[:50]}...",
                    success=True,
                    metadata={
                        "source": "yun-fallback",
                        "engine_available": False
                    },
                    confidence=0.5
                )
        
        except Exception as e:
            return SkillResponse(
                content="抱歉，处理过程中出现错误",
                success=False,
                error=str(e),
                confidence=0.0
            )
    
    def check_evolution(self) -> Dict[str, Any]:
        """检查是否需要演化"""
        if self._engine:
            decision = self._engine.check_evolution()
            return {
                "should_evolve": decision.should_evolve,
                "total_score": decision.total_score,
                "priority": decision.priority,
                "recommendation": decision.recommendation
            }
        return {"should_evolve": False, "reason": "engine_not_available"}
    
    def evolve(self, manual: bool = False) -> Dict[str, Any]:
        """执行演化"""
        if self._engine:
            result = self._engine.evolve(manual=manual)
            return {
                "triggered": result.triggered,
                "steps_completed": result.steps_completed,
                "improvements": result.improvements
            }
        return {"triggered": False, "reason": "engine_not_available"}
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        if self._engine:
            stats = self._engine.get_statistics()
            stats["interaction_count"] = self._interaction_count
            return stats
        return {
            "interaction_count": self._interaction_count,
            "engine_available": False
        }


# ============== 全局实例 ==============

_skill: Optional[YunHermesSkill] = None


def get_skill() -> YunHermesSkill:
    """获取全局技能实例"""
    global _skill
    if _skill is None:
        _skill = YunHermesSkill()
    return _skill


# ============== 标准化接口函数 ==============

def handle_request(user_input: str, scene_type: str = "general") -> SkillResponse:
    """
    处理请求 - 主入口
    
    Args:
        user_input: 用户输入
        scene_type: 场景类型
    
    Returns:
        SkillResponse: 标准化响应
    """
    skill = get_skill()
    context = ExecutionContext(user_input=user_input, scene_type=scene_type)
    return skill.execute(context)


def get_stats() -> Dict[str, Any]:
    """获取统计信息"""
    return get_skill().get_stats()


def check_evolution() -> Dict[str, Any]:
    """检查演化状态"""
    return get_skill().check_evolution()


def trigger_evolution(manual: bool = False) -> Dict[str, Any]:
    """触发演化"""
    return get_skill().evolve(manual=manual)


# ============== 测试入口 ==============

if __name__ == "__main__":
    print("=" * 60)
    print("   云自进化闭环工作流 (yun-hermes-workflow)")
    print("   版本: 3.0.0 | 作者: 云")
    print("=" * 60)
    
    skill = get_skill()
    info = skill.get_info()
    
    print(f"\n技能名称: {info.name}")
    print(f"版本: {info.version}")
    print(f"描述: {info.description}")
    print(f"核心引擎: {'可用' if CORE_ENGINE_AVAILABLE else '不可用'}")
    
    # 测试处理
    print("\n" + "-" * 40)
    print("测试请求处理:")
    result = handle_request("帮我分析一下系统架构")
    print(f"响应: {result.content[:50]}...")
    print(f"成功: {result.success}")
    print(f"置信度: {result.confidence:.2f}")
    
    # 测试统计
    print("\n" + "-" * 40)
    print("统计信息:")
    stats = get_stats()
    print(f"交互数: {stats.get('interaction_count', 0)}")
    print(f"进化等级: {stats.get('evolution_level', 'N/A')}")
    
    # 测试演化检查
    print("\n" + "-" * 40)
    print("演化检查:")
    evolution = check_evolution()
    print(f"需要演化: {evolution['should_evolve']}")
    if evolution.get('recommendation'):
        print(f"建议: {evolution['recommendation']}")
    
    print("\n" + "=" * 60)
    print("测试完成")
