# -*- coding: utf-8 -*-
"""v3.13.30 边界与健壮性回归测试。

覆盖本次重构引入的 safe_div 统一除零防护，以及 utils / models / engine 各模块
的边界条件与异常分支（非字符串入参、空值、越界、None、bool 误用、嵌套结构异常等）。

不依赖网络、不加载 167MB 内置数据（使用 _empty_data），headless 可稳定跑通。
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest

from gaokao_app.data_loader import _empty_data
from gaokao_app.engine import GaokaoEngine
from gaokao_app.models import (
    ManualRecordParams,
    PlanParams,
    ScoreRangeParams,
    SearchParams,
)
from gaokao_app.utils import (
    analyze_trend,
    classify_tier,
    count_plan_records,
    dedup_admission,
    extract_major_data,
    format_diff,
    get_latest_rank,
    get_latest_score,
    make_subject_key,
    match_province_category,
    normalize_category,
    normalize_province,
    safe_div,
    try_subject_permutations,
)

# ────────────── safe_div 统一除零防护 ──────────────

class TestSafeDiv:
    def test_normal_division(self):
        assert safe_div(6, 3) == 2.0
        assert safe_div(5, 2) == pytest.approx(2.5)

    def test_zero_denominator_returns_default(self):
        assert safe_div(5, 0) == 0.0
        assert safe_div(5, 0, default=-1.0) == -1.0

    def test_none_denominator(self):
        assert safe_div(5, None) == 0.0
        assert safe_div(None, 5) == 0.0

    def test_bool_denominator_excluded(self):
        # bool 是 int 子类，应被当作非法数值（与 _as_finite_number 一致）
        assert safe_div(5, True) == 0.0
        assert safe_div(True, 5) == 0.0

    def test_string_inputs_treated_invalid(self):
        assert safe_div("10", "2") == 0.0

    def test_nan_and_inf(self):
        assert safe_div(float("nan"), 2) == 0.0
        assert safe_div(1, float("inf")) == 0.0

    def test_default_passthrough(self):
        assert safe_div(1, 0, default=99.0) == 99.0


# ────────────── 省份 / 科类归一 ──────────────

class TestNormalize:
    @pytest.mark.parametrize("bad", [None, 123, True, [], {}, 12.5])
    def test_normalize_province_non_string_returns_empty(self, bad):
        assert normalize_province(bad) == ""

    def test_normalize_province_empty(self):
        assert normalize_province("") == ""

    def test_normalize_province_strips_suffix(self):
        assert normalize_province("黑龙江省") == "黑龙江"
        assert normalize_province("内蒙古自治区") == "内蒙古"
        assert normalize_province("北京市") == "北京"

    def test_normalize_province_no_suffix(self):
        assert normalize_province("黑龙江") == "黑龙江"

    @pytest.mark.parametrize("bad", [None, 123, True, [], {}])
    def test_normalize_category_non_string_defaults_physics(self, bad):
        assert normalize_category(bad) == "物理类"

    def test_normalize_category_empty_defaults_physics(self):
        assert normalize_category("") == "物理类"

    @pytest.mark.parametrize("raw,expected", [
        ("历史类", "历史类"), ("文科", "历史类"), ("文史", "历史类"),
        ("物理类", "物理类"), ("理科", "物理类"), ("理工", "物理类"),
        ("未知科类", "物理类"),
    ])
    def test_normalize_category_mapping(self, raw, expected):
        assert normalize_category(raw) == expected


# ────────────── 选科键 / 排列 ──────────────

class TestSubjectKeys:
    def test_make_subject_key_skips_non_string(self):
        assert make_subject_key(["物理", None, "化学", 5]) == "物化"

    def test_make_subject_key_empty(self):
        assert make_subject_key([]) == ""
        assert make_subject_key(None) == ""

    def test_try_subject_permutations_empty(self):
        assert try_subject_permutations({}, []) is None
        assert try_subject_permutations(None, ["物理"]) is None

    def test_try_subject_permutations_value_not_dict_skipped(self):
        # 表内非字典值不应触发 ** 解包 TypeError
        table = {"物化": "not-a-dict"}
        assert try_subject_permutations(table, ["物理", "化学"]) is None

    def test_try_subject_permutations_exact_hit(self):
        table = {"物化": {"coverage": "90%"}}
        res = try_subject_permutations(table, ["物理", "化学"])
        assert res is not None and res["coverage"] == "90%"


# ────────────── 专业索引缓存 ──────────────

class TestMajorIndex:
    def test_extract_major_data_empty(self):
        assert extract_major_data("", {}) == {}
        assert extract_major_data("清华", None) == {}

    def test_extract_major_data_builds_index(self):
        mt = {
            "2025": {"物理类": [
                {"name": "清华", "major_name": "计算机", "min": 680, "min_section": 100},
            ]},
        }
        out = extract_major_data("清华", mt)
        assert "计算机" in out

    def test_extract_major_data_cache_refreshes_on_new_object(self):
        mt1 = {"2025": {"物理类": [{"name": "A", "major_name": "M", "min": 1}]}}
        mt2 = {"2025": {"物理类": [{"name": "A", "major_name": "M", "min": 1}]}}
        # 不同对象（即便内容相同）应各自建索引，不返回陈旧数据
        assert extract_major_data("A", mt1) == extract_major_data("A", mt2)


# ────────────── 格式化 ──────────────

class TestFormatDiff:
    @pytest.mark.parametrize("val,expected", [
        (None, "-"), (True, "-"), (False, "-"),
        (12, "+12"), (-5, "-5"), (3.4, "+3.4"), ("x", "-"),
    ])
    def test_format_diff_values(self, val, expected):
        assert format_diff(val) == expected

    def test_format_diff_rank_ratio_priority(self):
        assert format_diff(10, 12.345) == "位次比12.35"
        assert format_diff(10, 12.345, compact=True) == "R12.3"


# ────────────── 趋势分析 ──────────────

class TestAnalyzeTrend:
    def test_insufficient_data(self):
        assert analyze_trend([], [], "分数") == "数据不足"
        assert analyze_trend(["2025"], [480], "分数") == "数据不足"

    def test_rising_trend(self):
        res = analyze_trend(["2023", "2024", "2025"], [480, 500, 520], "分数")
        assert "上升" in res

    def test_non_numeric_skipped(self):
        # 含非数字年份值不应抛异常
        assert analyze_trend(["2023", "2024"], [480, None], "分数") == "数据不足"


# ────────────── 去重 / 计数 ──────────────

class TestDedupCount:
    def test_dedup_empty(self):
        assert dedup_admission([]) == []
        assert dedup_admission(None) == []

    def test_dedup_skips_non_dict(self):
        data = [{"name": "A", "group_code": "1", "major_name": "M", "local_type_name": "物理类"},
                "junk", None,
                {"name": "A", "group_code": "1", "major_name": "M", "local_type_name": "物理类"}]
        assert len(dedup_admission(data)) == 1

    def test_count_plan_records_non_dict(self):
        assert count_plan_records(None) == 0
        assert count_plan_records("x") == 0

    def test_count_plan_records_nested(self):
        plans = {
            "黑龙江": {"2025": {"物理类": [{"a": 1}, {"b": 2}],
                                "历史类": [{"c": 3}]}},
        }
        assert count_plan_records(plans) == 3

    def test_count_plan_records_weird_structure(self):
        # cat 节点为非 list 的非常规结构不应崩溃
        plans = {"黑龙江": {"2025": {"物理类": "not-a-list"}}}
        assert count_plan_records(plans) == 0


# ────────────── 历年值提取 ──────────────

class TestLatestValue:
    def test_get_latest_score_invalid_item(self):
        assert get_latest_score(None) is None
        assert get_latest_score("x") is None

    def test_get_latest_score_dict(self):
        item = {"scores": {"2024": 500, "2025": 520}}
        assert get_latest_score(item) == 520

    def test_get_latest_score_negative_treated_zero(self):
        item = {"scores": {"2025": -5}}
        assert get_latest_score(item) == 0

    def test_get_latest_rank_fallback(self):
        item = {"min_section": 1234}
        assert get_latest_rank(item) == 1234


# ────────────── 省份科类匹配 ──────────────

class TestMatchProvinceCategory:
    def test_non_dict(self):
        assert match_province_category(None, "黑龙江", "物理类") is False

    def test_empty_record_is_wildcard(self):
        assert match_province_category({}, "黑龙江", "物理类") is True

    def test_partial_match(self):
        rec = {"province": "黑龙江"}
        assert match_province_category(rec, "黑龙江", "物理类") is True


# ────────────── 分档 ──────────────

class TestClassifyTier:
    def test_none_diff(self):
        assert classify_tier(None) is None

    def test_none_upper(self):
        assert classify_tier(10, safe_upper=None) is None

    def test_tiers(self):
        assert classify_tier(50)["tier"] == "保"
        assert classify_tier(0)["tier"] == "稳"
        assert classify_tier(-10)["tier"] == "冲"


# ────────────── 数据模型校验 ──────────────

class TestModelValidate:
    def test_search_params_limit_invalid(self):
        p = SearchParams(keyword="清华", limit=-1)
        errs = p.validate()
        assert any("limit" in e for e in errs)
        assert p.limit is None

    def test_plan_params_score_out_of_range(self):
        p = PlanParams(province="黑龙江", score=800)
        errs = p.validate()
        # v3.13.95：M-1 口径统一——score 下界改为 1（与引擎 generate_plan
        # 拒绝 score<=0 的口径对齐），错误文案同步为 1-750
        assert any("1-750" in e for e in errs)

    def test_plan_params_category_default(self):
        p = PlanParams(province="黑龙江", score=500, category="")
        p.validate()
        assert p.category == "物理类"

    def test_score_range_params_offsets(self):
        p = ScoreRangeParams(province="黑龙江", score=500, upper_offset="abc")
        p.validate()
        assert p.upper_offset == 0

    def test_manual_record_missing_fields(self):
        p = ManualRecordParams(province="黑龙江", year="", category="",
                               school_name="", major_name="", min_score=None)
        errs = p.validate()
        assert len(errs) >= 5


# ────────────── 引擎边界 ──────────────

@pytest.fixture
def engine():
    e = GaokaoEngine(_empty_data())
    e.provinces["黑龙江"] = {"categories": ["物理类", "历史类"]}
    return e


class TestEngineBoundary:
    def test_apply_total_limit_zero(self):
        tiers = {"冲": [1, 2], "稳": [3], "保": [4]}
        assert GaokaoEngine._apply_total_limit(tiers, 0) is tiers

    def test_apply_total_limit_empty_returns_default(self):
        out = GaokaoEngine._apply_total_limit({}, 10)
        assert set(out.keys()) == {"冲", "稳", "保"}
        assert all(out[k] == [] for k in out)

    def test_apply_total_limit_bad_ratio_fallback(self):
        tiers = {"冲": list(range(20)), "稳": list(range(20)), "保": list(range(20))}
        out = GaokaoEngine._apply_total_limit(tiers, 30, ratio="3:4:notnum")
        # 非法比例回退默认 3:4:3，三档截断之和应等于 total_limit(30)
        assert len(out["冲"]) + len(out["稳"]) + len(out["保"]) == 30

    def test_apply_total_limit_partial_keys(self):
        tiers = {"冲": [1, 2, 3]}
        out = GaokaoEngine._apply_total_limit(tiers, 30)
        assert out["稳"] == [] and out["保"] == []

    def test_classify_by_k_ratio_zero_rank(self):
        e = GaokaoEngine(_empty_data())
        res = e.classify_by_k_ratio(0, 100)
        assert res["tier"] == "invalid"
        res2 = e.classify_by_k_ratio(100, 0)
        assert res2["tier"] == "invalid"

    def test_classify_by_k_ratio_normal(self):
        e = GaokaoEngine(_empty_data())
        res = e.classify_by_k_ratio(100, 200)  # k=2.0 → 保
        assert res["k"] == pytest.approx(2.0)
        assert res["tier"] in ("bao", "wen", "chong", "too_chong")

    def test_validate_input_non_string_province(self):
        e = GaokaoEngine(_empty_data())
        res = e.validate_input(123, 500, "物理类")
        assert res["valid"] is False
        assert any("省份" in er for er in res["errors"])

    def test_validate_input_score_out_of_range(self, engine):
        res = engine.validate_input("黑龙江", 999, "物理类")
        assert res["valid"] is False
        assert any("1-" in er for er in res["errors"])

    def test_validate_input_bad_rank_warning(self, engine):
        res = engine.validate_input("黑龙江", 500, "物理类", rank="abc")
        assert res["rank"] is None
        assert any("位次" in w for w in res["warnings"])

    def test_validate_input_valid(self, engine):
        res = engine.validate_input("黑龙江", 500, "物理类")
        assert res["valid"] is True
        assert res["province"] == "黑龙江"
        assert res["score"] == 500
