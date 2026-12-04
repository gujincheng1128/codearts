"""
高考志愿填报助手 - 工具函数模块

提供纯函数工具：冲稳保分类、省份标准化、模糊查询、历年分数/位次提取、
录取数据去重、省份科类匹配、选科组合键、质量评分、院校标签、
格式化展示（方案/选科/统计计数）、趋势分析。

所有函数均为无副作用纯函数，便于单元测试。
依赖关系：仅依赖 config.py 中的常量，不依赖 engine/data_loader 等模块。
"""
from __future__ import annotations


from itertools import permutations
from typing import Optional

from .config import (
    SUBJECT_ABBREV, QUALITY_985, QUALITY_211, QUALITY_LOCAL_CITY,
)

# 东北省会城市集合（用于质量评分加分）
LOCAL_CITIES = frozenset({"哈尔滨", "长春", "沈阳"})


def classify_tier(diff: int, rush_th: int = 25, stable_range: int = 20,
                  safe_upper: int = 80) -> Optional[dict]:
    """依据考生分差划分冲/稳/保三档并给出录取概率区间。

    规则（diff = 考生分 - 院校去年线）：
      冲：-50 ≤ diff < -25（概率20-40%，冲一冲）
      冲：-25 ≤ diff < -5（概率40-60%，冲一冲）
      稳：-5 ≤ diff ≤ 20（概率80-90%，稳妥）
      保：20 < diff ≤ safe_upper（概率90%+，保底）
    超过 safe_upper 的不予推荐（避免浪费志愿位）。
    """
    # 边界处理：非数字/None 输入直接视为不可分类，避免 None > N 触发 TypeError
    if diff is None or not isinstance(diff, (int, float)):
        return None
    if diff > safe_upper:
        return None
    if diff > 20:
        return {"tier": "保", "probability": "90%+"}
    if diff >= -5:
        return {"tier": "稳", "probability": "80-90%"}
    if diff >= -25:
        return {"tier": "冲", "probability": "40-60%"}
    if diff >= -50:
        return {"tier": "冲", "probability": "20-40%"}
    return None


_PROVINCE_SUFFIXES = ("壮族自治区", "回族自治区", "维吾尔自治区", "自治区", "特别行政区", "省", "市")

def normalize_province(province: str) -> str:
    """去除省份/直辖市/自治区后缀，返回简称。长后缀优先匹配，避免误切。"""
    if not province:
        return ""
    for suffix in _PROVINCE_SUFFIXES:
        if province.endswith(suffix):
            province = province[: -len(suffix)]
            break
    return province.strip()


def normalize_category(raw: str) -> str:
    """将各种科类表述统一为 '物理类' 或 '历史类'。"""
    if not raw:
        return "物理类"
    if "历史" in raw or "文科" in raw or "文史" in raw:
        return "历史类"
    return "物理类"


def fuzzy_get(data: dict, key: str, default=None):
    """精确命中后回退到包含匹配，找不到返回 default。空key不触发包含匹配。"""
    if not data or not key:
        return default
    if key in data:
        return data[key]
    for k in data:
        if not k:
            continue
        if key in k or k in key:
            return data[k]
    return default


def fuzzy_match_key(data: dict, category: str) -> str:
    """返回 data 中与 category 匹配的键，无匹配时原样返回 category。空category不触发包含匹配。"""
    if not data or not category:
        return category or ''
    if category in data:
        return category
    for key in data:
        if not key:
            continue
        if category in key or key in category:
            return key
    return category


def get_latest_value(item: dict, dict_key: str, fallback_keys: tuple) -> Optional[int]:
    """从 item 中提取最新年份数值：优先 dict_key 子字典取最大年份，否则回退到 fallback_keys。

    负分数视为无效返回 0；非数字值跳过；空输入返回 None。
    """
    if not isinstance(item, dict):
        return None

    values = item.get(dict_key) or {}
    if isinstance(values, dict) and values:
        try:
            latest_year = max(
                (int(k) for k in values.keys() if str(k).isdigit()),
                default=None,
            )
            if latest_year is not None:
                val = values.get(str(latest_year), values.get(latest_year))
                if isinstance(val, (int, float)):
                    return max(int(val), 0)
        except (ValueError, TypeError):
            pass

    for key in fallback_keys:
        raw = item.get(key)
        if raw is None:
            continue
        try:
            return max(int(float(str(raw).strip())), 0)
        except (ValueError, TypeError):
            continue
    return None


def get_latest_score(item: dict) -> Optional[int]:
    """提取院校历年最低分（最新年份优先）。"""
    return get_latest_value(item, "scores", ("min", "min_score"))


def get_latest_rank(item: dict) -> Optional[int]:
    """提取院校历年最低位次（最新年份优先）。"""
    return get_latest_value(item, "ranks", ("min_section", "min_rank"))


def dedup_admission(data: list) -> list:
    """按 (院校名, 专业组代码, 专业名, 科类) 四元组去重，保留首次出现项。"""
    if not data:
        return []
    seen: set[tuple] = set()
    result: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        key = (item.get("name", ""), item.get("group_code", ""),
               item.get("major_name", ""), item.get("local_type_name", ""))
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def match_province_category(record: dict, province: str, category: str) -> bool:
    """判断记录是否匹配指定省份与科类；记录字段为空时视为通配。"""
    if not isinstance(record, dict):
        return False
    rec_prov = record.get("province", "") or ""
    rec_cat = record.get("local_type_name", record.get("category", "")) or ""
    if not rec_prov and not rec_cat:
        return True
    match_prov = not rec_prov or province in rec_prov or rec_prov in province
    match_cat = not rec_cat or category in rec_cat or rec_cat in category
    return match_prov and match_cat


def make_subject_key(subjects: list) -> str:
    """将选科列表转为简写键，如 ['物理','化学','生物'] -> '物化生'。"""
    return "".join(SUBJECT_ABBREV[s] if s in SUBJECT_ABBREV else s[:1] for s in subjects)


def try_subject_permutations(subject_major: dict, subjects: list) -> Optional[dict]:
    """在 subject_major 表中按选科全排列查找匹配项，命中则返回组合信息。"""
    if not subjects or not isinstance(subject_major, dict):
        return None
    key = make_subject_key(subjects)
    if key in subject_major:
        return {"subjects": subjects, "key": key, **subject_major[key]}
    for perm in permutations(subjects):
        perm_key = make_subject_key(list(perm))
        if perm_key in subject_major:
            return {"subjects": subjects, "key": perm_key, **subject_major[perm_key]}
    return None


def compute_quality_score(f985: bool, f211: bool, city: str) -> int:
    """计算院校质量评分：985/211/东北省会城市加权。"""
    return (
        (QUALITY_985 if f985 else 0)
        + (QUALITY_211 if f211 else 0)
        + (QUALITY_LOCAL_CITY if city in LOCAL_CITIES else 0)
    )


def build_school_tags(s: dict, include_dual: bool = False) -> str:
    """生成院校标签字符串，如 '985/211' 或 '双一流/985/211'。"""
    parts = []
    if include_dual and s.get("dual_class"):
        parts.append("双一流")
    if s.get("f985"):
        parts.append("985")
    if s.get("f211"):
        parts.append("211")
    kzy_tags = s.get("kzy_tags", [])
    if kzy_tags and not parts:
        parts.extend(kzy_tags[:3])
    return "/".join(parts) if parts else "普通"


def build_school_tag_symbol(s: dict) -> str:
    """院校标签符号：985→★，211→◆，其余→空格。"""
    return "★" if s.get("f985") else ("◆" if s.get("f211") else " ")


# ═══════════════ 格式化展示工具 ═══════════════

def format_subject_result(subjects: list, result: dict) -> str:
    """格式化选科-专业对照分析结果为文本。"""
    text = (f"═══════════════════════════════════════════\n"
            f"  选科-专业对照分析\n"
            f"════════════════════════════════════════════\n"
            f"选科组合: {' + '.join(subjects)}\n"
            f"简写: {result.get('key', '')}\n"
            f"专业覆盖率: {result.get('coverage', '未知')}\n\n"
            f"可报专业方向:\n")
    for m in result.get("majors", []):
        text += f"  ● {m}\n"
    if result.get("restricted"):
        text += "\n受限专业:\n"
        for r in result["restricted"]:
            text += f"  ✗ {r}\n"
    text += ("\n════════════════════════════════════════════\n"
             "提示: 各校具体选科要求以招生章程为准\n"
             "════════════════════════════════════════════\n")
    return text


def format_tier(tier_name: str, items: list, prob_range: str,
                tag_builder=None, max_display: int = 20,
                compare_years: Optional[list] = None) -> str:
    """格式化冲/稳/保某一档的院校列表为文本表格，显示院校-专业组-专业及对比年分数。"""
    cmp_years = compare_years or []
    cmp_headers = "".join(f"│ {y[-2:]}年 " for y in cmp_years)

    text = f"{tier_name}（录取概率 {prob_range}）共 {len(items)} 条\n"
    text += f"┌────┬────────────────────────┬────────────────────────┬──────┬──────┬────────┬──────┬──────{cmp_headers}│\n"
    header = f"│ #  │ 院校                   │ 专业组/专业            │ 代码 │ 分差 │ 概率   │ 城市 │ 性质 {cmp_headers}│\n"
    text += header
    text += f"├────┼────────────────────────┼────────────────────────┼──────┼──────┼────────┼──────┼──────{cmp_headers}│\n"
    for i, s in enumerate(items[:max_display], 1):
        name = (s.get("school", "未知")[:22]).ljust(22)
        tag = tag_builder(s) if tag_builder else " "
        code = s.get("school_code", "")[:4].ljust(4)
        diff_val = s.get('diff', 0)
        rank_ratio = s.get('rank_ratio')
        if rank_ratio:
            diff = f"R{rank_ratio:.1f}".rjust(4)
        else:
            diff = (f"{diff_val:+d}" if isinstance(diff_val, int) else f"{diff_val:.2f}").rjust(4)
        prob = s.get("probability", "").ljust(6)
        city = s.get("city", "")[:4].ljust(4)
        nat = s.get("nature", "")[:4].ljust(4)
        group_str = s.get("group", "")[:22].ljust(22)
        scores = s.get("scores", {})
        cmp_vals = ""
        for y in cmp_years:
            v = scores.get(y, "")
            cmp_vals += f"│ {str(v)[:4]:>4} "
        text += f"│ {i:2d} │{tag}{name}│ {group_str}│ {code}│ {diff}│ {prob}│ {city}│ {nat}{cmp_vals}│\n"
        if s.get("major"):
            major_str = f"  {s['major']}"[:22].ljust(22)
            cmp_empty = "".join("│      " for _ in cmp_years)
            text += f"│    │                        │ {major_str}│      │      │        │      │      {cmp_empty}│\n"
    text += f"└────┴────────────────────────┴────────────────────────┴──────┴──────┴────────┴──────┴──────{cmp_headers}┘\n\n"
    return text


def count_user_records(user_adm: dict) -> int:
    """统计用户导入数据条数（支持 list 与 dict 嵌套结构）。"""
    if not user_adm or not isinstance(user_adm, dict):
        return 0
    total = 0
    for cats in user_adm.values():
        if isinstance(cats, list):
            total += len(cats)
        elif isinstance(cats, dict):
            total += sum(len(v) for v in cats.values() if isinstance(v, list))
    return total


def count_plan_records(plans: dict) -> int:
    """统计招生计划条数，结构为 plans[prov][year][cat] = [records]。

    兼容 cat 节点为 list 或 dict 的非常规情况，仅累计 list 节点长度。
    """
    if not isinstance(plans, dict):
        return 0
    total = 0
    for prov_data in plans.values():
        if not isinstance(prov_data, dict):
            continue
        for year_data in prov_data.values():
            if not isinstance(year_data, dict):
                continue
            for cat_data in year_data.values():
                if isinstance(cat_data, list):
                    total += len(cat_data)
                elif isinstance(cat_data, dict):
                    total += sum(len(v) for v in cat_data.values() if isinstance(v, list))
    return total


def analyze_trend(years: list, values: list, data_type: str) -> str:
    """分析历年数据趋势（分数或位次），返回趋势描述文本。

    years     : 年份列表（按时间顺序）
    values    : 对应年份的值列表
    data_type : "分数" 或 "位次"

    返回示例："持续上升（2023~2025：480~520，波动40分）"
    """
    if not years or not values or len(values) < 2:
        return "数据不足"

    try:
        numeric_values = []
        valid_years = []
        for i, v in enumerate(values):
            if v is not None:
                try:
                    numeric_values.append(int(v))
                    valid_years.append(years[i])
                except (ValueError, TypeError):
                    continue
        if len(numeric_values) < 2:
            return "数据不足"

        diffs = [numeric_values[i + 1] - numeric_values[i] for i in range(len(numeric_values) - 1)]
        avg_diff = sum(diffs) / len(diffs)

        if data_type == "位次":
            avg_diff = -avg_diff

        if avg_diff > 5:
            trend = "持续上升"
        elif avg_diff > 1:
            trend = "缓慢上升"
        elif avg_diff > -1:
            trend = "基本稳定"
        elif avg_diff > -5:
            trend = "缓慢下降"
        else:
            trend = "持续下降"

        max_val = max(numeric_values)
        min_val = min(numeric_values)
        range_val = max_val - min_val

        unit = "分" if data_type == "分数" else "位"
        return f"{trend}（{valid_years[0]}~{valid_years[-1]}：{min_val}~{max_val}，波动{range_val}{unit}）"
    except (ValueError, TypeError, IndexError):
        return "数据异常"


def format_diff_str(entry: dict) -> str:
    """安全格式化方案条目的分差文本（位次比优先，否则按分差）。"""
    if not isinstance(entry, dict):
        return "-"
    rank_ratio = entry.get("rank_ratio")
    if rank_ratio:
        try:
            return f"位次比{rank_ratio:.2f}"
        except (TypeError, ValueError):
            return "-"
    diff = entry.get("diff", 0)
    if diff is None:
        return "-"
    if isinstance(diff, int):
        return f"{diff:+d}"
    try:
        return f"{float(diff):+.1f}"
    except (TypeError, ValueError):
        return "-"


_major_data_cache: dict = {}


def clear_major_data_cache():
    """清除专业数据缓存（数据重载后调用）。"""
    global _major_data_cache
    _major_data_cache = {}


def extract_major_data(school_name: str, mt_data: dict) -> dict:
    """从 major_toudang 中提取指定院校的专业历年数据（带缓存索引）。

    使用 mt_data 的 tuple(sorted(keys)) 作为缓存键，避免 id() 复用导致缓存污染。
    """
    try:
        cache_key = tuple(sorted(mt_data.keys())) if isinstance(mt_data, dict) else ()
    except Exception:
        cache_key = ()
    if cache_key not in _major_data_cache:
        index: dict[str, dict] = {}
        for year in mt_data:
            if not isinstance(year, str):
                continue
            for cat in mt_data.get(year, {}):
                for item in mt_data[year].get(cat, []):
                    if not isinstance(item, dict):
                        continue
                    name = item.get("name", "")
                    if name not in index:
                        index[name] = {}
                    major_name = item.get("major_name", "")
                    if major_name not in index[name]:
                        index[name][major_name] = {"years": {}, "categories": set()}
                    index[name][major_name]["years"][year] = {
                        "min": item.get("min", 0),
                        "min_section": item.get("min_section", 0),
                        "category": cat,
                    }
                    index[name][major_name]["categories"].add(cat)
        _major_data_cache[cache_key] = index
    return _major_data_cache[cache_key].get(school_name, {})
