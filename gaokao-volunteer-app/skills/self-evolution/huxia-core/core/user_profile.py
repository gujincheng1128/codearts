# -*- coding: utf-8 -*-
"""
用户画像系统 - UserProfile (huxia-core 简化版)
参考 evolving-agent 实现，适配 huxia-core 架构

功能:
- 用户偏好跟踪（语言、响应风格、技术栈）
- 交互历史分析
- 动态用户模型更新
- 跨会话记忆用户习惯

Author: WinClaw
Version: 1.0
Date: 2026-04-20
"""

import json
import time
import uuid
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field, asdict
from datetime import datetime
from collections import defaultdict


@dataclass
class PreferenceRecord:
    """偏好记录"""
    key: str              # 偏好键
    value: Any            # 偏好值
    confidence: float     # 置信度 0-1
    sample_count: int     # 样本数量
    first_seen: float     # 首次出现时间戳
    last_seen: float      # 最后出现时间戳
    source: str           # 来源 (explicit/implicit/inferred)


@dataclass
class InteractionRecord:
    """交互记录"""
    id: str
    timestamp: float
    query: str
    domain: str
    skill_used: str
    success: bool
    duration: float
    feedback: Optional[str] = None
    rating: Optional[int] = None


@dataclass
class DomainPreference:
    """领域偏好"""
    domain: str
    preferred_format: str = "detailed"
    typical_tasks: List[str] = field(default_factory=list)
    success_rate: float = 0.5
    total_interactions: int = 0


class UserProfile:
    """用户画像系统"""
    
    def __init__(self, user_id: str, persist_dir: str = "./data"):
        self.user_id = user_id
        self.persist_dir = Path(persist_dir) / "user_profiles"
        self.persist_dir.mkdir(parents=True, exist_ok=True)

        # 偏好存储
        self.preferences: Dict[str, PreferenceRecord] = {}
        self.domain_prefs: Dict[str, DomainPreference] = {}

        # 交互历史
        self.interactions: List[InteractionRecord] = []

        # 学习统计
        self.stats = {
            "total_interactions": 0,
            "successful_interactions": 0,
            "explicit_learning_count": 0,
            "implicit_learning_count": 0,
        }

        # 加载已有数据
        self._load()

        # 初始化默认偏好
        self._init_defaults()
    
    def _init_defaults(self):
        """初始化默认偏好"""
        defaults = {
            "language": PreferenceRecord(
                key="language", value="zh-CN", confidence=0.9,
                sample_count=1, first_seen=time.time(),
                last_seen=time.time(), source="default"
            ),
            "response_style": PreferenceRecord(
                key="response_style", value="balanced", confidence=0.5,
                sample_count=0, first_seen=time.time(),
                last_seen=time.time(), source="default"
            ),
            "technical_level": PreferenceRecord(
                key="technical_level", value="intermediate", confidence=0.5,
                sample_count=0, first_seen=time.time(),
                last_seen=time.time(), source="default"
            ),
        }
        for key, pref in defaults.items():
            if key not in self.preferences:
                self.preferences[key] = pref

    def learn_explicit(self, key: str, value: Any, confidence: float = 1.0):
        """显式学习 - 用户直接告知偏好"""
        now = time.time()
        
        if key in self.preferences:
            pref = self.preferences[key]
            pref.value = value
            pref.confidence = max(pref.confidence, confidence)
            pref.sample_count += 1
            pref.last_seen = now
            pref.source = "explicit"
        else:
            self.preferences[key] = PreferenceRecord(
                key=key, value=value, confidence=confidence,
                sample_count=1, first_seen=now, last_seen=now,
                source="explicit"
            )
        
        self.stats["explicit_learning_count"] += 1
        self._save()
    
    def learn_implicit(self, interaction: InteractionRecord):
        """隐式学习 - 从交互行为推断偏好"""
        self.interactions.append(interaction)
        self.stats["total_interactions"] += 1
        if interaction.success:
            self.stats["successful_interactions"] += 1
        
        # 推断响应风格偏好
        self._infer_response_style(interaction)
        
        # 更新领域偏好
        self._update_domain_preference(interaction)
        
        # 推断技术水平
        self._infer_technical_level(interaction)
        
        self._save()
    
    def _infer_response_style(self, interaction: InteractionRecord):
        """从交互推断响应风格偏好"""
        query_len = len(interaction.query)
        
        if query_len < 50:
            preferred = "brief"
            target_key = "short_query_response_style"
        elif query_len < 200:
            preferred = "balanced"
            target_key = "medium_query_response_style"
        else:
            preferred = "detailed"
            target_key = "long_query_response_style"
        
        self._update_preference(target_key, preferred, base_confidence=0.3)
    
    def _update_domain_preference(self, interaction: InteractionRecord):
        """更新领域偏好"""
        domain = interaction.domain
        if domain not in self.domain_prefs:
            self.domain_prefs[domain] = DomainPreference(domain=domain)
        
        dp = self.domain_prefs[domain]
        dp.total_interactions += 1
        
        if dp.total_interactions > 1:
            dp.success_rate = (
                (dp.success_rate * (dp.total_interactions - 1) + (1 if interaction.success else 0))
                / dp.total_interactions
            )
        else:
            dp.success_rate = 1.0 if interaction.success else 0.0
        
        # 记录典型任务
        if interaction.query and len(interaction.query) > 10:
            task_keyword = interaction.query[:20].strip()
            if task_keyword not in dp.typical_tasks:
                dp.typical_tasks.append(task_keyword)
                dp.typical_tasks = dp.typical_tasks[-10:]
    
    def _infer_technical_level(self, interaction: InteractionRecord):
        """从查询内容推断技术水平"""
        query_lower = interaction.query.lower()
        
        technical_terms = ["api", "sdk", "cli", "docker", "database"]
        advanced_terms = ["distributed", "scalability", "architecture"]
        beginner_terms = ["入门", "基础", "beginner", "basic", "怎么用"]
        
        advanced_count = sum(1 for t in advanced_terms if t in query_lower)
        technical_count = sum(1 for t in technical_terms if t in query_lower)
        beginner_count = sum(1 for t in beginner_terms if t in query_lower)
        
        if advanced_count >= 2:
            level = "advanced"
            confidence = 0.6
        elif technical_count >= 2:
            level = "intermediate"
            confidence = 0.5
        elif beginner_count >= 1:
            level = "beginner"
            confidence = 0.4
        else:
            return
        
        self._update_preference("technical_level", level, confidence)
    
    def _update_preference(self, key: str, value: Any, base_confidence: float = 0.3):
        """更新偏好，内部方法"""
        now = time.time()
        
        if key in self.preferences:
            pref = self.preferences[key]
            new_confidence = min(1.0, pref.confidence + base_confidence)
            
            if pref.value == value:
                new_confidence = min(1.0, new_confidence + 0.1)
            
            pref.value = value
            pref.confidence = new_confidence
            pref.sample_count += 1
            pref.last_seen = now
            pref.source = "implicit"
        else:
            self.preferences[key] = PreferenceRecord(
                key=key, value=value, confidence=base_confidence,
                sample_count=1, first_seen=now, last_seen=now,
                source="implicit"
            )
        
        self.stats["implicit_learning_count"] += 1
    
    def get_preference(self, key: str, default: Any = None) -> Tuple[Any, float]:
        """获取偏好值和置信度"""
        if key in self.preferences:
            pref = self.preferences[key]
            return pref.value, pref.confidence
        return default, 0.0
    
    def get_domain_context(self, domain: str) -> Dict[str, Any]:
        """获取特定领域的用户上下文"""
        if domain in self.domain_prefs:
            dp = self.domain_prefs[domain]
            return {
                "preferred_format": dp.preferred_format,
                "typical_tasks": dp.typical_tasks,
                "success_rate": dp.success_rate,
                "total_interactions": dp.total_interactions,
            }
        return {}
    
    def get_interaction_stats(self, days: int = 30) -> Dict[str, Any]:
        """获取交互统计"""
        cutoff = time.time() - (days * 86400)
        recent = [i for i in self.interactions if i.timestamp >= cutoff]
        
        return {
            "total_interactions": len(recent),
            "successful_interactions": sum(1 for i in recent if i.success),
            "avg_duration": sum(i.duration for i in recent) / len(recent) if recent else 0,
            "top_domains": self._get_top_domains(recent, limit=5),
        }
    
    def _get_top_domains(self, interactions: List[InteractionRecord], limit: int = 5):
        """获取最常用的领域"""
        counts = defaultdict(int)
        for i in interactions:
            counts[i.domain] += 1
        return sorted(counts.items(), key=lambda x: -x[1])[:limit]
    
    def get_all_preferences(self) -> Dict[str, Any]:
        """获取所有偏好"""
        return {
            key: {
                "value": pref.value,
                "confidence": pref.confidence,
                "source": pref.source,
            }
            for key, pref in self.preferences.items()
        }
    
    def _save(self):
        """保存到磁盘"""
        data = {
            "user_id": self.user_id,
            "preferences": {
                key: asdict(pref) for key, pref in self.preferences.items()
            },
            "domain_prefs": {
                key: asdict(dp) for key, dp in self.domain_prefs.items()
            },
            "interactions": [
                asdict(i) for i in self.interactions[-500:]
            ],
            "stats": self.stats,
        }

        file_path = self.persist_dir / f"{self.user_id}.json"
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _load(self):
        """从磁盘加载"""
        file_path = self.persist_dir / f"{self.user_id}.json"
        if not file_path.exists():
            return

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.preferences = {
                key: PreferenceRecord(**pref)
                for key, pref in data.get("preferences", {}).items()
            }

            self.domain_prefs = {
                key: DomainPreference(**dp)
                for key, dp in data.get("domain_prefs", {}).items()
            }

            self.interactions = [
                InteractionRecord(**i)
                for i in data.get("interactions", [])
            ]

            self.stats = data.get("stats", self.stats)
        except Exception as e:
            print(f"[UserProfile] 加载失败：{e}")


# ============ 用户画像管理器 ============

class UserProfileManager:
    """用户画像管理器 - 管理多个用户的画像"""

    def __init__(self, storage_path: str = "./data", default_user_id: str = "default_user"):
        self.persist_dir = Path(storage_path) / "user_profiles"
        self.profiles: Dict[str, UserProfile] = {}
        self.default_user_id = default_user_id

    def get_or_create_profile(self, user_id: str) -> UserProfile:
        """获取或创建用户画像"""
        if user_id not in self.profiles:
            self.profiles[user_id] = UserProfile(user_id, str(self.persist_dir.parent))
        return self.profiles[user_id]
    
    def get_profile(self, user_id: str) -> Optional[UserProfile]:
        """获取现有用户画像"""
        return self.profiles.get(user_id)
    
    def record_interaction(self, user_id: str, record: InteractionRecord):
        """记录一次交互到指定用户画像"""
        profile = self.get_or_create_profile(user_id)
        profile.learn_implicit(record)
