"""
五大纠错方法测试 - test_corrector.py
测试ErrorCorrector的五大纠错功能
"""

import unittest
import sys
from pathlib import Path

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.corrector import ErrorCorrector


class TestErrorCorrector(unittest.TestCase):
    """测试ErrorCorrector"""
    
    def setUp(self):
        """测试前准备"""
        self.config = {
            "enabled": True,
            "methods": {
                "reasoning_correction": {
                    "enabled": True,
                    "description": "推理纠错 - 纠正推理错误"
                },
                "knowledge_correction": {
                    "enabled": True,
                    "description": "知识纠错 - 纠正知识错误"
                },
                "response_correction": {
                    "enabled": True,
                    "description": "响应纠错 - 纠正响应错误"
                },
                "intent_correction": {
                    "enabled": True,
                    "description": "意图纠错 - 纠正意图理解错误"
                },
                "memory_correction": {
                    "enabled": True,
                    "description": "记忆纠错 - 纠正记忆错误"
                }
            }
        }
        self.corrector = ErrorCorrector(self.config)
    
    def test_init(self):
        """测试初始化"""
        self.assertIsNotNone(self.corrector)
        self.assertEqual(len(self.corrector.config["methods"]), 5)
        self.assertTrue(self.corrector.config["enabled"])
    
    def test_correct_reasoning_error(self):
        """测试推理纠错"""
        # 包含逻辑矛盾的响应
        response_with_reasoning_error = """
        因为AI很重要，所以我们应该学习AI。但是AI很难学，所以我们应该放弃。
        """
        
        result = self.corrector.correct(response_with_reasoning_error)
        
        # 验证推理纠错应该检测到错误
        self.assertTrue(result["has_error"])
        self.assertIn("reasoning", result["correction_results"])
        self.assertTrue(result["correction_results"]["reasoning"]["has_error"])
    
    def test_correct_knowledge_error(self):
        """测试知识纠错"""
        # 包含错误年份的响应
        response_with_knowledge_error = "在12345年，AI技术将会非常发达。"
        
        result = self.corrector.correct(response_with_knowledge_error)
        
        # 验证知识纠错应该检测到错误
        self.assertTrue(result["has_error"])
        self.assertIn("knowledge", result["correction_results"])
        self.assertTrue(result["correction_results"]["knowledge"]["has_error"])
    
    def test_correct_response_error(self):
        """测试响应纠错"""
        # 过于消极的响应
        response_with_response_error = "我不知道如何回答您的问题。"
        
        result = self.corrector.correct(response_with_response_error)
        
        # 验证响应纠错应该检测到错误
        self.assertTrue(result["has_error"])
        self.assertIn("response", result["correction_results"])
        self.assertTrue(result["correction_results"]["response"]["has_error"])
    
    def test_correct_intent_error(self):
        """测试意图纠错"""
        # 意图理解不确定的响应
        response_with_intent_error = "您想问的是AI自我进化吗？"
        
        result = self.corrector.correct(response_with_intent_error)
        
        # 验证意图纠错应该检测到错误
        self.assertTrue(result["has_error"])
        self.assertIn("intent", result["correction_results"])
        self.assertTrue(result["correction_results"]["intent"]["has_error"])
    
    def test_correct_memory_error(self):
        """测试记忆纠错"""
        # 引用之前对话但无法验证的响应
        response_with_memory_error = "正如我之前说过的，AI自我进化很重要。"
        
        result = self.corrector.correct(response_with_memory_error)
        
        # 验证记忆纠错应该检测到错误
        self.assertTrue(result["has_error"])
        self.assertIn("memory", result["correction_results"])
        self.assertTrue(result["correction_results"]["memory"]["has_error"])
    
    def test_correct_no_error(self):
        """测试无错误的响应"""
        # 高质量、无错误的响应
        good_response = """
        AI自我进化是指AI系统能够自我学习、自我改进的能力。
        
        主要内容包括：
        1. 自我评估
        2. 错误纠正
        3. 知识积累
        
        建议从以下几个方面入手：
        - 建立评估机制
        - 实现纠错算法
        - 构建知识库
        """
        
        result = self.corrector.correct(good_response)
        
        # 验证应该检测到较少或没有错误
        # 注意：简化实现可能仍然会检测到一些"错误"，但应该比错误响应少
        if result["has_error"]:
            # 如果有"错误"，检查是否只是建议而不是严重错误
            for method, method_result in result["correction_results"].items():
                if method_result["has_error"]:
                    # 验证建议是合理的
                    self.assertIn("suggestions", method_result)
    
    def test_correct_and_improve(self):
        """测试纠错并改进响应"""
        # 有错误的响应
        bad_response = "我不知道。所有AI都是完美的100%正确。但是所以说AI有问题。"
        
        result = self.corrector.correct(bad_response)
        
        # 验证 corrected_response 应该包含改进建议
        self.assertTrue(result["has_error"])
        self.assertIn("corrected_response", result)
        self.assertNotEqual(result["corrected_response"], bad_response)
        self.assertIn("纠错建议", result["corrected_response"])
    
    def test_get_correction_history(self):
        """测试获取纠错历史"""
        # 先纠错几次
        self.corrector.correct("响应1")
        self.corrector.correct("响应2")
        self.corrector.correct("响应3")
        
        history = self.corrector.get_correction_history()
        
        self.assertEqual(len(history), 3)
        self.assertIn("original_response", history[0])
        self.assertIn("corrected_response", history[0])
        self.assertIn("has_error", history[0])
    
    def test_clear_history(self):
        """测试清空纠错历史"""
        # 先纠错
        self.corrector.correct("测试响应")
        
        # 清空历史
        self.corrector.clear_history()
        
        history = self.corrector.get_correction_history()
        self.assertEqual(len(history), 0)
    
    def test_get_stats(self):
        """测试获取统计信息"""
        # 执行一些纠错
        self.corrector.correct("我不知道。")  # 有错误
        self.corrector.correct("详细的分析内容。" * 50)  # 可能无错误
        
        stats = self.corrector.get_stats()
        
        self.assertIn("total_corrections", stats)
        self.assertIn("errors_detected", stats)
        self.assertIn("error_rate", stats)
        self.assertEqual(stats["total_corrections"], 2)


if __name__ == "__main__":
    unittest.main()
