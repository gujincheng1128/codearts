"""
测试记忆系统
"""
import pytest
import tempfile
import shutil
from pathlib import Path


class TestUnifiedMemory:
    """测试统一记忆系统"""
    
    @pytest.fixture
    def temp_dir(self):
        dir_path = Path(tempfile.mkdtemp())
        yield dir_path
        shutil.rmtree(dir_path, ignore_errors=True)
    
    def test_memory_init(self, temp_dir):
        """测试记忆系统初始化"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        stats = memory.get_stats()
        assert "hot_count" in stats
        assert stats["hot_count"] == 0
    
    def test_hot_memory(self, temp_dir):
        """测试HOT层记忆"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        mid = memory.add_hot("测试内容", {"important": True})
        assert mid.startswith("hot_")
        
        results = memory.get_hot()
        assert len(results) == 1
        assert results[0]["content"] == "测试内容"
        
        memory.add_hot("另一条")
        results = memory.get_hot(limit=1)
        assert len(results) == 1
    
    def test_warm_memory(self, temp_dir):
        """测试WARM层记忆"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        filepath = memory.add_warm("今日工作记录")
        assert filepath.endswith(".md")
        
        memories = memory.get_warm(days=1)
        assert len(memories) >= 1
    
    def test_cold_memory(self, temp_dir):
        """测试COLD层记忆"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        result = memory.add_cold("长期知识", section="技术")
        assert result is True
        
        content = memory.get_cold()
        assert "长期知识" in content
        
        results = memory.search_cold("长期")
        assert len(results) >= 1
    
    def test_semantic_memory(self, temp_dir):
        """测试语义记忆"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        entry_id = memory.add_semantic(
            "Python性能优化技巧",
            {"topic": "performance"},
            category="coding"
        )
        assert entry_id > 0
        
        results = memory.search_semantic("Python", top_k=5)
        assert len(results) >= 1
    
    def test_skill_library(self, temp_dir):
        """测试技能库"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        skill_id = memory.store_skill({
            "id": "skill_test",
            "name": "测试技能",
            "actions": ["action1", "action2"]
        })
        assert skill_id == "skill_test"
        
        skill = memory.get_skill("skill_test")
        assert skill is not None
        assert skill["name"] == "测试技能"
    
    def test_evolution_log(self, temp_dir):
        """测试进化日志"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        memory.log_evolution({
            "type": "test",
            "description": "测试进化事件"
        })
        
        logs = memory.get_evolution_log()
        assert len(logs) >= 1
        assert logs[0]["type"] == "test"
    
    def test_consolidate(self, temp_dir):
        """测试记忆巩固"""
        from core.memory import UnifiedMemory
        memory = UnifiedMemory(str(temp_dir))
        
        memory.add_hot("重要信息", {"important": True})
        memory.add_hot("普通信息")
        
        memory.consolidate()
        
        results = memory.get_hot()
        assert len(results) == 0
