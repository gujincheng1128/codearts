"""
高考志愿填报助手 - 统计分析模块

提供录取数据的质量评分、分布统计和版本比较功能。
所有函数均为无副作用纯函数，便于单元测试。
依赖关系：仅依赖 config.py 中的常量和 typing 模块。
"""

from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

# ────────────── 质量评分 ──────────────

def compute_quality_score(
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
        if _is_local_city(school.get("city", "")):
            score += 0.5

    # 双一流（985/211 的并集，避免 double count）
    if include_dual:
        if _is_flag(school.get("f985")) or _is_flag(school.get("f211")):
            score += 1.0

    return round(score, 2)


def _is_flag(value) -> bool:
    """把 985/211 等标识字段统一转为布尔值。

    权威源（gaokao.cn）用字符串 ``"1"`` / ``"2"`` 表示是/否，
    而 ``"2"`` 在 Python 里是**非空字符串 = truthy**，
    裸判断会让「否」被当成「是」。
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value > 0 and abs(value - 1) < 0.01
    return str(value).strip() in {"1", "True", "true", "yes", "是", "Y", "y", "T", "t"}


def _is_local_city(city: str) -> bool:
    """判断是否为本省会城市。

    与 ``config_region.get_province_full_name``（省份全称）方向相反：
    这里做**城市名归一**，将 ``"哈尔滨市"`` → ``"哈尔滨"``，
    用于 ``LOCAL_CITIES`` 等固定集合比对。
    """
    if not city or not isinstance(city, str):
        return False
    t = city.strip()
    for suf in ("自治州", "地区", "特别行政区", "自治区", "盟", "市", "州", "县", "区"):
        if t.endswith(suf) and len(t) > len(suf):
            t = t[: -len(suf)]
            break
    from .config import LOCAL_CITIES
    return t in LOCAL_CITIES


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

def compare_versions(
    old_data: dict,
    new_data: dict,
    key_fields: Tuple[str, ...] = ("name", "group_code", "major_name", "local_type_name"),
) -> Dict[str, Dict[str, int]]:
    """对比两版数据，统计新增、删除、不变项的数量。

    Args:
        old_data: 旧版数据字典。
        new_data: 新版数据字典。
        key_fields: 用于去重的字段顺序元组。

    Returns:
        字典，键为 ``"new"``、``"deleted"``、``"unchanged"``，值为对应计数的字典。
           每个计数字典再键为 ``"count"``。
    """
    from .dedup import build_dedup_key, dedup_admission

    old_set: Set[Tuple[str, ...]] = set()
    for item in dedup_admission(old_data, key_func=build_dedup_key):
        old_set.add(build_dedup_key(item))

    new_set: Set[Tuple[str, ...]] = set()
    for item in dedup_admission(new_data, key_func=build_dedup_key):
        new_set.add(build_dedup_key(item))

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
    "compute_quality_score",
    "statistics_distribution",
    "compare_versions",
    "_is_flag",
    "_is_local_city",
]