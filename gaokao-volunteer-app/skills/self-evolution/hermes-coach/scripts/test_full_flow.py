"""
Hermes 对话 + 自我学习 + 自我纠错 完整测试
=============================================
测试流程：
1. 运行 Hermes 对话
2. Hermes Coach 分析对话质量
3. 知识蒸馏提取知识点
4. 生成优化建议（自我纠错）
"""

import sys
import os
import json
import logging
from datetime import datetime

# 设置路径
sys.path.insert(0, r"D:\aimax\skill\hermes-coach\scripts")
sys.path.insert(0, r"D:\aimax\claw\Hermes Agent\Hermes Agent")

# 加载 Hermes Coach
from coach import HermesCoach, QualityGrade, KnowledgeItem

_log = logging.getLogger("HermesTest")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")


def print_header(title):
    """打印标题"""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def print_section(title):
    """打印分节"""
    print(f"\n## {title}")
    print("-" * 40)


def simulate_hermes_dialogue():
    """
    模拟一场高质量的 Hermes 对话
    主题：Agent 自我进化策略
    """
    print_header("第一步：Hermes 对话模拟")
    
    # 模拟对话内容（模拟之前星空和 Hermes 的真实对话）
    dialogue = [
        {
            "role": "eryun",
            "content": "Hermes，我们来讨论一下 Agent 的自我进化策略。传统的 RL 有什么局限性？"
        },
        {
            "role": "hermes",
            "content": """
好问题。传统 RL 的局限性主要体现在这几个方面：

**1. 样本效率低**
强化学习需要大量交互数据。以 GRPO 为例，在复杂任务上可能需要数万次迭代才能收敛。而我们在 Hermes 中采用的策略是先用少量高质量样本做 SFT，再用 RL 做微调，效率提升明显。

**2. 奖励函数设计困难**
设计一个既能引导正确方向、又不会导致reward hacking的奖励函数，是非常困难的。我们在 Atropos 项目中采用了三层奖励机制：
- 结果奖励（task completion）
- 过程奖励（reasoning quality）
- 防作弊奖励（penalty for shortcut solutions）

**3. 泛化能力差**
单一任务的 RL 模型往往在新场景表现急剧下降。我们的解法是引入多样化的训练环境（Atropos 支持 Docker、SSH、Modal 等），让模型见过更多变体。

**4. 训练不稳定**
PPO/GRPO 的训练过程容易出现梯度爆炸或崩溃。我们的经验是：
- 使用 smaller model 引导 larger model
- 梯度裁剪 + 学习率衰减
- 引入 KL 散度约束

这些方法组合使用，训练稳定性提升显著。
"""
        },
        {
            "role": "eryun",
            "content": "那你说的「盲区互扫」机制是怎么工作的？"
        },
        {
            "role": "hermes",
            "content": """
「盲区互扫」是我们在 dual-agent-evolution 中设计的一个机制：

**核心思想**：两个 Agent 互相扮演对方的"盲区发现者"

**工作流程**：

1. **初始化阶段**
   - Agent A 和 Agent B 各有自己的知识盲区集合
   - 每轮对话后，检测自己哪些问题回答不够好

2. **交叉探测**
   - Agent A 生成针对 Agent B 盲区的探测问题
   - Agent B 生成针对 Agent A 盲区的探测问题
   - 双方交换问题并作答

3. **盲区更新**
   - 如果某方答对了自己原本不会的问题 → 知识更新
   - 如果某方仍然答错 → 记录为顽固盲区

4. **知识蒸馏**
   - 提取双方交互中产生的新知识
   - 分类存储（经验、方法、工具、反模式）

**实际效果**：
在测试中，经过5轮互扫后，Agent 的综合质量评分从 45.2 提升到 62.8，知识密度满分 100，知识覆盖面显著扩大。

一个关键发现：Agent 往往会高估自己的能力边界，所以"让他人来找盲区"比自己反思更有效。
"""
        },
        {
            "role": "eryun",
            "content": "8维评分系统是怎么设计的？"
        },
        {
            "role": "hermes",
            "content": """
8维评分系统是我们从实践中总结出来的质量评估框架：

| 维度 | 权重 | 评分依据 |
|------|------|----------|
| 对话深度 | 20% | 消息长度趋势、总信息量、推理链条 |
| 知识广度 | 15% | 知识分类覆盖范围（5大类） |
| 新颖性 | 15% | 独特见解、创新观点、技术细节 |
| 可信度 | 15% | 经验验证、案例支撑、事实依据 |
| 知识密度 | 10% | 每轮产出的知识点数量 |
| 多样性 | 5% | 来源分布、概念跨度 |
| 可行动性 | 10% | 可转化为具体步骤的指导 |
| 深度分析 | 10% | 推理完整性、因果链清晰度 |

**计算方法**：
```
综合评分 = Σ(各维度分数 × 权重)
等级划分：S(≥90) / A(≥75) / B(≥60) / C(≥40) / D(<40)
```

**实际应用发现**：
- 可行动性往往最低（得分的平均值为 35），说明 Agent 倾向于给方向性建议而非具体步骤
- 知识密度和多样性受对话轮次影响大
- 新颖性和可信度经常成反比——越新颖的观点越难提供充分验证

这个评分系统的价值在于：可以量化地追踪 Agent 的成长曲线，而不是靠主观感受。
"""
        }
    ]
    
    print(f"✅ 模拟对话已完成，共 {len(dialogue)} 轮")
    print(f"   - 话题：Agent 自我进化策略")
    print(f"   - 涉及：RL 局限、盲区互扫、8维评分")
    
    return dialogue


def run_self_learning(dialogue):
    """
    第二步：自我学习 - 知识蒸馏
    """
    print_header("第二步：自我学习 - 知识蒸馏")
    
    print_section("正在分析对话内容...")
    
    coach = HermesCoach(base_dir=r"D:\aimax\skill\hermes-coach\memory")
    
    # 分析对话
    result = coach.analyze_dialogue(dialogue, session_id="test_20260420_001")
    
    print(f"✅ 分析完成！")
    print(f"\n📊 综合评分：{result.quality_scores.overall_score:.1f}/100 ({result.quality_scores.grade})")
    
    return coach, result


def run_self_correction(result):
    """
    第三步：自我纠错 - 生成优化建议
    """
    print_header("第三步：自我纠错 - 优化建议")
    
    print_section("基于8维评分的分析结果")
    
    scores = result.quality_scores
    score_data = scores.to_dict()
    
    # 表格展示
    print(f"""
| 评分维度 | 得分 | 评价 |
|:---------|:----:|:-----|
| 对话深度 | {scores.depth_score:5.1f} | {"✅ 优秀" if scores.depth_score >= 70 else "⚠️ 需提升"} |
| 知识广度 | {scores.breadth_score:5.1f} | {"✅ 优秀" if scores.breadth_score >= 70 else "⚠️ 需提升"} |
| 新颖性 | {scores.novelty_avg:5.1f} | {"✅ 优秀" if scores.novelty_avg >= 70 else "⚠️ 需提升"} |
| 可信度 | {scores.confidence_avg:5.1f} | {"✅ 优秀" if scores.confidence_avg >= 70 else "⚠️ 需提升"} |
| 知识密度 | {scores.density_score:5.1f} | {"✅ 优秀" if scores.density_score >= 70 else "⚠️ 需提升"} |
| 多样性 | {scores.diversity_score:5.1f} | {"✅ 优秀" if scores.diversity_score >= 70 else "⚠️ 需提升"} |
| 可行动性 | {scores.actionability_score:5.1f} | {"✅ 优秀" if scores.actionability_score >= 70 else "⚠️ 需提升"} |
| 深度分析 | {scores.depth_analysis_score:5.1f} | {"✅ 优秀" if scores.depth_analysis_score >= 70 else "⚠️ 需提升"} |
""")
    
    print_section("🎯 优化建议（自我纠错）")
    
    for i, suggestion in enumerate(result.suggestions, 1):
        print(f"  {i}. {suggestion}")
    
    return result.suggestions


def show_knowledge_distillation(result):
    """
    展示知识蒸馏结果
    """
    print_header("第四步：知识蒸馏成果")
    
    print_section(f"提取到 {len(result.knowledge_items)} 条高质量知识")
    
    # 按类别分组
    by_category = {}
    for item in result.knowledge_items:
        cat = item.category
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(item)
    
    # 输出
    category_names = {
        "method": "🔧 方法论",
        "experience": "💡 经验",
        "tool": "🛠️ 工具",
        "concept": "📝 概念",
        "anti-pattern": "⚠️ 反模式"
    }
    
    for cat, items in by_category.items():
        cat_name = category_names.get(cat, cat)
        print(f"\n### {cat_name} ({len(items)} 条)")
        print("-" * 40)
        
        for item in items[:3]:  # 每类最多展示3条
            quality_bar = "█" * int(item.quality_score * 10) + "░" * (10 - int(item.quality_score * 10))
            print(f"  [{quality_bar}] {item.quality_score:.0%}")
            print(f"  {item.content[:80]}...")
            print()


def show_insights(result):
    """
    展示关键洞察
    """
    print_header("第五步：关键洞察")
    
    print_section("从对话中发现的重要洞察")
    
    for i, insight in enumerate(result.key_insights, 1):
        print(f"  {i}. {insight}")


def main():
    """主流程"""
    # 设置输出编码
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    
    print("""
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║        🌟 Hermes 对话 + 自我学习 + 自我纠错 测试 🌟      ║
║                                                          ║
║        测试内容：Agent 自我进化策略讨论                   ║
║        测试时间：""" + datetime.now().strftime("%Y-%m-%d %H:%M") + """                          ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝
    """)
    
    # 步骤1：模拟对话
    dialogue = simulate_hermes_dialogue()
    
    # 步骤2：自我学习（知识蒸馏）
    coach, result = run_self_learning(dialogue)
    
    # 输出完整报告（对话记录优先）
    print_header("生成完整分析报告")
    print(coach.format_report_markdown(result, messages=dialogue))
    
    # 步骤3：自我纠错（优化建议）
    suggestions = run_self_correction(result)
    
    # 步骤4：展示知识蒸馏成果
    show_knowledge_distillation(result)
    
    # 步骤5：展示关键洞察
    show_insights(result)
    
    # 最终总结
    print_header("测试完成 - 总结")
    
    scores = result.quality_scores
    print(f"""
📊 测试结果：
   - 综合评分：{scores.overall_score:.1f}/100（{scores.grade}级）
   - 知识蒸馏：{len(result.knowledge_items)} 条高质量知识
   - 优化建议：{len(suggestions)} 条
   
🎯 结论：
   这次对话达到了 "{scores.grade} 级" 水准，
   {"优势明显，可以继续深化当前策略。" if scores.grade in ["S", "A"] else "还有提升空间，建议关注可行动性和新颖性。"}
   
💾 分析结果已保存至：
   {coach.base_dir / 'history' / f'{result.session_id}.json'}
    """)


if __name__ == "__main__":
    main()
