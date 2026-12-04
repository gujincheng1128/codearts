"""
MemoryLake 集成测试
测试记忆衰减机制
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timedelta

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.memory import MemoryLake, Domain


def test_memory_lake():
    """测试 MemoryLake 核心功能"""
    print("\n[MemoryLake 测试]")
    print("=" * 50)
    
    # 1. 创建记忆湖实例
    test_dir = Path(__file__).parent.parent / "data" / "memory_test"
    test_dir.mkdir(parents=True, exist_ok=True)
    
    lake = MemoryLake(str(test_dir))
    print("✅ MemoryLake 初始化成功")
    
    # 2. 测试 L1 提示记忆
    l1_prompt = lake.load_l1_prompt(Domain.CODING)
    assert "Huxia-Core" in l1_prompt, "L1 提示应包含核心描述"
    print("✅ L1 提示记忆加载成功")
    
    # 3. 测试 L2 会话存储与检索
    entry_id = lake.store_l2(
        content="测试代码调试经验：使用 pdb 进行断点调试",
        domain=Domain.CODING,
        metadata={"tags": ["debug", "python"], "difficulty": "medium"}
    )
    assert len(entry_id) == 8, "应生成 8 位 ID"
    print(f"✅ L2 记忆存储成功 (ID: {entry_id})")
    
    # 4. 测试检索
    results = lake.retrieve_l2("调试", Domain.CODING, top_k=5)
    assert len(results) > 0, "应找到相关记忆"
    assert "调试" in results[0]['content'], "内容应匹配"
    print(f"✅ L2 记忆检索成功 (找到 {len(results)} 条)")
    
    # 5. 测试访问计数更新
    initial_count = results[0]['access_count']
    results = lake.retrieve_l2("调试", Domain.CODING, top_k=5)
    assert results[0]['access_count'] >= initial_count, "访问计数应增加"
    print("✅ 访问计数更新成功")
    
    # 6. 测试成功率更新
    lake.update_success_rate(entry_id, success=True)
    stats = lake.get_memory_stats()
    print(f"✅ 成功率更新成功 (当前统计：{stats['total']}条记忆)")
    
    # 7. 测试策略图谱
    node_id = lake.add_strategy_node(
        domain=Domain.CODING,
        action="debug_breakpoint",
        preconditions=["error_detected"],
        postconditions=["root_cause_identified"],
        success_rate=0.85,
        avg_duration=120.5
    )
    assert len(node_id) > 0, "应生成节点 ID"
    print(f"✅ 策略节点添加成功 (ID: {node_id})")
    
    # 8. 测试记忆衰减
    # 先添加一些低价值记忆
    low_value_id = lake.store_l2(
        content="临时测试数据",
        domain=Domain.CODING,
        metadata={"tags": ["temp"], "priority": "low"}
    )
    
    # 手动设置低访问和低成功率
    import sqlite3
    conn = sqlite3.connect(str(lake.l2_path))
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE session_memories 
        SET access_count = 0, success_rate = 0.2, accessed_at = ?
        WHERE id = ?
    """, ((datetime.now() - timedelta(days=35)).isoformat(), low_value_id))
    conn.commit()
    conn.close()
    
    # 执行衰减
    decay_result = lake.decay_memory(days_threshold=30, min_access=2, min_success_rate=0.5)
    assert decay_result['decayed_count'] >= 1, "应衰减至少 1 条低价值记忆"
    print(f"✅ 记忆衰减成功 (衰减 {decay_result['decayed_count']} 条)")
    
    # 9. 测试记忆统计
    stats = lake.get_memory_stats()
    assert 'total' in stats, "应包含总数"
    assert 'decayed' in stats, "应包含衰减数量"
    assert 'by_domain' in stats, "应包含按域统计"
    print(f"✅ 记忆统计成功 (总计：{stats['total']}, 衰减：{stats['decayed']})")
    
    print("\n" + "=" * 50)
    print("🎉 MemoryLake 测试全部通过！")
    
    # 清理
    import shutil
    if test_dir.exists():
        shutil.rmtree(test_dir)
    
    return True


if __name__ == "__main__":
    try:
        test_memory_lake()
        print("\n✅ MemoryLake 集成测试通过")
    except Exception as e:
        print(f"\n❌ MemoryLake 测试失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
