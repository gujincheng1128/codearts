"""技能标准入口 — 统一 API"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core.engine import EvolutionEngine
from core.tools import ToolIntegration

_engine: EvolutionEngine = None
_tools: ToolIntegration = None


def _get_engine() -> EvolutionEngine:
    global _engine
    if _engine is None:
        _engine = EvolutionEngine(str(Path(__file__).parent.parent))
    return _engine


def _get_tools() -> ToolIntegration:
    global _tools
    if _tools is None:
        _tools = ToolIntegration()
        _tools.connect_memory(_get_engine().memory)
    return _tools


def handle_request(user_input: str, scene_type: str = "general") -> dict:
    engine = _get_engine()
    result = engine.run(user_input, scene_type)
    return {
        "content": result.response,
        "success": result.success,
        "metadata": {
            "quality_score": result.quality.score,
            "quality_grade": result.quality.grade,
            "used_reuse": result.reuse.is_matched,
            "is_deduplicated": result.dedup.is_duplicate,
            "evolution_level": engine.get_stats()["evolution_level"],
        },
        "confidence": result.quality.score / 100.0,
    }


def get_stats() -> dict:
    return _get_engine().get_stats()


def check_evolution() -> dict:
    d = _get_engine().check_evolution()
    return {"should_evolve": d.should_evolve, "total_score": d.total_score,
            "priority": d.priority, "conditions": [str(c) for c in d.conditions]}


def trigger_evolution(manual: bool = False) -> dict:
    return _get_engine().evolve(manual=manual)


def call_tool(name: str, **kwargs) -> dict:
    r = _get_tools().call(name, **kwargs)
    return {"success": r.success, "output": r.output, "error": r.error,
            "elapsed_ms": r.elapsed_ms, "cached": r.cached}


def get_tools_list() -> list:
    return _get_tools().list_tools()


if __name__ == "__main__":
    print("=" * 60)
    print("  OpenCode Evolution Core v3.0")
    print("=" * 60)
    r = handle_request("测试请求")
    print(f"结果: {r['content'][:60]}...")
    print(f"质量: {r['metadata']['quality_score']} {r['metadata']['quality_grade']}")
    print(f"统计: {get_stats()}")
    print("=" * 60)
