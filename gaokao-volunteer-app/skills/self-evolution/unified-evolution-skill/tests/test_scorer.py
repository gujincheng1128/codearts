"""
测试八维度评分系统
"""
import pytest


class TestEightDimensionScorer:
    """测试八维度评分系统"""
    
    @pytest.fixture
    def scorer(self):
        from core.scorer import EightDimensionScorer
        return EightDimensionScorer()
    
    def test_scorer_init(self, scorer):
        """测试评分器初始化"""
        stats = scorer.get_stats()
        assert stats["total"] == 0
    
    def test_basic_score(self, scorer):
        """测试基本评分"""
        response = "这是一个简单的回答。"
        report = scorer.score(response)
        
        assert report.total_score >= 0
        assert report.total_score <= 100
        assert report.grade in ["S", "A", "B", "C", "D"]
        assert len(report.dimension_scores) == 8
    
    def test_dialogue_depth_score(self, scorer):
        """测试对话深度评分"""
        response = """
        首先，我需要分析问题的根本原因。
        其次，我们要找出底层逻辑。
        最后，这是解决方案。
        
        你是否考虑过这个问题？
        还有什么疑问吗？
        """
        report = scorer.score(response)
        
        dd_score = report.dimension_scores["dialogue_depth"]
        assert dd_score.score > 50
        assert any("追问" in d or "层次" in d for d in dd_score.details)
    
    def test_knowledge_breadth_score(self, scorer):
        """测试知识广度评分"""
        response = """
        从技术角度看，需要优化代码算法。
        从商业角度看，要关注用户增长。
        从设计角度看，界面体验很重要。
        """
        report = scorer.score(response)
        
        kb_score = report.dimension_scores["knowledge_breadth"]
        assert kb_score.score > 50
    
    def test_novelty_score(self, scorer):
        """测试新颖性评分"""
        response = """
        我的理解是，这个问题需要从不同角度分析。
        我认为关键在于创新思维。
        从我的经验来看，应该这样做。
        """
        report = scorer.score(response)
        
        novelty_score = report.dimension_scores["novelty"]
        assert novelty_score.score > 50
    
    def test_credibility_score(self, scorer):
        """测试可信度评分"""
        response = """
        根据官方文档，这个方法是正确的。
        我确定这个方案是可行的。
        """
        report = scorer.score(response)
        
        cred_score = report.dimension_scores["credibility"]
        assert cred_score.score > 50
        assert any("来源" in d for d in cred_score.details)
    
    def test_actionability_score(self, scorer):
        """测试可行动性评分"""
        response = """
        建议按以下步骤执行：
        1. 首先检查配置
        2. 然后运行测试
        3. 最后部署上线
        """
        report = scorer.score(response)
        
        action_score = report.dimension_scores["actionability"]
        assert action_score.score > 60
    
    def test_grade_determination(self, scorer):
        """测试等级判定"""
        high_quality_response = """
        根据官方文档和最佳实践，我确定这个问题的根本原因是数据库连接池配置不当。
        
        首先，建议检查连接池大小。从我的经验来看，应该设置为CPU核心数的2倍。
        其次，可以引入缓存层来优化性能。
        
        具体步骤：
        1. 修改配置文件
        2. 重启服务
        3. 监控性能指标
        
        底层逻辑是：连接池过小导致等待，过大会导致资源浪费。
        """
        report = scorer.score(high_quality_response)
        
        assert report.grade in ["A", "S", "B"]
    
    def test_suggestions(self, scorer):
        """测试改进建议"""
        response = "这是一个回答。"
        report = scorer.score(response)
        
        assert len(report.suggestions) >= 1
    
    def test_score_history(self, scorer):
        """测试评分历史"""
        scorer.score("回答1")
        scorer.score("回答2")
        scorer.score("回答3")
        
        stats = scorer.get_stats()
        assert stats["total"] == 3
        assert "average_score" in stats
        assert "grade_distribution" in stats
