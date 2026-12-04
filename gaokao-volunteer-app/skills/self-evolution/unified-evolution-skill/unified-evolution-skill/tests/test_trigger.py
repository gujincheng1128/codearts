"""
测试触发检测引擎
"""
import pytest
import tempfile
import shutil
from pathlib import Path


class TestTriggerEngine:
    """测试触发检测引擎"""
    
    @pytest.fixture
    def temp_dir(self):
        dir_path = Path(tempfile.mkdtemp())
        yield dir_path
        shutil.rmtree(dir_path, ignore_errors=True)
    
    def test_trigger_init(self, temp_dir):
        """测试触发引擎初始化"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        metrics = engine.get_metrics()
        assert "error_count" in metrics
        assert metrics["error_count"] == 0
    
    def test_manual_trigger(self, temp_dir):
        """测试手动触发"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        result = engine.check_all(manual_trigger=True)
        assert result.should_evolve is True
        assert result.trigger_score == 100.0
        assert result.primary_trigger == "manual"
    
    def test_error_rate_trigger(self, temp_dir):
        """测试错误率触发"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        for _ in range(5):
            engine.record_error()
        
        result = engine.check_all()
        assert result.trigger_level in ["MEDIUM", "HIGH", "CRITICAL"]
    
    def test_task_recording(self, temp_dir):
        """测试任务记录"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        engine.record_task(success=True)
        engine.record_task(success=False)
        engine.record_task(success=False)
        
        metrics = engine.get_metrics()
        assert metrics["total_tasks"] == 3
        assert metrics["error_count"] == 2
    
    def test_knowledge_gap_recording(self, temp_dir):
        """测试知识缺口记录"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        engine.record_knowledge_gap(count=3)
        
        metrics = engine.get_metrics()
        assert metrics["unanswered_questions"] == 3
    
    def test_performance_update(self, temp_dir):
        """测试性能更新"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        engine.update_performance(85.0)
        engine.update_performance(70.0)
        
        metrics = engine.get_metrics()
        assert metrics["performance_current"] == 70.0
    
    def test_mark_evolution_done(self, temp_dir):
        """测试标记进化完成"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        engine.record_error()
        engine.record_knowledge_gap()
        
        engine.mark_evolution_done()
        
        metrics = engine.get_metrics()
        assert metrics["error_count"] == 0
        assert metrics["unanswered_questions"] == 0
        assert metrics["last_evolution"] is not None
    
    def test_trigger_levels(self, temp_dir):
        """测试触发等级"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        result = engine.check_all()
        assert result.trigger_level in ["IDLE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    
    def test_get_status(self, temp_dir):
        """测试获取状态"""
        from core.trigger import TriggerEngine
        engine = TriggerEngine(str(temp_dir))
        
        status = engine.get_status()
        assert "should_evolve" in status
        assert "trigger_score" in status
        assert "trigger_level" in status
        assert "metrics" in status
