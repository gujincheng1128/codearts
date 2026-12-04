"""
MIRAGE-SE V2: 简化版学习飞轮
融合 WinClaw MIRAGE-SE simplified_learning_flywheel.py 最佳实践

Layer 6: 自学习飞轮层
核心职责：学习队列管理 + 自动策略提取 + 异步工作器
"""

import asyncio
import json
import time
import hashlib
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from collections import deque
from pathlib import Path
import gzip


@dataclass
class LearningEvent:
    """学习事件"""
    event_id: str
    scenario_type: str
    input_data: Dict[str, Any]
    output_data: Dict[str, Any]
    feedback: Optional[Dict[str, Any]]
    reward: Optional[float]
    timestamp: str
    metadata: Dict[str, Any] = field(default_factory=dict)


class LearningQueue:
    """学习队列 - 基于文件持久化"""
    
    def __init__(
        self,
        data_dir: str = "./data/learning",
        max_size: int = 1000,
        auto_persist: bool = True
    ):
        self.data_dir = Path(data_dir)
        self.max_size = max_size
        self.auto_persist = auto_persist
        
        # 内存队列
        self._queue: deque = deque(maxlen=max_size)
        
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
        
        # 确保目录存在
        self.data_dir.mkdir(parents=True, exist_ok=True)
    
    def _generate_event_id(self) -> str:
        """生成事件ID"""
        ts = datetime.now().strftime('%Y%m%d%H%M%S')
        rand = hashlib.md5(str(time.time()).encode()).hexdigest()[:6]
        return f"evt_{ts}_{rand}"
    
    async def enqueue(
        self,
        scenario_type: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        metadata: Dict[str, Any] = None
    ) -> str:
        """添加学习事件"""
        async with self._lock:
            event_id = self._generate_event_id()
            
            event = LearningEvent(
                event_id=event_id,
                scenario_type=scenario_type,
                input_data=input_data,
                output_data=output_data,
                feedback=None,
                reward=None,
                timestamp=datetime.now().isoformat(),
                metadata=metadata or {}
            )
            
            self._queue.append(event)
            
            # 更新索引
            if scenario_type not in self._scenario_index:
                self._scenario_index[scenario_type] = []
            self._scenario_index[scenario_type].append(len(self._queue) - 1)
            
            self._stats["total_enqueued"] += 1
            
            if self.auto_persist:
                await self._persist_async()
            
            return event_id
    
    async def dequeue(
        self,
        scenario_type: str = None,
        min_reward: float = None,
        limit: int = 100
    ) -> List[LearningEvent]:
        """从队列获取事件"""
        async with self._lock:
            events = []
            
            for event in self._queue:
                if scenario_type and event.scenario_type != scenario_type:
                    continue
                
                if min_reward is not None and event.reward is not None:
                    if event.reward < min_reward:
                        continue
                
                events.append(event)
                
                if len(events) >= limit:
                    break
            
            self._stats["total_dequeued"] += len(events)
            return events
    
    async def add_feedback(
        self,
        event_id: str,
        feedback: Dict[str, Any],
        reward: float = None
    ) -> bool:
        """添加反馈"""
        async with self._lock:
            for event in self._queue:
                if event.event_id == event_id:
                    event.feedback = feedback
                    event.reward = reward
                    
                    if reward is not None:
                        self._stats["total_with_feedback"] += 1
                    
                    if self.auto_persist:
                        await self._persist_async()
                    
                    return True
            
            return False
    
    async def _persist_async(self):
        """异步持久化"""
        try:
            data = {
                "queue": [
                    {
                        "event_id": e.event_id,
                        "scenario_type": e.scenario_type,
                        "input_data": e.input_data,
                        "output_data": e.output_data,
                        "feedback": e.feedback,
                        "reward": e.reward,
                        "timestamp": e.timestamp,
                        "metadata": e.metadata
                    }
                    for e in self._queue
                ],
                "stats": self._stats
            }
            
            filepath = self.data_dir / "learning_queue.json"
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        
        except Exception as e:
            print(f"持久化失败: {e}")
    
    async def _load_persisted(self):
        """加载持久化数据"""
        try:
            filepath = self.data_dir / "learning_queue.json"
            if not filepath.exists():
                return
            
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self._queue.clear()
            self._scenario_index.clear()
            
            for item in data.get("queue", []):
                event = LearningEvent(
                    event_id=item["event_id"],
                    scenario_type=item["scenario_type"],
                    input_data=item["input_data"],
                    output_data=item["output_data"],
                    feedback=item.get("feedback"),
                    reward=item.get("reward"),
                    timestamp=item["timestamp"],
                    metadata=item.get("metadata", {})
                )
                self._queue.append(event)
            
            for i, event in enumerate(self._queue):
                if event.scenario_type not in self._scenario_index:
                    self._scenario_index[event.scenario_type] = []
                self._scenario_index[event.scenario_type].append(i)
            
            self._stats = data.get("stats", self._stats)
        
        except Exception as e:
            print(f"加载持久化数据失败: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        scenario_stats = {}
        for scenario_type, indices in self._scenario_index.items():
            with_feedback = sum(
                1 for i in indices
                if self._queue[i].reward is not None
            )
            
            scenario_stats[scenario_type] = {
                "total": len(indices),
                "with_feedback": with_feedback,
                "feedback_rate": with_feedback / len(indices) * 100 if indices else 0
            }
        
        return {
            "queue_size": len(self._queue),
            "max_size": self.max_size,
            **self._stats,
            "scenario_stats": scenario_stats
        }


class AutoStrategyExtractor:
    """自动策略提取器 - 从学习事件中提取策略"""
    
    def __init__(
        self,
        learning_queue: LearningQueue,
        output_dir: str = "./data/strategies"
    ):
        self.learning_queue = learning_queue
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 提取配置
        self.config = {
            "min_samples": 10,
            "min_avg_reward": 0.7,
            "top_k_patterns": 5,
            "auto_extract_threshold": 50
        }
    
    async def extract_strategy(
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
        events = await self.learning_queue.dequeue(
            scenario_type=scenario_type,
            min_reward=min_reward,
            limit=min_samples * 2
        )
        
        if len(events) < min_samples:
            print(f"样本不足: {len(events)} < {min_samples}")
            return None
        
        # 分析成功模式
        patterns = self._analyze_success_patterns(events)
        
        # 提取决策规则
        rules = self._extract_decision_rules(events)
        
        # 计算平均奖励
        rewards = [e.reward for e in events if e.reward is not None]
        avg_reward = sum(rewards) / len(rewards) if rewards else 0
        
        # 构建策略
        strategy = {
            "strategy_id": f"strategy_{scenario_type}_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "scenario_type": scenario_type,
            "created_at": datetime.now().isoformat(),
            "sample_count": len(events),
            "avg_reward": avg_reward,
            "patterns": patterns,
            "rules": rules,
            "version": "1.0",
            "metadata": {
                "extraction_method": "automatic",
                "source": "learning_queue"
            }
        }
        
        # 保存策略
        await self._save_strategy(strategy)
        
        print(f"策略提取完成: {strategy['strategy_id']}")
        return strategy
    
    def _analyze_success_patterns(
        self,
        events: List[LearningEvent]
    ) -> Dict[str, Any]:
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
    
    def _extract_decision_rules(
        self,
        events: List[LearningEvent]
    ) -> List[Dict[str, Any]]:
        """提取决策规则"""
        rules = []
        
        # 按奖励排序，取 top-k
        sorted_events = sorted(
            [e for e in events if e.reward is not None],
            key=lambda e: e.reward,
            reverse=True
        )
        
        top_events = sorted_events[:self.config["top_k_patterns"]]
        
        for i, event in enumerate(top_events, 1):
            rule = {
                "rule_id": f"rule_{i}",
                "priority": i,
                "input_condition": {k: str(v)[:50] for k, v in list(event.input_data.items())[:3]},
                "output_action": {k: str(v)[:50] for k, v in list(event.output_data.items())[:2]},
                "expected_reward": event.reward,
                "confidence": event.reward
            }
            rules.append(rule)
        
        return rules
    
    async def _save_strategy(self, strategy: Dict[str, Any]):
        """保存策略"""
        filename = self.output_dir / f"{strategy['strategy_id']}.json"
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(strategy, f, indent=2, ensure_ascii=False)
    
    async def get_all_strategies(self) -> List[Dict[str, Any]]:
        """获取所有已提取的策略"""
        strategies = []
        
        if not self.output_dir.exists():
            return strategies
        
        for filepath in self.output_dir.glob("strategy_*.json"):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    strategies.append(json.load(f))
            except Exception as e:
                print(f"读取策略失败: {e}")
        
        return strategies


class LearningFlywheel:
    """学习飞轮 - 集成学习队列和策略提取"""
    
    def __init__(
        self,
        data_dir: str = "./data/learning_flywheel",
        config: Dict[str, Any] = None
    ):
        self.data_dir = Path(data_dir)
        self.config = config or {}
        
        # 组件
        self.learning_queue = LearningQueue(
            data_dir=str(self.data_dir / "learning_queue"),
            max_size=self.config.get("max_queue_size", 1000),
            auto_persist=self.config.get("auto_persist", True)
        )
        
        self.strategy_extractor = AutoStrategyExtractor(
            learning_queue=self.learning_queue,
            output_dir=str(self.data_dir / "strategies")
        )
        
        # 运行状态
        self._running = False
        self._worker_task = None
        
        # 自动提取间隔
        self.auto_extract_interval = self.config.get(
            "auto_extract_interval",
            300  # 5分钟
        )
    
    async def start(self):
        """启动学习飞轮"""
        print("启动学习飞轮...")
        self._running = True
        
        # 加载持久化数据
        await self.learning_queue._load_persisted()
        
        # 启动后台工作器
        self._worker_task = asyncio.create_task(self._background_worker())
        
        print("学习飞轮已启动")
    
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
        """后台工作器"""
        while self._running:
            try:
                # 自动提取策略
                await self.strategy_extractor.auto_extract()
                await asyncio.sleep(self.auto_extract_interval)
            
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"后台工作器错误: {e}")
                await asyncio.sleep(self.auto_extract_interval)
    
    async def add_learning_event(
        self,
        scenario_type: str,
        input_data: Dict[str, Any],
        output_data: Dict[str, Any],
        metadata: Dict[str, Any] = None
    ) -> str:
        """添加学习事件"""
        return await self.learning_queue.enqueue(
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
        """添加反馈"""
        return await self.learning_queue.add_feedback(
            event_id=event_id,
            feedback=feedback,
            reward=reward
        )
    
    async def extract_strategy(
        self,
        scenario_type: str,
        min_samples: int = None,
        min_reward: float = None
    ) -> Optional[Dict[str, Any]]:
        """手动提取策略"""
        return await self.strategy_extractor.extract_strategy(
            scenario_type=scenario_type,
            min_samples=min_samples,
            min_reward=min_reward
        )
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        return {
            "running": self._running,
            "learning_queue": self.learning_queue.get_stats(),
            "config": {
                "auto_extract_interval": self.auto_extract_interval,
                "max_queue_size": self.learning_queue.max_size
            }
        }


# ========== 自动提取扩展 ==========
async def auto_extract(self):
    """自动提取所有场景的策略"""
    stats = self.learning_queue.get_stats()
    
    for scenario_type, scenario_stats in stats.get("scenario_stats", {}).items():
        total = scenario_stats["total"]
        
        if total >= self.config.get("auto_extract_threshold", 50):
            print(f"自动触发策略提取: {scenario_type}")
            await self.extract_strategy(scenario_type)


# 为 AutoStrategyExtractor 添加自动提取方法
AutoStrategyExtractor.auto_extract = auto_extract


# ========== 导出 ==========
__all__ = ["LearningFlywheel", "LearningQueue", "AutoStrategyExtractor", "LearningEvent"]
