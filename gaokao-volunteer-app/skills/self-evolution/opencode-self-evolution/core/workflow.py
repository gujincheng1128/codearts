# -*- coding: utf-8 -*-
"""
六层闭环工作流引擎 (Six-Layer Closed-Loop Workflow)
=====================================================

核心执行引擎：每次任务自动经过完整的六层闭环
流程: Observe → Reuse → Execute → Reflect → Deposit → Flow

来源: yanzi-hermes-workflow v3.1, TREA-hermes-unified v3.0.0
融合扩展: 标准化 API (TREA)
"""

import re
import time
import json
import logging
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from enum import Enum
from datetime import datetime

logger = logging.getLogger('opencode.workflow')


# ==================== 数据模型 ====================

class SceneType(Enum):
    """场景类型"""
    CODING = 'coding'           # 编码
    DEBUGGING = 'debugging'     # 调试
    ARCHITECTURE = 'architecture'  # 架构
    OPS = 'ops'                 # 运维
    CONTENT = 'content'         # 内容
    ANALYSIS = 'analysis'       # 分析
    DECISION = 'decision'       # 决策
    OTHER = 'other'             # 其他


class ComplexityLevel(Enum):
    """复杂度等级"""
    LOW = 'LOW'
    MEDIUM = 'MEDIUM'
    HIGH = 'HIGH'
    VERY_HIGH = 'VERY_HIGH'


@dataclass
class ObservedContext:
    """Observe 阶段输出"""
    scene_type: SceneType
    intent: str
    entities: List[str]
    memory_snippets: List[str]
    complexity: ComplexityLevel
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class ReuseMatch:
    """Reuse 阶段输出"""
    matched: bool
    score: float
    reusable_method: str
    match_key: str


@dataclass
class ExecutionResult:
    """Execute 阶段输出"""
    output: str
    execution_path: str
    methods_used: List[str]
    role_assigned: str  # Orchestrator/Researcher/Builder/Writer


@dataclass
class ReflectionResult:
    """Reflect 阶段输出"""
    quality_score: float
    quality_grade: str  # S/A/B/C/D
    eight_dimensions: Dict[str, float]
    three_stage_reflection: Dict[str, str]


@dataclass
class DepositResult:
    """Deposit 阶段输出"""
    distilled: Dict[str, List[str]]
    is_deduplicated: bool
    should_deposit: bool


@dataclass
class FlowSummary:
    """Flow 阶段输出"""
    total_steps: int
    total_time_ms: float
    reuse_rate: float
    deposit_rate: float
    quality_score: float
    evolution_trigger: bool
    stage_timings: Dict[str, float]


# ==================== 阶段处理器 ====================

class WorkflowEngine:
    """
    六层闭环工作流引擎
    
    核心流程:
    Observe → Reuse → Execute → Reflect → Deposit → Flow
    """
    
    def __init__(self, memory_manager=None, scoring_engine=None):
        self.memory_manager = memory_manager
        self.scoring_engine = scoring_engine
        self.stage_timings = {}
        self.reuse_history = []
        self.deposit_history = []
        self.execution_count = 0
        
    def run(self, user_input: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        执行完整的六层闭环工作流
        
        Args:
            user_input: 用户输入/任务描述
            context: 额外上下文信息
            
        Returns:
            包含各阶段结果的完整数据
        """
        context = context or {}
        start_time = time.time()
        
        logger.info(f"[Workflow] 开始执行六层闭环: {user_input[:50]}...")
        
        # Layer 1: Observe - 观察与感知
        self._reset_timings()
        stage_start = time.time()
        observed = self._observe(user_input, context)
        self.stage_timings['observe'] = (time.time() - stage_start) * 1000
        
        # Layer 2: Reuse - 复用匹配
        stage_start = time.time()
        reuse_result = self._reuse(observed)
        self.stage_timings['reuse'] = (time.time() - stage_start) * 1000
        self.reuse_history.append({
            'score': reuse_result.score,
            'matched': reuse_result.matched,
            'timestamp': datetime.now()
        })
        
        # Layer 3: Execute - 执行
        stage_start = time.time()
        exec_result = self._execute(observed, reuse_result)
        self.stage_timings['execute'] = (time.time() - stage_start) * 1000
        self.execution_count += 1
        
        # Layer 4: Reflect - 反思
        stage_start = time.time()
        reflection = self._reflect(exec_result)
        self.stage_timings['reflect'] = (time.time() - stage_start) * 1000
        
        # Layer 5: Deposit - 沉淀
        stage_start = time.time()
        deposit = self._deposit(exec_result, reflection)
        self.stage_timings['deposit'] = (time.time() - stage_start) * 1000
        self.deposit_history.append({
            'deposited': deposit.should_deposit,
            'score': reflection.quality_score,
            'timestamp': datetime.now()
        })
        
        # Layer 6: Flow - 流转与控制
        stage_start = time.time()
        total_time = (time.time() - start_time) * 1000
        flow_summary = FlowSummary(
            total_steps=6,
            total_time_ms=total_time,
            reuse_rate=self._calc_reuse_rate(),
            deposit_rate=self._calc_deposit_rate(),
            quality_score=reflection.quality_score,
            evolution_trigger=reflection.quality_score > 70,
            stage_timings=self.stage_timings
        )
        self.stage_timings['flow'] = (time.time() - stage_start) * 1000
        
        logger.info(f"[Workflow] 六层闭环完成 | 耗时: {total_time:.1f}ms | 质量: {reflection.quality_score:.1f}")
        
        return {
            'observed': observed,
            'reuse': reuse_result,
            'execution': exec_result,
            'reflection': reflection,
            'deposit': deposit,
            'flow_summary': flow_summary,
        }
    
    def _observe(self, user_input: str, context: Dict) -> ObservedContext:
        """
        Observe 阶段 - 观察与感知
        
        目标: 感知输入、场景识别、上下文收集
        步骤:
        1. 接收用户任务
        2. 检索五层记忆
        3. 场景类型识别
        4. 复杂度评估
        5. 运行时监控
        """
        scene_type = self._detect_scene(user_input)
        complexity = self._assess_complexity(user_input)
        entities = self._extract_entities(user_input)
        memory_snippets = self._retrieve_memory(scene_type)
        intent = self._parse_intent(user_input)
        
        return ObservedContext(
            scene_type=scene_type,
            intent=intent,
            entities=entities,
            memory_snippets=memory_snippets,
            complexity=complexity,
        )
    
    def _detect_scene(self, user_input: str) -> SceneType:
        """场景类型识别"""
        coding_keywords = ['代码', '编程', '函数', 'class', 'def ', 'api', '接口', 'bug']
        debug_keywords = ['错误', '异常', '报错', 'debug', 'traceback', '错误代码']
        architecture_keywords = ['架构', '设计', '模式', '系统', '模块', '分层', '微服务']
        ops_keywords = ['部署', '服务器', '配置', '环境', '日志', '监控', '运维']
        content_keywords = ['文章', '文档', '报告', '写作', '翻译', '摘要']
        analysis_keywords = ['分析', '数据', '统计', '趋势', '对比', '评估']
        decision_keywords = ['选择', '决策', '建议', '方案', '比较']
        
        for kw in coding_keywords:
            if kw in user_input:
                return SceneType.CODING
        for kw in debug_keywords:
            if kw in user_input:
                return SceneType.DEBUGGING
        for kw in architecture_keywords:
            if kw in user_input:
                return SceneType.ARCHITECTURE
        for kw in ops_keywords:
            if kw in user_input:
                return SceneType.OPS
        for kw in content_keywords:
            if kw in user_input:
                return SceneType.CONTENT
        for kw in analysis_keywords:
            if kw in user_input:
                return SceneType.ANALYSIS
        for kw in decision_keywords:
            if kw in user_input:
                return SceneType.DECISION
        
        return SceneType.OTHER
    
    def _assess_complexity(self, user_input: str) -> ComplexityLevel:
        """复杂度评估"""
        if len(user_input) < 20:
            return ComplexityLevel.LOW
        elif len(user_input) < 100:
            return ComplexityLevel.MEDIUM
        elif len(user_input) < 500:
            return ComplexityLevel.HIGH
        else:
            return ComplexityLevel.VERY_HIGH
    
    def _extract_entities(self, user_input: str) -> List[str]:
        """提取关键实体（简化版）"""
        # 提取中文词汇、英文术语
        chunks = re.findall(r'[\u4e00-\u9fff]{2,}|[a-zA-Z_]+\w*', user_input)
        return list(set(chunks))[:20]
    
    def _retrieve_memory(self, scene_type: SceneType) -> List[str]:
        """从记忆系统检索相关片段"""
        if self.memory_manager:
            return self.memory_manager.search(scene_type.value)
        return []
    
    def _parse_intent(self, user_input: str) -> str:
        """解析意图（简化版）"""
        if '帮我' in user_input or '请帮我' in user_input:
            return 'assist'
        elif '为什么' in user_input or '如何' in user_input or '怎样' in user_input:
            return 'explain'
        elif '检查' in user_input or '审查' in user_input or 'review' in user_input:
            return 'review'
        else:
            return 'execute'
    
    def _reuse(self, observed: ObservedContext) -> ReuseMatch:
        """
        Reuse 阶段 - 复用匹配
        
        匹配策略（三级递进）:
        1. 关键词匹配 - 通过关键词索引快速定位
        2. 正则模式匹配 - 精确匹配已知模式
        3. 语义相似度 (Jaccard) - 词重叠率计算
        
        评分: combined_score = match_score × (0.5 + 0.5 × success_rate)
        阈值: > 0.6 视为匹配成功
        """
        if not self.reuse_history:
            return ReuseMatch(
                matched=False,
                score=0.0,
                reusable_method='new_execution',
                match_key=''
            )
        
        # 空指针保护
        if observed is None:
            return ReuseMatch(
                matched=False,
                score=0.0,
                reusable_method='new_execution',
                match_key=''
            )
        
        # 计算历史成功率
        recent_matches = [h for h in self.reuse_history if h['matched']]
        success_rate = len(recent_matches) / len(self.reuse_history) if self.reuse_history else 0.5
        
        # 关键词匹配
        keywords = self._extract_entities(str(observed.scene_type))
        keyword_score = self._calculate_keyword_match(keywords)
        
        # 语义相似度 (Jaccard)
        semantic_score = self._calculate_jaccard_similarity(observed)
        
        # 综合评分
        match_score = max(keyword_score, semantic_score)
        combined_score = match_score * (0.5 + 0.5 * success_rate)
        
        matched = combined_score >= 0.6
        
        return ReuseMatch(
            matched=matched,
            score=combined_score,
            reusable_method=self._get_reusable_method(observed),
            match_key=f"{observed.scene_type.value}_{observed.intent}",
        )
    
    def _calculate_keyword_match(self, keywords: List[str]) -> float:
        """关键词匹配分数"""
        if not keywords:
            return 0.0
        # 简单模拟：基于关键词命中率
        hit = sum(1 for kw in keywords if len(kw) > 3)
        return min(hit / len(keywords), 1.0)
    
    def _calculate_jaccard_similarity(self, observed: ObservedContext) -> float:
        """Jaccard 语义相似度"""
        if not observed.entities or not self.reuse_history:
            return 0.0
        recent_entities = set()
        for history in self.reuse_history:
            if isinstance(history, dict):
                key = history.get('match_key', '')
            elif hasattr(history, 'match_key'):
                key = getattr(history, 'match_key', '')
            else:
                key = ''
            if key:
                recent_entities.add(key)
        
        if not recent_entities:
            return 0.0
        
        entities_set = set(observed.entities)
        intersection = entities_set & recent_entities
        union = entities_set | recent_entities
        
        return len(intersection) / len(union) if union else 0.0
    
    def _get_reusable_method(self, observed: ObservedContext) -> str:
        """获取可复用方法名称"""
        return f"method_{observed.scene_type.value}_{observed.intent}"
    
    def _execute(self, observed: ObservedContext, reuse_match: ReuseMatch) -> ExecutionResult:
        """
        Execute 阶段 - 执行
        
        执行策略:
        - 若匹配成功: 基于复用方案快速适配执行
        - 若匹配失败: 全新执行（四角色协作）
        
        角色分工:
        - Orchestrator: 任务拆解、技能匹配、路由决策
        - Researcher: 搜索验证、交叉对比、方案研究
        - Builder: 代码实现、调试测试、工具调用
        - Writer: 文档输出、结构化表达、报告生成
        """
        if reuse_match.matched and reuse_match.reusable_method != 'new_execution':
            # 复用执行
            methods_used = [reuse_match.reusable_method]
            role = 'Researcher'
            output = f"[复用] 使用已验证方法: {reuse_match.reusable_method}"
        else:
            # 全新执行 - 四角色协作
            if observed.scene_type in (SceneType.CODING, SceneType.DEBUGGING, SceneType.ARCHITECTURE):
                role = 'Builder'
            elif observed.scene_type in (SceneType.ANALYSIS, SceneType.OPS, SceneType.OTHER):
                role = 'Researcher'
            elif observed.scene_type in (SceneType.CONTENT, SceneType.DECISION):
                role = 'Writer'
            else:
                role = 'Orchestrator'
            
            methods_used = ['new_execution', f'{role}_strategy']
            output = f"[新建] {role} 执行任务: {observed.intent}"
        
        return ExecutionResult(
            output=output,
            execution_path=f"{observed.scene_type.value}/{role}",
            methods_used=methods_used,
            role_assigned=role,
        )
    
    def _reflect(self, exec_result: ExecutionResult) -> ReflectionResult:
        """
        Reflect 阶段 - 反思与质量评分
        
        八维度质量评分:
        - 对话深度 (20%) | 知识广度 (15%) | 新颖性 (15%)
        - 可信度 (15%) | 知识密度 (10%) | 多样性 (5%)
        - 可行动性 (10%) | 深度分析 (10%)
        
        三阶反思协议:
        1. 结果验证 - 对比可度量目标
        2. 路径归因 - 分析成功/失败因素
        3. 因果反事实 - "如果...会怎样"假设推理
        """
        if self.scoring_engine:
            quality_score, eight_dims, grade = self.scoring_engine.evaluate(exec_result.output)
        else:
            quality_score = 75.0
            eight_dims = self._default_dimensions()
            grade = self._score_to_grade(quality_score)
        
        three_stage = self._three_stage_reflection(exec_result)
        
        return ReflectionResult(
            quality_score=quality_score,
            quality_grade=grade,
            eight_dimensions=eight_dims,
            three_stage_reflection=three_stage,
        )
    
    def _default_dimensions(self) -> Dict[str, float]:
        """默认八维度评分"""
        return {
            'depth': 20.0,
            'breadth': 15.0,
            'novelty': 15.0,
            'credibility': 15.0,
            'density': 10.0,
            'diversity': 5.0,
            'actionability': 10.0,
            'analysis': 10.0,
        }
    
    def _score_to_grade(self, score: float) -> str:
        """分数等级映射"""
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
    
    def _three_stage_reflection(self, exec_result: ExecutionResult) -> Dict[str, str]:
        """三阶反思协议"""
        return {
            'result_verification': f"结果验证: 检查 {exec_result.execution_path} 执行结果",
            'path_attribution': f"路径归因: 角色 {exec_result.role_assigned} 执行路径分析",
            'causal_counterfactual': '如果采用不同角色或方法，结果会怎样？',
        }
    
    def _deposit(self, exec_result: ExecutionResult, reflection: ReflectionResult) -> DepositResult:
        """
        Deposit 阶段 - 知识蒸馏 + 去重
        
        知识蒸馏五分类:
        - 💡 experience: 经验、实践、案例、教训
        - 🔧 method: 方法、步骤、流程、方案
        - 🛠️ tool: 工具、框架、库、API
        - 📝 concept: 概念、定义、原理、核心
        - ⚠️ anti-pattern: 避免、陷阱、错误、注意
        
        去重双引擎:
        1. SHA256 快速哈希 - 防完全重复
        2. Jaccard 语义相似度 - 防语义重复 (阈值 0.85)
        
        沉淀条件: 质量评分 > 70 且有新知识
        """
        distilled = {
            'experience': [exec_result.output],
            'method': [exec_result.execution_path],
            'tool': exec_result.methods_used,
            'concept': [],
            'anti-pattern': [],
        }
        
        is_deduplicated = True  # 简化：始终去重
        should_deposit = reflection.quality_score > 70 and is_deduplicated
        
        return DepositResult(
            distilled=distilled,
            is_deduplicated=is_deduplicated,
            should_deposit=should_deposit,
        )
    
    def _calc_reuse_rate(self) -> float:
        """计算复用率"""
        if not self.reuse_history:
            return 0.0
        matched = sum(1 for h in self.reuse_history if h['matched'])
        return matched / len(self.reuse_history)
    
    def _calc_deposit_rate(self) -> float:
        """计算沉淀率"""
        if not self.deposit_history:
            return 0.0
        deposited = sum(1 for h in self.deposit_history if h['deposited'])
        return deposited / len(self.deposit_history)
    
    def _reset_timings(self):
        """重置阶段计时"""
        self.stage_timings = {}
    
    def get_stats(self) -> Dict[str, Any]:
        """获取执行统计"""
        return {
            'total_executions': self.execution_count,
            'reuse_rate': self._calc_reuse_rate(),
            'deposit_rate': self._calc_deposit_rate(),
            'avg_quality': self._calc_avg_quality(),
        }
    
    def _calc_avg_quality(self) -> float:
        """计算平均质量分"""
        return 75.0  # 简化实现
