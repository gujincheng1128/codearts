"""
知识版本管理模块测试
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from core.knowledge_version_manager import (
    KnowledgeVersionManager,
    KnowledgeStatus,
    ChangeType,
    create_version_manager,
    get_knowledge_stats
)


def test_create_knowledge():
    """测试创建知识"""
    print("\n[TEST] 测试创建知识...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建新知识
    entry = manager.create_knowledge(
        content="使用索引可以显著提升数据库查询性能，特别是在 WHERE 子句中的字段",
        category="method",
        source="test_session_001",
        tags=["database", "performance"],
        confidence=0.8
    )

    # 验证
    assert entry.id is not None, "应生成 ID"
    assert entry.title == "使用索引可以显著提升数据库查询性能，特别是在 WHERE 子句中的字段"
    assert entry.category == "method"
    assert entry.status == "unverified"
    assert entry.confidence_score == 0.8
    assert len(entry.tags) == 2

    # 验证当前版本
    current_version = manager.get_current_version(entry.id)
    assert current_version is not None, "应有当前版本"
    assert current_version.content == entry.title
    assert current_version.status == "unverified"

    print(f"  创建知识 ID: {entry.id[:8]}")
    print(f"  分类：{entry.category}")
    print(f"  状态：{entry.status}")
    print("  ✅ 创建知识测试通过")
    return True


def test_update_knowledge():
    """测试更新知识"""
    print("\n[TEST] 测试更新知识...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建知识
    entry = manager.create_knowledge(
        content="使用索引可以提升查询性能",
        category="method",
        source="test"
    )
    original_version_id = entry.current_version_id

    # 更新知识
    new_version = manager.update_knowledge(
        knowledge_id=entry.id,
        new_content="使用 B+ 树索引可以显著提升数据库查询性能，特别是对于范围查询和等值查询",
        new_tags=["database", "performance", "indexing"],
        reason="补充了索引类型和适用场景",
        updated_by="test_user"
    )

    # 验证新版本
    assert new_version.content != original_version_id, "内容应改变"
    assert new_version.parent_version_id == original_version_id, f"应有父版本 {original_version_id}, 实际：{new_version.parent_version_id}"

    # 验证条目已更新
    updated_entry = manager.get_knowledge(entry.id)
    assert updated_entry.current_version_id == new_version.version_id, "当前版本应更新"
    assert len(updated_entry.tags) == 3, "标签应更新"

    # 验证版本历史
    history = manager.get_version_history(entry.id)
    assert len(history) == 2, f"应有 2 个版本，实际：{len(history)}"

    print(f"  版本数：{len(history)}")
    print(f"  当前版本：{new_version.version_id[:8]}")
    print("  ✅ 更新知识测试通过")
    return True


def test_verify_knowledge():
    """测试知识验证"""
    print("\n[TEST] 测试知识验证...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建知识
    entry = manager.create_knowledge(
        content="快速排序的平均时间复杂度是 O(n log n)",
        category="fact",
        source="test"
    )

    # 部分验证
    v1 = manager.verify_knowledge(
        knowledge_id=entry.id,
        new_status=KnowledgeStatus.PARTIALLY_VERIFIED.value,
        verification_note="经代码测试验证，性能符合预期",
        verified_by="tester"
    )
    assert v1.status == KnowledgeStatus.PARTIALLY_VERIFIED.value
    assert entry.verification_score == 0.5

    # 完全确认
    v2 = manager.verify_knowledge(
        knowledge_id=entry.id,
        new_status=KnowledgeStatus.CONFIRMED.value,
        verification_note="已验证于多个生产环境",
        verified_by="senior_engineer"
    )
    assert v2.status == KnowledgeStatus.CONFIRMED.value
    assert entry.verification_score == 1.0

    # 验证状态流转
    history = manager.get_version_history(entry.id)
    statuses = [v.status for v in history]
    assert statuses == ["confirmed", "partially_verified", "unverified"]

    print(f"  最终状态：{entry.status}")
    print(f"  验证分数：{entry.verification_score}")
    print("  ✅ 知识验证测试通过")
    return True


def test_rollback():
    """测试回滚"""
    print("\n[TEST] 测试回滚...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建知识
    entry = manager.create_knowledge(
        content="Python 列表是动态数组",
        category="fact",
        source="test"
    )
    original_version = entry.current_version_id

    # 更新 1
    manager.update_knowledge(
        knowledge_id=entry.id,
        new_content="Python 列表是动态数组，支持随机访问和尾部 O(1) 插入",
        reason="添加特性说明"
    )

    # 更新 2
    manager.update_knowledge(
        knowledge_id=entry.id,
        new_content="Python 列表是动态数组，支持随机访问、尾部 O(1) 插入，但中间插入是 O(n)",
        reason="补充复杂度分析"
    )

    # 回滚到原始版本
    rollback_version = manager.rollback_to_version(
        knowledge_id=entry.id,
        version_id=original_version,
        reason="回滚到初始版本"
    )

    # 验证回滚
    assert rollback_version.content == "Python 列表是动态数组"
    assert rollback_version.parent_version_id is not None

    # 验证版本历史
    history = manager.get_version_history(entry.id)
    assert len(history) == 4, f"应有 4 个版本，实际：{len(history)}"

    print(f"  回滚后内容：{rollback_version.content}")
    print(f"  总版本数：{len(history)}")
    print("  ✅ 回滚测试通过")
    return True


def test_version_diff():
    """测试版本对比"""
    print("\n[TEST] 测试版本对比...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建知识
    entry = manager.create_knowledge(
        content="HTTP 状态码 200 表示成功",
        category="fact",
        source="test"
    )

    # 更新
    manager.update_knowledge(
        knowledge_id=entry.id,
        new_content="HTTP 状态码 200 表示请求成功，201 表示资源创建成功",
        reason="添加 201 状态码说明"
    )

    # 获取版本
    history = manager.get_version_history(entry.id)
    v1 = history[1]  # 旧版本
    v2 = history[0]  # 新版本

    # 对比
    diff = manager.get_version_diff(entry.id, v1.version_id, v2.version_id)

    # 验证
    assert diff["changes"]["content_changed"] == True
    assert diff["changes"]["category_changed"] == False
    assert diff["changes"]["status_changed"] == False

    print(f"  内容变化：{diff['changes']['content_changed']}")
    print(f"  时间差：{diff['changes']['time_diff']:.2f}秒")
    print("  ✅ 版本对比测试通过")
    return True


def test_update_history():
    """测试更新历史"""
    print("\n[TEST] 测试更新历史...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建知识
    entry = manager.create_knowledge(
        content="测试知识",
        category="fact",
        source="test"
    )

    # 多次更新
    manager.update_knowledge(entry.id, new_content="更新 1", reason="第一次更新")
    manager.update_knowledge(entry.id, new_content="更新 2", reason="第二次更新")
    manager.verify_knowledge(entry.id, KnowledgeStatus.CONFIRMED.value, "已确认")

    # 获取更新历史
    updates = manager.get_update_history(entry.id)

    # 验证
    assert len(updates) >= 4, f"应有至少 4 条更新记录，实际：{len(updates)}"
    # 最后一次更新应该是验证
    assert updates[-1].change_type == ChangeType.CORRECT.value, f"最后一条应为 CORRECT，实际：{updates[-1].change_type}"

    print(f"  更新记录数：{len(updates)}")
    print(f"  变更类型：{[u.change_type for u in updates]}")
    print("  ✅ 更新历史测试通过")
    return True


def test_list_knowledge():
    """测试列出知识"""
    print("\n[TEST] 测试列出知识...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建多个知识
    manager.create_knowledge("知识 1", category="fact", source="test")
    manager.create_knowledge("知识 2", category="method", source="test")
    manager.create_knowledge("知识 3", category="method", source="test")

    # 列出所有
    all_knowledge = manager.list_knowledge()
    assert len(all_knowledge) >= 3, f"应至少 3 个知识，实际：{len(all_knowledge)}"

    # 按分类过滤
    methods = manager.list_knowledge(category="method")
    assert len(methods) >= 2, f"应至少 2 个方法类，实际：{len(methods)}"

    # 按状态过滤
    unverified = manager.list_knowledge(status="unverified")
    assert len(unverified) >= 1, f"应至少 1 个未验证，实际：{len(unverified)}"

    print(f"  总知识数：{len(all_knowledge)}")
    print(f"  方法类：{len(methods)}")
    print("  ✅ 列出知识测试通过")
    return True


def test_stats():
    """测试统计信息"""
    print("\n[TEST] 测试统计信息...")

    manager = KnowledgeVersionManager(f"./data/test_{int(time.time())}")

    # 创建知识
    manager.create_knowledge("知识 1", category="fact")
    manager.create_knowledge("知识 2", category="method")
    manager.create_knowledge("知识 3", category="method")

    # 更新一次
    entries = manager.list_knowledge()
    manager.update_knowledge(entries[0].id, new_content="更新后")

    # 获取统计
    stats = manager.get_stats()

    # 验证
    assert stats["total_knowledge"] >= 3
    assert stats["total_versions"] >= 4  # 3 个初始 + 至少 1 个更新
    assert stats["by_category"]["method"] >= 2
    assert stats["by_category"]["fact"] >= 1

    print(f"  总知识：{stats['total_knowledge']}")
    print(f"  总版本：{stats['total_versions']}")
    print(f"  分类分布：{stats['by_category']}")
    print("  ✅ 统计信息测试通过")
    return True


def test_factory_functions():
    """测试工厂函数"""
    print("\n[TEST] 测试工厂函数...")

    test_dir = f"./data/test_{int(time.time())}"

    # 测试 create_version_manager
    manager = create_version_manager(test_dir)
    assert isinstance(manager, KnowledgeVersionManager)

    # 测试 get_knowledge_stats
    stats = get_knowledge_stats(test_dir)
    assert "total_knowledge" in stats

    print("  ✅ 工厂函数测试通过")
    return True


if __name__ == "__main__":
    try:
        test_create_knowledge()
        test_update_knowledge()
        test_verify_knowledge()
        test_rollback()
        test_version_diff()
        test_update_history()
        test_list_knowledge()
        test_stats()
        test_factory_functions()

        print("\n✅ 所有知识版本管理测试通过！")
    except Exception as e:
        print(f"\n❌ 测试失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
