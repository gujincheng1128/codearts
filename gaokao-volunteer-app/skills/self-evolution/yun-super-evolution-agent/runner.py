"""
runner.py — 超级进化Agent 运行器 (Super Evolution Agent Runner)

Standalone CLI runner for the yun-super-evolution-agent.
Usage:
    python runner.py                     # Interactive mode
    python runner.py --query "..."       # One-shot mode
    python runner.py --status            # Show stats
"""

import sys
import os
import json
import time
import argparse

# Ensure core module is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core import SuperEvolutionAgent


def setup_logging():
    import logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def get_default_config() -> dict:
    """Default configuration if config.yaml is not available."""
    return {
        "base": {
            "name": "yun-super-evolution-agent",
            "version": "1.0.0",
            "author": "云 (yun)",
        },
        "workflow": {
            "enabled": True,
            "quality_threshold": 70,
        },
        "scoring": {
            "enabled": True,
            "dimensions": {
                "dialogue_depth": {"weight": 0.20, "threshold": 90},
                "knowledge_breadth": {"weight": 0.15, "threshold": 90},
                "novelty": {"weight": 0.15, "threshold": 90},
                "credibility": {"weight": 0.15, "threshold": 90},
                "knowledge_density": {"weight": 0.10, "threshold": 90},
                "diversity": {"weight": 0.05, "threshold": 90},
                "actionability": {"weight": 0.10, "threshold": 90},
                "deep_analysis": {"weight": 0.10, "threshold": 90},
            },
        },
        "memory": {
            "enabled": True,
            "base_path": os.path.join(os.path.dirname(__file__), "data", "memory"),
            "L0": {"enabled": True},
            "L1": {"enabled": True},
            "L2": {"enabled": False},
            "L3": {"enabled": False},
            "L4": {"enabled": True},
            "L5": {"enabled": True, "max_items": 100},
            "L6": {"enabled": True},
        },
        "trigger": {
            "enabled": True,
            "decision_threshold": 40,
            "high_priority_threshold": 60,
            "urgent_threshold": 80,
            "dimensions": {
                "error_rate": {"weight": 0.25, "threshold": 0.10},
                "knowledge_gap": {"weight": 0.30, "threshold": 2},
                "performance_drop": {"weight": 0.20, "threshold": 0.10},
                "time_based": {"weight": 0.10, "threshold": 7},
                "proactive": {"weight": 0.15, "threshold": 100},
            },
        },
        "correction": {
            "enabled": True,
            "methods": {
                "reasoning_correction": {"enabled": True},
                "knowledge_correction": {"enabled": True},
                "response_correction": {"enabled": True},
                "intent_correction": {"enabled": True},
                "memory_correction": {"enabled": True},
            },
        },
        "systems": {
            "enabled": True,
            "AROS": {"enabled": True, "modules": ["redundancy_detector", "response_strengthener"]},
            "IOS": {"enabled": True, "modules": ["intent_recognizer", "intent_validator"]},
            "EROS": {"enabled": True, "modules": ["error_detector", "error_recovery_engine"]},
            "SCOS": {"enabled": True, "modules": ["self_critique_engine", "high_risk_detector"]},
            "improvement_plan": {"enabled": True, "modules": ["memory_improvement", "context_improvement", "task_decomposition_improvement", "error_avoidance_improvement"]},
            "ROS": {"enabled": True, "modules": ["rule_reviewer", "rule_optimizer"]},
            "KMOS": {"enabled": True, "modules": ["knowledge_extractor", "knowledge_retriever", "knowledge_updater"]},
            "TPOS": {"enabled": True, "modules": ["redundancy_detector", "reasoning_strengthener"]},
        },
        "roles": {
            "enabled": True,
            "orchestrator": {"enabled": True, "responsibility": "任务拆解、路由决策"},
            "researcher": {"enabled": True, "responsibility": "搜索、验证、交叉对比"},
            "builder": {"enabled": True, "responsibility": "实现、调试、测试"},
            "writer": {"enabled": True, "responsibility": "叙事、表达、结构化"},
        },
        "performance": {
            "enabled": True,
            "data_file": os.path.join(os.path.dirname(__file__), "data", "performance_data.json"),
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Yun Super Evolution Agent")
    parser.add_argument("--query", "-q", type=str, help="One-shot query")
    parser.add_argument("--status", "-s", action="store_true", help="Show agent status")
    parser.add_argument("--evolve", "-e", action="store_true", help="Run evolution")
    parser.add_argument("--interactive", "-i", action="store_true", help="Interactive mode")
    parser.add_argument("--config", "-c", type=str, default=None, help="Config path")
    args = parser.parse_args()

    setup_logging()

    # Load config
    config = None
    config_path = args.config
    if not config_path:
        config_path = os.path.join(os.path.dirname(__file__), "config", "config.yaml")
    if os.path.exists(config_path):
        try:
            import yaml
            with open(config_path, "r", encoding="utf-8") as f:
                config = yaml.safe_load(f)
        except Exception as e:
            print(f"Config load failed ({config_path}): {e}")
    if not config:
        print(f"Using default embedded config (config.yaml not loaded)")
        config = get_default_config()

    # Initialize agent
    agent = SuperEvolutionAgent(config=config)
    print(f"🤖 Super Evolution Agent initialized (v{config.get('base', {}).get('version', '1.0.0')})")

    if args.status:
        print("\n" + agent.get_status())
        return

    if args.evolve:
        result = agent.evolve()
        print(f"\n🔬 Evolution Result:")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # Query processing
    if args.query:
        result = agent.process(args.query)
        print(f"\n📊 Processing Result:")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # Interactive mode (default)
    print("\nInteractive mode. Type 'exit' to quit, 'status' for stats, 'evolve' to evolve.\n")
    while True:
        try:
            q = input(">> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        if q.lower() in ("exit", "quit", "q"):
            break
        if q.lower() == "status":
            print(agent.get_status())
            continue
        if q.lower() == "evolve":
            result = agent.evolve()
            print(json.dumps(result, ensure_ascii=False, indent=2))
            continue

        print()
        result = agent.process(q)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print()

    agent.close()
    print("Goodbye.")


if __name__ == "__main__":
    main()
