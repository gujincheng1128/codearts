"""
Hermes Coach 测试脚本
"""

import sys
import os
import io

# 设置UTF-8输出（解决Windows编码问题）
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

# 添加scripts目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from coach import HermesCoach


def test_basic_analysis():
    """测试基础分析功能"""
    print("\n" + "=" * 50)
    print("测试 1: 基础对话分析")
    print("=" * 50)
    
    messages = [
        {"role": "eryun", "content": "Hermes，你在处理错误时有哪些最佳实践？"},
        {"role": "hermes", "content": """
我在Hermes中采用分层错误处理策略：

1. **错误分类层**：根据异常类型、来源模块和严重程度进行打分。

2. **自适应重试层**：
   - 网络超时 → 指数退避
   - API限流 → 固定间隔等待

3. **降级保障层**：主路径不可用时自动切换备用方案。

关键经验：
- 错误日志要包含足够的上下文
- 重试一定要有上限
- 最容易被忽略的是"部分成功"的处理

这套系统经过几十个版本的迭代，在生产环境中表现很稳定。
"""},
        {"role": "eryun", "content": "这个分层思路很有意思！"},
        {"role": "hermes", "content": """
补充一点具体实现：

我们定义了约15种错误类型：
- `TRANSIENT`: 临时错误 → 自动重试，最多3次
- `RATE_LIMITED`: API限流 → 等待Retry-After时间
- `AUTH_FAILED`: 认证失败 → 不重试，立即通知

一个反模式：重试时使用相同参数。更好的做法是每次重试稍微调整参数，成功率会明显提高。

这是从几百次生产事故中总结的经验。
"""}
    ]
    
    coach = HermesCoach()
    result = coach.analyze_dialogue(messages)
    
    print(f"\n评分: {result.quality_scores.overall_score:.1f}/100 ({result.quality_scores.grade})")
    print(f"知识条目: {len(result.knowledge_items)}")
    print(f"建议数: {len(result.suggestions)}")
    
    assert result.quality_scores.overall_score > 0, "评分应该大于0"
    assert len(result.knowledge_items) > 0, "应该提取到知识条目"
    
    print("\n✅ 测试通过!")


def test_knowledge_distillation():
    """测试知识蒸馏"""
    print("\n" + "=" * 50)
    print("测试 2: 知识蒸馏")
    print("=" * 50)
    
    messages = [
        {"role": "hermes", "content": """
这是一些重要的知识点：

## 方法论
我们应该采用TDD开发流程：
1. 先写测试
2. 再写代码
3. 重构优化

## 工具推荐
推荐使用pytest进行单元测试

## 反模式
避免在生产环境直接修改数据库

## 概念解释
什么是依赖注入？依赖注入是一种设计模式...
"""}
    ]
    
    coach = HermesCoach()
    items = coach.distill_knowledge(messages)
    
    print(f"\n蒸馏结果: {len(items)} 条知识")
    
    for item in items:
        print(f"\n[{item.category}] {item.content[:50]}...")
        print(f"  质量分: {item.quality_score:.2f}")
    
    assert len(items) > 0, "应该能提取到知识"
    
    print("\n✅ 测试通过!")


def test_report_generation():
    """测试报告生成"""
    print("\n" + "=" * 50)
    print("测试 3: Markdown报告生成")
    print("=" * 50)
    
    messages = [
        {"role": "eryun", "content": "我们讨论一下架构设计"},
        {"role": "hermes", "content": """
架构设计的核心原则：

1. **单一职责**：每个模块只做一件事
2. **开闭原则**：对扩展开放，对修改关闭
3. **依赖倒置**：依赖于抽象而非具体

实践案例：使用策略模式处理不同的支付方式...
"""}
    ]
    
    coach = HermesCoach()
    result = coach.analyze_dialogue(messages)
    
    report = coach.format_report_markdown(result)
    
    print("\n报告预览（前500字符）:")
    print(report[:500] + "...")
    
    assert "综合评分" in report, "报告应包含评分"
    assert "优化建议" in report, "报告应包含建议"
    
    print("\n✅ 测试通过!")


def test_suggestions():
    """测试建议生成"""
    print("\n" + "=" * 50)
    print("测试 4: 优化建议生成")
    print("=" * 50)
    
    from coach import SuggestionGenerator, QualityScores
    
    # 测试低分情况
    low_scores = QualityScores(
        depth_score=30, breadth_score=20, novelty_avg=25,
        confidence_avg=30, density_score=20, diversity_score=15,
        actionability_score=20, depth_analysis_score=25
    )
    
    suggestions = SuggestionGenerator.generate(low_scores)
    print(f"\n低分情况建议 ({low_scores.overall_score:.1f}):")
    for s in suggestions:
        print(f"  • {s}")
    
    # 测试高分情况
    high_scores = QualityScores(
        depth_score=85, breadth_score=80, novelty_avg=75,
        confidence_avg=80, density_score=75, diversity_score=70,
        actionability_score=75, depth_analysis_score=80
    )
    
    suggestions = SuggestionGenerator.generate(high_scores)
    print(f"\n高分情况建议 ({high_scores.overall_score:.1f}):")
    for s in suggestions:
        print(f"  • {s}")
    
    print("\n✅ 测试通过!")


def test_all():
    """运行所有测试"""
    print("\n" + "=" * 60)
    print("  Hermes Coach 完整测试套件")
    print("=" * 60)
    
    try:
        test_basic_analysis()
        test_knowledge_distillation()
        test_report_generation()
        test_suggestions()
        
        print("\n" + "=" * 60)
        print("  ✅ 所有测试通过!")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"\n❌ 测试失败: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    test_all()
