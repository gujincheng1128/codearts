"""
知识蒸馏模块测试
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from core.knowledge_distiller import (
    KnowledgeDistiller,
    DistilledKnowledge,
    DistillationReport,
    create_distiller,
    distill_text,
    distill_messages
)


def test_knowledge_item():
    """测试知识条目"""
    print("\n[TEST] 测试知识条目...")

    # 创建知识条目
    item = DistilledKnowledge(
        content="使用索引可以显著提升数据库查询性能，特别是在 WHERE 子句中的字段",
        category="method",
        source="test_session_001",
        novelty_score=0.6,
        confidence_score=0.9,
        applicability_score=0.85,
        tags=["database", "performance"],
        related_concepts=["索引", "查询优化"]
    )

    # 验证综合分数
    expected_score = 0.6 * 30 + 0.9 * 35 + 0.85 * 35
    assert abs(item.composite_score - expected_score) < 0.1, \
        f"综合分数计算错误：{item.composite_score} != {expected_score}"

    # 验证 Markdown 输出
    markdown = item.to_markdown()
    assert "METHOD" in markdown, "Markdown 应包含类别"
    assert "database" in markdown, "Markdown 应包含标签"

    print("  ✅ 知识条目测试通过")
    return True


def test_distill_from_text():
    """测试从文本蒸馏"""
    print("\n[TEST] 测试从文本蒸馏...")

    distiller = KnowledgeDistiller("./data/test")

    # 测试文本
    text = """
    在开发 Python 应用时，使用异步 IO 可以显著提升性能。
    首先需要理解 asyncio 的基本概念，然后使用 async/await 语法。
    我发现异步编程的关键是避免阻塞操作，这很重要。
    不要使用同步的 IO 操作，这会降低性能。
    通常建议使用 aiohttp 进行 HTTP 请求，这是常见做法。
    """

    report = distiller.distill_text(text, source="test_text")

    # 验证报告
    assert report.total_messages_analyzed == 1, "应分析 1 条消息"
    assert len(report.knowledge_items) > 0, "应提取至少 1 条知识"

    # 验证分类
    categories = [item.category for item in report.knowledge_items]
    assert "method" in categories, "应包含方法类知识"
    assert "insight" in categories or "anti-pattern" in categories, \
        "应包含洞察或反模式类知识"

    # 验证质量评分
    assert report.overall_quality >= 0, "质量评分应 >= 0"
    assert report.quality_grade in ["S", "A", "B", "C", "D"], \
        f"等级应为 S/A/B/C/D，实际：{report.quality_grade}"

    print(f"  提取知识：{len(report.knowledge_items)} 条")
    print(f"  质量评分：{report.overall_quality:.1f}/100 ({report.quality_grade})")
    print("  ✅ 文本蒸馏测试通过")
    return True


def test_distill_from_messages():
    """测试从消息列表蒸馏"""
    print("\n[TEST] 测试从消息列表蒸馏...")

    distiller = KnowledgeDistiller("./data/test")

    # 模拟对话消息
    messages = [
        {
            "role": "user",
            "content": "如何优化 Python 代码的性能？"
        },
        {
            "role": "assistant",
            "content": """
            优化 Python 性能有几个关键方法：
            
            首先，使用内置函数和数据结构，它们通常已经过优化。
            其次，避免在循环中进行重复计算，可以缓存结果。
            
            我发现使用生成器而不是列表可以显著减少内存占用，这很重要。
            对于 IO 密集型任务，应该使用异步编程。
            
            不要使用全局变量，这会导致代码难以维护和测试。
            通常建议使用 profile 工具先找出瓶颈，再进行优化。
            """
        },
        {
            "role": "user",
            "content": "异步编程有什么注意事项？"
        },
        {
            "role": "assistant",
            "content": """
            异步编程的关键注意事项：
            
            1. 确保所有 IO 操作都是异步的
            2. 避免在 async 函数中使用阻塞调用
            3. 使用 asyncio.gather 并发执行多个任务
            
            通常建议使用 asyncio.create_task 来创建后台任务。
            不要混合使用同步和异步代码，这会导致难以调试的问题。
            """
        }
    ]

    report = distiller.distill_from_messages(messages, source="dialogue")

    # 验证报告
    assert report.total_messages_analyzed == 4, "应分析 4 条消息"
    assert len(report.knowledge_items) >= 3, "应提取至少 3 条知识"

    # 验证统计
    assert len(report.by_category) > 0, "应有分类统计"
    assert report.avg_confidence >= 0, "平均可信度应 >= 0"

    # 验证高价值条目
    high_value = [i for i in report.knowledge_items if i.composite_score >= 70]
    print(f"  总知识条目：{len(report.knowledge_items)}")
    print(f"  高价值条目：{len(high_value)}")
    print(f"  分类分布：{report.by_category}")
    print(f"  质量评分：{report.overall_quality:.1f}/100 ({report.quality_grade})")

    print("  ✅ 消息蒸馏测试通过")
    return True


def test_knowledge_categories():
    """测试各类别识别"""
    print("\n[TEST] 测试类别识别...")

    distiller = KnowledgeDistiller("./data/test")

    test_cases = [
        ("首先，打开配置文件，然后修改参数，最后保存", "method"),
        ("我意识到这个设计模式的本质是解耦", "insight"),
        ("通常，REST API 使用 HTTP 动词来表示操作", "pattern"),
        ("不要直接在数据库连接上执行查询，这很危险", "anti-pattern"),
        ("Python 是一种动态类型语言", "fact"),
    ]

    for text, expected_category in test_cases:
        report = distiller.distill_text(text)
        if report.knowledge_items:
            actual_category = report.knowledge_items[0].category
            assert actual_category == expected_category, \
                f"文本 '{text[:30]}...' 应为 {expected_category}，实际：{actual_category}"

    print("  ✅ 类别识别测试通过")
    return True


def test_report_markdown():
    """测试报告 Markdown 生成"""
    print("\n[TEST] 测试报告 Markdown 生成...")

    distiller = KnowledgeDistiller("./data/test")

    # 创建包含多条知识的报告（需要较长的消息才能提取知识）
    messages = [
        {
            "role": "assistant",
            "content": """
            使用索引可以显著提升数据库查询性能。
            首先创建索引，然后测试查询速度。
            我发现索引对 WHERE 子句特别有效。
            不要为小表创建索引，这反而降低性能。
            通常建议使用 B+ 树索引。
            """
        }
    ]

    report = distiller.distill_from_messages(messages)

    # 生成 Markdown
    markdown = report.to_markdown()

    # 验证内容（只要有知识条目就应该有质量评分）
    assert len(report.knowledge_items) > 0, "应提取至少 1 条知识"
    assert "# 🧪 知识蒸馏报告" in markdown, "应包含标题"
    assert "知识分布" in markdown, "应包含分布统计"
    assert "知识详情" in markdown, "应包含知识详情"

    print(f"  报告长度：{len(markdown)} 字符")
    print(f"  知识条目：{len(report.knowledge_items)}")
    print(f"  质量评分：{report.overall_quality:.1f}/100 ({report.quality_grade})")
    print("  ✅ Markdown 生成测试通过")
    return True


def test_distiller_factory():
    """测试工厂函数"""
    print("\n[TEST] 测试工厂函数...")

    # 测试 create_distiller
    distiller = create_distiller("./data/test")
    assert isinstance(distiller, KnowledgeDistiller), "应返回 KnowledgeDistiller 实例"

    # 测试 distill_text
    report = distill_text("测试文本内容", "./data/test")
    assert isinstance(report, DistillationReport), "应返回 DistillationReport"

    # 测试 distill_messages
    messages = [{"role": "user", "content": "测试消息"}]
    report = distill_messages(messages, "./data/test")
    assert isinstance(report, DistillationReport), "应返回 DistillationReport"

    print("  ✅ 工厂函数测试通过")
    return True


if __name__ == "__main__":
    try:
        test_knowledge_item()
        test_distill_from_text()
        test_distill_from_messages()
        test_knowledge_categories()
        test_report_markdown()
        test_distiller_factory()

        print("\n✅ 所有知识蒸馏测试通过！")
    except Exception as e:
        print(f"\n❌ 测试失败：{e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
