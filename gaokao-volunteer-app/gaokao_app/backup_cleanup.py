"""
高考志愿填报助手 - 备份清理策略模块

提供自动备份清理功能，基于时间、用途和存储空间三个维度进行管理。

核心原则：
1. 时间窗口：保留最近 N 天的备份，删除过期备份
2. 用途分类：保留关键恢复备份，清理临时/中间备份
3. 空间限制：设置最大备份总量，超出时按策略清理

备份文件分类与保留策略：
- 代码备份 (*.py.bak_YYYY_MM_DD)：保留最近 3 版
- 数据备份 (*.json.bak_* 或 *.json.bak_before_*)：保留最近 7 天
- 临时/中间备份 (*.bak_archive_* 或 *.bak_tmp_*)：保留最近 3 个
- 快照/检查点 (.*.bak 或 .*.bak_r*)：保留最近 5 个

用法：
    from gaokao_app.backup_cleanup import cleanup_backups
    cleanup_backups()  # 默认清理所有备份类型
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .config_paths import APP_DIR  # v3.13.95：清理根改为项目目录，USER_DATA_DIR 不再使用

# ────────────── 配置常量 ──────────────

# 默认保留策略（按备份类型）：code=data按天数，temp/snapshot按数量
DEFAULT_RETENTION: Dict[str, int] = {
    "code": 3,       # 代码备份：保留最近 3 天
    "data": 7,       # 数据备份：保留最近 7 天
    "temp": 3,       # 临时备份：保留最近 3 个
    "snapshot": 5,   # 快照：保留最近 5 个
}

# 最大备份总量（按目录，单位：MB）
MAX_TOTAL_BACKUP_MB: Dict[str, int] = {
    "gaokao_app": 500,   # 主程序目录：500 MB
    "crawl": 2000,       # 爬虫数据目录：2 GB
    "user": 100,         # 用户数据目录：100 MB
}

# 备份文件名模式（用于匹配）
BACKUP_PATTERNS: Dict[str, List[str]] = {
    "code": [r"\.py\.bak_\d+_\d+_\d+$"],
    "data": [r"\.bak_before_", r"\.bak_noWebsite_"],
    # v3.13.95 修复（问题13）：.bak_archive_ 按 docstring 语义归入 temp 类
    # （按数量保留 3 个），旧代码误放在 data 类（按 7 天删除）
    "temp": [r"\.bak_tmp_", r"\.bak_temp_", r"\.bak_archive_"],
    "snapshot": [r"\.\w+\.bak$", r"\.\w+\.bak_r\d+$"],
}


# ────────────── 辅助函数 ──────────────

def _get_file_age_days(filepath: str) -> Optional[int]:
    """计算文件相对于现在的天数。失败返回 None。"""
    try:
        mtime = os.path.getmtime(filepath)
        return max((datetime.now() - datetime.fromtimestamp(mtime)).days, 0)
    except OSError:
        return None


def _get_file_size_mb(filepath: str) -> Optional[float]:
    """获取文件大小（MB）。失败返回 None。"""
    try:
        return os.path.getsize(filepath) / (1024 * 1024)
    except OSError:
        return None


def _match_pattern(filename: str, patterns: List[str]) -> bool:
    """检查文件名是否匹配任意模式。"""
    return any(re.search(p, filename) for p in patterns)


def _classify_backup(filename: str) -> Optional[str]:
    """对备份文件进行分类，返回类别名或 None。"""
    for category, patterns in BACKUP_PATTERNS.items():
        if _match_pattern(filename, patterns):
            return category
    return None


def _iter_backup_files(base: str, enabled: Dict[str, bool]) -> List[Tuple[str, str, int, Optional[float]]]:
    """遍历目录树，收集所有需清理的备份文件。

    返回列表：(filepath, category, age_days, size_mb)
    """
    results: List[Tuple[str, str, int, Optional[float]]] = []
    for root, _dirs, files in os.walk(base):
        for fname in files:
            category = _classify_backup(fname)
            if category is None or not enabled.get(category, False):
                continue
            filepath = os.path.join(root, fname)
            age = _get_file_age_days(filepath)
            if age is None:
                continue
            size_mb = _get_file_size_mb(filepath)
            results.append((filepath, category, age, size_mb))
    return results


def _group_by_dir_category(
    files: List[Tuple[str, str, int, Optional[float]]],
    base: str,
) -> Dict[str, Dict[str, List[Tuple[str, str, int, Optional[float]]]]]:
    """将文件按目录和类别分组，每组内按年龄从旧到新排序。"""
    grouped: Dict[str, Dict[str, List[Tuple[str, str, int, Optional[float]]]]] = {}
    for filepath, category, age, size_mb in files:
        dir_key = os.path.relpath(os.path.dirname(filepath), base)
        if dir_key == ".":
            dir_key = "root"
        grouped.setdefault(dir_key, {"code": [], "data": [], "temp": [], "snapshot": []})
        grouped[dir_key][category].append((filepath, category, age, size_mb))

    for dir_groups in grouped.values():
        for cat_files in dir_groups.values():
            cat_files.sort(key=lambda x: x[2])  # 按年龄从旧到新
    return grouped


def _select_files_to_remove(
    grouped: Dict[str, Dict[str, List[Tuple[str, str, int, Optional[float]]]]],
    max_total_mb: Dict[str, int],
    base: str,
) -> Tuple[List[str], Dict[str, int], Dict[str, Dict[str, int]]]:
    """根据保留策略和空间限制，选出需删除的文件路径。

    返回：(删除文件路径列表, 各类别删除数, 各目录各类别删除数)
    """
    to_remove: List[str] = []
    cat_removed: Dict[str, int] = {"code": 0, "data": 0, "temp": 0, "snapshot": 0}
    dir_removed: Dict[str, Dict[str, int]] = {}

    for dir_key, categories in grouped.items():
        dir_removed[dir_key] = {"code": 0, "data": 0, "temp": 0, "snapshot": 0}


        # 空间限制：若目录超限，优先删除最旧文件
        # v3.13.95 修复（问题12）：MAX_TOTAL_BACKUP_MB 键为相对路径第一段
        # （gaokao_app/crawl），旧代码用完整子目录路径匹配导致限制逻辑整体失效
        top_dir = dir_key.replace("\\", "/").split("/")[0]
        limit_mb = max_total_mb.get(top_dir, max_total_mb.get(dir_key, 0))
        if limit_mb > 0:
            # v3.13.100 修复（F-7 清理口径）：MAX_TOTAL_BACKUP_MB 的语义是
            # "最大备份总量"，旧写法却用 _calculate_directory_size_mb 统计
            # 整目录大小（含 224MB builtin_data.json、dist 产物等非备份文件）
            # → 目录极易超限，备份文件被按"最旧优先"全部删光；反之备份堆积
            # 但目录总大小未超限则永不清理。改为只对本次收集到的备份文件
            # 自身大小求和判断。
            all_files = [f for cat in categories.values() for f in cat]
            backup_total_mb = sum(size_mb or 0 for _, _, _, size_mb in all_files)
            if backup_total_mb > limit_mb:
                for filepath, _cat, _age, size_mb in sorted(all_files, key=lambda x: x[2]):
                    if backup_total_mb - (size_mb or 0) <= limit_mb:
                        break
                    if os.path.exists(filepath):
                        to_remove.append(filepath)
                        # 复用遍历时已得到的分类 _cat：旧代码丢弃它又重新调用
                        # _classify_backup，且 `or "code"` 会把未匹配文件误归为 code。
                        cat = _cat or "code"
                        cat_removed[cat] = cat_removed.get(cat, 0) + 1
                        dir_removed[dir_key][cat] = dir_removed[dir_key].get(cat, 0) + 1
                        backup_total_mb -= (size_mb or 0)

        # 按保留策略删除
        for category, files in categories.items():
            retention = DEFAULT_RETENTION.get(category, 7)
            if category in ("temp", "snapshot"):
                # 按数量保留：保留最新的 N 个，删除旧的
                remove_candidates = files[retention:]
            else:
                # 按天数保留：删除年龄 > retention 的
                remove_candidates = [f for f in files if f[2] > retention]

            for filepath, _cat, _age, _size in remove_candidates:
                if filepath in to_remove:
                    continue
                if os.path.exists(filepath):
                    to_remove.append(filepath)
                    cat_removed[category] = cat_removed.get(category, 0) + 1
                    dir_removed[dir_key][category] = dir_removed[dir_key].get(category, 0) + 1

    return to_remove, cat_removed, dir_removed


def _calculate_directory_size_mb(directory: str) -> float:
    """计算目录下所有文件的总大小（MB）。"""
    total = 0.0
    try:
        for root, _dirs, files in os.walk(directory):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f)) / (1024 * 1024)
                except OSError:
                    pass
    except OSError:
        pass
    return round(total, 2)


def _perform_removal(to_remove: List[str]) -> Tuple[int, List[str]]:
    """执行文件删除，返回 (成功数, 错误列表)。"""
    removed = 0
    errors: List[str] = []
    for filepath in to_remove:
        try:
            os.remove(filepath)
            removed += 1
        except OSError as e:
            errors.append(f"删除失败: {filepath}: {e}")
    return removed, errors


# ────────────── 核心清理函数 ──────────────

def cleanup_backups(
    code_backups: bool = True,
    data_backups: bool = True,
    temp_backups: bool = True,
    snapshot_backups: bool = True,
    max_total_mb: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    """根据策略清理备份文件。

    Args:
        code_backups: 是否清理代码备份 (*.py.bak_YYYY_MM_DD)
        data_backups: 是否清理数据备份 (*.json.bak_*, *.bak_before_*)
        temp_backups: 是否清理临时备份 (*.bak_tmp_*, *.bak_archive_*)
        snapshot_backups: 是否清理快照/检查点备份
        max_total_mb: 可选的每目录最大备份总量覆盖配置

    Returns:
        清理结果统计字典
    """
    if max_total_mb is None:
        max_total_mb = MAX_TOTAL_BACKUP_MB

    # v3.13.95 修复（问题12）：旧代码 base=USER_DATA_DIR.parent 即整个 %APPDATA%
    # （Roaming）目录，会对系统中所有应用程序的 .bak 文件 os.walk 并删除——
    # 越界误删第三方文件。清理根应锚定在本应用项目/exe 目录（与
    # MAX_TOTAL_BACKUP_MB 的 gaokao_app/crawl 键名对应）。
    base = str(APP_DIR) if APP_DIR else "."
    enabled = {
        "code": code_backups,
        "data": data_backups,
        "temp": temp_backups,
        "snapshot": snapshot_backups,
    }

    # 收集与分组
    backup_files = _iter_backup_files(base, enabled)
    grouped = _group_by_dir_category(backup_files, base)

    # 选出需删除的文件
    to_remove, cat_removed, dir_removed = _select_files_to_remove(
        grouped, max_total_mb, base
    )

    # 执行删除
    total_removed, errors = _perform_removal(to_remove)

    return {
        "total_removed": total_removed,
        "by_category": cat_removed,
        "by_directory": dir_removed,
        "errors": errors,
    }


# ────────────── 演示主程序 ──────────────

if __name__ == "__main__":
    print("=== 备份清理策略演示 ===\n")
    result = cleanup_backups()
    print("=== 清理结果 ===")
    print(f"总共删除: {result['total_removed']} 个备份文件")
    print("\n按类别统计:")
    for cat, count in result["by_category"].items():
        print(f"  {cat}: {count} 个")
    print("\n按目录统计:")
    for dir_name, counts in result["by_directory"].items():
        print(f"  {dir_name or 'root'}: {counts}")
    print("\n错误:")
    if result["errors"]:
        for err in result["errors"]:
            print(f"  - {err}")
    else:
        print("  无错误")
