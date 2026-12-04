"""
高考志愿填报助手 - 去重模块

提供基于四元组键的录取数据去重与合并功能。
所有函数均为无副作用纯函数，便于单元测试。
依赖关系：仅依赖 config.py 中的常量和 typing 模块。
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Set, Tuple

# ────────────── 关键字段键 ──────────────


def build_dedup_key(
    item: dict,
    keys: Tuple[str, ...] = ("name", "group_code", "major_name", "local_type_name"),
) -> Tuple[str, ...]:
    """从字典项构建去重使用的四元组键。

    Args:
        item: 录取数据字典项。
        keys: 用于去重的字段顺序元组，默认为
              ``("name", "group_code", "major_name", "local_type_name")``。

    Returns:
        由字段值组成的元组，用于集合判重。
    """
    vals = []
    for k in keys:
        v = item.get(k, "")
        if not isinstance(v, str):
            v = str(v) if v is not None else ""
        vals.append(v)
    return tuple(vals)


# ────────────── 基础去重 ──────────────


def dedup_admission(data: List[dict], key_func: Optional[Callable] = None) -> List[dict]:
    """按 (院校名, 专业组代码, 专业名, 科类) 四元组去重，保留首次出现项。

    使用本地 ``seen`` 集合做 O(1) 判重，消除原 ``any()`` 线性扫描的 O(n²) 开销。
    如需跨调用复用去重缓存，请在调用前使用 ``_seed_dedup_caches`` 预构建缓存并自行传入 ``key_func``。

    Args:
        data: 录取数据列表，每项应为包含院校/专业信息的字典。
        key_func: 自定义键提取函数，若为 None 使用默认 ``build_dedup_key``。

    Returns:
        去重后的数据列表。
    """
    if not data:
        return []

    # 使用默认键提取函数
    if key_func is None:
        key_func = build_dedup_key

    seen: Set[Tuple[str, ...]] = set()
    result: List[dict] = []

    for item in data:
        if not isinstance(item, dict):
            continue
        key = key_func(item)
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


# ────────────── 缓存初始化 ──────────────


def _seed_dedup_caches(
    builtin: dict,
    provinces: Optional[List[str]] = None,
) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
    """从已有数据构建去重集合缓存（覆盖所有年份/科类）。

    返回 ``(mt_dedup, tg_dedup)``：键为 ``(year, category)``，值为已存在记录的去重键集合。
    与原 ``any()``/集合推导式逐次重建相比，缓存只需构建一次，后续每次判重为 O(1)。

    Args:
        builtin: 内置数据字典。
        provinces: 省份列表，若为 None 则使用配置中的默认值。

    Returns:
        元组 ``(mt_dedup, tg_dedup)``，分别对应投档组和专业组的去重缓存。
    """
    from .config import DEFAULT_PROVINCE

    if provinces is None:
        provinces = [DEFAULT_PROVINCE]

    mt_dedup: Dict[str, Set[str]] = {}
    tg_dedup: Dict[str, Set[str]] = {}

    for province in provinces:
        # 投档组去重缓存
        tg_data = builtin.get("toudang_groups", {}).get(province, {})
        mt_keys: Set[str] = set()
        for _yr, yd in tg_data.items():
            if isinstance(yd, dict):
                for entries in yd.values():
                    if isinstance(entries, list):
                        for rec in entries:
                            if isinstance(rec, dict):
                                key = build_dedup_key(rec, ("name", "group_code"))
                                mt_keys.add(key)
        mt_dedup[(province,)] = mt_keys

        # 专业组去重缓存
        tg_data2 = builtin.get("major_toudang", {}).get(province, {})
        tg_keys: Set[str] = set()
        for _yr, yd in tg_data2.items():
            if isinstance(yd, dict):
                for entries in yd.values():
                    if isinstance(entries, list):
                        for rec in entries:
                            if isinstance(rec, dict):
                                key = build_dedup_key(rec, ("name", "group_code"))
                                tg_keys.add(key)
        tg_dedup[(province,)] = tg_keys

    return mt_dedup, tg_dedup


# ────────────── 合并去重 ──────────────


def merge_dedup(
    existing: List[dict],
    new: List[dict],
    policy: str = "keep_new",
) -> List[dict]:
    """合并两个数据集，使用指定策略处理重复项。

    Args:
        existing: 已有数据列表。
        new: 新数据列表。
        policy: 处理策略，可选值：
            - ``"keep_new"``：如有重复，保留新数据（默认）
            - ``"keep_existing"``：如有重复，保留原有数据
            - ``"merge"``：合并重复项的字段值

    Returns:
        合并后的数据列表。
    """
    if not existing:
        return new[:]
    if not new:
        return existing[:]

    # v3.13.95 修复（D-1）：预构建 key→index 映射，重复项替换/合并为 O(1)。
    # 旧实现 keep_new/merge 策略对每个重复项全量重扫 existing 并重算去重键，
    # 大列表全重复时为 O(n²)（分钟级卡顿）；且 merge 策略原地修改 existing
    # 的元素字典，污染调用方原数据，违反模块"无副作用纯函数"承诺。
    key_to_index: Dict[Tuple[str, ...], int] = {}
    result: List[dict] = []
    for item in existing:
        if isinstance(item, dict):
            key_to_index[build_dedup_key(item)] = len(result)
        result.append(item)

    for item in new:
        if not isinstance(item, dict):
            continue
        key = build_dedup_key(item)
        idx = key_to_index.get(key)
        if idx is None:
            result.append(item)
            key_to_index[key] = len(result) - 1
        elif policy == "keep_new":
            # 保留新数据：替换同键旧项
            result[idx] = item
        elif policy == "merge":
            # 合并字段：新数据的非空字段覆盖原有。
            # 复制后合并，不修改调用方的原数据
            merged = dict(result[idx])
            for k, v in item.items():
                if v and k in merged:
                    merged[k] = v
            result[idx] = merged
        # keep_existing：保留原有数据，跳过

    return result


# ────────────── 导出接口 ──────────────

__all__ = [
    "build_dedup_key",
    "dedup_admission",
    "_seed_dedup_caches",
    "merge_dedup",
]
