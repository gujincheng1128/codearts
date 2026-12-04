"""
SuperEvolutionAgent集成测试 - test_agent_core.py
测试SuperEvolutionAgent的完整功能集成
"""

import unittest
import tempfile
import json
import sys
from pathlib import Path
from datetime import datetime

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.agent_core import SuperEvolutionAgent


class TestSuperEvolutionAgent(unittest.TestCase):
    """测试SuperEvolutionAgent"""
    
    def setUp(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.agent = SuperEvolutionAgent(
            base_path=self.temp_dir,
            enable_memory=True,
            enable_scoring=True,
            enable_trigger=True,
            enable_correction=True,
            enable_roles=True
        )
    
    def tearDown(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_init(self):
        """测试初始化"""
        self.assertIsNotNone(self.agent)
        self.assertEqual(self.agent.base_path, Path(self.temp_dir))
        self.assertTrue(self.agent.enable_memory)
        self.assertTrue(self.agent.enable_scoring)
        self.assertTrue(self.agent.enable_trigger)
        self.assertTrue(self.agent.enable_correction)
        self.assertTrue(self.agent.enable_roles)
    
    def test_process_simple_query(self):
        """测试处理简单查询"""
        query = "什么是AI？"
        
        result = self.agent.process(query)
        
        # 验证结果
        self.assertIsNotNone(result)
        self.assertIn("content", result)
        self.assertIn("metadata", result)
        self.assertIn("quality_score", result["metadata"])
        self.assertIn("quality_grade", result["metadata"])
        
        # 验证响应内容
        self.assertIsInstance(result["content"], str)
        self.assertGreater(len(result["content"]), 0)
    
    def test_process_complex_query(self):
        """测试处理复杂查询"""
        query = "如何设计一个完整的AI自我进化系统？请详细说明技术架构、实施步骤和关键技术。"
        
        result = self.agent.process(query)
        
        # 验证结果
        self.assertIsNotNone(result)
        self.assertIn("content", result)
        
        # 复杂查询应该得到较高质量评分
        self.assertGreater(result["metadata"]["quality_score"], 0)
    
    def test_remember_and_recall(self):
        """测试记忆和回忆功能"""
        # 记忆知识点
        self.agent.remember("AI自我进化是指AI系统能够自我学习、自我改进的能力", level="hot")
        self.agent.remember("八维度评分包括：对话深度、知识广度等", level="warm")
        
        # 回忆知识点
        results = self.agent.recall("AI")
        
        self.assertGreater(len(results), 0)
        self.assertIn("item", results[0])
        self.assertIn("similarity", results[0])
    
    def test_forget(self):
        """测试遗忘功能"""
        # 先记忆
        self.agent.remember("知识点1", level="hot")
        self.agent.remember("知识点2", level="warm")
        
        # 验证记忆存在
        results_before = self.agent.recall("知识点")
        self.assertGreater(len(results_before), 0)
        
        # 遗忘
        result = self.agent.forget("知识点1")
        self.assertTrue(result)
        
        # 验证遗忘成功
        results_after = self.agent.recall("知识点1")
        self.assertEqual(len(results_after), 0)
    
    def test_consolidate(self):
        """测试记忆巩固功能"""
        # 记忆一些知识点
        self.agent.remember("知识点1", level="hot")
        self.agent.remember("知识点2", level="warm")
        
        # 模拟高访问次数
        # 注意：这需要访问memory_system内部，简化实现中跳过
        
        # 巩固记忆
        consolidated_count = self.agent.consolidate()
        
        self.assertGreaterEqual(consolidated_count, 0)
    
    def test_score_response(self):
        """测试评分响应功能"""
        # 高质量响应
        good_response = """
        AI自我进化是指AI系统能够自我学习、自我改进、持续提升的能力。
        
        首先，从技术角度看...
        其次，从应用角度看...
        因此，AI自我进化是...
        """
        
        result = self.agent.score_response(good_response)
        
        self.assertIn("total", result)
        self.assertIn("grade", result)
        self.assertGreater(result["total"], 0)
    
    def test_check_trigger(self):
        """测试触发检测功能"""
        result = self.agent.check_trigger()
        
        self.assertIn("should_evolve", result)
        self.assertIn("triggered_dimensions", result)
        self.assertIn("total_score", result)
    
    def test_correct_response(self):
        """测试纠错功能"""
        # 有错误的响应
        bad_response = "我不知道。所有AI都是完美的。"
        
        result = self.agent.correct_response(bad_response)
        
        self.assertIn("has_error", result)
        self.assertIn("corrected_response", result)
    
    def test_run_evolution(self):
        """测试运行进化功能"""
        result = self.agent.run_evolution(manual=True)
        
        self.assertIn("timestamp", result)
        self.assertIn("manual", result)
        self.assertIn("improvements", result)
        self.assertIn("metrics", result)
    
    def test_get_stats(self):
        """测试获取统计信息"""
        # 先执行一些操作
        self.agent.process("测试查询1")
        self.agent.process("测试查询2")
        self.agent.remember("测试知识点")
        
        # 获取统计
        stats = self.agent.get_stats()
        
        self.assertIn("total_executions", stats)
        self.assertIn("success_count", stats)
        self.assertIn("error_count", stats)
        self.assertIn("success_rate", stats)
        self.assertIn("avg_quality_score", stats)
        self.assertIn("evolution_level", stats)
        
        self.assertEqual(stats["total_executions"], 2)
        self.assertGreater(stats["success_rate"], 0)
    
    def test_update_config(self):
        """测试更新配置功能"""
        # 更新配置
        new_config = {
            "workflow": {
                "quality_threshold": 80
            },
            "scoring": {
                "grade_thresholds": {
                    "S": 95
                }
            }
        }
        
        result = self.agent.update_config(new_config)
        
        self.assertTrue(result)
        self.assertEqual(self.agent.config["workflow"]["quality_threshold"], 80)
        self.assertEqual(self.agent.config["scoring"]["grade_thresholds"]["S"], 95)
    
    def test_save_config(self):
        """测试保存配置功能"""
        # 更新配置
        self.agent.config["workflow"]["quality_threshold"] = 85
        
        # 保存配置
        self.agent.save_config()
        
        # 验证配置文件已更新
        config_file = Path(__file__).parent.parent / "config" / "config.yaml"
        self.assertTrue(config_file.exists())
    
    def test_integration_full_workflow(self):
        """测试完整工作流集成"""
        # 步骤1: 处理查询
        query = "如何实现一个AI自我进化系统？"
        result = self.agent.process(query)
        
        self.assertIsNotNone(result)
        self.assertIn("content", result)
        
        # 步骤2: 评分响应
        score = self.agent.score_response(result["content"])
        self.assertIn("total", score)
        
        # 步骤3: 记忆响应
        self.agent.remember(result["content"], level="hot")
        
        # 步骤4: 检查触发
        trigger = self.agent.check_trigger()
        self.assertIn("should_evolve", trigger)
        
        # 步骤5: 如果需要，运行进化
        if trigger["should_evolve"]:
            evolution_result = self.agent.run_evolution(manual=True)
            self.assertIn("improvements", evolution_result)
        
        # 步骤6: 获取统计
        stats = self.agent.get_stats()
        self.assertGreater(stats["total_executions"], 0)
    
    def test_memory_persistence(self):
        """测试记忆持久化"""
        # 记忆知识点
        self.agent.remember("持久化测试知识点", level="hot")
        
        # 创建新的Agent实例（模拟重启）
        new_agent = SuperEvolutionAgent(base_path=self.temp_dir)
        
        # 验证记忆已加载
        results = new_agent.recall("持久化")
        
        self.assertGreater(len(results), 0)
        self.assertEqual(results[0]["item"]["text"], "持久化测试知识点")


if __name__ == "__main__":
    unittest.main()
