"""
测试五大纠错引擎
"""
import pytest


class TestSelfCorrectionEngine:
    """测试五大纠错引擎"""
    
    @pytest.fixture
    def corrector(self):
        from core.corrector import SelfCorrectionEngine
        return SelfCorrectionEngine()
    
    def test_corrector_init(self, corrector):
        """测试纠错引擎初始化"""
        stats = corrector.get_correction_stats()
        assert stats["total"] == 0
    
    def test_post_mortem_method(self, corrector):
        """测试事后复盘法"""
        from core.corrector import CorrectionMethod
        
        result = corrector.correct("这是一个简单的回答", method=CorrectionMethod.POST_MORTEM)
        
        assert result.method == CorrectionMethod.POST_MORTEM
        assert result.confidence >= 0
        assert "analysis" in result.perspectives
    
    def test_cross_validate_method(self, corrector):
        """测试交叉验证法"""
        from core.corrector import CorrectionMethod
        
        result = corrector.correct("回答内容", method=CorrectionMethod.CROSS_VALIDATE)
        
        assert result.method == CorrectionMethod.CROSS_VALIDATE
        assert "user" in result.perspectives
        assert "expert" in result.perspectives
        assert "critic" in result.perspectives
    
    def test_challenge_assumption_method(self, corrector):
        """测试假设挑战法"""
        from core.corrector import CorrectionMethod
        
        response = "如果假设系统正常运行，那么应该不会有问题。"
        result = corrector.correct(response, method=CorrectionMethod.CHALLENGE_ASSUMPTION)
        
        assert result.method == CorrectionMethod.CHALLENGE_ASSUMPTION
        assert "assumptions" in result.perspectives
    
    def test_feedback_loop_method(self, corrector):
        """测试反馈闭环法"""
        from core.corrector import CorrectionMethod
        
        context = {"feedback": {"positive": True}}
        result = corrector.correct("回答", context, method=CorrectionMethod.FEEDBACK_LOOP)
        
        assert result.method == CorrectionMethod.FEEDBACK_LOOP
        assert "保持当前策略" in result.improvements
    
    def test_knowledge_trace_method(self, corrector):
        """测试知识溯源法"""
        from core.corrector import CorrectionMethod
        
        result = corrector.correct("根据文档，这是正确的。", method=CorrectionMethod.KNOWLEDGE_TRACE)
        
        assert result.method == CorrectionMethod.KNOWLEDGE_TRACE
        assert "sources" in result.perspectives
    
    def test_auto_method_selection(self, corrector):
        """测试自动方法选择"""
        result = corrector.correct("这个可能是对的")
        assert result.method is not None
        
        result2 = corrector.correct("回答", context={"important_decision": True})
        from core.corrector import CorrectionMethod
        assert result2.method == CorrectionMethod.CROSS_VALIDATE
    
    def test_short_response_detection(self, corrector):
        """测试短响应检测"""
        from core.corrector import CorrectionMethod
        
        result = corrector.correct("短", method=CorrectionMethod.POST_MORTEM)
        
        assert any("短" in issue or "空" in issue for issue in result.issues_found)
    
    def test_uncertainty_detection(self, corrector):
        """测试不确定性表达检测"""
        from core.corrector import CorrectionMethod
        
        response = "可能大概也许应该这样做吧。"
        result = corrector.correct(response, method=CorrectionMethod.POST_MORTEM)
        
        assert any("不确定" in issue for issue in result.issues_found)
    
    def test_correction_history(self, corrector):
        """测试纠错历史"""
        from core.corrector import CorrectionMethod
        
        corrector.correct("回答1", method=CorrectionMethod.POST_MORTEM)
        corrector.correct("回答2", method=CorrectionMethod.CROSS_VALIDATE)
        corrector.correct("回答3", method=CorrectionMethod.KNOWLEDGE_TRACE)
        
        stats = corrector.get_correction_stats()
        assert stats["total"] == 3
        assert "by_method" in stats
    
    def test_perspectives_analysis(self, corrector):
        """测试多视角分析"""
        from core.corrector import CorrectionMethod
        
        response = "这是一个关于算法和架构的技术回答，例如使用缓存可以提升性能。"
        result = corrector.correct(response, method=CorrectionMethod.CROSS_VALIDATE)
        
        assert "user" in result.perspectives
        assert "expert" in result.perspectives
        assert "critic" in result.perspectives
