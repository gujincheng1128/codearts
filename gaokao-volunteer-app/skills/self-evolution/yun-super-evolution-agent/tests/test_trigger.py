"""
五维度触发检测器测试 - test_trigger.py
测试TriggerDetector的五维度触发检测功能
"""

import unittest
import sys
from pathlib import Path
from datetime import datetime, timedelta

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.trigger import TriggerDetector


class TestTriggerDetector(unittest.TestCase):
    """测试TriggerDetector"""
    
    def setUp(self):
        """测试前准备"""
        self.config = {
            "enabled": True,
            "dimensions": {
                "error_rate": {
                    "weight": 0.25,
                    "threshold": 0.10,  # 错误率 > 10%
                    "description": "错误率触发",
                    "check_frequency": "every_interaction"
                },
                "knowledge_gap": {
                    "weight": 0.30,
                    "threshold": 2,  # 未解问题 ≥ 2
                    "description": "知识缺口触发",
                    "check_frequency": "every_interaction"
                },
                "performance_drop": {
                    "weight": 0.20,
                    "threshold": 0.10,  # 性能下降 ≥ 10%
                    "description": "性能下降触发",
                    "check_frequency": "every_10_interactions"
                },
                "time_based": {
                    "weight": 0.10,
                    "threshold": 7,  # 距上次进化 ≥ 7天
                    "description": "时间触发",
                    "check_frequency": "daily"
                },
                "proactive": {
                    "weight": 0.15,
                    "threshold": 100,  # 每100次交互
                    "description": "主动触发",
                    "check_frequency": "every_100_interactions"
                }
            },
            "decision_threshold": 40,   # ≥40分启动演化
            "high_priority_threshold": 60,  # ≥60分高优先级
            "urgent_threshold": 80        # ≥80分紧急
        }
        self.detector = TriggerDetector(self.config)
    
    def test_init(self):
        """测试初始化"""
        self.assertIsNotNone(self.detector)
        self.assertEqual(len(self.detector.config["dimensions"]), 5)
        self.assertEqual(self.detector.config["decision_threshold"], 40)
    
    def test_check_error_rate_high(self):
        """测试高错误率触发"""
        # 模拟高错误率统计
        stats = {
            "total_executions": 100,
            "error_count": 15,  # 错误率 15% > 10% 阈值
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        result = self.detector.check(stats)
        
        # 验证错误率维度应该触发
        self.assertIn("error_rate", result["triggered_dimensions"])
        self.assertTrue(result["should_evolve"])
    
    def test_check_error_rate_low(self):
        """测试低错误率不触发"""
        # 模拟低错误率统计
        stats = {
            "total_executions": 100,
            "error_count": 5,  # 错误率 5% < 10% 阈值
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        result = self.detector.check(stats)
        
        # 验证错误率维度不应该触发
        self.assertNotIn("error_rate", result["triggered_dimensions"])
    
    def test_check_knowledge_gap(self):
        """测试知识缺口触发"""
        # 模拟知识缺口统计（记忆少 = 未解问题多）
        stats = {
            "total_executions": 100,
            "error_count": 5,
            "memory_count": 5,  # 未解问题估算：10 - 5 = 5 ≥ 2 阈值
            "avg_quality_score": 75.0
        }
        
        result = self.detector.check(stats)
        
        # 验证知识缺口维度应该触发
        self.assertIn("knowledge_gap", result["triggered_dimensions"])
    
    def test_check_performance_drop(self):
        """测试性能下降触发"""
        # 模拟性能下降统计
        stats = {
            "total_executions": 100,
            "error_count": 5,
            "memory_count": 10,
            "avg_quality_score": 70.0  # 性能下降 (80-70)/80 = 12.5% > 10% 阈值
        }
        
        result = self.detector.check(stats)
        
        # 验证性能下降维度应该触发
        self.assertIn("performance_drop", result["triggered_dimensions"])
    
    def test_check_time_based_no_previous(self):
        """测试时间触发（无上次进化记录）"""
        # 确保上次进化时间为None
        self.detector.last_evolution_time = None
        
        stats = {
            "total_executions": 100,
            "error_count": 5,
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        result = self.detector.check(stats)
        
        # 验证时间维度应该触发（因为无上次进化记录）
        self.assertIn("time_based", result["triggered_dimensions"])
    
    def test_check_time_based_recent(self):
        """测试时间触发（近期已进化）"""
        # 设置上次进化时间为昨天
        self.detector.last_evolution_time = datetime.now() - timedelta(days=1)
        
        stats = {
            "total_executions": 100,
            "error_count": 5,
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        result = self.detector.check(stats)
        
        # 验证时间维度不应该触发（1天 < 7天阈值）
        self.assertNotIn("time_based", result["triggered_dimensions"])
    
    def test_check_proactive(self):
        """测试主动触发"""
        # 设置交互计数
        self.detector.interaction_count = 99  # 下一次就是100的倍数
        
        stats = {
            "total_executions": 100,
            "error_count": 5,
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        # 第一次检查（count=100，应该触发）
        result = self.detector.check(stats)
        self.assertIn("proactive", result["triggered_dimensions"])
        
        # 第二次检查（count=101，不应该触发）
        result = self.detector.check(stats)
        self.assertNotIn("proactive", result["triggered_dimensions"])
    
    def test_decision_should_evolve(self):
        """测试决策：应该进化"""
        # 模拟多个维度触发，总分应该≥40
        stats = {
            "total_executions": 100,
            "error_count": 15,  # 错误率 15% → 触发
            "memory_count": 5,   # 未解问题 5 → 触发
            "avg_quality_score": 70.0  # 性能下降 12.5% → 触发
        }
        
        result = self.detector.check(stats)
        
        self.assertTrue(result["should_evolve"])
        self.assertGreater(result["total_score"], 40)
    
    def test_decision_should_not_evolve(self):
        """测试决策：不应该进化"""
        # 模拟没有维度触发，总分应该<40
        stats = {
            "total_executions": 100,
            "error_count": 5,    # 错误率 5% → 不触发
            "memory_count": 10,  # 未解问题 0 → 不触发
            "avg_quality_score": 80.0  # 无性能下降 → 不触发
        }
        
        # 设置上次进化时间为昨天
        self.detector.last_evolution_time = datetime.now() - timedelta(days=1)
        
        result = self.detector.check(stats)
        
        self.assertFalse(result["should_evolve"])
        self.assertLess(result["total_score"], 40)
    
    def test_priority_levels(self):
        """测试优先级判定"""
        # 测试紧急优先级
        self.detector.interaction_count = 99
        self.detector.last_evolution_time = None  # 时间触发
        
        stats = {
            "total_executions": 100,
            "error_count": 20,  # 高错误率
            "memory_count": 3,   # 高知识缺口
            "avg_quality_score": 60.0  # 高性能下降
        }
        
        result = self.detector.check(stats)
        
        # 多个维度触发，总分应该很高
        if result["total_score"] >= 80:
            self.assertEqual(result["priority"], "urgent")
        elif result["total_score"] >= 60:
            self.assertEqual(result["priority"], "high")
        elif result["total_score"] >= 40:
            self.assertEqual(result["priority"], "normal")
        else:
            self.assertEqual(result["priority"], "low")
    
    def test_record_evolution(self):
        """测试记录进化"""
        # 记录进化
        self.detector.record_evolution()
        
        # 验证
        self.assertIsNotNone(self.detector.last_evolution_time)
        
        # 再次检查（时间维度不应该触发）
        stats = {
            "total_executions": 100,
            "error_count": 5,
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        result = self.detector.check(stats)
        self.assertNotIn("time_based", result["triggered_dimensions"])
    
    def test_get_trigger_history(self):
        """测试获取触发历史"""
        # 先检查几次
        stats = {
            "total_executions": 100,
            "error_count": 10,
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        self.detector.check(stats)
        self.detector.check(stats)
        
        history = self.detector.get_trigger_history()
        
        self.assertEqual(len(history), 2)
        self.assertIn("total_score", history[0])
        self.assertIn("should_evolve", history[0])
    
    def test_clear_history(self):
        """测试清空触发历史"""
        # 先检查
        stats = {
            "total_executions": 100,
            "error_count": 10,
            "memory_count": 10,
            "avg_quality_score": 75.0
        }
        
        self.detector.check(stats)
        
        # 清空历史
        self.detector.clear_history()
        
        history = self.detector.get_trigger_history()
        self.assertEqual(len(history), 0)


if __name__ == "__main__":
    unittest.main()
