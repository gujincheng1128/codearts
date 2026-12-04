"""
高考志愿填报助手 - 数据持久化模块

提供数据的保存、加载、备份、恢复和缓存管理功能。
所有函数均为无副作用纯函数，便于单元测试。
依赖关系：仅依赖 config.py 中的常量和 json 模块。
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from typing import Any, Dict, List, Optional

from .config import DATA_FILE, USER_DATA_DIR

# ────────────── 文件路径辅助 ──────────────

def _data_path(filename: str) -> str:
    """返回用户数据目录下的完整文件路径。"""
    return str(USER_DATA_DIR / filename)


# ────────────── 数据备份与恢复 ──────────────

def save_data(data: Any, filename: str = DATA_FILE, backup: bool = True) -> bool:
    """安全保存数据到用户数据目录。

    在保存前如开启备份模式，会将原文件重命名为 .bak 后缀，
    以便在恢复时能回滚。

    Args:
        data: 待保存的数据（任 Python 对象，将被序列化为 JSON）。
        filename: 文件名，默认为 config.py 中的 DATA_FILE。
        backup: 是否在保存前创建备份，默认 True。

    Returns:
        如保存成功返回 True，否则返回 False。
    """
    path = _data_path(filename)

    # Ⅰ. 备份机制
    if backup and os.path.exists(path):
        bak_path = path + ".bak"
        try:
            os.replace(path, bak_path)
        except OSError:
            # 如备份失败，继续尝试直接保存
            pass

    # Ⅱ. 写入新数据
    try:
        with open(path, "w", encoding="utf-8-sig") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except (OSError, TypeError):
        # 记录错误但不抛出，让调用方决定如何处理
        return False


def load_data(filename: str = DATA_FILE) -> Optional[Any]:
    """从用户数据目录加载数据。

    如文件不存在或格式损坏，返回 None 而非抛出异常。

    Args:
        filename: 文件名，默认为 config.py 中的 DATA_FILE。

    Returns:
        如加载成功返回数据 dict/list，否则返回 None。
    """
    path = _data_path(filename)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None


def backup_data(filename: str = DATA_FILE, backup_name: str = None) -> bool:
    """手动创建数据备份。

    Args:
        filename: 待备份的文件名，默认为 DATA_FILE。
        backup_name: 备份文件名，若为 None 则使用原名 + ".bak"。

    Returns:
        如备份成功返回 True，否则返回 False。
    """
    path = _data_path(filename)
    if not os.path.exists(path):
        return False

    bak_name = backup_name or path + ".bak"
    try:
        # 使用 copy2 而非 os.replace：复制保留原文件，避免备份操作误删原始数据
        shutil.copy2(path, bak_name)
        return True
    except OSError:
        return False


def restore_data(backup_name: str = None, target_name: str = None) -> Optional[Any]:
    """从备份文件恢复数据。

    Args:
        backup_name: 备份文件名，若为 None 则使用 DATA_FILE + ".bak"。
        target_name: 恢复后的目标文件名，若为 None 则覆盖原 DATA_FILE。

    Returns:
        如恢复成功返回恢复后的数据，否则返回 None。
    """
    bak = backup_name or str(DATA_FILE) + ".bak"
    if not os.path.exists(bak):
        return None

    data = load_data(bak)
    if data is None:
        return None

    target = target_name or DATA_FILE
    if save_data(data, target_name=target):
        return data
    return None


# ────────────── 缓存管理 ──────────────

def _cache_dir(filename: str) -> str:
    """返回探针缓存目录的完整路径。"""
    cache_dir = os.path.join(str(USER_DATA_DIR), "probe_cache")
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


def load_json_cache(name: str, cache_subdir: str = "probe_cache") -> Optional[Dict]:
    """从探针缓存加载 JSON 数据。

    Args:
        name: 缓存文件名（不含 .json 后缀）。
        cache_subdir: 缓存子目录，默认为 "probe_cache"。

    Returns:
        如缓存存在返回数据 dict，否则返回 None。
    """
    cache_dir = os.path.join(str(USER_DATA_DIR), cache_subdir)
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, f"{name}.json")
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None
    return None


def save_json_cache(name: str, data: Dict, cache_subdir: str = "probe_cache") -> bool:
    """保存探针缓存数据。

    Args:
        name: 缓存文件名（不含 .json 后缀）。
        data: 待保存的数据 dict。
        cache_subdir: 缓存子目录，默认为 "probe_cache"。

    Returns:
        如保存成功返回 True，否则返回 False。
    """
    cache_dir = os.path.join(str(USER_DATA_DIR), cache_subdir)
    os.makedirs(cache_dir, exist_ok=True)
    cache_file = os.path.join(cache_dir, f"{name}.json")
    try:
        with open(cache_file, "w", encoding="utf-8-sig") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except (OSError, json.JSONEncodeError):
        return False


# ────────────── 更新历史 ──────────────

def save_update_history(entry: Dict[str, Any], filename: str = "update_history.json") -> bool:
    """保存更新历史记录。

    每条记录应包含至少 timestamp、operation、status 三个键。

    Args:
        entry: 包含更新信息的字典。
        filename: 历史记录文件名，默认为 "update_history.json"。

    Returns:
        如保存成功返回 True，否则返回 False。
    """
    # 读取Existing记录
    existing = load_data(filename)
    if existing is None:
        existing = []
    if not isinstance(existing, list):
        existing = [existing]
    existing.append(entry)
    return save_data(existing, filename)


def get_update_history(filename: str = "update_history.json") -> List[Dict[str, Any]]:
    """获取更新历史记录。

    Returns:
        更新历史记录列表，每条记录包含 timestamp、operation、status 等键。
    """
    data = load_data(filename)
    if data is None:
        return []
    if not isinstance(data, list):
        return [data]
    return data


# ────────────── 快照 ──────────────

def snapshot(data: Any, filename: str = DATA_FILE, snapshot_name: str = None) -> str:
    """生成数据快照。

    快照是带时间戳的文件名，便于版本追踪和回滚。

    Args:
        data: 待快照的数据。
        filename: 基础文件名，默认为 DATA_FILE。
        snapshot_name: 快照文件名，若为 None 则使用时间戳格式。

    Returns:
        生成的快照文件路径。
    """
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if snapshot_name is None:
        snapshot_name = f"{DATA_FILE}_{ts}"
    elif "{ts}" in snapshot_name:
        snapshot_name = snapshot_name.replace("{ts}", ts)

    path = _data_path(snapshot_name)
    save_data(data, snapshot_name)
    return path


# ────────────── 导出接口 ──────────────

__all__ = [
    "save_data",
    "load_data",
    "backup_data",
    "restore_data",
    "_cache_dir",
    "load_json_cache",
    "save_json_cache",
    "save_update_history",
    "get_update_history",
    "snapshot",
]