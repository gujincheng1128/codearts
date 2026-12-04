"""
六层闭环引擎测试 - test_workflow.py
测试WorkflowEngine的六层闭环功能
"""

import unittest
import tempfile
import json
from pathlib import Path
import sys

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.workflow import WorkflowEngine


class TestWorkflowEngine(unittest.TestCase):
    """测试WorkflowEngine"""
    
    def setUp(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.config = {
            "enabled": True,
            "quality_threshold": 70
        }
        self.engine = WorkflowEngine(self.config)
    
    def tearDown(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_init(self):
        """测试初始化"""
        self.assertIsNotNone(self.engine)
        self.assertTrue(self.engine.config["enabled"])
        self.assertEqual(self.engine.config["quality_threshold"], 70)
    
    def test_run_workflow(self):
        """测试运行工作流"""
        # 模拟观察结果和执行结果
        observed_context = {
            "query": "什么是AI自我进化？",
            "intent": "definition",
            "context": {},
            "timestamp": "2026-06-05T18:00:00"
        }
        
        execution_result = {
            "content": "AI自我进化是指AI系统能够自我学习、自我改进、持续提升的能力。" * 10,  # 长文本
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:01"
        }
        
        # 运行工作流
        result = self.engine.run(observed_context, execution_result)
        
        # 验证结果
        self.assertIsNotNone(result)
        self.assertIn("observe", result)
        self.assertIn("reuse", result)
        self.assertIn("execute", result)
        self.assertIn("reflect", result)
        self.assertIn("deposit", result)
        self.assertIn("flow", result)
    
    def test_reuse(self):
        """测试Reuse阶段"""
        observed_context = {
            "query": "测试查询",
            "intent": "test",
            "context": {},
            "timestamp": "2026-06-05T18:00:00"
        }
        
        # 先沉淀一些知识
        execution_result = {
            "content": "测试内容 " * 100,
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:01"
        }
        
        # 第一次运行（应该不匹配）
        result1 = self.engine.run(observed_context, execution_result)
        self.assertFalse(result1["reuse"]["matched"])
        
        # 第二次运行（应该匹配）
        result2 = self.engine.run(observed_context, execution_result)
        self.assertTrue(result2["reuse"]["matched"])
    
    def test_reflect(self):
        """测试Reflect阶段"""
        observed_context = {
            "query": "测试查询",
            "intent": "test",
            "context": {},
            "timestamp": "2026-06-05T18:00:00"
        }
        
        execution_result = {
            "content": "详细的分析内容。" * 50,  # 长文本
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:01"
        }
        
        result = self.engine.run(observed_context, execution_result)
        
        # 验证评分结果
        reflect_result = result["reflect"]
        self.assertIn("quality_score", reflect_result)
        self.assertIn("grade", reflect_result)
        self.assertIn("problems", reflect_result)
        self.assertIn("suggestions", reflect_result)
        
        # 长文本应该得到较高分数
        self.assertGreater(reflect_result["quality_score"], 0)
    
    def test_deposit(self):
        """测试Deposit阶段"""
        observed_context = {
            "query": "测试查询",
            "intent": "test",
            "context": {},
            "timestamp": "2026-06-05T18:00:00"
        }
        
        # 高质量内容（应该沉淀）
        execution_result_good = {
            "content": "详细的分析内容，包含多个方面。" * 50,
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:01"
        }
        
        result_good = self.engine.run(observed_context, execution_result_good)
        self.assertTrue(result_good["deposit"]["deposited"])
        
        # 低质量内容（不应该沉淀）
        self.engine.config["quality_threshold"] = 100  # 设置高阈值
        execution_result_bad = {
            "content": "短",
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:02"
        }
        
        result_bad = self.engine.run(observed_context, execution_result_bad)
        self.assertFalse(result_bad["deposit"]["deposited"])
    
    def test_flow(self):
        """测试Flow阶段"""
        observed_context = {
            "query": "测试查询",
            "intent": "test",
            "context": {},
            "timestamp": "2026-06-05T18:00:00"
        }
        
        execution_result = {
            "content": "测试内容",
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:01"
        }
        
        result = self.engine.run(observed_context, execution_result)
        
        # 验证Flow结果
        flow_result = result["flow"]
        self.assertIn("flow_id", flow_result)
        self.assertIn("timestamp", flow_result)
        self.assertIn("query", flow_result)
        self.assertIn("quality_score", flow_result)
        self.assertIn("deposited", flow_result)
    
    def test_get_stats(self):
        """测试获取统计信息"""
        stats = self.engine.get_stats()
        
        self.assertIn("total_runs", stats)
        self.assertIn("reuse_count", stats)
        self.assertIn("deposit_count", stats)
        self.assertIn("flow_count", stats)
    
    def test_clear_knowledge_base(self):
        """测试清空知识库"""
        # 先添加一些知识
        observed_context = {
            "query": "测试查询",
            "intent": "test",
            "context": {},
            "timestamp": "2026-06-05T18:00:00"
        }
        
        execution_result = {
            "content": "测试内容 " * 100,
            "reasoning": {"observed_context": observed_context},
            "timestamp": "2026-06-05T18:00:01"
        }
        
        self.engine.run(observed_context, execution_result)
        
        # 清空知识库
        self.engine.clear_knowledge_base()
        
        # 验证
        self.assertEqual(len(self.engine.knowledge_base), 0)


if __name__ == "__main__":
    unittest.main()
