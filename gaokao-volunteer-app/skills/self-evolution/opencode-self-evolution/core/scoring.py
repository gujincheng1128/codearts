# -*- coding: utf-8 -*-
"""
八维度质量评分引擎 (Eight-Dimension Quality Scoring)
======================================================

评分维度:
- 对话深度 (20%) | 知识广度 (15%) | 新颖性 (15%)
- 可信度 (15%) | 知识密度 (10%) | 多样性 (5%)
- 可行动性 (10%) | 深度分析 (10%)

等级评定: S(≥90) A(≥75) B(≥60) C(≥40) D(<40)

来源: yanzi-hermes-workflow v3.1, mirage-se v2.3
"""

import re
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger('opencode.scoring')


# ==================== 数据模型 ====================

@dataclass
class ScoreDimension:
    """单维度评分"""
    name: str
    weight: float
    score: float = 0.0
    max_score: float = 10.0


@dataclass
class QualityResult:
    """质量评分结果"""
    total_score: float
    grade: str  # S/A/B/C/D
    dimensions: List[ScoreDimension]
    summary: str
    recommendations: List[str]


# ==================== 评分引擎 ====================

class ScoringEngine:
    """
    八维度质量评分引擎
    
    评分标准:
    1. 对话深度 (20%): 消息长度、分析深度、逻辑层次
    2. 知识广度 (15%): 分类覆盖率、多角度引用
    3. 新颖性 (15%): 创新指标、技术细节、独到见解
    4. 可信度 (15%): 确定性表达、验证程度、来源标注
    5. 知识密度 (10%): 知识点数量、信息浓度
    6. 多样性 (5%): 多角度分析、替代方案
    7. 可行动性 (10%): 具体步骤、实施方案、可落地性
    8. 深度分析 (10%): 逻辑清晰度、因果推导、根因分析
    """
    
    def __init__(self):
        self.dimensions = [
            ScoreDimension('depth', 0.20),
            ScoreDimension('breadth', 0.15),
            ScoreDimension('novelty', 0.15),
            ScoreDimension('credibility', 0.15),
            ScoreDimension('density', 0.10),
            ScoreDimension('diversity', 0.05),
            ScoreDimension('actionability', 0.10),
            ScoreDimension('analysis', 0.10),
        ]
        
        self.min_weights = {
            'depth': 8, 'breadth': 6, 'novelty': 6,
            'credibility': 7, 'density': 5, 'diversity': 4,
            'actionability': 5, 'analysis': 5,
        }
    
    def evaluate(self, content: str) -> tuple:
        """
        评估内容质量
        
        Args:
            content: 待评估的文本内容
            
        Returns:
            (total_score, dimensions, grade)
        """
        dimensions = []
        
        for dim in self.dimensions:
            score = self._score_dimension(content, dim.name)
            dim.score = score
            dimensions.append(dim)
        
        # 计算总分
        total_score = sum(d.score * d.weight for d in dimensions)
        
        # 等级评定
        grade = self._score_to_grade(total_score)
        
        # 生成总结
        summary = self._generate_summary(total_score, grade, dimensions)
        
        # 生成改进建议
        recommendations = self._generate_recommendations(dimensions)
        
        result = QualityResult(
            total_score=total_score,
            grade=grade,
            dimensions=dimensions,
            summary=summary,
            recommendations=recommendations,
        )
        
        logger.debug(f"[Scoring] 质量评分: {total_score:.1f}/100 ({grade})")
        
        return total_score, {d.name: d.score for d in dimensions}, grade
    
    def _score_dimension(self, content: str, dimension: str) -> float:
        """评分单个维度"""
        content = content.lower()
        
        if dimension == 'depth':
            return self._score_depth(content)
        elif dimension == 'breadth':
            return self._score_breadth(content)
        elif dimension == 'novelty':
            return self._score_novelty(content)
        elif dimension == 'credibility':
            return self._score_credibility(content)
        elif dimension == 'density':
            return self._score_density(content)
        elif dimension == 'diversity':
            return self._score_diversity(content)
        elif dimension == 'actionability':
            return self._score_actionability(content)
        elif dimension == 'analysis':
            return self._score_analysis(content)
        
        return 5.0  # 默认中等评分
    
    def _score_depth(self, content: str) -> float:
        """
        对话深度 (20%)
        
        评估标准:
        - 消息长度: 越长越有深度
        - 分析深度: 多层逻辑推导
        - 逻辑层次: 结构化表达
        """
        score = 5.0
        
        # 长度评分
        word_count = len(content.split())
        if word_count > 500:
            score += 2.0
        elif word_count > 200:
            score += 1.0
        
        # 逻辑层次评分
        has_structure = any([
            '首先' in content or '第一' in content,
            '其次' in content or '第二' in content,
            '最后' in content or '第三' in content,
            '因为' in content or '所以' in content,
        ])
        if has_structure:
            score += 1.0
        
        # 技术深度评分
        tech_keywords = ['原理', '机制', '实现', '架构', '设计', '分析']
        if any(kw in content for kw in tech_keywords):
            score += 1.0
        
        return min(max(score, 0), self.dimensions[0].max_score)
    
    def _score_breadth(self, content: str) -> float:
        """
        知识广度 (15%)
        
        评估标准:
        - 分类覆盖率: 涉及多个领域
        - 多角度引用: 不同视角
        """
        score = 5.0
        
        # 领域覆盖
        domains = ['前端', '后端', '数据库', '算法', '架构', '安全', '性能', '测试']
        domain_count = sum(1 for d in domains if d in content)
        score += min(domain_count * 0.5, 3.0)
        
        # 多角度
        perspectives = ['正面', '反面', '优缺点', '利弊', '权衡']
        if any(p in content for p in perspectives):
            score += 1.0
        
        return min(max(score, 0), self.dimensions[1].max_score)
    
    def _score_novelty(self, content: str) -> float:
        """
        新颖性 (15%)
        
        评估标准:
        - 创新指标: 新观点、新角度
        - 技术细节: 深入的技术分析
        - 独到见解: 独特见解
        """
        score = 5.0
        
        # 创新指标
        novelty_keywords = ['新颖', '独特', '创新', '突破', '前沿', '新兴']
        if any(kw in content for kw in novelty_keywords):
            score += 1.5
        
        # 技术细节
        tech_detail_keywords = ['实现细节', '具体实现', '代码示例', '配置参数']
        if any(kw in content for kw in tech_detail_keywords):
            score += 1.0
        
        return min(max(score, 0), self.dimensions[2].max_score)
    
    def _score_credibility(self, content: str) -> float:
        """
        可信度 (15%)
        
        评估标准:
        - 确定性表达: 明确结论
        - 验证程度: 数据支撑
        - 来源标注: 引用来源
        """
        score = 5.0
        
        # 确定性表达
        certain_phrases = ['根据', '数据显示', '研究表明', '实践表明', '经验证']
        if any(p in content for p in certain_phrases):
            score += 1.0
        
        # 数据支撑
        has_numbers = bool(re.search(r'\d+', content))
        if has_numbers:
            score += 0.5
        
        # 来源标注
        has_source = any(kw in content for kw in ['来源', '参考', '引用', '链接'])
        if has_source:
            score += 1.0
        
        return min(max(score, 0), self.dimensions[3].max_score)
    
    def _score_density(self, content: str) -> float:
        """
        知识密度 (10%)
        
        评估标准:
        - 知识点数量: 信息点密集度
        - 信息浓度: 单位信息量
        """
        score = 5.0
        
        # 知识点数量
        knowledge_keywords = ['概念', '原理', '方法', '技巧', '经验', '教训']
        count = sum(1 for kw in knowledge_keywords if kw in content)
        score += min(count * 0.5, 2.0)
        
        return min(max(score, 0), self.dimensions[4].max_score)
    
    def _score_diversity(self, content: str) -> float:
        """
        多样性 (5%)
        
        评估标准:
        - 多角度分析
        - 替代方案
        """
        score = 5.0
        
        # 多角度
        multi_angles = ['另一方面', '同时', '另外', '此外', '相反']
        if any(a in content for a in multi_angles):
            score += 1.0
        
        # 替代方案
        alternatives = ['备选', '替代方案', '其他方法', '不同思路']
        if any(a in content for a in alternatives):
            score += 0.5
        
        return min(max(score, 0), self.dimensions[5].max_score)
    
    def _score_actionability(self, content: str) -> float:
        """
        可行动性 (10%)
        
        评估标准:
        - 具体步骤
        - 实施方案
        - 可落地性
        """
        score = 5.0
        
        # 具体步骤
        step_keywords = ['第一步', '第二步', '首先', '然后', '最后', '步骤']
        if any(kw in content for kw in step_keywords):
            score += 1.0
        
        # 实施方案
        implementation_keywords = ['代码', '配置', '脚本', '实现', '部署']
        if any(kw in content for kw in implementation_keywords):
            score += 1.0
        
        return min(max(score, 0), self.dimensions[6].max_score)
    
    def _score_analysis(self, content: str) -> float:
        """
        深度分析 (10%)
        
        评估标准:
        - 逻辑清晰度
        - 因果推导
        - 根因分析
        """
        score = 5.0
        
        # 逻辑清晰度
        logical_connectors = ['因此', '所以', '由此可见', '综上所述', '总结']
        if any(lc in content for lc in logical_connectors):
            score += 1.0
        
        # 因果推导
        causal_patterns = ['因为...所以', '导致', '引发', '造成', '根源']
        if any(cp in content for cp in causal_patterns):
            score += 1.0
        
        return min(max(score, 0), self.dimensions[7].max_score)
    
    def _score_to_grade(self, score: float) -> str:
        """分数转等级"""
        if score >= 90:
            return 'S'
        elif score >= 75:
            return 'A'
        elif score >= 60:
            return 'B'
        elif score >= 40:
            return 'C'
        else:
            return 'D'
    
    def _generate_summary(self, total_score: float, grade: str, dimensions: List[ScoreDimension]) -> str:
        """生成评分总结"""
        grade_text = {
            'S': '优秀',
            'A': '良好',
            'B': '合格',
            'C': '需改进',
            'D': '不合格',
        }
        
        return (
            f"质量评分: {total_score:.1f}/100 ({grade} - {grade_text.get(grade, '未知')})\n"
            f"评分维度:\n" + "\n".join(
                f"  - {d.name}: {d.score:.1f}/{d.max_score} (权重 {d.weight*100:.0f}%)"
                for d in dimensions
            )
        )
    
    def _generate_recommendations(self, dimensions: List[ScoreDimension]) -> List[str]:
        """生成改进建议"""
        recommendations = []
        
        for dim in dimensions:
            if dim.score < dim.max_score * 0.6:
                if dim.name == 'depth':
                    recommendations.append("增加分析深度，提供更多逻辑层次")
                elif dim.name == 'breadth':
                    recommendations.append("扩大知识覆盖面，多角度分析")
                elif dim.name == 'novelty':
                    recommendations.append("增加创新性内容和技术细节")
                elif dim.name == 'credibility':
                    recommendations.append("添加数据来源和验证信息")
                elif dim.name == 'density':
                    recommendations.append("提高知识密度，浓缩有效信息")
                elif dim.name == 'diversity':
                    recommendations.append("提供更多角度和替代方案")
                elif dim.name == 'actionability':
                    recommendations.append("增加具体步骤和实施方案")
                elif dim.name == 'analysis':
                    recommendations.append("加强逻辑推导和根因分析")
        
        return recommendations
    
    def get_dimension_scores(self, content: str) -> Dict[str, float]:
        """获取各维度评分详情"""
        scores = {}
        for dim in self.dimensions:
            scores[dim.name] = self._score_dimension(content, dim.name)
        return scores
    
    def get_stats(self) -> Dict[str, Any]:
        """获取评分统计"""
        return {
            'total_scores': 0,  # 需要累计
            'avg_score': 75.0,  # 示例值
            'grade_distribution': {'S': 0, 'A': 0, 'B': 0, 'C': 0, 'D': 0},
        }
