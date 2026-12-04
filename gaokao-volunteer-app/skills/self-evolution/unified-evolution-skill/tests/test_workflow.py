"""
测试工作流引擎
"""
import pytest
import tempfile
import shutil
from pathlib import Path


class TestWorkflowEngine:
    """测试工作流引擎"""
    
    @pytest.fixture
    def temp_dir(self):
        dir_path = Path(tempfile.mkdtemp())
        yield dir_path
        shutil.rmtree(dir_path, ignore_errors=True)
    
    def test_workflow_init(self, temp_dir):
        """测试工作流初始化"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        status = engine.get_status()
        assert "total_evolutions" in status
    
    def test_basic_run(self, temp_dir):
        """测试基本运行"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        report = engine.run(manual=True)
        
        assert report["status"] == "completed"
        assert "evolution_id" in report
        assert "steps" in report
        assert "duration_seconds" in report
    
    def test_six_steps(self, temp_dir):
        """测试六步闭环"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        report = engine.run(manual=True)
        
        steps = report["steps"]
        assert "observe" in steps
        assert "reuse" in steps
        assert "execute" in steps
        assert "reflect" in steps
        assert "deposit" in steps
        assert "flow" in steps
    
    def test_with_dialogue(self, temp_dir):
        """测试带对话的运行"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        dialogue_turns = [
            {"role": "user", "content": "问题1"},
            {"role": "assistant", "content": "回答1"},
        ]
        
        report = engine.run(manual=True, dialogue_turns=dialogue_turns)
        
        assert report["status"] == "completed"
        assert report["steps"]["execute"]["dialogue_turns"] == 2
    
    def test_evolution_id(self, temp_dir):
        """测试进化ID"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        custom_id = "ev_test_001"
        report = engine.run(evolution_id=custom_id, manual=True)
        
        assert report["evolution_id"] == custom_id
    
    def test_self_review(self, temp_dir):
        """测试自我复盘"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        review = engine.perform_review()
        
        assert review.evolution_id is not None
        assert len(review.capabilities) >= 0
        assert review.boundary_summary != ""
    
    def test_report_saving(self, temp_dir):
        """测试报告保存"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        report = engine.run(manual=True)
        
        reports = list(Path(temp_dir).glob("**/report_*.json"))
        assert len(reports) >= 1
    
    def test_multiple_runs(self, temp_dir):
        """测试多次运行"""
        from core.workflow import WorkflowEngine
        engine = WorkflowEngine(str(temp_dir))
        
        report1 = engine.run(manual=True)
        report2 = engine.run(manual=True)
        report3 = engine.run(manual=True)
        
        status = engine.get_status()
        assert status["total_evolutions"] >= 3
    
    def test_evolution_result(self, temp_dir):
        """测试进化结果"""
        from core.workflow import WorkflowEngine, EvolutionResult
        engine = WorkflowEngine(str(temp_dir))
        
        report = engine.run(manual=True)
        
        assert "total_changes" in report
        assert report["total_changes"] >= 0
