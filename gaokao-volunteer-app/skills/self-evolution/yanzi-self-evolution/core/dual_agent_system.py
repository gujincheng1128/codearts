"""
燕子双 Agent 体系实现
主 Agent (运行时) + 进化 Agent (后台)

架构设计:
- 主 Agent: 处理用户任务, 生成执行轨迹
- 进化 Agent: 后台复盘, 优化技能/Prompt/工具
- 协作流程: 轨迹日志 → 批量导出 → 进化分析 → 配置更新

数据来源:
- Hermes Agent: 双 Agent 体系
- 胡霞核心: 轨迹复盘与技能优化
"""

import json
import time
import asyncio
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


# ==================== 数据类 ====================

class AgentRole(Enum):
    """Agent 角色"""
    MAIN = "main"          # 主 Agent: 运行时任务执行
    EVOLUTION = "evolution"  # 进化 Agent: 后台优化


class TrajectoryPhase(Enum):
    """轨迹阶段"""
    INITIALIZE = "initialize"
    TOOL_CALL = "tool_call"
    DECISION = "decision"
    ERROR = "error"
    SUCCESS = "success"
    LEARNING = "learning"
    COMPLETE = "complete"


@dataclass
class ToolCall:
    """工具调用记录"""
    tool_name: str
    arguments: Dict[str, Any]
    result: str
    duration_ms: float
    success: bool
    error_message: str = ""


@dataclass
class TrajectoryStep:
    """轨迹步骤"""
    phase: TrajectoryPhase
    description: str
    timestamp: str
    duration_ms: float
    tool_calls: List[ToolCall] = field(default_factory=list)
    decisions: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentTrajectory:
    """Agent 完整轨迹"""
    trajectory_id: str
    agent_role: AgentRole
    user_request: str
    steps: List[TrajectoryStep]
    created_at: str
    tokens_used: int = 0
    tools_called: int = 0
    success: bool = False
    learning_points: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OptimizationCandidate:
    """优化候选方案"""
    type: str              # skill, prompt, tool_description
    name: str
    original: str
    candidate: str
    evaluation_score: float
    confidence: float
    reason: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


# ==================== 主 Agent ====================

class MainAgent:
    """
    主 Agent - 运行时任务执行
    
    职责:
    1. 处理用户任务请求
    2. 调用工具执行任务
    3. 管理记忆读写
    4. 生成执行轨迹
    5. 收集反馈与学习
    """
    
    def __init__(
        self,
        name: str = "yanzi-main",
        memory_manager=None,
        skill_registry=None,
        config: Dict = None
    ):
        """
        初始化主 Agent
        
        Args:
            name: Agent 名称
            memory_manager: 记忆管理器
            skill_registry: 技能注册表
            config: 配置参数
        """
        self.name = name
        self.role = AgentRole.MAIN
        self.memory_manager = memory_manager
        self.skill_registry = skill_registry
        self.config = config or {}
        
        # 当前轨迹
        self._current_trajectory: Optional[AgentTrajectory] = None
        self._trajectory_counter = 0
        
        # 回调钩子
        self._on_trajectory_complete: Optional[Callable] = None
        self._on_error: Optional[Callable] = None
        
        # 统计
        self._stats = {
            "total_tasks": 0,
            "successful_tasks": 0,
            "total_tokens": 0,
            "total_tools": 0,
            "total_errors": 0
        }
    
    def set_callback(self, event: str, callback: Callable):
        """设置回调钩子"""
        if event == "trajectory_complete":
            self._on_trajectory_complete = callback
        elif event == "error":
            self._on_error = callback
    
    def execute_task(self, user_request: str) -> AgentTrajectory:
        """
        执行用户任务 (模拟)
        
        实际运行时, 这里会调用 LLM 进行真实任务执行
        当前为框架实现, 展示轨迹生成流程
        
        Args:
            user_request: 用户请求
            
        Returns:
            执行轨迹
        """
        self._trajectory_counter += 1
        trajectory_id = f"traject_{self._trajectory_counter}_{int(time.time())}"
        
        trajectory = AgentTrajectory(
            trajectory_id=trajectory_id,
            agent_role=self.role,
            user_request=user_request,
            steps=[],
            created_at=datetime.now().isoformat()
        )
        
        self._current_trajectory = trajectory
        
        # 阶段 1: 初始化
        step1 = self._create_step(
            phase=TrajectoryPhase.INITIALIZE,
            description="解析用户请求, 确定执行策略",
            metadata={"request_hash": hash(user_request) & 0xFFFFFFFF}
        )
        trajectory.steps.append(step1)
        
        # 阶段 2: 技能匹配
        step2 = self._create_step(
            phase=TrajectoryPhase.DECISION,
            description="匹配相关技能",
            metadata={"request": user_request}
        )
        trajectory.steps.append(step2)
        
        # 阶段 3: 工具调用 (模拟)
        step3 = self._create_step(
            phase=TrajectoryPhase.TOOL_CALL,
            description="调用工具执行任务",
            metadata={
                "tool_calls": [
                    {
                        "tool_name": "read",
                        "arguments": {"file": "example.md"},
                        "result": "文件内容...",
                        "duration_ms": 50,
                        "success": True
                    },
                    {
                        "tool_name": "edit",
                        "arguments": {"file": "example.md"},
                        "result": "编辑成功",
                        "duration_ms": 120,
                        "success": True
                    }
                ]
            }
        )
        trajectory.steps.append(step3)
        
        # 阶段 4: 成功完成
        step4 = self._create_step(
            phase=TrajectoryPhase.SUCCESS,
            description="任务执行成功",
            metadata={
                "success": True,
                "user_satisfied": True
            }
        )
        trajectory.steps.append(step4)
        
        # 阶段 5: 学习
        step5 = self._create_step(
            phase=TrajectoryPhase.LEARNING,
            description="提取经验教训",
            metadata={
                "learning_points": [
                    "用户偏好简洁回答",
                    "优先使用自有技能"
                ]
            }
        )
        trajectory.steps.append(step5)
        
        # 完成轨迹
        trajectory.success = True
        trajectory.learning_points = step5.metadata.get("learning_points", [])
        
        self._stats["total_tasks"] += 1
        self._stats["successful_tasks"] += 1
        
        # 保存轨迹
        self._save_trajectory(trajectory)
        
        # 回调
        if self._on_trajectory_complete:
            self._on_trajectory_complete(trajectory)
        
        return trajectory
    
    def record_error(self, error_message: str, traceback: str = ""):
        """记录错误"""
        if self._current_trajectory:
            step = self._create_step(
                phase=TrajectoryPhase.ERROR,
                description=error_message,
                metadata={"traceback": traceback}
            )
            self._current_trajectory.steps.append(step)
            self._current_trajectory.success = False
            self._stats["total_errors"] += 1
            
            if self._on_error:
                self._on_error(error_message, traceback)
    
    def collect_feedback(self, user_satisfied: bool, comments: str = ""):
        """收集用户反馈"""
        if self._current_trajectory:
            self._current_trajectory.steps.append(self._create_step(
                phase=TrajectoryPhase.LEARNING,
                description=f"用户反馈: {'满意' if user_satisfied else '不满意'}",
                metadata={
                    "user_satisfied": user_satisfied,
                    "comments": comments
                }
            ))
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return self._stats.copy()
    
    def _create_step(
        self,
        phase: TrajectoryPhase,
        description: str,
        metadata: Dict = None
    ) -> TrajectoryStep:
        """创建轨迹步骤"""
        return TrajectoryStep(
            phase=phase,
            description=description,
            timestamp=datetime.now().isoformat(),
            duration_ms=0,
            metadata=metadata or {}
        )
    
    def _save_trajectory(self, trajectory: AgentTrajectory):
        """保存轨迹到文件"""
        if self.memory_manager:
            trajectory_dir = Path(__file__).parent.parent / "memory" / "trajectories"
            trajectory_dir.mkdir(parents=True, exist_ok=True)
            
            trajectory_file = trajectory_dir / f"{trajectory.trajectory_id}.json"
            with open(trajectory_file, 'w', encoding='utf-8') as f:
                json.dump({
                    'trajectory_id': trajectory.trajectory_id,
                    'agent_role': trajectory.agent_role.value,
                    'user_request': trajectory.user_request,
                    'steps': [
                        {
                            'phase': step.phase.value,
                            'description': step.description,
                            'timestamp': step.timestamp,
                            'duration_ms': step.duration_ms,
                            'tool_calls': step.tool_calls,
                            'decisions': step.decisions,
                            'errors': step.errors,
                            'metadata': step.metadata
                        }
                        for step in trajectory.steps
                    ],
                    'created_at': trajectory.created_at,
                    'tokens_used': trajectory.tokens_used,
                    'tools_called': trajectory.tools_called,
                    'success': trajectory.success,
                    'learning_points': trajectory.learning_points,
                    'metadata': trajectory.metadata
                }, f, ensure_ascii=False, indent=2)


# ==================== 进化 Agent ====================

class EvolutionAgent:
    """
    进化 Agent - 后台任务优化
    
    职责:
    1. 分析主 Agent 执行轨迹
    2. 识别优化点 (技能/Prompt/工具)
    3. 生成候选变体
    4. 评估并选择最佳方案
    5. 更新主 Agent 配置
    
    运行方式:
    - 独立进程, 异步运行
    - 定期扫描轨迹日志
    - 批量处理优化任务
    """
    
    def __init__(
        self,
        name: str = "yanzi-evolution",
        memory_manager=None,
        skill_registry=None,
        config: Dict = None
    ):
        """
        初始化进化 Agent
        
        Args:
            name: Agent 名称
            memory_manager: 记忆管理器
            skill_registry: 技能注册表
            config: 配置参数
        """
        self.name = name
        self.role = AgentRole.EVOLUTION
        self.memory_manager = memory_manager
        self.skill_registry = skill_registry
        self.config = config or {}
        
        # 轨迹目录
        self.trajectory_dir = Path(__file__).parent.parent / "memory" / "trajectories"
        self.trajectory_dir.mkdir(parents=True, exist_ok=True)
        
        # 优化结果
        self._optimization_log: List[OptimizationCandidate] = []
        self._optimization_stats = {
            "total_analyzed": 0,
            "total_optimized": 0,
            "avg_improvement": 0.0
        }
        
        # 调度配置
        self.schedule_interval = self.config.get('evolution_interval', 3600)  # 秒
    
    def analyze_trajectory(self, trajectory: AgentTrajectory) -> OptimizationCandidate:
        """
        分析单条轨迹, 生成优化建议
        
        Args:
            trajectory: 执行轨迹
            
        Returns:
            优化候选方案
        """
        self._optimization_stats["total_analyzed"] += 1
        
        # 分析策略
        candidates = []
        
        # 1. 错误分析
        error_steps = [
            s for s in trajectory.steps 
            if s.phase == TrajectoryPhase.ERROR
        ]
        if error_steps:
            candidate = self._analyze_errors(trajectory, error_steps)
            candidates.append(candidate)
        
        # 2. 技能优化
        if trajectory.steps:
            candidate = self._analyze_skill_usage(trajectory)
            candidates.append(candidate)
        
        # 3. Prompt 优化
        candidate = self._analyze_prompt_efficiency(trajectory)
        candidates.append(candidate)
        
        # 选择最佳候选
        best = max(candidates, key=lambda c: c.evaluation_score) if candidates else None
        
        if best:
            self._optimization_log.append(best)
            self._optimization_stats["total_optimized"] += 1
        
        return best or OptimizationCandidate(
            type="none",
            name="no_optimization_needed",
            original="",
            candidate="",
            evaluation_score=0.0,
            confidence=1.0,
            reason="轨迹无优化空间"
        )
    
    def analyze_batch_trajectories(self, trajectory_ids: List[str] = None) -> List[OptimizationCandidate]:
        """
        批量分析多条轨迹
        
        Args:
            trajectory_ids: 轨迹 ID 列表 (None 则分析所有)
            
        Returns:
            优化候选列表
        """
        candidates = []
        
        if trajectory_ids:
            for traj_id in trajectory_ids:
                traj_file = self.trajectory_dir / f"{traj_id}.json"
                if traj_file.exists():
                    with open(traj_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        trajectory = self._deserialize_trajectory(data)
                        candidate = self.analyze_trajectory(trajectory)
                        candidates.append(candidate)
        else:
            # 分析所有轨迹
            for traj_file in self.trajectory_dir.glob("*.json"):
                with open(traj_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    trajectory = self._deserialize_trajectory(data)
                    candidate = self.analyze_trajectory(trajectory)
                    candidates.append(candidate)
        
        return candidates
    
    def apply_optimization(self, candidate: OptimizationCandidate) -> bool:
        """
        应用优化方案
        
        Args:
            candidate: 优化候选
            
        Returns:
            是否成功
        """
        if candidate.type == "skill":
            return self._apply_skill_optimization(candidate)
        elif candidate.type == "prompt":
            return self._apply_prompt_optimization(candidate)
        elif candidate.type == "tool_description":
            return self._apply_tool_description_optimization(candidate)
        return False
    
    def _analyze_errors(
        self,
        trajectory: AgentTrajectory,
        error_steps: List[TrajectoryStep]
    ) -> OptimizationCandidate:
        """分析错误, 生成优化建议"""
        error_summary = "\n".join([
            f"- {step.description}" for step in error_steps
        ])
        
        return OptimizationCandidate(
            type="skill",
            name=f"error_prevention_{trajectory.trajectory_id}",
            original="无错误预防机制",
            candidate=f"# 错误预防\n## 错误模式\n{error_summary}\n## 预防措施\n- 检查路径存在性\n- 添加异常处理\n- 提供降级方案",
            evaluation_score=0.8,
            confidence=0.9,
            reason=f"发现 {len(error_steps)} 处错误, 需预防措施"
        )
    
    def _analyze_skill_usage(self, trajectory: AgentTrajectory) -> OptimizationCandidate:
        """分析技能使用情况"""
        # 统计工具调用
        tool_calls = []
        for step in trajectory.steps:
            if step.tool_calls:
                tool_calls.extend(step.tool_calls)
        
        if not tool_calls:
            return OptimizationCandidate(
                type="skill",
                name="no_tool_usage",
                original="",
                candidate="",
                evaluation_score=0.0,
                confidence=0.5,
                reason="轨迹中无工具调用"
            )
        
        # 分析高频工具
        tool_counts = {}
        for call in tool_calls:
            tool_counts[call.tool_name] = tool_counts.get(call.tool_name, 0) + 1
        
        top_tool = max(tool_counts.items(), key=lambda x: x[1]) if tool_counts else ("", 0)
        
        return OptimizationCandidate(
            type="skill",
            name=f"skill_enhancement_{top_tool[0]}",
            original="标准工具调用",
            candidate=f"# {top_tool[0]} 技能优化\n## 使用统计\n- 调用次数: {top_tool[1]}\n## 优化建议\n- 添加缓存机制\n- 批量处理\n- 错误重试",
            evaluation_score=0.6 + (0.2 if top_tool[1] > 5 else 0),
            confidence=0.7,
            reason=f"工具 {top_tool[0]} 调用 {top_tool[1]} 次, 有优化空间"
        )
    
    def _analyze_prompt_efficiency(
        self,
        trajectory: AgentTrajectory
    ) -> OptimizationCandidate:
        """分析 Prompt 效率"""
        # 简化版: 基于成功率和 Token 使用
        success_rate = 1.0 if trajectory.success else 0.0
        token_efficiency = 1.0 / max(trajectory.tokens_used, 1) * 1000
        
        score = success_rate * 0.7 + min(token_efficiency, 1.0) * 0.3
        
        return OptimizationCandidate(
            type="prompt",
            name="prompt_efficiency",
            original="当前 Prompt 体系",
            candidate="# Prompt 优化建议\n## 效率分析\n- 成功率: {success_rate:.1%}\n- Token 效率: {token_efficiency:.1f}\n## 建议\n- 精简系统提示\n- 减少冗余描述\n- 使用模板化 Prompt",
            evaluation_score=score,
            confidence=0.8,
            reason=f"Prompt 效率评分: {score:.2f}"
        )
    
    def _apply_skill_optimization(
        self,
        candidate: OptimizationCandidate
    ) -> bool:
        """应用技能优化"""
        if not candidate.candidate:
            return False
        
        # 保存优化后的技能
        skill_dir = Path(__file__).parent.parent / "skills" / candidate.name
        skill_dir.mkdir(parents=True, exist_ok=True)
        
        skill_file = skill_dir / "SKILL.md"
        with open(skill_file, 'w', encoding='utf-8') as f:
            f.write(candidate.candidate)
        
        return True
    
    def _apply_prompt_optimization(
        self,
        candidate: OptimizationCandidate
    ) -> bool:
        """应用 Prompt 优化"""
        if not candidate.candidate:
            return False
        
        # 更新 config.yaml 或创建 prompt 模板
        prompt_file = Path(__file__).parent.parent / "prompts" / "optimized.md"
        prompt_file.parent.mkdir(parents=True, exist_ok=True)
        with open(prompt_file, 'w', encoding='utf-8') as f:
            f.write(candidate.candidate)
        
        return True
    
    def _apply_tool_description_optimization(
        self,
        candidate: OptimizationCandidate
    ) -> bool:
        """优化工具描述"""
        if not candidate.candidate:
            return False
        
        # 更新工具描述文件
        tool_desc_dir = Path(__file__).parent.parent / "tools"
        tool_desc_dir.mkdir(parents=True, exist_ok=True)
        
        tool_file = tool_desc_dir / "optimized_tools.md"
        with open(tool_file, 'w', encoding='utf-8') as f:
            f.write(candidate.candidate)
        
        return True
    
    def _deserialize_trajectory(self, data: Dict) -> AgentTrajectory:
        """反序列化轨迹"""
        steps = []
        for step_data in data.get('steps', []):
            step = TrajectoryStep(
                phase=TrajectoryPhase(step_data.get('phase', 'complete')),
                description=step_data.get('description', ''),
                timestamp=step_data.get('timestamp', ''),
                duration_ms=step_data.get('duration_ms', 0),
                metadata=step_data.get('metadata', {})
            )
            steps.append(step)
        
        return AgentTrajectory(
            trajectory_id=data.get('trajectory_id', ''),
            agent_role=AgentRole(data.get('agent_role', 'main')),
            user_request=data.get('user_request', ''),
            steps=steps,
            created_at=data.get('created_at', ''),
            tokens_used=data.get('tokens_used', 0),
            tools_called=data.get('tools_called', 0),
            success=data.get('success', False),
            learning_points=data.get('learning_points', []),
            metadata=data.get('metadata', {})
        )
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return self._optimization_stats.copy()
    
    def get_optimization_log(self) -> List[OptimizationCandidate]:
        """获取优化日志"""
        return self._optimization_log.copy()


# ==================== 双 Agent 协作 ====================

class DualAgentSystem:
    """
    双 Agent 协作系统
    
    架构:
    ┌─────────────────────────────────────────────────────────────┐
    │                  燕子双 Agent 协作系统                       │
    ├─────────────────────────────────────────────────────────────┤
    │                                                             │
    │  主 Agent (运行时)           进化 Agent (后台)               │
    │  ├─ 处理用户任务             ├─ 分析执行轨迹                 │
    │  ├─ 调用工具执行             ├─ 生成候选变体                 │
    │  ├─ 管理记忆读写             ├─ 评估优化方案                 │
    │  └─ 生成执行轨迹             └─ 更新主 Agent 配置            │
    │                                                             │
    │         │                          │                        │
    │         │      轨迹日志             │                        │
    │         │◄────────────────────────►│                        │
    │         │      定期导出             │                        │
    │         │                          │                        │
    └─────────┴──────────────────────────┴────────────────────────┘
    """
    
    def __init__(
        self,
        config: Dict = None
    ):
        """
        初始化双 Agent 系统
        
        Args:
            config: 配置参数
        """
        self.config = config or {}
        
        # 初始化子模块
        from core.memory_manager import MemoryManager
        from core.skill_registry import SkillRegistry
        
        self.memory_manager = MemoryManager(
            memory_dir=str(Path(__file__).parent.parent / "memory"),
            state_db=str(Path(__file__).parent.parent / "state.db")
        )
        
        self.skill_registry = SkillRegistry(
            skills_dir=str(Path(__file__).parent.parent / "skills")
        )
        
        # 初始化 Agent
        self.main_agent = MainAgent(
            name=self.config.get('main_agent_name', 'yanzi-main'),
            memory_manager=self.memory_manager,
            skill_registry=self.skill_registry,
            config=self.config.get('main_agent', {})
        )
        
        self.evolution_agent = EvolutionAgent(
            name=self.config.get('evolution_agent_name', 'yanzi-evolution'),
            memory_manager=self.memory_manager,
            skill_registry=self.skill_registry,
            config=self.config.get('evolution_agent', {})
        )
        
        # 建立回调连接
        self.main_agent.set_callback(
            "trajectory_complete",
            self._on_trajectory_complete
        )
        
        # 后台任务
        self._running = False
        self._background_task = None
    
    def _on_trajectory_complete(self, trajectory: AgentTrajectory):
        """轨迹完成回调 - 触发进化 Agent 分析"""
        if not self._running:
            return
        self.evolution_agent.analyze_trajectory(trajectory)
    
    def start(self):
        """启动双 Agent 系统"""
        self._running = True
        print(f"[DualAgent] 主 Agent 启动: {self.main_agent.name}")
        print(f"[DualAgent] 进化 Agent 启动: {self.evolution_agent.name}")
        print(f"[DualAgent] 进化间隔: {self.evolution_agent.schedule_interval}s")
    
    def stop(self):
        """停止双 Agent 系统"""
        self._running = False
        print("[DualAgent] 系统停止")
    
    def execute_task(self, user_request: str) -> AgentTrajectory:
        """
        执行用户任务 (主 Agent)
        
        Args:
            user_request: 用户请求
            
        Returns:
            执行轨迹
        """
        return self.main_agent.execute_task(user_request)
    
    def trigger_evolution(self):
        """
        手动触发进化 Agent 分析
        """
        print("[DualAgent] 手动触发进化分析...")
        candidates = self.evolution_agent.analyze_batch_trajectories()
        
        print(f"[DualAgent] 分析完成, 生成 {len(candidates)} 个优化方案")
        
        # 应用优化
        applied = 0
        for candidate in candidates:
            if candidate.evaluation_score > 0.6:
                if self.evolution_agent.apply_optimization(candidate):
                    applied += 1
                    print(f"  ✓ 应用优化: {candidate.name} (score: {candidate.evaluation_score:.2f})")
        
        print(f"[DualAgent] 成功应用 {applied}/{len(candidates)} 个优化")
    
    def get_status(self) -> Dict:
        """获取系统状态"""
        return {
            "running": self._running,
            "main_agent": self.main_agent.get_stats(),
            "evolution_agent": self.evolution_agent.get_stats(),
            "memory_stats": self.memory_manager.get_stats(),
            "skill_stats": self.skill_registry.get_stats()
        }
    
    def __repr__(self):
        return f"DualAgentSystem(main={self.main_agent.name}, evolution={self.evolution_agent.name})"


# ==================== 主函数 (测试) ====================

if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    
    print("=" * 60)
    print("燕子双 Agent 体系测试")
    print("=" * 60)
    
    # 初始化系统
    system = DualAgentSystem()
    system.start()
    
    # 模拟任务执行
    print("\n[测试] 执行用户任务...")
    trajectory = system.execute_task("修复 Vue 组件的 TypeError")
    
    print(f"\n轨迹 ID: {trajectory.trajectory_id}")
    print(f"成功: {trajectory.success}")
    print(f"步骤数: {len(trajectory.steps)}")
    print(f"学习点: {trajectory.learning_points}")
    
    # 触发进化分析
    print("\n[测试] 触发进化分析...")
    system.trigger_evolution()
    
    # 显示状态
    print("\n[测试] 系统状态:")
    status = system.get_status()
    print(f"  主 Agent 任务数: {status['main_agent']['total_tasks']}")
    print(f"  进化 Agent 分析数: {status['evolution_agent']['total_analyzed']}")
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
