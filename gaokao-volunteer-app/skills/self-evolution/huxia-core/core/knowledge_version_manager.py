# -*- coding: utf-8 -*-
"""
知识版本管理模块 - KnowledgeVersionManager
为知识条目提供版本控制、更新追踪和回滚能力

功能:
- 知识版本历史管理
- 知识更新和撤销
- 版本对比
- 知识状态流转（unverified -> partially_verified -> confirmed）

Author: WinClaw
Version: 1.0
Date: 2026-04-20
"""

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any
from enum import Enum
import hashlib


# ============================================================
# 枚举定义
# ============================================================

class KnowledgeStatus(Enum):
    """知识状态"""
    UNVERIFIED = "unverified"           # 未验证
    PARTIALLY_VERIFIED = "partially_verified"  # 部分验证
    CONFIRMED = "confirmed"             # 已确认
    REJECTED = "rejected"               # 已拒绝
    ARCHIVED = "archived"               # 已归档


class ChangeType(Enum):
    """变更类型"""
    CREATE = "create"                   # 创建
    UPDATE = "update"                   # 更新
    CORRECT = "correct"                 # 修正
    MERGE = "merge"                     # 合并
    SPLIT = "split"                     # 拆分
    ARCHIVE = "archive"                 # 归档
    DELETE = "delete"                   # 删除


# ============================================================
# 数据结构
# ============================================================

@dataclass
class KnowledgeVersion:
    """知识版本"""
    version_id: str = ""                  # 版本 ID
    knowledge_id: str = ""                # 知识 ID
    content: str = ""                     # 内容
    category: str = "fact"                # 分类
    status: str = "unverified"            # 状态
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据
    changed_at: str = ""                  # 变更时间
    changed_by: str = ""                  # 变更者
    change_reason: str = ""               # 变更原因
    parent_version_id: str = ""           # 父版本 ID

    def __post_init__(self):
        if not self.version_id:
            self.version_id = str(uuid.uuid4())
        if not self.changed_at:
            self.changed_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def content_hash(self) -> str:
        """内容哈希（用于检测内容变化）"""
        return hashlib.md5(self.content.encode('utf-8')).hexdigest()[:8]


@dataclass
class KnowledgeEntry:
    """知识条目（主记录）"""
    id: str = ""                        # 知识 ID
    current_version_id: str = ""        # 当前版本 ID
    title: str = ""                     # 标题（从内容提取）
    category: str = "fact"              # 分类
    status: str = "unverified"          # 状态
    tags: List[str] = field(default_factory=list)
    source: str = ""                    # 来源
    confidence_score: float = 0.0       # 置信度
    verification_score: float = 0.0     # 验证分数
    created_at: str = ""                # 创建时间
    updated_at: str = ""                # 更新时间
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        if not self.updated_at:
            self.updated_at = self.created_at

    @property
    def is_latest(self) -> bool:
        """是否为最新版本"""
        return self.status != "archived" and self.status != "rejected"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class UpdateRecord:
    """更新记录"""
    knowledge_id: str = ""                # 知识 ID
    old_version_id: str = ""              # 旧版本 ID
    new_version_id: str = ""              # 新版本 ID
    change_type: str = ""                 # 变更类型
    change_summary: str = ""              # 变更摘要
    changed_at: str = ""                  # 变更时间
    changed_by: str = ""                  # 变更者
    diff: Dict[str, Any] = field(default_factory=dict)  # 差异
    id: str = ""                          # 记录 ID

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())
        if not self.changed_at:
            self.changed_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 版本管理器
# ============================================================

class KnowledgeVersionManager:
    """
    知识版本管理器

    用法:
        manager = KnowledgeVersionManager(data_dir="./data/knowledge")
        
        # 创建新知识
        entry = manager.create_knowledge(
            content="使用索引可以显著提升数据库查询性能",
            category="method",
            source="distillation_session_001"
        )
        
        # 更新知识
        manager.update_knowledge(
            knowledge_id=entry.id,
            new_content="使用 B+ 树索引可以显著提升数据库查询性能，特别是对于范围查询",
            reason="补充了索引类型和适用场景"
        )
        
        # 获取版本历史
        history = manager.get_version_history(entry.id)
        
        # 回滚到指定版本
        manager.rollback_to_version(entry.id, version_id)
    """

    def __init__(self, data_dir: str = "./data"):
        self.data_dir = Path(data_dir) / "knowledge"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # 内存缓存
        self._entries: Dict[str, KnowledgeEntry] = {}
        self._versions: Dict[str, KnowledgeVersion] = {}
        self._updates: List[UpdateRecord] = []

        # 加载现有数据
        self._load_data()

    def _load_data(self):
        """加载现有数据"""
        # 加载知识条目
        entries_file = self.data_dir / "entries.json"
        if entries_file.exists():
            try:
                with open(entries_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for item in data:
                        entry = KnowledgeEntry(**item)
                        self._entries[entry.id] = entry
            except Exception as e:
                print(f"[Warning] 加载知识条目失败：{e}")

        # 加载版本历史
        versions_file = self.data_dir / "versions.json"
        if versions_file.exists():
            try:
                with open(versions_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for item in data:
                        version = KnowledgeVersion(**item)
                        self._versions[version.version_id] = version
            except Exception as e:
                print(f"[Warning] 加载版本历史失败：{e}")

        # 加载更新记录
        updates_file = self.data_dir / "updates.json"
        if updates_file.exists():
            try:
                with open(updates_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for item in data:
                        update = UpdateRecord(**item)
                        self._updates.append(update)
            except Exception as e:
                print(f"[Warning] 加载更新记录失败：{e}")

    def _save_data(self):
        """保存数据"""
        # 保存知识条目
        entries_file = self.data_dir / "entries.json"
        with open(entries_file, 'w', encoding='utf-8') as f:
            json.dump([e.to_dict() for e in self._entries.values()], f, ensure_ascii=False, indent=2)

        # 保存版本历史
        versions_file = self.data_dir / "versions.json"
        with open(versions_file, 'w', encoding='utf-8') as f:
            json.dump([v.to_dict() for v in self._versions.values()], f, ensure_ascii=False, indent=2)

        # 保存更新记录
        updates_file = self.data_dir / "updates.json"
        with open(updates_file, 'w', encoding='utf-8') as f:
            json.dump([u.to_dict() for u in self._updates], f, ensure_ascii=False, indent=2)

    def create_knowledge(
        self,
        content: str,
        category: str = "fact",
        source: str = "",
        tags: List[str] = None,
        confidence: float = 0.5,
        metadata: Dict[str, Any] = None,
        created_by: str = "system"
    ) -> KnowledgeEntry:
        """
        创建新知识

        Args:
            content: 知识内容
            category: 分类
            source: 来源
            tags: 标签
            confidence: 置信度
            metadata: 元数据
            created_by: 创建者

        Returns:
            KnowledgeEntry 知识条目
        """
        # 创建知识条目
        entry = KnowledgeEntry(
            title=content[:50].strip(),
            category=category,
            status=KnowledgeStatus.UNVERIFIED.value,
            tags=tags or [],
            source=source,
            confidence_score=confidence,
            metadata=metadata or {}
        )

        # 创建初始版本
        version = KnowledgeVersion(
            knowledge_id=entry.id,
            content=content,
            category=category,
            status=KnowledgeStatus.UNVERIFIED.value,
            changed_by=created_by,
            change_reason="初始创建",
            parent_version_id=""
        )

        # 保存
        self._entries[entry.id] = entry
        self._versions[version.version_id] = version
        entry.current_version_id = version.version_id
        entry.updated_at = version.changed_at

        # 记录更新
        self._record_update(
            knowledge_id=entry.id,
            old_version_id="",
            new_version_id=version.version_id,
            change_type=ChangeType.CREATE.value,
            change_summary=f"创建新知识：{content[:30]}...",
            changed_by=created_by
        )

        self._save_data()
        return entry

    def update_knowledge(
        self,
        knowledge_id: str,
        new_content: str = None,
        new_category: str = None,
        new_tags: List[str] = None,
        reason: str = "",
        updated_by: str = "system"
    ) -> KnowledgeVersion:
        """
        更新知识

        Args:
            knowledge_id: 知识 ID
            new_content: 新内容
            new_category: 新分类
            new_tags: 新标签
            reason: 更新原因
            updated_by: 更新者

        Returns:
            KnowledgeVersion 新版本
        """
        if knowledge_id not in self._entries:
            raise ValueError(f"知识不存在：{knowledge_id}")

        entry = self._entries[knowledge_id]
        old_version = self._versions[entry.current_version_id]

        # 创建新版本
        new_version = KnowledgeVersion(
            knowledge_id=knowledge_id,
            content=new_content if new_content is not None else old_version.content,
            category=new_category if new_category is not None else old_version.category,
            status=old_version.status,
            changed_by=updated_by,
            change_reason=reason,
            parent_version_id=old_version.version_id
        )

        # 更新条目
        entry.current_version_id = new_version.version_id
        if new_tags is not None:
            entry.tags = new_tags
        entry.updated_at = new_version.changed_at

        # 保存
        self._versions[new_version.version_id] = new_version
        self._entries[knowledge_id] = entry

        # 记录更新
        self._record_update(
            knowledge_id=knowledge_id,
            old_version_id=old_version.version_id,
            new_version_id=new_version.version_id,
            change_type=ChangeType.UPDATE.value,
            change_summary=reason or "知识更新",
            changed_by=updated_by,
            diff={
                "content_changed": new_content is not None,
                "category_changed": new_category is not None,
                "tags_changed": new_tags is not None
            }
        )

        self._save_data()
        return new_version

    def verify_knowledge(
        self,
        knowledge_id: str,
        new_status: str,
        verification_note: str = "",
        verified_by: str = "system"
    ) -> KnowledgeVersion:
        """
        验证知识（更新状态）

        Args:
            knowledge_id: 知识 ID
            new_status: 新状态
            verification_note: 验证说明
            verified_by: 验证者

        Returns:
            KnowledgeVersion 新版本
        """
        if knowledge_id not in self._entries:
            raise ValueError(f"知识不存在：{knowledge_id}")

        entry = self._entries[knowledge_id]
        old_version = self._versions[entry.current_version_id]

        # 验证状态流转
        valid_transitions = {
            KnowledgeStatus.UNVERIFIED.value: [
                KnowledgeStatus.PARTIALLY_VERIFIED.value,
                KnowledgeStatus.CONFIRMED.value,
                KnowledgeStatus.REJECTED.value
            ],
            KnowledgeStatus.PARTIALLY_VERIFIED.value: [
                KnowledgeStatus.CONFIRMED.value,
                KnowledgeStatus.REJECTED.value,
                KnowledgeStatus.UNVERIFIED.value
            ],
            KnowledgeStatus.CONFIRMED.value: [
                KnowledgeStatus.PARTIALLY_VERIFIED.value,
                KnowledgeStatus.ARCHIVED.value
            ]
        }

        if new_status not in valid_transitions.get(old_version.status, []):
            raise ValueError(f"无效的状态流转：{old_version.status} -> {new_status}")

        # 创建新版本
        new_version = KnowledgeVersion(
            knowledge_id=knowledge_id,
            content=old_version.content,
            category=old_version.category,
            status=new_status,
            changed_by=verified_by,
            change_reason=verification_note or f"状态更新：{old_version.status} -> {new_status}",
            parent_version_id=old_version.version_id
        )

        # 更新条目
        entry.status = new_status
        entry.current_version_id = new_version.version_id
        entry.updated_at = new_version.changed_at

        # 更新验证分数
        if new_status == KnowledgeStatus.CONFIRMED.value:
            entry.verification_score = 1.0
        elif new_status == KnowledgeStatus.PARTIALLY_VERIFIED.value:
            entry.verification_score = 0.5
        elif new_status == KnowledgeStatus.REJECTED.value:
            entry.verification_score = 0.0

        # 保存
        self._versions[new_version.version_id] = new_version
        self._entries[knowledge_id] = entry

        # 记录更新
        self._record_update(
            knowledge_id=knowledge_id,
            old_version_id=old_version.version_id,
            new_version_id=new_version.version_id,
            change_type=ChangeType.CORRECT.value,
            change_summary=f"验证：{old_version.status} -> {new_status}",
            changed_by=verified_by
        )

        self._save_data()
        return new_version

    def rollback_to_version(self, knowledge_id: str, version_id: str, reason: str = "") -> KnowledgeVersion:
        """
        回滚到指定版本

        Args:
            knowledge_id: 知识 ID
            version_id: 目标版本 ID
            reason: 回滚原因

        Returns:
            KnowledgeVersion 回滚后的版本
        """
        if knowledge_id not in self._entries:
            raise ValueError(f"知识不存在：{knowledge_id}")

        if version_id not in self._versions:
            raise ValueError(f"版本不存在：{version_id}")

        entry = self._entries[knowledge_id]
        target_version = self._versions[version_id]
        current_version = self._versions[entry.current_version_id]

        # 创建回滚版本
        rollback_version = KnowledgeVersion(
            knowledge_id=knowledge_id,
            content=target_version.content,
            category=target_version.category,
            status=target_version.status,
            changed_by="system",
            change_reason=reason or f"回滚到版本 {version_id[:8]}",
            parent_version_id=current_version.version_id
        )

        # 更新条目
        entry.current_version_id = rollback_version.version_id
        entry.updated_at = rollback_version.changed_at

        # 保存
        self._versions[rollback_version.version_id] = rollback_version
        self._entries[knowledge_id] = entry

        # 记录更新
        self._record_update(
            knowledge_id=knowledge_id,
            old_version_id=current_version.version_id,
            new_version_id=rollback_version.version_id,
            change_type=ChangeType.UPDATE.value,
            change_summary=f"回滚：{current_version.version_id[:8]} -> {version_id[:8]}",
            changed_by="system"
        )

        self._save_data()
        return rollback_version

    def get_version_history(self, knowledge_id: str) -> List[KnowledgeVersion]:
        """
        获取版本历史

        Args:
            knowledge_id: 知识 ID

        Returns:
            List[KnowledgeVersion] 版本列表（从新到旧）
        """
        if knowledge_id not in self._entries:
            return []

        history = []
        current_version_id = self._entries[knowledge_id].current_version_id
        visited = set()  # 防止循环引用

        # 沿着版本链回溯
        while current_version_id and current_version_id not in visited:
            if current_version_id in self._versions:
                version = self._versions[current_version_id]
                history.append(version)
                visited.add(current_version_id)
                current_version_id = version.parent_version_id
            else:
                break

        return history

    def get_version_diff(self, knowledge_id: str, version_id_1: str, version_id_2: str) -> Dict[str, Any]:
        """
        获取两个版本之间的差异

        Args:
            knowledge_id: 知识 ID
            version_id_1: 版本 1 ID
            version_id_2: 版本 2 ID

        Returns:
            Dict 差异信息
        """
        if version_id_1 not in self._versions or version_id_2 not in self._versions:
            return {}

        v1 = self._versions[version_id_1]
        v2 = self._versions[version_id_2]

        return {
            "knowledge_id": knowledge_id,
            "version_1": {
                "id": v1.version_id,
                "content": v1.content,
                "category": v1.category,
                "status": v1.status,
                "changed_at": v1.changed_at
            },
            "version_2": {
                "id": v2.version_id,
                "content": v2.content,
                "category": v2.category,
                "status": v2.status,
                "changed_at": v2.changed_at
            },
            "changes": {
                "content_changed": v1.content != v2.content,
                "category_changed": v1.category != v2.category,
                "status_changed": v1.status != v2.status,
                "time_diff": (datetime.fromisoformat(v2.changed_at) - datetime.fromisoformat(v1.changed_at)).total_seconds()
            }
        }

    def get_update_history(self, knowledge_id: str) -> List[UpdateRecord]:
        """
        获取更新历史

        Args:
            knowledge_id: 知识 ID

        Returns:
            List[UpdateRecord] 更新记录列表
        """
        return [u for u in self._updates if u.knowledge_id == knowledge_id]

    def get_knowledge(self, knowledge_id: str) -> Optional[KnowledgeEntry]:
        """获取知识条目"""
        return self._entries.get(knowledge_id)

    def get_current_version(self, knowledge_id: str) -> Optional[KnowledgeVersion]:
        """获取当前版本"""
        if knowledge_id not in self._entries:
            return None

        entry = self._entries[knowledge_id]
        return self._versions.get(entry.current_version_id)

    def list_knowledge(self, status: str = None, category: str = None, limit: int = 100) -> List[KnowledgeEntry]:
        """
        列出知识条目

        Args:
            status: 状态过滤
            category: 分类过滤
            limit: 最大数量

        Returns:
            List[KnowledgeEntry] 知识条目列表
        """
        results = list(self._entries.values())

        if status:
            results = [e for e in results if e.status == status]
        if category:
            results = [e for e in results if e.category == category]

        # 按更新时间排序
        results.sort(key=lambda x: x.updated_at, reverse=True)

        return results[:limit]

    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = len(self._entries)
        by_status = {}
        by_category = {}

        for entry in self._entries.values():
            by_status[entry.status] = by_status.get(entry.status, 0) + 1
            by_category[entry.category] = by_category.get(entry.category, 0) + 1

        return {
            "total_knowledge": total,
            "total_versions": len(self._versions),
            "total_updates": len(self._updates),
            "by_status": by_status,
            "by_category": by_category,
            "avg_versions_per_knowledge": len(self._versions) / max(1, total)
        }

    def _record_update(
        self,
        knowledge_id: str,
        old_version_id: str,
        new_version_id: str,
        change_type: str,
        change_summary: str,
        changed_by: str,
        diff: Dict[str, Any] = None
    ):
        """记录更新"""
        record = UpdateRecord(
            knowledge_id=knowledge_id,
            old_version_id=old_version_id,
            new_version_id=new_version_id,
            change_type=change_type,
            change_summary=change_summary,
            changed_by=changed_by,
            diff=diff or {}
        )
        self._updates.append(record)


# ============================================================
# 便捷函数
# ============================================================

def create_version_manager(data_dir: str = "./data") -> KnowledgeVersionManager:
    """创建版本管理器实例"""
    return KnowledgeVersionManager(data_dir)


def get_knowledge_stats(data_dir: str = "./data") -> Dict[str, Any]:
    """获取知识统计"""
    manager = KnowledgeVersionManager(data_dir)
    return manager.get_stats()
