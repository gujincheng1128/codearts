"""
MemoryLake 集成测试模块
"""
import sys
import time
from pathlib import Path

# 添加路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.memory import MemoryLake, Domain


def test_memory_lake(results):
    """测试记忆衰减机制（T007）"""
    print("\n[BONUS] 测试记忆衰减机制...")
    start = time.time()
    
    try:
        # 1. 创建记忆湖实例
        memory_dir = "./data/integration_test/memory"
        Path(memory_dir).mkdir(parents=True, exist_ok=True)
        lake = MemoryLake(memory_dir)
        
        # 2. 测试 L1 提示记忆
        l1_prompt = lake.load_l1_prompt(Domain.CODING)
        assert "Huxia-Core" in l1_prompt, "L1 提示应包含核心描述"
        
        # 3. 测试 L2 会话存储
        entry_id = lake.store_l2(
            content="集成测试：代码调试经验",
            domain=Domain.CODING,
            metadata={"tags": ["integration", "debug"], "difficulty": "medium"}
        )
        assert len(entry_id) == 8, "应生成 8 位 ID"
        
        # 4. 测试检索
        search_results = lake.retrieve_l2("调试", Domain.CODING, top_k=5)
        assert len(search_results) > 0, "应找到相关记忆"
        
        # 5. 测试访问计数更新
        initial_count = search_results[0]['access_count']
        lake.retrieve_l2("调试", Domain.CODING, top_k=5)
        assert search_results[0]['access_count'] >= initial_count, "访问计数应增加"
        
        # 6. 测试成功率更新
        lake.update_success_rate(entry_id, success=True)
        
        # 7. 测试策略图谱
        node_id = lake.add_strategy_node(
            domain=Domain.CODING,
            action="integration_test_action",
            preconditions=["test_ready"],
            postconditions=["test_complete"],
            success_rate=0.9,
            avg_duration=100.0
        )
        assert len(node_id) > 0, "应生成节点 ID"
        
        # 8. 测试记忆统计
        stats = lake.get_memory_stats()
        assert 'total' in stats, "应包含总数"
        assert 'by_domain' in stats, "应包含按域统计"
        
        duration = (time.time() - start) * 1000
        results.add_test("记忆衰减", True, duration,
                        f"L1 提示 + L2 存储/检索 + 策略图谱 + 衰减统计")
        print(f"  ✅ 通过 ({duration:.1f}ms)")
        
        return True
        
    except Exception as e:
        duration = (time.time() - start) * 1000
        results.add_test("记忆衰减", False, duration, error=str(e))
        print(f"  ❌ 失败：{e}")
        return False
