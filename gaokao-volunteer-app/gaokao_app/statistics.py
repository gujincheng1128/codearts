"""
高考志愿填报助手 - 统计分析模块

提供录取数据的质量评分、分布统计和版本比较功能。
所有函数均为无副作用纯函数，便于单元测试。
依赖关系：仅依赖 config.py 中的常量和 typing 模块。
"""

from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

from .utils import city_key
from .utils import is_flag as _is_flag

# ────────────── 质量评分 ──────────────


def compute_school_quality_score(
    school: dict,
    include_985: bool = True,
    include_211: bool = True,
    include_local_city: bool = True,
    include_dual: bool = False,
) -> float:
    """计算院校质量评分。

    评分规则：
    - 985/211/双一流 等标识每项计 1.0 分
    - 就读本省会城市额外加 0.5 分
    - 普通院校计 0.0 分

    Args:
        school: 院校字典，应包含 ``school_status``、``school_category`` 等键。
        include_985：是否计入 985 标识，默认 True。
        include_211：是否计入 211 标识，默认 True。
        include_local_city：是否计入本省会城市额外加分，默认 True。
        include_dual：是否计入双一流（985/211 的并集），默认 False。

    Returns:
        质量评分（0.0 - 2.0 之间的浮点数）。
    """
    if not isinstance(school, dict):
        return 0.0

    score = 0.0

    # 985 标识
    if include_985:
        if _is_flag(school.get("f985")):
            score += 1.0

    # 211 标识
    if include_211:
        if _is_flag(school.get("f211")):
            score += 1.0

    # 本省会城市额外加分
    if include_local_city:
        if _is_northeast_capital_city(school.get("city", "")):
            score += 0.5

    # 双一流（985/211 的并集，避免 double count）
    if include_dual:
        if _is_flag(school.get("f985")) or _is_flag(school.get("f211")):
            score += 1.0

    return round(score, 2)


def _is_northeast_capital_city(city: str) -> bool:
    """判断是否为东北三省省会城市（哈尔滨/长春/沈阳）。

    使用固定的全局 ``LOCAL_CITIES`` 集合，不随考生省份动态变化。
    函数名保留 ``capital_city`` 而非 ``local_city``，以避免与"相对考生省份的本地城市"混淆。
    城市名归一委托 ``utils.city_key``，消除与 utils 的后缀剥离逻辑重复。
    """
    from .config import LOCAL_CITIES

    return city_key(city) in LOCAL_CITIES


# ────────────── 分数分布统计 ──────────────


def statistics_distribution(
    data: List[dict],
    score_key: str = "min_score",
    category_key: str = "category",
    province_key: str = "province",
) -> Dict[str, Dict[str, Any]]:
    """计算录取数据的分数分布统计。

    Args:
        data: 录取数据列表。
        score_key: 分数字段名，默认 ``"min_score"``。
        category_key: 科类字段名，默认 ``"category"``。
        province_key: 省份字段名，默认 ``"province"``。

    Returns:
        以省份为键，以科类为子键，包含 ``count``、``min``、``max``、``avg`` 的字典。
    """
    from collections import defaultdict

    stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: defaultdict(dict))

    for item in data:
        if not isinstance(item, dict):
            continue
        province = item.get(province_key, "")
        category = item.get(category_key, "")
        score_val = item.get(score_key)

        if score_val is None:
            continue

        try:
            score = float(score_val)
        except (ValueError, TypeError):
            continue

        if province not in stats:
            stats[province] = {}
        if category not in stats[province]:
            stats[province][category] = {
                "count": 0,
                "min": float("inf"),
                "max": float("-inf"),
                "total": 0.0,
            }

        s = stats[province][category]
        s["count"] += 1
        s["min"] = min(s["min"], score)
        s["max"] = max(s["max"], score)
        s["total"] += score

    # 计算平均值并清理无限值
    for province in stats:
        for category in stats[province]:
            s = stats[province][category]
            if s["count"] > 0:
                s["avg"] = round(s["total"] / s["count"], 2)
            else:
                s.pop("avg", None)
            s.pop("total", None)
            # 将 inf 转换为 None
            if s["min"] == float("inf"):
                s["min"] = None
            if s["max"] == float("-inf"):
                s["max"] = None

    return dict(stats)


# ────────────── 版本比较 ──────────────


def _flatten_records(data) -> list:
    """把 list 或嵌套 dict 结构展平为记录列表。

    支持：list[记录]、``{科类: [记录]}``、``{省: {科类: [记录]}}`` 两级嵌套。
    其他类型（None/标量等）返回空列表。
    """
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        records: list = []
        for value in data.values():
            if isinstance(value, list):
                records.extend(value)
            elif isinstance(value, dict):
                for sub in value.values():
                    if isinstance(sub, list):
                        records.extend(sub)
        return records
    return []


def compare_versions(
    old_data,
    new_data,
    key_fields: Tuple[str, ...] = ("name", "group_code", "major_name", "local_type_name"),
) -> Dict[str, Dict[str, int]]:
    """对比两版数据，统计新增、删除、不变项的数量。

    Args:
        old_data: 旧版数据（list[记录] 或嵌套 dict，如 ``{省: {科类: [记录]}}``，
            dict 结构会自动展平为记录列表）。
        new_data: 新版数据（结构同上）。
        key_fields: 用于去重的字段顺序元组。

    Returns:
        字典，键为 ``"new"``、``"deleted"``、``"unchanged"``，值为对应计数的字典。
           每个计数字典再键为 ``"count"``。
    """
    from .dedup import build_dedup_key

    # v3.13.95 修复（S-1）：类型标注原为 dict 但实现按 list 迭代——传 dict 时
    # 迭代的是键字符串，全部被 isinstance(dict) 判断跳过，比较结果恒为全 0，
    # 版本对比功能静默失效。入口统一展平 list/dict 两种合法结构。
    old_records = _flatten_records(old_data)
    new_records = _flatten_records(new_data)

    # v3.13.100 修复（F-13 性能）：旧写法先 dedup_admission 再对每条重算一次
    # build_dedup_key——几十万条记录时 key 计算与临时列表构建全部翻倍。
    # set 本身即可去重，直接集合推导式一次完成，语义完全等价。
    old_set: Set[Tuple[str, ...]] = {
        build_dedup_key(item) for item in old_records if isinstance(item, dict)
    }
    new_set: Set[Tuple[str, ...]] = {
        build_dedup_key(item) for item in new_records if isinstance(item, dict)
    }

    # 新增：在 new 中但不在 old 中
    added = new_set - old_set
    # 删除：在 old 中但不在 new 中
    removed = old_set - new_set
    # 不变：同时存在于两者中
    common = old_set & new_set

    result: Dict[str, Dict[str, int]] = {
        "new": {"count": len(added)},
        "deleted": {"count": len(removed)},
        "unchanged": {"count": len(common)},
    }
    return result


# ────────────── 导出接口 ──────────────

__all__ = [
    "compute_school_quality_score",
    "statistics_distribution",
    "compare_versions",
    "_is_flag",
    "_is_northeast_capital_city",
]
