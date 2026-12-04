"""
八维度质量评分器测试 - test_scorer.py
测试QualityScorer的八维度评分功能
"""

import unittest
import sys
from pathlib import Path

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.scorer import QualityScorer


class TestQualityScorer(unittest.TestCase):
    """测试QualityScorer"""
    
    def setUp(self):
        """测试前准备"""
        self.config = {
            "dimensions": {
                "dialogue_depth": {"weight": 0.20, "threshold": 90},
                "knowledge_breadth": {"weight": 0.15, "threshold": 90},
                "novelty": {"weight": 0.15, "threshold": 90},
                "credibility": {"weight": 0.15, "threshold": 90},
                "knowledge_density": {"weight": 0.10, "threshold": 90},
                "diversity": {"weight": 0.05, "threshold": 90},
                "actionability": {"weight": 0.10, "threshold": 90},
                "deep_analysis": {"weight": 0.10, "threshold": 90}
            },
            "grade_thresholds": {
                "S": 90,
                "A": 75,
                "B": 60,
                "C": 40,
                "D": 0
            }
        }
        self.scorer = QualityScorer(self.config)
    
    def test_init(self):
        """测试初始化"""
        self.assertIsNotNone(self.scorer)
        self.assertEqual(len(self.scorer.dimensions), 8)
        self.assertEqual(self.scorer.grade_thresholds["S"], 90)
    
    def test_score_high_quality(self):
        """测试高质量响应评分"""
        high_quality_response = """
        AI自我进化是指AI系统能够自我学习、自我改进、持续提升的能力。
        
        首先，从技术角度看，AI自我进化包括以下几个方面：
        1. 自我评估：AI能够评估自己的输出质量，识别不足之处。
        2. 错误纠正：AI能够识别并纠正自己的错误，避免重复犯错。
        3. 知识积累：AI能够不断积累新知识和经验，丰富自己的知识库。
        
        其次，从应用角度看，AI自我进化可以带来以下好处：
        - 提高响应质量：通过持续学习，AI的回答会越来越准确。
        - 减少错误率：通过错误纠正，AI会越来越少犯错。
        - 增强适应能力：AI可以适应新的场景和任务。
        
        因此，AI自我进化是未来AI系统的重要发展方向。根据最新研究显示，
        具备自我进化能力的AI系统，其性能可以持续提升，平均每月提升5-10%。
        
        建议从以下几个方面入手：
        1. 建立自我评估机制
        2. 实现错误自动纠正
        3. 构建知识积累系统
        
        综上所述，AI自我进化是一个系统工程，需要多方面的协同配合。
        """
        
        result = self.scorer.score(high_quality_response)
        
        # 验证结果
        self.assertIsNotNone(result)
        self.assertIn("total", result)
        self.assertIn("grade", result)
        self.assertIn("dimensions", result)
        
        # 高质量响应应该得到较高分数
        self.assertGreater(result["total"], 70)
        self.assertIn(result["grade"], ["A", "S"])
    
    def test_score_low_quality(self):
        """测试低质量响应评分"""
        low_quality_response = "我不知道。"
        
        result = self.scorer.score(low_quality_response)
        
        # 验证结果
        self.assertIsNotNone(result)
        self.assertIn("total", result)
        self.assertIn("grade", result)
        
        # 低质量响应应该得到较低分数
        self.assertLess(result["total"], 50)
        self.assertIn(result["grade"], ["C", "D"])
    
    def test_score_dialogue_depth(self):
        """测试对话深度评分"""
        # 长文本 + 多层次分析
        response_long = "详细分析。" * 100
        
        # 短文本
        response_short = "简短回答。"
        
        score_long = self.scorer._score_dialogue_depth(response_long)
        score_short = self.scorer._score_dialogue_depth(response_short)
        
        self.assertGreater(score_long, score_short)
    
    def test_score_knowledge_breadth(self):
        """测试知识广度评分"""
        # 涉及多个领域
        response_broad = "编程AI算法，艺术设计，商业营销，健康生活。"
        
        # 只涉及一个领域
        response_narrow = "编程AI算法。"
        
        score_broad = self.scorer._score_knowledge_breadth(response_broad)
        score_narrow = self.scorer._score_knowledge_breadth(response_narrow)
        
        self.assertGreater(score_broad, score_narrow)
    
    def test_score_novelty(self):
        """测试新颖性评分"""
        # 包含创新关键词
        response_novel = "这是一个创新的、独特的、前沿的方法。"
        
        # 普通表达
        response_ordinary = "这是一个方法。"
        
        score_novel = self.scorer._score_novelty(response_novel)
        score_ordinary = self.scorer._score_novelty(response_ordinary)
        
        self.assertGreater(score_novel, score_ordinary)
    
    def test_score_credibility(self):
        """测试可信度评分"""
        # 确定性表达 + 引用来源
        response_credible = "根据研究显示，数据表明，这个结论是正确的。"
        
        # 不确定表达
        response_uncertain = "可能、也许、大概是对的。"
        
        score_credible = self.scorer._score_credibility(response_credible)
        score_uncertain = self.scorer._score_credibility(response_uncertain)
        
        self.assertGreater(score_credible, score_uncertain)
    
    def test_get_grade(self):
        """测试等级评定"""
        self.assertEqual(self.scorer._get_grade(95), "S")
        self.assertEqual(self.scorer._get_grade(85), "A")
        self.assertEqual(self.scorer._get_grade(70), "B")
        self.assertEqual(self.scorer._get_grade(50), "C")
        self.assertEqual(self.scorer._get_grade(30), "D")
    
    def test_get_scoring_history(self):
        """测试获取评分历史"""
        # 先评分几次
        self.scorer.score("响应1")
        self.scorer.score("响应2")
        self.scorer.score("响应3")
        
        history = self.scorer.get_scoring_history()
        
        self.assertEqual(len(history), 3)
        self.assertIn("total_score", history[0])
        self.assertIn("grade", history[0])
    
    def test_clear_history(self):
        """测试清空评分历史"""
        # 先评分
        self.scorer.score("测试响应")
        
        # 清空历史
        self.scorer.clear_history()
        
        history = self.scorer.get_scoring_history()
        self.assertEqual(len(history), 0)


if __name__ == "__main__":
    unittest.main()
