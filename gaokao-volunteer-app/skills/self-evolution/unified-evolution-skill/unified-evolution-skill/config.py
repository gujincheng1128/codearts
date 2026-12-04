"""
统一配置模块 - 融合多系统配置
"""
from pathlib import Path
from typing import Dict, Any
from dataclasses import dataclass, field
import logging


@dataclass
class TriggerConfig:
    """触发检测配置"""
    weights: Dict[str, float] = field(default_factory=lambda: {
        "error_rate": 0.25,
        "knowledge_gap": 0.30,
        "performance_drop": 0.20,
        "time_based": 0.10,
        "proactive": 0.15,
    })
    thresholds: Dict[str, float] = field(default_factory=lambda: {
        "error_rate": 3,
        "knowledge_gap": 2,
        "performance_drop": 10,
        "time_based_hours": 168,
        "proactive_interval": 24,
    })
    min_trigger_score: float = 40.0


@dataclass
class MemoryConfig:
    """记忆系统配置"""
    hot_max_items: int = 100
    warm_retention_days: int = 7
    semantic_db: str = "memory.db"
    fts_enabled: bool = True


@dataclass
class ScorerConfig:
    """评分配置"""
    weights: Dict[str, float] = field(default_factory=lambda: {
        "dialogue_depth": 0.20,
        "knowledge_breadth": 0.15,
        "novelty": 0.15,
        "credibility": 0.15,
        "knowledge_density": 0.10,
        "diversity": 0.05,
        "actionability": 0.10,
        "deep_analysis": 0.10,
    })


@dataclass
class WorkflowConfig:
    """工作流配置"""
    enable_dialogue: bool = True
    max_dialogue_turns: int = 10
    evolution_interval_hours: int = 168
    enable_dream_consolidation: bool = True


class Config:
    """全局配置管理"""
    
    _instance = None
    
    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, base_dir: str = None):
        if hasattr(self, '_initialized') and self._initialized:
            return
        
        self.base_dir = Path(base_dir) if base_dir else Path(__file__).parent
        self.data_dir = self.base_dir / "data"
        self.memory_dir = self.data_dir / "memory"
        self.knowledge_dir = self.data_dir / "knowledge"
        self.logs_dir = self.data_dir / "logs"
        self.reports_dir = self.data_dir / "reports"
        
        self._ensure_dirs()
        
        self.trigger = TriggerConfig()
        self.memory = MemoryConfig()
        self.scorer = ScorerConfig()
        self.workflow = WorkflowConfig()
        
        self._setup_logging()
        self._initialized = True
    
    def _ensure_dirs(self):
        for d in [self.memory_dir, self.knowledge_dir, self.logs_dir, self.reports_dir]:
            d.mkdir(parents=True, exist_ok=True)
    
    def _setup_logging(self):
        log_file = self.logs_dir / "unified.log"
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
            handlers=[
                logging.FileHandler(log_file, encoding="utf-8"),
                logging.StreamHandler(),
            ]
        )
    
    @property
    def db_path(self) -> Path:
        return self.memory_dir / self.memory.semantic_db
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "base_dir": str(self.base_dir),
            "data_dir": str(self.data_dir),
            "trigger": self.trigger.__dict__,
            "memory": self.memory.__dict__,
            "scorer": self.scorer.__dict__,
            "workflow": self.workflow.__dict__,
        }


def get_config(base_dir: str = None) -> Config:
    return Config(base_dir)
