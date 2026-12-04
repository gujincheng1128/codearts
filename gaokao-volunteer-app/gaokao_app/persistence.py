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
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from .config import DATA_FILE, USER_DATA_DIR

# v3.13.100 修复（F-6）：模块级写锁。data_loader 侧有 _SAVE_LOCK + fsync 的
# 完整防护，persistence 侧此前完全没有——两个线程并发 save_data 同名文件
# 会共用同一 .tmp，截断与替换交错可留下半截内容。同类操作防护必须对称。
_SAVE_LOCK = threading.Lock()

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

    # Ⅰ. 备份机制：复制（copy2）而非移动——旧实现 os.replace 会先移走主文件，
    # 若后续写入失败，主路径上已无文件且无回滚，用户数据"看起来消失"。
    # copy2 保留主文件原样，写失败时数据仍在，无需回滚逻辑。
    if backup and os.path.exists(path):
        bak_path = path + ".bak"
        try:
            shutil.copy2(path, bak_path)
        except OSError:
            # 如备份失败，继续尝试直接保存
            pass

    # Ⅱ. 原子写入（v3.13.95 修复，问题4）：先写 .tmp 成功后再 os.replace。
    # 旧实现直接 open(path, "w") 覆盖写，写入中途崩溃/断电会留下半截 JSON；
    # 磁盘满等 OSError 会导致主文件被截断损坏。
    # v3.13.100 加固：① 全程持模块锁（防并发 .tmp 交错）；② flush+fsync
    # 后再 replace（防断电时元数据已持久化而数据未落盘）；③ 写出统一
    # 无 BOM（与 data_loader.save_builtin_data 字节形态一致，旧写 utf-8-sig
    # 会让 orjson 读取路径解析失败、data_sync 哈希误判）。
    tmp_path = path + ".tmp"
    with _SAVE_LOCK:
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, path)
            return True
        except (OSError, TypeError, ValueError):
            # 序列化失败（TypeError/ValueError）或 IO 失败（OSError），
            # 清理残留 .tmp 后返回 False；主文件与 .bak 均未被破坏
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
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
    # v3.13.95 修复（问题3）：UnicodeDecodeError 继承 ValueError，不被
    # JSONDecodeError/OSError 拦截——GBK/ANSI 编码文件（如记事本另存的
    # 中文 Windows 默认编码）会导致异常穿透，违反"损坏返回 None"契约。
    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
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
    if save_data(data, filename=target):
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
        # v3.13.95 修复（问题3）：与 load_data 对齐，补捕 UnicodeDecodeError
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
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
    try:
        cache_dir = os.path.join(str(USER_DATA_DIR), cache_subdir)
        os.makedirs(cache_dir, exist_ok=True)
        cache_file = os.path.join(cache_dir, f"{name}.json")
        # v3.13.100 修复（F-6）：裸 open("w") 覆盖写没有原子性，爬虫中断/
        # 断电即缓存损坏。改为 tmp+replace 原子写并持锁，与 save_data 对齐；
        # 写出统一无 BOM。
        with _SAVE_LOCK:
            tmp_file = cache_file + ".tmp"
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_file, cache_file)
        return True
    except (OSError, TypeError, ValueError):
        # json.JSONEncodeError 在标准库不存在（只有 JSONDecodeError）。
        # 写入失败的真实异常是 OSError（IO）与 TypeError/ValueError（不可序列化），
        # os.makedirs 也移入 try，避免目录创建失败绕过容错直接冒泡。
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
    # v3.13.100 修复（F-4）：旧写法丢弃 save_data 的返回值，保存失败时仍
    # 返回拼好的路径——调用方拿到一个并不存在的"快照路径"，假成功。
    # 现校验保存结果，失败返回空串。
    if save_data(data, snapshot_name):
        return path

    return ""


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
