"""
燕子学习飞轮 - 经验收集、策略提取、能力沉淀
融合 Hermes + 胡霞核心 + MIRAGE-SE 学习机制

闭环流程:
任务执行 → 结果记录 → 反馈收集 → 策略提取 → 能力沉淀
"""

import json
import time
import hashlib
import asyncio
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from collections import deque
from pathlib import Path


@dataclass
class LearningEvent:
    """学习事件"""
    event_id: str
    scenario_type: str  # coding, site_ops, content, general
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    feedback: Optional[Dict[str, Any]] = None
    reward: Optional[float] = None  # 0-1
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)
    key_learnings: List[str] = field(default_factory=list)


@dataclass
class Strategy:
    """提取的策略"""
    strategy_id: str
    scenario_type: str
    name: str
    description: str
    rules: List[Dict[str, Any]]
    sample_count: int
    avg_reward: float
    created_at: str
    version: str = "1.0.0"


class LearningFlywheel:
    """
    学习飞轮 - 从经验中提取可复用策略
    
    融合来源:
    - Hermes Agent: 成功驱动学习闭环
    - 胡霞核心：事件记录与策略提取
    - MIRAGE-SE: 经验资产化
    """
    
    # 策略提取阈值
    MIN_SAMPLES = 5
    MIN_AVG_REWARD = 0.7
    
    def __init__(
        self,
        data_dir: str,
        config: Dict = None
    ):
        """
        初始化学习飞轮
        
        Args:
            data_dir: 数据目录
            config: 配置参数
        """
        self.data_dir = Path(data_dir)
        self.config = config or {}
        
        # 确保目录存在
        self.data_dir.mkdir(parents=True, exist_ok=True)
        (self.data_dir / "events").mkdir(exist_ok=True)
        (self.data_dir / "strategies").mkdir(exist_ok=True)
        
        # 内存队列
        self._queue: deque = deque(maxlen=self.config.get('max_queue_size', 1000))
        
        # 场景索引
        self._scenario_index: Dict[str, List[int]] = {}
        
        # 统计信息
        self._stats = {
            "total_events": 0,
            "total_with_feedback": 0,
            "strategies_extracted": 0
        }
        
        # 加载已有数据
        self._load_events()
    
    def add_event(
        self,
        scenario_type: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        metadata: Dict[str, Any] = None
    ) -> str:
        """
        添加学习事件
        
        Args:
            scenario_type: 场景类型
            input_data: 输入数据
            output_data: 输出数据
            metadata: 元数据
            
        Returns:
            event_id: 事件 ID
        """
        event_id = self._generate_event_id()
        
        event = LearningEvent(
            event_id=event_id,
            scenario_type=scenario_type,
            input_data=input_data,
            output_data=output_data,
            metadata=metadata or {}
        )
        
        self._queue.append(event)
        
        # 更新索引
        if scenario_type not in self._scenario_index:
            self._scenario_index[scenario_type] = []
        self._scenario_index[scenario_type].append(len(self._queue) - 1)
        
        self._stats["total_events"] += 1
        
        # 持久化
        self._save_event(event)
        
        return event_id
    
    def add_feedback(
        self,
        event_id: str,
        feedback: Dict[str, Any],
        reward: float
    ) -> bool:
        """
        添加反馈
        
        Args:
            event_id: 事件 ID
            feedback: 反馈内容
            reward: 奖励值 (0-1)
            
        Returns:
            是否成功
        """
        # 查找事件
        for event in self._queue:
            if event.event_id == event_id:
                event.feedback = feedback
                event.reward = reward
                self._stats["total_with_feedback"] += 1
                self._save_event(event)
                return True
        
        return False
    
    def extract_strategy(
        self,
        scenario_type: str,
        min_samples: int = None,
        min_reward: float = None
    ) -> Optional[Strategy]:
        """
        提取策略
        
        Args:
            scenario_type: 场景类型
            min_samples: 最小样本数
            min_reward: 最小平均奖励
            
        Returns:
            提取的策略或 None
        """
        min_samples = min_samples or self.MIN_SAMPLES
        min_reward = min_reward or self.MIN_AVG_REWARD
        
        # 获取该场景的所有事件
        events = [
            e for e in self._queue
            if e.scenario_type == scenario_type and e.reward is not None
        ]
        
        if len(events) < min_samples:
            return None
        
        # 计算平均奖励
        avg_reward = sum(e.reward for e in events) / len(events)
        
        if avg_reward < min_reward:
            return None
        
        # 提取规则（简化版：从成功案例中提取共同模式）
        rules = self._extract_rules(events)
        
        strategy = Strategy(
            strategy_id=self._generate_strategy_id(scenario_type),
            scenario_type=scenario_type,
            name=f"{scenario_type}_strategy",
            description=f"从{len(events)}个样本中提取的策略",
            rules=rules,
            sample_count=len(events),
            avg_reward=avg_reward,
            created_at=datetime.now().isoformat()
        )
        
        # 保存策略
        self._save_strategy(strategy)
        self._stats["strategies_extracted"] += 1
        
        return strategy
    
    def get_strategies(self, scenario_type: str = None) -> List[Strategy]:
        """
        获取策略列表
        
        Args:
            scenario_type: 场景类型（None 则返回所有）
            
        Returns:
            策略列表
        """
        strategies = []
        strategy_dir = self.data_dir / "strategies"
        
        for file in strategy_dir.glob("*.json"):
            try:
                with open(file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    strategy = Strategy(
                        strategy_id=data['strategy_id'],
                        scenario_type=data['scenario_type'],
                        name=data['name'],
                        description=data['description'],
                        rules=data['rules'],
                        sample_count=data['sample_count'],
                        avg_reward=data['avg_reward'],
                        created_at=data['created_at']
                    )
                    
                    if scenario_type is None or strategy.scenario_type == scenario_type:
                        strategies.append(strategy)
            except Exception:
                continue
        
        return strategies
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        stats = self._stats.copy()
        stats["queue_size"] = len(self._queue)
        stats["scenario_types"] = list(self._scenario_index.keys())
        return stats
    
    def _generate_event_id(self) -> str:
        """生成事件 ID"""
        ts = datetime.now().strftime('%Y%m%d%H%M%S')
        suffix = hashlib.md5(str(time.time()).encode()).hexdigest()[:6]
        return f"evt_{ts}_{suffix}"
    
    def _generate_strategy_id(self, scenario_type: str) -> str:
        """生成策略 ID"""
        ts = datetime.now().strftime('%Y%m%d%H%M%S')
        return f"strategy_{scenario_type}_{ts}"
    
    def _extract_rules(self, events: List[LearningEvent]) -> List[Dict]:
        """从事件中提取规则"""
        rules = []
        
        # 简化版：提取高频输入模式
        input_patterns = {}
        for event in events:
            for key, value in event.input_data.items():
                if key not in input_patterns:
                    input_patterns[key] = {}
                value_str = str(value)[:50]
                input_patterns[key][value_str] = input_patterns[key].get(value_str, 0) + 1
        
        # 生成规则
        for key, patterns in input_patterns.items():
            if patterns:
                most_common = max(patterns.items(), key=lambda x: x[1])
                rules.append({
                    "type": "input_pattern",
                    "key": key,
                    "common_value": most_common[0],
                    "frequency": most_common[1] / len(events)
                })
        
        return rules[:5]  # 最多 5 条规则
    
    def _save_event(self, event: LearningEvent):
        """保存事件"""
        event_file = self.data_dir / "events" / f"{event.event_id}.json"
        with open(event_file, 'w', encoding='utf-8') as f:
            json.dump({
                'event_id': event.event_id,
                'scenario_type': event.scenario_type,
                'input_data': event.input_data,
                'output_data': event.output_data,
                'feedback': event.feedback,
                'reward': event.reward,
                'timestamp': event.timestamp,
                'metadata': event.metadata,
                'key_learnings': event.key_learnings
            }, f, ensure_ascii=False, indent=2)
    
    def _save_strategy(self, strategy: Strategy):
        """保存策略"""
        strategy_file = self.data_dir / "strategies" / f"{strategy.strategy_id}.json"
        with open(strategy_file, 'w', encoding='utf-8') as f:
            json.dump({
                'strategy_id': strategy.strategy_id,
                'scenario_type': strategy.scenario_type,
                'name': strategy.name,
                'description': strategy.description,
                'rules': strategy.rules,
                'sample_count': strategy.sample_count,
                'avg_reward': strategy.avg_reward,
                'created_at': strategy.created_at,
                'version': strategy.version
            }, f, ensure_ascii=False, indent=2)
    
    def _load_events(self):
        """加载已有事件"""
        events_dir = self.data_dir / "events"
        if events_dir.exists():
            for file in events_dir.glob("*.json"):
                try:
                    with open(file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        event = LearningEvent(
                            event_id=data['event_id'],
                            scenario_type=data['scenario_type'],
                            input_data=data['input_data'],
                            output_data=data['output_data'],
                            feedback=data.get('feedback'),
                            reward=data.get('reward'),
                            timestamp=data['timestamp'],
                            metadata=data.get('metadata', {}),
                            key_learnings=data.get('key_learnings', [])
                        )
                        self._queue.append(event)
                except Exception:
                    pass
