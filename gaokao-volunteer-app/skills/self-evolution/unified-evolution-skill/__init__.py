"""
统一进化技能系统 - 主入口

融合多个AI Agent技能系统:
- 记忆系统 (memory_v3.py)
- 闭环引擎 (orchestrator.py)
- 触发检测 (trigger.py)
- 质量评分 (eight_dim_scorer.py)
- 纠错引擎 (self_correction.py)
"""
from config import Config, get_config
from core import (
    UnifiedMemory,
    WorkflowEngine,
    TriggerEngine,
    EightDimensionScorer,
    SelfCorrectionEngine,
)


class UnifiedEvolutionSkill:
    """统一进化技能系统"""
    
    def __init__(self, base_dir: str = None):
        self.config = get_config(base_dir)
        self.memory = UnifiedMemory(base_dir)
        self.trigger = TriggerEngine(base_dir)
        self.scorer = EightDimensionScorer()
        self.corrector = SelfCorrectionEngine()
        self.workflow = WorkflowEngine(base_dir)
    
    def run_evolution(self, manual: bool = False) -> dict:
        """执行进化周期"""
        trigger_result = self.trigger.check_all(manual_trigger=manual)
        
        if not trigger_result.should_evolve and not manual:
            return {"status": "skipped", "reason": trigger_result.reason}
        
        report = self.workflow.run(manual=manual)
        
        self.trigger.mark_evolution_done()
        
        return report
    
    def score_response(self, response: str, context: dict = None) -> dict:
        """评分响应"""
        report = self.scorer.score(response, context)
        return {
            "total_score": report.total_score,
            "grade": report.grade,
            "suggestions": report.suggestions,
        }
    
    def correct_response(self, response: str, context: dict = None) -> dict:
        """纠错响应"""
        result = self.corrector.correct(response, context)
        return {
            "method": result.method.value,
            "issues": result.issues_found,
            "improvements": result.improvements,
            "confidence": result.confidence,
        }
    
    def remember(self, content: str, level: str = "warm", **kwargs) -> str:
        """记住内容"""
        if level == "hot":
            return self.memory.add_hot(content, kwargs.get("metadata"))
        elif level == "warm":
            return self.memory.add_warm(content)
        elif level == "cold":
            return self.memory.add_cold(content, kwargs.get("section"))
        elif level == "semantic":
            return self.memory.add_semantic(content, kwargs.get("metadata"), 
                                           kwargs.get("score", 1.0),
                                           kwargs.get("category", "general"),
                                           kwargs.get("tags"))
        return self.memory.add_warm(content)
    
    def recall(self, query: str, levels: list = None) -> list:
        """回忆内容"""
        levels = levels or ["hot", "warm", "cold", "semantic"]
        results = []
        
        if "hot" in levels:
            results.extend([{"level": "hot", **m} for m in self.memory.get_hot(query)])
        if "warm" in levels:
            results.extend([{"level": "warm", **r} for r in self.memory.search_warm(query)])
        if "cold" in levels:
            results.extend([{"level": "cold", **r} for r in self.memory.search_cold(query)])
        if "semantic" in levels:
            results.extend([{"level": "semantic", **r} for r in self.memory.search_semantic(query)])
        
        return results
    
    def get_status(self) -> dict:
        """获取系统状态"""
        return {
            "memory": self.memory.get_stats(),
            "trigger": self.trigger.get_status(),
            "scorer": self.scorer.get_stats(),
            "corrector": self.corrector.get_correction_stats(),
            "workflow": self.workflow.get_status(),
        }


def create_skill(base_dir: str = None) -> UnifiedEvolutionSkill:
    """创建统一技能实例"""
    return UnifiedEvolutionSkill(base_dir)


if __name__ == "__main__":
    skill = create_skill()
    
    print("=== 系统状态 ===")
    status = skill.get_status()
    print(f"记忆统计: {status['memory']}")
    print(f"触发状态: {status['trigger']['trigger_level']}")
    
    print("\n=== 测试记忆 ===")
    skill.remember("测试知识", level="hot", metadata={"important": True})
    skill.remember("长期知识", level="cold", section="技术")
    
    print("\n=== 测试评分 ===")
    score = skill.score_response("根据文档，这个方法是正确的。")
    print(f"得分: {score['total_score']:.1f} 等级: {score['grade']}")
    
    print("\n=== 测试纠错 ===")
    correction = skill.correct_response("这个可能大概是对的。")
    print(f"方法: {correction['method']} 置信度: {correction['confidence']}")
