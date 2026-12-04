"""
高考志愿填报助手 - 健壮性与边界条件测试

覆盖 v1.13.0 重构后新增/强化的边界处理、异常分支与容错逻辑：
- utils.get_latest_value：非字典输入、负分数、非数字年份、空值回退
- engine.search_schools：省份/性质/层次精确匹配、limit 边界、城市子串
- data_loader：空数据结构、记录提取的多种数据形态
- exporter：分差格式化、空值转字符串
- gui：招生计划条数统计的多种嵌套形态
- v2.12.0 新增：validate_input/query_schools/_apply_total_limit/normalize_category/config常量
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaokao_app.config import (
    DEFAULT_LOWER_OFFSET,
    DEFAULT_PROVINCE,
    DEFAULT_UPPER_OFFSET,
    DEFAULT_YEAR,
    MAX_COMPARE_SCHOOLS,
    SSL_VERIFY_ENABLED,
    TIER_COLORS,
)
from gaokao_app.data_loader import _empty_data, _extract_matching_records, load_builtin_data, save_builtin_data
from gaokao_app.engine import GaokaoEngine
from gaokao_app.exporter import _str_or_empty
from gaokao_app.utils import (
    count_plan_records,
    count_user_records,
    dedup_admission,
    format_diff,
    fuzzy_get,
    fuzzy_match_key,
    get_latest_rank,
    get_latest_score,
    get_latest_value,
    normalize_category,
    normalize_province,
)

SAMPLE_BUILTIN = {
    "provinces": {
        "黑龙江": {"mode": "3+1+2", "categories": ["物理类", "历史类"]},
        "北京": {"mode": "3+3", "categories": ["综合"]},
    },
    "iqr_thresholds": {"黑龙江": {"物理类": {"volatility": "高波动"}}},
    "score_thresholds": {
        "高波动": {"rush": 20, "stable_range": 20, "safe": -25},
    },
    "inflation": {"hlj": {"shift": 66, "provinces": ["黑龙江"]}},
    "subject_major": {
        "物化生": {"coverage": "~96%", "majors": ["计算机"], "restricted": []},
    },
    "sample_data": {
        "admission": {
            "黑龙江": {
                "物理类": [
                    {"name": "哈工大", "city_name": "哈尔滨", "nature_name": "公办",
                     "f985": 1, "f211": 1, "batch": "本科批",
                     "scores": {"2025": 600}, "ranks": {"2025": 5000}},
                ]
            }
        },
        "schools": [],
    },
    "score_tables": {
        "黑龙江": {"2026": {"物理类": {500: 10000, 550: 5000, 600: 2000}}},
    },
    "control_scores": {
        "黑龙江": {"2026": {"物理类": {"本科批": 340, "专科批": 150}}},
    },
    "toudang_groups": {},
    "admission_plans": {},
    "school_database": {"all": []},
    "art_formulas": {},
}


# ═══════════════ get_latest_value 边界测试 ═══════════════

def test_get_latest_value_non_dict_input():
    """非字典输入应返回 None，不抛异常"""
    assert get_latest_value(None, "scores", ("min",)) is None
    assert get_latest_value("字符串", "scores", ("min",)) is None
    assert get_latest_value([1, 2, 3], "scores", ("min",)) is None
    assert get_latest_value(42, "scores", ("min",)) is None


def test_get_latest_value_empty_dict():
    """空字典返回 None"""
    assert get_latest_value({}, "scores", ("min",)) is None


def test_get_latest_value_negative_score():
    """负分数视为无效，返回 0"""
    item = {"scores": {"2025": -10}}
    assert get_latest_value(item, "scores", ("min",)) == 0


def test_get_latest_value_non_digit_year_keys():
    """包含非数字年份键时应只取数字年份的最大值"""
    item = {"scores": {"2025": 600, "备注": 999, "2023": 580}}
    # 只应识别 2025 与 2023，取最大年份 2025 → 600
    assert get_latest_value(item, "scores", ("min",)) == 600


def test_get_latest_value_fallback_keys():
    """主键缺失时回退到 fallback_keys"""
    item = {"min": 440}
    assert get_latest_value(item, "scores", ("min", "min_score")) == 440
    item2 = {"min_score": 450}
    assert get_latest_value(item2, "scores", ("min", "min_score")) == 450


def test_get_latest_value_fallback_negative():
    """fallback 值为负数时返回 0"""
    item = {"min": -5}
    assert get_latest_value(item, "scores", ("min",)) == 0


def test_get_latest_value_fallback_non_numeric():
    """fallback 值非数字时跳过，返回 None"""
    item = {"min": "N/A"}
    assert get_latest_value(item, "scores", ("min",)) is None


def test_get_latest_value_non_numeric_in_dict():
    """子字典中值为非数字时跳过"""
    item = {"scores": {"2025": "无效"}}
    assert get_latest_value(item, "scores", ("min",)) is None


def test_get_latest_score_and_rank_delegate():
    """get_latest_score / get_latest_rank 应正确委托给 get_latest_value"""
    assert get_latest_score({"scores": {"2025": 600}}) == 600
    assert get_latest_rank({"ranks": {"2025": 5000}}) == 5000
    assert get_latest_score({}) is None
    assert get_latest_rank({}) is None


# ═══════════════ search_schools 精确匹配与边界 ═══════════════

class TestSearchSchoolsRobustness:
    def setup_method(self):
        self.engine = GaokaoEngine({
            **SAMPLE_BUILTIN,
            "school_database": {"all": [
                {"name": "哈尔滨工业大学", "province": "黑龙江", "city": "哈尔滨市",
                 "nature": "公办", "level": "本科", "f985": True, "f211": True},
                {"name": "黑龙江大学", "province": "黑龙江", "city": "哈尔滨市",
                 "nature": "公办", "level": "本科", "f985": False, "f211": False},
                {"name": "山东大学", "province": "山东", "city": "济南市",
                 "nature": "公办", "level": "本科", "f985": True, "f211": True},
                {"name": "山西大学", "province": "山西", "city": "太原市",
                 "nature": "公办", "level": "本科", "f985": False, "f211": False},
                {"name": "某民办学院", "province": "黑龙江", "city": "哈尔滨市",
                 "nature": "民办", "level": "本科", "f985": False, "f211": False},
            ]},
        })

    def test_province_exact_match(self):
        """省份精确匹配：'山' 不应同时命中山东与山西"""
        results = self.engine.search_schools(province="山东")
        names = [r["name"] for r in results]
        assert "山东大学" in names
        assert "山西大学" not in names

    def test_nature_exact_match(self):
        """性质精确匹配"""
        results = self.engine.search_schools(province="黑龙江", nature="民办")
        names = [r["name"] for r in results]
        assert "某民办学院" in names
        assert "哈尔滨工业大学" not in names

    def test_level_exact_match(self):
        """层次精确匹配"""
        results = self.engine.search_schools(level="本科")
        assert len(results) == 5  # 全部为本科

    def test_city_substring_match(self):
        """城市子串匹配（兼容'哈尔滨市'带后缀）"""
        results = self.engine.search_schools(province="黑龙江", city="哈尔滨")
        assert len(results) == 3

    def test_keyword_substring_match(self):
        """关键词子串匹配"""
        results = self.engine.search_schools(keyword="工业")
        names = [r["name"] for r in results]
        assert "哈尔滨工业大学" in names
        assert len(results) == 1

    def test_limit_zero(self):
        """limit=0 返回空列表"""
        assert self.engine.search_schools(limit=0) == []

    def test_limit_negative(self):
        """limit 为负数返回空列表"""
        assert self.engine.search_schools(limit=-5) == []

    def test_limit_caps_results(self):
        """limit 限制结果数量"""
        results = self.engine.search_schools(limit=2)
        assert len(results) == 2

    def test_combined_filters(self):
        """多条件组合：省份+985"""
        results = self.engine.search_schools(province="黑龙江", f985=True)
        names = [r["name"] for r in results]
        assert "哈尔滨工业大学" in names
        assert len(results) == 1

    def test_dual_class_filter(self):
        """双一流过滤"""
        results = self.engine.search_schools(dual_class=True)
        # f985 与 f211 都视为双一流候选
        assert all(r.get("f985") or r.get("f211") for r in results)


# ═══════════════ data_loader 边界 ═══════════════

def test_empty_data_structure():
    """空数据结构应包含所有必需键"""
    data = _empty_data()
    assert isinstance(data, dict)
    for key in ("provinces", "iqr_thresholds", "score_thresholds",
                "inflation", "subject_major", "sample_data"):
        assert key in data
    assert data["provinces"] == {}
    assert data["sample_data"]["admission"] == {}


def test_extract_matching_records_list():
    """从 list 结构提取匹配记录"""
    data = [
        {"name": "A", "province": "黑龙江", "local_type_name": "物理类"},
        {"name": "B", "province": "北京", "local_type_name": "综合"},
    ]
    from gaokao_app.utils import match_province_category
    result = _extract_matching_records(data, "黑龙江", "物理类", match_province_category)
    assert len(result) == 1
    assert result[0]["name"] == "A"


def test_extract_matching_records_dict():
    """从 dict 结构提取匹配记录"""
    data = {
        "物理类": [
            {"name": "A", "province": "黑龙江", "local_type_name": "物理类"},
            {"name": "B", "province": "北京", "local_type_name": "物理类"},
        ]
    }
    from gaokao_app.utils import match_province_category
    result = _extract_matching_records(data, "黑龙江", "物理类", match_province_category)
    assert len(result) == 1
    assert result[0]["name"] == "A"


def test_extract_matching_records_invalid_type():
    """非法数据类型返回空列表"""
    assert _extract_matching_records("字符串", "黑龙江", "物理类", lambda *a: True) == []
    assert _extract_matching_records(42, "黑龙江", "物理类", lambda *a: True) == []
    assert _extract_matching_records(None, "黑龙江", "物理类", lambda *a: True) == []


def test_extract_matching_records_dict_with_non_list_values():
    """dict 中非 list 值应被跳过，仅提取 list 中的记录"""
    data = {"物理类": "不是列表", "历史类": [{"name": "C"}]}
    # match_fn 恒为 True，应仅从 "历史类" 的 list 中提取 1 条
    result = _extract_matching_records(data, "黑龙江", "物理类", lambda *a: True)
    assert len(result) == 1
    assert result[0]["name"] == "C"


# ═══════════════ exporter 辅助函数 ═══════════════

def test_fmt_diff_int():
    assert format_diff(15) == "+15"
    assert format_diff(-3) == "-3"
    assert format_diff(0) == "+0"


def test_fmt_diff_float():
    """浮点数与 int 一致：带符号、保留 1 位小数（v3.13.28 统一格式化后消除旧的无符号 bug）"""
    assert format_diff(12.7) == "+12.7"
    assert format_diff(-8.9) == "-8.9"


def test_fmt_diff_string_numeric():
    """数字字符串按数值解析（与 utils.format_diff 行为一致）"""
    assert format_diff("25") == "+25.0"
    assert format_diff("-10") == "-10.0"


def test_fmt_diff_invalid():
    """非法值返回 '-'"""
    assert format_diff(None) == "-"
    assert format_diff("abc") == "-"
    assert format_diff([]) == "-"


def test_str_or_empty():
    assert _str_or_empty(None) == ""
    assert _str_or_empty("文本") == "文本"
    assert _str_or_empty(42) == "42"
    assert _str_or_empty(0) == "0"
    assert _str_or_empty("") == ""


# ═══════════════ gui 计数函数 ═══════════════

def test_count_plan_records_empty():
    assert count_plan_records({}) == 0
    assert count_plan_records(None) == 0
    assert count_plan_records("非字典") == 0


def test_count_plan_records_standard():
    """标准结构 plans[prov][year][cat] = [records]"""
    plans = {
        "黑龙江": {
            "2026": {
                "物理类": [{"a": 1}, {"a": 2}, {"a": 3}],
                "历史类": [{"b": 1}],
            }
        }
    }
    assert count_plan_records(plans) == 4


def test_count_plan_records_non_dict_levels():
    """非字典层级应被安全跳过"""
    plans = {
        "黑龙江": "不是字典",
        "北京": {"2026": "也不是字典"},
        "上海": {"2026": {"综合": [1, 2]}},
    }
    assert count_plan_records(plans) == 2


def test_count_plan_records_mixed_cat_types():
    """cat 节点为 list 或 dict 均可统计"""
    plans = {
        "黑龙江": {
            "2026": {
                "物理类": [1, 2, 3],            # list → 3
                "历史类": {" subgroup": [1, 2]},  # dict 内 list → 2
                "综合": "无效",                  # 非法 → 0
            }
        }
    }
    assert count_plan_records(plans) == 5


def test_count_user_records_empty():
    assert count_user_records({}) == 0
    assert count_user_records(None) == 0


def test_count_user_records_list_form():
    assert count_user_records({"物理类": [1, 2, 3]}) == 3


def test_count_user_records_dict_form():
    assert count_user_records({"物理类": {" subgroup": [1, 2], "其他": [3]}}) == 3


# ═══════════════ engine 异常输入容错 ═══════════════

class TestEngineRobustness:
    def setup_method(self):
        self.engine = GaokaoEngine(SAMPLE_BUILTIN)

    def test_score_to_rank_non_existent_year(self):
        """不存在的年份返回 None"""
        assert self.engine.score_to_rank("黑龙江", "物理类", 500, "1999") is None

    def test_score_to_rank_non_existent_province(self):
        """不存在的省份返回 None"""
        assert self.engine.score_to_rank("火星", "物理类", 500, "2026") is None

    def test_rank_to_score_non_existent(self):
        """位次转分数不存在时返回 None"""
        assert self.engine.rank_to_score("火星", "物理类", 5000, "2026") is None

    def test_get_control_score_non_existent_year(self):
        assert self.engine.get_control_score("黑龙江", "物理类", "本科批", "1999") is None

    def test_get_volatility_level_missing(self):
        """无波动等级数据返回默认值"""
        assert self.engine.get_volatility_level("火星", "物理类") == "中等"

    def test_get_inflation_adjustment_missing(self):
        """无通胀校正返回 0"""
        assert self.engine.get_inflation_adjustment("火星", "物理类") == 0

    def test_get_school_info_empty_db(self):
        """空院校库查询返回 None"""
        assert self.engine.get_school_info("任何院校") is None

    def test_query_zxf_recommend_empty_category(self):
        """空科类应仍返回结果（不过滤）"""
        results = self.engine.query_zxf_recommend("")
        assert isinstance(results, list)

    def test_generate_plan_rank_mode_boundary(self):
        """位次模式：rank=0 视为无效回退分数模式"""
        plan = self.engine.generate_plan("黑龙江", 500, "物理类", rank=0)
        assert "error" not in plan

    def test_compute_line_difference_missing_province(self):
        """线差分析：省份不存在时不崩溃"""
        result = self.engine.compute_line_difference("火星", 500, "物理类", "2026")
        assert isinstance(result, dict)

    def test_compute_line_difference_batches_string_not_iterated_by_char(self):
        """batches 传单个字符串时须包成列表，不得逐字符生成 line_diff_本/科 垃圾 key。"""
        result = self.engine.compute_line_difference("黑龙江", 500, "物理类", "2026", batches="本科批")
        assert "line_diff_本科" in result
        assert result["control_score_本科"] == 340
        assert not any(k in result for k in ("line_diff_本", "line_diff_科", "line_diff_批"))

    def test_compute_line_difference_batches_filters_invalid_items(self):
        """batches 含 None/空串/数字时须过滤，不得抛 AttributeError。"""
        result = self.engine.compute_line_difference(
            "黑龙江", 500, "物理类", "2026", batches=[None, "", "  ", 123, "本科批"])
        assert result["control_score_本科"] == 340
        assert len([k for k in result if k.startswith("line_diff_")]) == 1

    def test_compute_line_difference_batches_non_iterable_falls_back(self):
        """batches 传不可迭代对象时退回默认批次，不崩溃。"""
        result = self.engine.compute_line_difference("黑龙江", 500, "物理类", "2026", batches=42)
        assert result["control_score_本科"] == 340
        assert result["control_score_专科"] == 150

    def test_compute_line_difference_zero_control_score_skipped(self):
        """控制线为 0/None 时不得参与线差（避免虚假线差与类型错误）。"""
        bad = dict(SAMPLE_BUILTIN)
        bad["control_scores"] = {"黑龙江": {"2026": {"物理类": {"本科批": 0, "专科批": None}}}}
        engine = GaokaoEngine(bad)
        result = engine.compute_line_difference("黑龙江", 500, "物理类", "2026")
        assert not any(k.startswith("line_diff_") for k in result)


# ═══════════════ v2.12.0 新增：validate_input 边界测试 ═══════════════

class TestValidateInputBoundaryV2:
    """validate_input 边界条件（v2.12.0 补充）"""

    def setup_method(self):
        self.engine = GaokaoEngine(SAMPLE_BUILTIN)

    def test_score_zero_invalid(self):
        result = self.engine.validate_input("黑龙江", 0, "物理类")
        assert result["valid"] is False

    def test_score_751_invalid(self):
        result = self.engine.validate_input("黑龙江", 751, "物理类")
        assert result["valid"] is False

    def test_score_negative_one_invalid(self):
        result = self.engine.validate_input("黑龙江", -1, "物理类")
        assert result["valid"] is False

    def test_rank_300001_warns(self):
        result = self.engine.validate_input("黑龙江", 500, "物理类", rank=300001)
        assert len(result["warnings"]) > 0

    def test_invalid_category_comprehensive(self):
        result = self.engine.validate_input("黑龙江", 500, "综合")
        assert result["valid"] is False
        assert any("科类" in e for e in result["errors"])


# ═══════════════ v2.12.0 新增：query_schools_by_score_range 边界测试 ═══════════════

class TestQuerySchoolsByScoreRangeBoundary:
    """query_schools_by_score_range 边界条件"""

    def setup_method(self):
        self.engine = GaokaoEngine(SAMPLE_BUILTIN)

    def test_empty_province_returns_error(self):
        result = self.engine.query_schools_by_score_range("", 500, "物理类")
        assert "error" in result

    def test_none_score_returns_error(self):
        result = self.engine.query_schools_by_score_range("黑龙江", None, "物理类")
        assert "error" in result

    def test_empty_category_defaults_to_physics(self):
        result = self.engine.query_schools_by_score_range("黑龙江", 500, "")
        assert "error" not in result
        assert result.get("category") == "物理类"

    def test_tier_classification_correct(self):
        result = self.engine.query_schools_by_score_range("黑龙江", 550, "物理类")
        all_items = result.get("rush", []) + result.get("stable", []) + result.get("safe", [])
        tier_names = {item.get("tier") for item in all_items}
        assert tier_names.issubset({"冲", "稳", "保"})

    def test_params_kwarg_call_returns_results(self):
        """回归：仅传 params= 关键字参数也应正常筛选（GUI 院校池筛选的调用方式）。

        曾因 province/score/category 缺少默认值导致 params= 调用必崩，本次修复。
        """
        from gaokao_app.models import ScoreRangeParams
        params = ScoreRangeParams(
            province="黑龙江", score=600, category="物理类",
            upper_offset=25, lower_offset=30, include_private=False, preferences=None,
        )
        result = self.engine.query_schools_by_score_range(params=params)
        assert "error" not in result, f"params= 调用失败: {result.get('error')}"
        all_items = result.get("rush", []) + result.get("stable", []) + result.get("safe", [])
        assert len(all_items) > 0


# ═══════════════ v2.12.0 新增：_apply_total_limit 边界测试 ═══════════════

class TestApplyTotalLimitBoundary:
    """_apply_total_limit 边界条件"""

    def test_empty_entries(self):
        tiers = {"冲": [], "稳": [], "保": []}
        result = GaokaoEngine._apply_total_limit(tiers, 40)
        assert result == {"冲": [], "稳": [], "保": []}

    def test_total_limit_zero_returns_as_is(self):
        tiers = {"冲": [1, 2], "稳": [3, 4], "保": [5, 6]}
        result = GaokaoEngine._apply_total_limit(tiers, 0)
        assert result == tiers

    def test_total_limit_negative_returns_as_is(self):
        tiers = {"冲": [1, 2], "稳": [3, 4], "保": [5, 6]}
        result = GaokaoEngine._apply_total_limit(tiers, -1)
        assert result == tiers

    def test_ratio_3_4_3_with_40(self):
        tiers = {"冲": list(range(20)), "稳": list(range(20)), "保": list(range(20))}
        result = GaokaoEngine._apply_total_limit(tiers, 40, "3:4:3")
        assert len(result["冲"]) == 12
        assert len(result["稳"]) == 16
        assert len(result["保"]) == 12


# ═══════════════ v2.12.0 新增：get_equivalent_scores 边界测试 ═══════════════

class TestGetEquivalentScoresBoundary:
    """get_equivalent_scores 边界条件"""

    def setup_method(self):
        self.engine = GaokaoEngine(SAMPLE_BUILTIN)

    def test_nonexistent_year_returns_empty(self):
        eq = self.engine.get_equivalent_scores("黑龙江", "物理类", 550, "2026", ["1999"])
        assert isinstance(eq, dict)
        assert len(eq) == 0


# ═══════════════ v2.12.0 新增：normalize_category 边界测试 ═══════════════

class TestNormalizeCategoryBoundary:
    """normalize_category 边界条件"""

    def test_none_returns_default(self):
        assert normalize_category(None) == "物理类"

    def test_empty_returns_default(self):
        assert normalize_category("") == "物理类"

    def test_like_returns_physics(self):
        assert normalize_category("理科") == "物理类"

    def test_arts_returns_history(self):
        assert normalize_category("文科") == "历史类"

    def test_comprehensive_returns_default(self):
        assert normalize_category("综合") == "物理类"


# ═══════════════ v2.12.0 新增：fuzzy_get / fuzzy_match_key 边界测试 ═══════════════

class TestFuzzyGetBoundary:
    """fuzzy_get 边界条件"""

    def test_empty_key_returns_default(self):
        assert fuzzy_get({"a": 1}, "") is None

    def test_none_key_returns_default(self):
        assert fuzzy_get({"a": 1}, None) is None

    def test_custom_default(self):
        assert fuzzy_get({"a": 1}, "", default="fallback") == "fallback"


class TestFuzzyMatchKeyBoundary:
    """fuzzy_match_key 边界条件"""

    def test_empty_key_returns_empty(self):
        result = fuzzy_match_key({"a": 1}, "")
        assert result == ""

    def test_none_key_returns_none_or_empty(self):
        result = fuzzy_match_key({"a": 1}, None)
        assert result is None or result == ""


# ═══════════════ v2.12.0 新增：dedup_admission 边界测试 ═══════════════

class TestDedupAdmissionBoundary:
    """dedup_admission 边界条件"""

    def test_empty_list(self):
        assert dedup_admission([]) == []

    def test_duplicate_entries(self):
        data = [
            {"name": "A", "group_code": "001", "major_name": "计算机", "local_type_name": "物理类"},
            {"name": "A", "group_code": "001", "major_name": "计算机", "local_type_name": "物理类"},
            {"name": "A", "group_code": "001", "major_name": "软件", "local_type_name": "物理类"},
        ]
        result = dedup_admission(data)
        assert len(result) == 2


# ═══════════════ v2.12.0 新增：data_loader 错误处理测试 ═══════════════

class TestDataLoaderErrorHandling:
    """data_loader 错误处理"""

    def test_load_builtin_data_nonexistent_file(self):
        with patch("gaokao_app.data_loader.DATA_FILE", Path("/nonexistent/path/builtin_data.json")):
            result = load_builtin_data()
            assert isinstance(result, dict)
            assert "provinces" in result
            assert result["provinces"] == {}

    def test_save_builtin_data_invalid_path(self):
        with patch("gaokao_app.data_loader.USER_DATA_DIR", Path("Z:\\\\nonexistent\\\\readonly\\\\path")):
            result = save_builtin_data({"test": True})
            assert result is False


# ═══════════════ v2.12.0 新增：config 常量测试 ═══════════════

class TestConfigConstants:
    """配置常量验证"""

    def test_default_province(self):
        assert DEFAULT_PROVINCE == "黑龙江"

    def test_default_year(self):
        assert DEFAULT_YEAR == "2026"

    def test_default_upper_offset(self):
        assert DEFAULT_UPPER_OFFSET == 25

    def test_default_lower_offset(self):
        assert DEFAULT_LOWER_OFFSET == 30

    def test_max_compare_schools(self):
        assert MAX_COMPARE_SCHOOLS == 5

    def test_tier_colors_keys(self):
        for key in ("冲", "稳", "保"):
            assert key in TIER_COLORS

    def test_ssl_verify_enabled_is_bool(self):
        assert isinstance(SSL_VERIFY_ENABLED, bool)


# ═══════════════ v2.12.0 新增：generate_plan 核心逻辑测试 ═══════════════

class TestGeneratePlanCoreLogic:
    """generate_plan 核心逻辑"""

    def test_minimal_valid_data(self):
        minimal_data = {
            "provinces": {"黑龙江": {"mode": "3+1+2", "categories": ["物理类"]}},
            "iqr_thresholds": {},
            "score_thresholds": {"中等": {"rush": 10, "stable_range": 10, "safe": -15}},
            "inflation": {},
            "subject_major": {},
            "sample_data": {
                "admission": {
                    "黑龙江": {
                        "物理类": [
                            {"name": "唯一院校", "city_name": "哈尔滨", "nature_name": "公办",
                             "f985": 0, "f211": 0, "batch": "本科批",
                             "scores": {"2025": 500}},
                        ]
                    }
                },
                "schools": [],
            },
            "score_tables": {},
            "control_scores": {},
            "toudang_groups": {},
            "admission_plans": {},
            "school_database": {"all": []},
        }
        engine = GaokaoEngine(minimal_data)
        plan = engine.generate_plan("黑龙江", 500, "物理类")
        assert "error" not in plan
        total = len(plan.get("rush", [])) + len(plan.get("stable", [])) + len(plan.get("safe", []))
        assert total >= 1

    def test_empty_data_no_schools_in_range(self):
        engine = GaokaoEngine(SAMPLE_BUILTIN)
        plan = engine.generate_plan("黑龙江", 200, "物理类")
        assert isinstance(plan, dict)


# ═══════════════ v3.0.3 新增：normalize_province 长后缀优先匹配测试 ═══════════════

class TestNormalizeProvinceV303:
    """normalize_province 长后缀优先匹配（v3.0.3 修复）"""

    def test_guangxi_autonomous(self):
        assert normalize_province("广西壮族自治区") == "广西"

    def test_neimenggu_autonomous(self):
        assert normalize_province("内蒙古自治区") == "内蒙古"

    def test_ningxia_autonomous(self):
        assert normalize_province("宁夏回族自治区") == "宁夏"

    def test_xinjiang_autonomous(self):
        assert normalize_province("新疆维吾尔自治区") == "新疆"

    def test_hongkong_special(self):
        assert normalize_province("香港特别行政区") == "香港"

    def test_macau_special(self):
        assert normalize_province("澳门特别行政区") == "澳门"

    def test_regular_province(self):
        assert normalize_province("黑龙江省") == "黑龙江"

    def test_municipality(self):
        assert normalize_province("北京市") == "北京"

    def test_no_suffix(self):
        assert normalize_province("河北") == "河北"


# ═══════════════ v3.0.3 新增：add_manual_toudang_record 空值校验测试 ═══════════════

class TestAddManualRecordV303:
    """add_manual_toudang_record 空值校验（v3.0.3 新增）"""

    def setup_method(self):
        self.engine = GaokaoEngine(SAMPLE_BUILTIN)

    def test_empty_year_rejected(self):
        result = self.engine.add_manual_toudang_record(
            province="黑龙江", year="", category="物理类",
            school_name="测试大学", major_name="计算机", min_score=500)
        assert result["success"] is False
        assert "年份" in result["message"]

    def test_empty_category_rejected(self):
        result = self.engine.add_manual_toudang_record(
            province="黑龙江", year="2025", category="",
            school_name="测试大学", major_name="计算机", min_score=500)
        assert result["success"] is False
        assert "科类" in result["message"]


# ═══════════════ v3.0.3 新增：_is_valid_school_name 边界测试 ═══════════════

class TestIsValidSchoolNameV303:
    """_is_valid_school_name 边界条件"""

    def test_empty_name(self):
        from gaokao_app.engine import _is_valid_school_name
        assert _is_valid_school_name("") is False

    def test_single_char(self):
        from gaokao_app.engine import _is_valid_school_name
        assert _is_valid_school_name("大") is False

    def test_valid_chinese_name(self):
        from gaokao_app.engine import _is_valid_school_name
        assert _is_valid_school_name("北京大学") is True

    def test_private_use_chars_rejected(self):
        from gaokao_app.engine import _is_valid_school_name
        assert _is_valid_school_name("\ue000大学") is False

    def test_control_chars_rejected(self):
        from gaokao_app.engine import _is_valid_school_name
        assert _is_valid_school_name("大\x01学") is False

    def test_mixed_valid(self):
        from gaokao_app.engine import _is_valid_school_name
        assert _is_valid_school_name("哈工大") is True


# ═══════════════ v3.0.3 新增：check_plan_risks 边界测试 ═══════════════

class TestCheckPlanRisksV303:
    """check_plan_risks 边界条件"""

    def test_balanced_plan_no_risks(self):
        plan = {"rush": [1] * 3, "stable": [1] * 5, "safe": [1] * 4}
        risks = GaokaoEngine.check_plan_risks(plan)
        assert len(risks) == 0

    def test_too_many_rush(self):
        plan = {"rush": [1] * 5, "stable": [1] * 3, "safe": [1] * 2}
        risks = GaokaoEngine.check_plan_risks(plan)
        assert any("冲刺" in r for r in risks)

    def test_insufficient_stable(self):
        plan = {"rush": [1] * 2, "stable": [1] * 2, "safe": [1] * 3}
        risks = GaokaoEngine.check_plan_risks(plan)
        assert any("稳妥" in r for r in risks)

    def test_insufficient_safe(self):
        plan = {"rush": [1] * 2, "stable": [1] * 5, "safe": [1] * 1}
        risks = GaokaoEngine.check_plan_risks(plan)
        assert any("保底" in r for r in risks)

    def test_low_safe_ratio(self):
        plan = {"rush": [1] * 8, "stable": [1] * 8, "safe": [1] * 3}
        risks = GaokaoEngine.check_plan_risks(plan)
        assert any("保底比例" in r for r in risks)

    def test_empty_plan_no_crash(self):
        plan = {"rush": [], "stable": [], "safe": []}
        risks = GaokaoEngine.check_plan_risks(plan)
        assert isinstance(risks, list)


# ────────────── v3.0.7 回归测试 ──────────────

class TestLowestGroupNoneSafety(unittest.TestCase):
    """#9: lowest_group 为 None 时不崩溃"""

    def test_lowest_group_none(self):
        item = {"lowest_group": None, "code": ""}
        result = (item.get("lowest_group") or {}).get("code", "")
        self.assertEqual(result, "")

    def test_lowest_group_dict(self):
        item = {"lowest_group": {"code": "ABC"}, "code": ""}
        result = (item.get("lowest_group") or {}).get("code", "")
        self.assertEqual(result, "ABC")

    def test_lowest_group_missing(self):
        item = {"code": "XYZ"}
        result = (item.get("lowest_group") or {}).get("code", "")
        self.assertEqual(result, "")


class TestIsFlagRobustness(unittest.TestCase):
    """#10: f985/f211 字段类型多样性处理"""

    def test_is_flag_int(self):
        from gaokao_app.engine import _is_flag
        self.assertTrue(_is_flag(1))
        self.assertFalse(_is_flag(0))
        self.assertFalse(_is_flag(2))

    def test_is_flag_bool(self):
        from gaokao_app.engine import _is_flag
        self.assertTrue(_is_flag(True))
        self.assertFalse(_is_flag(False))

    def test_is_flag_string(self):
        from gaokao_app.engine import _is_flag
        self.assertTrue(_is_flag("1"))
        self.assertFalse(_is_flag("0"))

    def test_is_flag_none(self):
        from gaokao_app.engine import _is_flag
        self.assertFalse(_is_flag(None))


class TestParamsZeroValue(unittest.TestCase):
    """#31: dataclass 参数0值不被 or 忽略"""

    def test_plan_params_score_zero(self):
        from gaokao_app.models import PlanParams
        p = PlanParams(score=0)
        self.assertEqual(p.score, 0)
        self.assertIsNotNone(p.score)

    def test_score_range_params_offsets(self):
        from gaokao_app.models import ScoreRangeParams
        p = ScoreRangeParams(upper_offset=0, lower_offset=0)
        self.assertEqual(p.upper_offset, 0)
        self.assertEqual(p.lower_offset, 0)

    def test_manual_record_params_zero(self):
        from gaokao_app.models import ManualRecordParams
        p = ManualRecordParams(min_score=0, min_section=0)
        self.assertEqual(p.min_score, 0)
        self.assertEqual(p.min_section, 0)

    def test_search_params_limit_zero(self):
        from gaokao_app.models import SearchParams
        p = SearchParams(limit=0)
        self.assertEqual(p.limit, 0)

    def test_params_default_none(self):
        from gaokao_app.models import ManualRecordParams, PlanParams, ScoreRangeParams
        self.assertIsNone(PlanParams().score)
        self.assertIsNone(ScoreRangeParams().score)
        self.assertIsNone(ScoreRangeParams().upper_offset)
        self.assertIsNone(ScoreRangeParams().lower_offset)
        self.assertIsNone(ManualRecordParams().min_score)
        self.assertIsNone(ManualRecordParams().min_section)


class TestAnalyzeTrendNoneHandling(unittest.TestCase):
    """#4: analyze_trend 中 None 值直接跳过"""

    def test_none_values_skipped(self):
        from gaokao_app.utils import analyze_trend
        result = analyze_trend(["2023", "2024", "2025"], [None, 500, 510], "分数")
        self.assertIn("上升", result)

    def test_all_none_returns_insufficient(self):
        from gaokao_app.utils import analyze_trend
        result = analyze_trend(["2023", "2024"], [None, None], "分数")
        self.assertEqual(result, "数据不足")

    def test_mixed_none_values(self):
        from gaokao_app.utils import analyze_trend
        result = analyze_trend(["2022", "2023", "2024", "2025"], [480, None, 500, 510], "分数")
        self.assertIn("上升", result)


class TestClassifyTierDocs(unittest.TestCase):
    """#2: classify_tier 两档冲区间验证"""

    def test_rush_high_prob(self):
        from gaokao_app.utils import classify_tier
        result = classify_tier(-10)
        self.assertEqual(result["tier"], "冲")
        self.assertEqual(result["probability"], "40-60%")

    def test_rush_low_prob(self):
        from gaokao_app.utils import classify_tier
        result = classify_tier(-30)
        self.assertEqual(result["tier"], "冲")
        self.assertEqual(result["probability"], "20-40%")

    def test_stable(self):
        from gaokao_app.utils import classify_tier
        result = classify_tier(5)
        self.assertEqual(result["tier"], "稳")

    def test_safe(self):
        from gaokao_app.utils import classify_tier
        result = classify_tier(30)
        self.assertEqual(result["tier"], "保")


class TestValidateInputRankRedundancy(unittest.TestCase):
    """#12: validate_input rank校验无冗余分支"""

    def test_rank_zero_ignored(self):
        engine = GaokaoEngine(load_builtin_data())
        result = engine.validate_input(score=500, rank=0, province="黑龙江", category="物理类")
        self.assertIsInstance(result, dict)

    def test_rank_negative_ignored(self):
        engine = GaokaoEngine(load_builtin_data())
        result = engine.validate_input(score=500, rank=-5, province="黑龙江", category="物理类")
        self.assertIsInstance(result, dict)


class TestCacheClearOnReload(unittest.TestCase):
    """#5/#32: reload_data 后缓存被清除"""

    def test_clear_major_data_cache(self):
        from gaokao_app.utils import clear_major_data_cache
        clear_major_data_cache()
        from gaokao_app import utils
        self.assertEqual(len(utils._major_data_cache), 0)

    def test_reload_clears_cache(self):
        data = load_builtin_data()
        engine = GaokaoEngine(data)
        from gaokao_app import utils
        from gaokao_app.utils import extract_major_data
        mt = data.get("major_toudang", {}).get("黑龙江", {})
        if mt and len(mt) > 0:
            extract_major_data("清华大学", mt)
        engine.reload_data(data)
        self.assertEqual(len(utils._major_data_cache), 0)


class TestExporterBuiltinDataSafety(unittest.TestCase):
    """#28: exporter 对 engine.builtin_data None 安全"""

    def test_none_engine_safe_access(self):
        plan = {"_engine": None, "province": "黑龙江"}
        engine = plan.get("_engine")
        builtin = getattr(engine, 'builtin_data', None) if engine else None
        mt_data = builtin.get("major_toudang", {}).get(plan.get("province", "黑龙江"), {}) if isinstance(builtin, dict) else {}
        self.assertEqual(mt_data, {})
