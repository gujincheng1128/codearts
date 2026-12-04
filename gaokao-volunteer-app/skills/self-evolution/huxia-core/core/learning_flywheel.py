# 融合版学习飞轮 - huxia-core v2.0
"""
huxia-core 学习飞轮 - 融合 mirage-se-v2 三齿轮机制

融合来源:
- mirage-se-v2: LearningQueue + AutoStrategyExtractor (简化、高效)
- huxia-core: 现有学习飞轮框架
- evolving-agent: 异步工作器模式

三齿轮机制:
- 齿轮一：定期自省 (10 分钟间隔自动提取)
- 齿轮二：技能创建 (工具调用≥5 次触发)
- 齿轮三：技能优化 (成功率≥70% 触发优化)

版本：v2.0
创建时间：2026-04-20
"""

import asyncio
import json
import time
import hashlib
import uuid
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from collections import deque


@dataclass
class LearningEvent:
    """学习事件"""
    event_id: str
    scenario_type: str  # code_debug, website_ops, content_creation, general
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    metadata: Dict[str, Any] = field(default_factory=dict)
    feedback: Dict[str, Any] = field(default_factory=dict)
    reward: float = 0.0
    created_at: float = field(default_factory=time.time)
    feedback_at: float = None
    
    def to_dict(self) -> Dict:
        return {
            'event_id': self.event_id,
            'scenario_type': self.scenario_type,
            'input_data': self.input_data,
            'output_data': self.output_data,
            'metadata': self.metadata,
            'feedback': self.feedback,
            'reward': self.reward,
            'created_at': self.created_at,
            'feedback_at': self.feedback_at
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'LearningEvent':
        return cls(**data)


class LearningQueue:
    """学习队列 - 内存 + 文件持久化 (mirage-se-v2 优化版)"""
    
    def __init__(self, data_dir: str, max_queue_size: int = 1000):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.max_queue_size = max_queue_size
        
        # 内存队列
        self.queue: List[LearningEvent] = []
        
        # 场景索引
        self._scenario_index: Dict[str, List[int]] = {}
        
        # 统计信息
        self._stats = {
            "total_enqueued": 0,
            "total_dequeued": 0,
            "total_with_feedback": 0
        }
        
        # 锁
        self._lock = asyncio.Lock()
        
        # 持久化文件
        self.events_path = self.data_dir / "learning_events.json"
        
        # 加载持久化数据
        self._load()
    
    def _load(self):
        """加载队列"""
        if self.events_path.exists():
            try:
                data = json.loads(self.events_path.read_text(encoding='utf-8'))
                self.queue = [LearningEvent.from_dict(e) for e in data.get('events', [])]
                
                # 重建索引
                self._scenario_index.clear()
                for i, event in enumerate(self.queue):
                    if event.scenario_type not in self._scenario_index:
                        self._scenario_index[event.scenario_type] = []
                    self._scenario_index[event.scenario_type].append(i)
                
                # 限制大小
                if len(self.queue) > self.max_queue_size:
                    self.queue = self.queue[-self.max_queue_size:]
                    # 重建索引
                    self._scenario_index = {}
                    for i, event in enumerate(self.queue):
                        if event.scenario_type not in self._scenario_index:
                            self._scenario_index[event.scenario_type] = []
                        self._scenario_index[event.scenario_type].append(i)
                
                self._stats = data.get('stats', self._stats)
                
            except Exception as e:
                print(f"加载学习队列失败：{e}")
    
    def _save(self):
        """保存队列"""
        data = {
            'events': [e.to_dict() for e in self.queue],
            'stats': self._stats
        }
        self.events_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
    
    async def _save_async(self):
        """异步保存"""
        await asyncio.to_thread(self._save)
    
    def _generate_event_id(self) -> str:
        """生成事件 ID"""
        ts = datetime.now().strftime('%Y%m%d%H%M%S')
        rand = hashlib.md5(str(time.time()).encode()).hexdigest()[:6]
        return f"evt_{ts}_{rand}"
    
    def add_event(
        self,
        scenario_type: str,
        input_data: Dict,
        output_data: Dict,
        metadata: Dict = None
    ) -> str:
        """添加学习事件 (同步)"""
        event = LearningEvent(
            event_id=self._generate_event_id(),
            scenario_type=scenario_type,
            input_data=input_data,
            output_data=output_data,
            metadata=metadata or {}
        )
        
        self.queue.append(event)
        
        # 更新索引
        if scenario_type not in self._scenario_index:
            self._scenario_index[scenario_type] = []
        self._scenario_index[scenario_type].append(len(self.queue) - 1)
        
        self._stats["total_enqueued"] += 1
        
        # 限制大小
        if len(self.queue) > self.max_queue_size:
            removed = self.queue[:len(self.queue) - self.max_queue_size]
            self.queue = self.queue[-self.max_queue_size:]
            # 重建索引
            self._rebuild_index()
        
        # 同步保存
        self._save()
        
        return event.event_id
    
    async def enqueue(
        self,
        scenario_type: str,
        input_data: Dict,
        output_data: Dict,
        metadata: Dict = None
    ) -> str:
        """添加学习事件 (异步)"""
        async with self._lock:
            return self.add_event(scenario_type, input_data, output_data, metadata)
    
    def _rebuild_index(self):
        """重建场景索引"""
        self._scenario_index.clear()
        for i, event in enumerate(self.queue):
            if event.scenario_type not in self._scenario_index:
                self._scenario_index[event.scenario_type] = []
            self._scenario_index[event.scenario_type].append(i)
    
    def add_feedback(self, event_id: str, feedback: Dict, reward: float) -> bool:
        """添加反馈"""
        for event in self.queue:
            if event.event_id == event_id:
                event.feedback = feedback
                event.reward = reward
                event.feedback_at = time.time()
                self._stats["total_with_feedback"] += 1
                self._save()
                return True
        return False
    
    async def add_feedback_async(self, event_id: str, feedback: Dict, reward: float) -> bool:
        """添加反馈 (异步)"""
        async with self._lock:
            return self.add_feedback(event_id, feedback, reward)
    
    def get_events(
        self,
        scenario_type: str = None,
        min_reward: float = None,
        limit: int = 100
    ) -> List[LearningEvent]:
        """获取事件"""
        events = self.queue
        
        if scenario_type:
            indices = self._scenario_index.get(scenario_type, [])
            events = [self.queue[i] for i in indices]
        
        if min_reward is not None:
            events = [e for e in events if e.reward >= min_reward]
        
        self._stats["total_dequeued"] += len(events)
        return events[:limit]
    
    def get_stats(self) -> Dict:
        """获取统计"""
        by_scenario = {}
        for scenario_type, indices in self._scenario_index.items():
            scenario_events = [self.queue[i] for i in indices]
            with_feedback = sum(1 for e in scenario_events if e.reward > 0)
            
            by_scenario[scenario_type] = {
                'count': len(scenario_events),
                'with_feedback': with_feedback,
                'feedback_rate': with_feedback / len(scenario_events) * 100 if scenario_events else 0,
                'avg_reward': sum(e.reward for e in scenario_events) / len(scenario_events) if scenario_events else 0
            }
        
        return {
            'total_events': len(self.queue),
            'max_queue_size': self.max_queue_size,
            'by_scenario': by_scenario,
            **self._stats
        }


class AutoStrategyExtractor:
    """自动策略提取器 - mirage-se-v2 简化版"""
    
    def __init__(self, data_dir: str, learning_queue: LearningQueue):
        self.data_dir = Path(data_dir)
        self.strategies_dir = self.data_dir / "strategies"
        self.strategies_dir.mkdir(parents=True, exist_ok=True)
        self.learning_queue = learning_queue
        
        # 提取配置
        self.config = {
            "min_samples": 5,           # 最小样本数 (从 10 降到 5，更快触发)
            "min_avg_reward": 0.7,      # 最小平均奖励
            "top_k_patterns": 5,        # 提取 top-k 规则
            "auto_extract_threshold": 50  # 自动触发阈值
        }
    
    def extract_strategy(
        self,
        scenario_type: str,
        min_samples: int = None,
        min_reward: float = None
    ) -> Optional[Dict[str, Any]]:
        """从学习事件中提取策略"""
        min_samples = min_samples or self.config["min_samples"]
        min_reward = min_reward or self.config["min_avg_reward"]
        
        print(f"提取 {scenario_type} 场景策略...")
        
        # 获取高质量样本
        events = self.learning_queue.get_events(
            scenario_type=scenario_type,
            min_reward=min_reward,
            limit=min_samples * 2
        )
        
        if len(events) < min_samples:
            print(f"样本不足：{len(events)} < {min_samples}")
            return None
        
        print(f"提取策略：{scenario_type}, 样本数：{len(events)}")
        
        # 分析成功模式
        patterns = self._analyze_success_patterns(events)
        
        # 提取决策规则
        rules = self._extract_decision_rules(events)
        
        # 计算平均奖励
        rewards = [e.reward for e in events if e.reward > 0]
        avg_reward = sum(rewards) / len(rewards) if rewards else 0
        
        # 生成策略
        strategy = {
            'strategy_id': f"strategy_{scenario_type}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            'scenario_type': scenario_type,
            'sample_count': len(events),
            'avg_reward': round(avg_reward, 2),
            'patterns': patterns,
            'rules': rules,
            'created_at': datetime.now().isoformat(),
            'version': '1.0',
            'metadata': {
                'extraction_method': 'automatic',
                'source': 'learning_queue'
            }
        }
        
        # 保存策略
        self._save_strategy(strategy)
        
        print(f"策略提取完成：{strategy['strategy_id']}")
        return strategy
    
    def _analyze_success_patterns(self, events: List[LearningEvent]) -> Dict[str, Any]:
        """分析成功模式"""
        patterns = {
            "input_patterns": {},
            "output_patterns": {},
            "common_features": []
        }
        
        # 统计输入字段频率
        total = len(events)
        input_field_counts = {}
        for event in events:
            for key in event.input_data.keys():
                input_field_counts[key] = input_field_counts.get(key, 0) + 1
        
        patterns["input_patterns"] = {
            k: {"count": v, "frequency": v / total}
            for k, v in input_field_counts.items()
            if v / total > 0.5  # 出现率 > 50%
        }
        
        return patterns
    
    def _extract_decision_rules(self, events: List[LearningEvent]) -> List[Dict[str, Any]]:
        """提取决策规则"""
        rules = []
        
        # 按奖励排序，取 top-k
        sorted_events = sorted(
            [e for e in events if e.reward > 0],
            key=lambda e: e.reward,
            reverse=True
        )
        
        top_events = sorted_events[:self.config["top_k_patterns"]]
        
        for i, event in enumerate(top_events, 1):
            rule = {
                "rule_id": f"rule_{i}",
                "priority": i,
                "input_condition": {
                    k: str(v)[:50] for k, v in list(event.input_data.items())[:3]
                },
                "output_action": {
                    k: str(v)[:50] for k, v in list(event.output_data.items())[:2]
                },
                "expected_reward": event.reward,
                "confidence": event.reward
            }
            rules.append(rule)
        
        return rules
    
    def _save_strategy(self, strategy: Dict[str, Any]):
        """保存策略"""
        filename = self.strategies_dir / f"{strategy['strategy_id']}.json"
        filename.write_text(
            json.dumps(strategy, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
    
    def get_all_strategies(self) -> List[Dict[str, Any]]:
        """获取所有已提取的策略"""
        strategies = []
        
        if not self.strategies_dir.exists():
            return strategies
        
        for filepath in self.strategies_dir.glob("strategy_*.json"):
            try:
                strategies.append(json.loads(filepath.read_text(encoding='utf-8')))
            except Exception as e:
                print(f"读取策略失败：{e}")
        
        return strategies
    
    def auto_extract(self) -> List[Dict[str, Any]]:
        """自动提取所有场景的策略"""
        stats = self.learning_queue.get_stats()
        extracted = []
        
        for scenario_type, scenario_stats in stats.get('by_scenario', {}).items():
            total = scenario_stats['count']
            
            if total >= self.config["auto_extract_threshold"]:
                print(f"自动触发策略提取：{scenario_type} (样本数：{total})")
                strategy = self.extract_strategy(scenario_type)
                if strategy:
                    extracted.append(strategy)
        
        return extracted


class LearningFlywheel:
    """学习飞轮 - 三齿轮机制 (mirage-se-v2 融合版)"""
    
    def __init__(
        self,
        data_dir: str = "./data/learning_flywheel",
        config: Dict[str, Any] = None
    ):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config = config or {}
        
        # 组件
        self.learning_queue = LearningQueue(
            data_dir=str(self.data_dir / "learning_queue"),
            max_queue_size=self.config.get("max_queue_size", 1000)
        )
        
        self.strategy_extractor = AutoStrategyExtractor(
            data_dir=str(self.data_dir),
            learning_queue=self.learning_queue
        )
        
        # 运行状态
        self._running = False
        self._worker_task = None
        
        # 齿轮配置
        self.gear1_interval = self.config.get("gear1_interval", 600)  # 齿轮一：10 分钟
        self.gear2_threshold = self.config.get("gear2_threshold", 5)  # 齿轮二：5 次
        self.gear3_min_reward = self.config.get("gear3_min_reward", 0.7)  # 齿轮三：70%
        
        # 齿轮计数器
        self._gear2_counters: Dict[str, int] = {}  # 场景调用计数
        
        # 回调
        self._on_skill_created = None
        self._on_skill_optimized = None
    
    async def start(self):
        """启动学习飞轮"""
        print("启动学习飞轮 (三齿轮机制)...")
        self._running = True
        
        # 启动后台工作器
        self._worker_task = asyncio.create_task(self._background_worker())
        
        print("学习飞轮已启动")
        print(f"  - 齿轮一 (定期自省): {self.gear1_interval}秒")
        print(f"  - 齿轮二 (技能创建): ≥{self.gear2_threshold}次调用")
        print(f"  - 齿轮三 (技能优化): ≥{self.gear3_min_reward*100}%成功率")
    
    async def stop(self):
        """停止学习飞轮"""
        print("停止学习飞轮...")
        self._running = False
        
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
    
    async def _background_worker(self):
        """后台工作器 - 齿轮一：定期自省"""
        while self._running:
            try:
                # 齿轮一：定期自动提取策略
                print(f"[齿轮一] 定期自省... ({datetime.now().strftime('%H:%M:%S')})")
                extracted = self.strategy_extractor.auto_extract()
                if extracted:
                    print(f"[齿轮一] 提取了 {len(extracted)} 个策略")
                
                await asyncio.sleep(self.gear1_interval)
            
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"后台工作器错误：{e}")
                await asyncio.sleep(self.gear1_interval)
    
    def record_tool_usage(self, tool_name: str, scenario_type: str):
        """记录工具调用 - 齿轮二触发器"""
        # 更新计数器
        if scenario_type not in self._gear2_counters:
            self._gear2_counters[scenario_type] = 0
        
        self._gear2_counters[scenario_type] += 1
        
        # 齿轮二：技能创建触发
        if self._gear2_counters[scenario_type] >= self.gear2_threshold:
            print(f"[齿轮二] 技能创建触发：{scenario_type} (调用次数：{self._gear2_counters[scenario_type]})")
            
            # 重置计数器
            self._gear2_counters[scenario_type] = 0
            
            # 触发策略提取
            strategy = self.strategy_extractor.extract_strategy(scenario_type)
            
            if strategy and self._on_skill_created:
                asyncio.create_task(self._on_skill_created(strategy))
    
    async def add_learning_event(
        self,
        scenario_type: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        metadata: Dict[str, Any] = None
    ) -> str:
        """添加学习事件"""
        return self.learning_queue.add_event(
            scenario_type=scenario_type,
            input_data=input_data,
            output_data=output_data,
            metadata=metadata
        )
    
    async def add_feedback(
        self,
        event_id: str,
        feedback: Dict[str, Any],
        reward: float
    ) -> bool:
        """添加反馈 - 齿轮三触发器"""
        result = self.learning_queue.add_feedback(event_id, feedback, reward)
        
        # 齿轮三：技能优化触发
        if result and reward >= self.gear3_min_reward:
            # 检查是否需要优化
            stats = self.learning_queue.get_stats()
            scenario_type = feedback.get('scenario_type')
            
            if scenario_type and scenario_type in stats.get('by_scenario', {}):
                avg_reward = stats['by_scenario'][scenario_type].get('avg_reward', 0)
                if avg_reward >= self.gear3_min_reward:
                    print(f"[齿轮三] 技能优化触发：{scenario_type} (平均奖励：{avg_reward:.2f})")
                    
                    # 触发策略优化
                    strategy = self.strategy_extractor.extract_strategy(scenario_type)
                    
                    if strategy and self._on_skill_optimized:
                        asyncio.create_task(self._on_skill_optimized(strategy))
        
        return result
    
    async def extract_strategy(
        self,
        scenario_type: str,
        min_samples: int = None,
        min_reward: float = None
    ) -> Optional[Dict[str, Any]]:
        """手动提取策略"""
        return self.strategy_extractor.extract_strategy(
            scenario_type=scenario_type,
            min_samples=min_samples,
            min_reward=min_reward
        )
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "running": self._running,
            "learning_queue": self.learning_queue.get_stats(),
            "gear_counters": self._gear2_counters.copy(),
            "config": {
                "gear1_interval": self.gear1_interval,
                "gear2_threshold": self.gear2_threshold,
                "gear3_min_reward": self.gear3_min_reward,
                "max_queue_size": self.learning_queue.max_queue_size
            }
        }
    
    def set_skill_created_callback(self, callback):
        """设置技能创建回调"""
        self._on_skill_created = callback
    
    def set_skill_optimized_callback(self, callback):
        """设置技能优化回调"""
        self._on_skill_optimized = callback


# ========== 导出 ==========
__all__ = [
    "LearningFlywheel",
    "LearningQueue",
    "AutoStrategyExtractor",
    "LearningEvent"
]
