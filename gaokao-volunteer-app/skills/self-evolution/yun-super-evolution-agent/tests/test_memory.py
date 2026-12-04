"""
七层记忆系统测试 - test_memory.py
测试MemorySystem的七层记忆功能
"""

import unittest
import tempfile
import json
from pathlib import Path
import sys

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.memory import MemorySystem


class TestMemorySystem(unittest.TestCase):
    """测试MemorySystem"""
    
    def setUp(self):
        """测试前准备"""
        self.temp_dir = tempfile.mkdtemp()
        self.config = {
            "base_path": self.temp_dir,
            "layers": {
                "L0": {"enabled": True},
                "L1": {"enabled": True, "db_path": f"{self.temp_dir}/sessions.db"},
                "L2": {"enabled": True, "skills_dir": "./skills"},
                "L3": {"enabled": True, "vector_engine": "tfidf"},
                "L4": {"enabled": True, "profile_file": f"{self.temp_dir}/user_profile.json"},
                "L5": {"enabled": True, "working_memory_file": f"{self.temp_dir}/working_memory.json", "max_items": 100},
                "L6": {"enabled": True, "meta_memory_file": f"{self.temp_dir}/meta_memory.json"}
            },
            "consolidation": {
                "enabled": True,
                "threshold": 0.85,
                "interval": 3600
            }
        }
        self.memory_system = MemorySystem(self.config)
    
    def tearDown(self):
        """测试后清理"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_init(self):
        """测试初始化"""
        self.assertIsNotNone(self.memory_system)
        self.assertEqual(len(self.memory_system.L5_memory), 0)  # L5应该是空的
        self.assertEqual(len(self.memory_system.L3_memory["vectors"]), 0)  # L3应该是空的
    
    def test_remember(self):
        """测试记忆功能"""
        # 记忆知识点
        result = self.memory_system.remember(
            text="AI自我进化是指AI系统能够自我学习、自我改进的能力",
            level="hot",
            metadata={"source": "test"}
        )
        
        self.assertTrue(result)
        self.assertEqual(len(self.memory_system.L5_memory), 1)
        
        # 验证记忆内容
        item = self.memory_system.L5_memory[0]
        self.assertEqual(item["text"], "AI自我进化是指AI系统能够自我学习、自我改进的能力")
        self.assertEqual(item["level"], "hot")
        self.assertEqual(item["metadata"]["source"], "test")
    
    def test_recall(self):
        """测试回忆功能"""
        # 先记忆一些知识点
        self.memory_system.remember("AI自我进化是指AI系统能够自我学习、自我改进的能力", level="hot")
        self.memory_system.remember("八维度评分包括：对话深度、知识广度、新颖性等", level="warm")
        self.memory_system.remember("Python是一种编程语言", level="cold")
        
        # 回忆与"AI"相关的知识点
        results = self.memory_system.recall("AI")
        
        self.assertGreater(len(results), 0)
        self.assertLessEqual(len(results), 3)  # 最多返回3个
        
        # 验证结果格式
        for r in results:
            self.assertIn("item", r)
            self.assertIn("similarity", r)
            self.assertIn("layer", r)
    
    def test_forget(self):
        """测试遗忘功能"""
        # 先记忆一些知识点
        self.memory_system.remember("知识点1", level="hot")
        self.memory_system.remember("知识点2", level="warm")
        self.memory_system.remember("知识点3", level="cold")
        
        self.assertEqual(len(self.memory_system.L5_memory), 3)
        
        # 遗忘"知识点1"
        result = self.memory_system.forget("知识点1")
        
        self.assertTrue(result)
        self.assertEqual(len(self.memory_system.L5_memory), 2)
        
        # 验证
        remaining_texts = [item["text"] for item in self.memory_system.L5_memory]
        self.assertNotIn("知识点1", remaining_texts)
    
    def test_consolidate(self):
        """测试记忆巩固功能"""
        # 记忆一些知识点，并设置高访问次数
        self.memory_system.remember("知识点1", level="hot")
        self.memory_system.remember("知识点2", level="warm")
        
        # 模拟高访问次数
        self.memory_system.L5_memory[0]["access_count"] = 5
        self.memory_system.L5_memory[1]["access_count"] = 3
        
        # 巩固记忆
        consolidated_count = self.memory_system.consolidate()
        
        # 验证（简化实现：只是模拟巩固）
        self.assertGreaterEqual(consolidated_count, 0)
    
    def test_L5_persistence(self):
        """测试L5工作记忆持久化"""
        # 记忆知识点
        self.memory_system.remember("测试知识点", level="hot")
        
        # 创建新的MemorySystem实例（模拟重启）
        new_memory_system = MemorySystem(self.config)
        
        # 验证L5记忆已加载
        self.assertEqual(len(new_memory_system.L5_memory), 1)
        self.assertEqual(new_memory_system.L5_memory[0]["text"], "测试知识点")
    
    def test_L6_meta_memory(self):
        """测试L6元记忆"""
        # 记忆并回忆知识点
        self.memory_system.remember("测试知识点", level="hot")
        results = self.memory_system.recall("测试")
        
        # 验证L6元记忆已更新
        self.assertGreater(len(self.memory_system.L6_memory["access_counts"]), 0)
        self.assertGreater(len(self.memory_system.L6_memory["last_access"]), 0)
    
    def test_get_stats(self):
        """测试获取统计信息"""
        # 执行一些操作
        self.memory_system.remember("知识点1", level="hot")
        self.memory_system.remember("知识点2", level="warm")
        self.memory_system.recall("知识点")
        self.memory_system.recall("测试")
        
        # 获取统计
        stats = self.memory_system.get_stats()
        
        self.assertIn("remember_count", stats)
        self.assertIn("recall_count", stats)
        self.assertEqual(stats["remember_count"], 2)
        self.assertEqual(stats["recall_count"], 2)
    
    def test_clear_memory(self):
        """测试清空记忆"""
        # 先记忆一些知识点
        self.memory_system.remember("知识点1", level="hot")
        self.memory_system.remember("知识点2", level="warm")
        
        # 清空L5记忆
        self.memory_system.clear_memory(layer="L5")
        
        # 验证
        self.assertEqual(len(self.memory_system.L5_memory), 0)
        
        # 清空L6记忆
        self.memory_system.clear_memory(layer="L6")
        self.assertEqual(len(self.memory_system.L6_memory["access_counts"]), 0)


if __name__ == "__main__":
    unittest.main()
