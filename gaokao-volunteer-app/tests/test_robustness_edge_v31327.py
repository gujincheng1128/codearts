# -*- coding: utf-8 -*-
"""边界加固与回归测试（v3.13.27）。

覆盖本次重构聚焦于「健壮性与边界加固」的关键路径：
  - 省份/科类归一化对非法（非字符串）入参的安全降级
  - 引擎公开入口（validate_input / generate_plan）对非法类型的防御
  - 冲稳保分档 classify_tier 对 None / 浮点 NaN 的安全返回
  - 参数模型（SearchParams / ManualRecordParams）校验与清理
  - 院校名校验、选科键、LRU 专业索引等纯函数边界

不触发 gui / customtkinter，离线即可运行。
"""
import pytest

from gaokao_app.engine import GaokaoEngine, _is_valid_school_name
from gaokao_app.models import ManualRecordParams, SearchParams
from gaokao_app.utils import (
    classify_tier,
    clear_major_data_cache,
    compute_quality_score,
    dedup_admission,
    extract_major_data,
    make_subject_key,
    normalize_category,
    normalize_province,
)

# ────────────── 省份 / 科类归一化边界 ──────────────

class TestNormalizeBoundary:
    @pytest.mark.parametrize("val,expected", [
        (None, ""),
        (123, ""),
        (False, ""),
        (0, ""),
        ("", ""),
        ("黑龙江省", "黑龙江"),
        ("黑龙江省", "黑龙江"),
        ("广东省", "广东"),
        ("北京市", "北京"),
        ("广西壮族自治区", "广西"),
        ("新疆生产建设兵团", "新疆生产建设兵团"),
    ])
    def test_normalize_province(self, val, expected):
        assert normalize_province(val) == expected

    @pytest.mark.parametrize("val,expected", [
        (None, "物理类"),
        (123, "物理类"),
        (False, "物理类"),
        ("", "物理类"),
        ("历史类", "历史类"),
        ("文科", "历史类"),
        ("文史", "历史类"),
        ("物理类", "物理类"),
        ("理科", "物理类"),
    ])
    def test_normalize_category(self, val, expected):
        assert normalize_category(val) == expected

    def test_normalize_never_raises_on_non_str(self):
        for bad in (None, 123, 0, False, 1.5, [], {}):
            assert normalize_province(bad) == ""
            assert normalize_category(bad) == "物理类"


# ────────────── 引擎公开入口防御 ──────────────

def _make_engine():
    data = {
        "provinces": {
            "黑龙江": {"categories": ["物理类", "历史类"]},
        },
        "iqr_thresholds": {},
        "score_thresholds": {
            "中等": {"rush": 25, "stable_range": 20, "safe": -25},
        },
        "school_database": {"schools": []},
    }
    return GaokaoEngine(data)


class TestEnginePublicEntryDefense:
    def test_validate_input_non_str_province(self):
        engine = _make_engine()
        # 非字符串省份不再穿透 AttributeError，而是返回清晰校验错误
        res = engine.validate_input(province=123, score=600, category="物理类")
        assert res["valid"] is False
        assert any("省份" in e for e in res["errors"])

    def test_validate_input_non_str_category(self):
        engine = _make_engine()
        # 非字符串科类被安全降级为默认「物理类」，不抛异常、不报错
        res = engine.validate_input(province="黑龙江", score=600, category=456)
        assert isinstance(res, dict)
        assert res["valid"] is True
        assert res["category"] == "物理类"

    def test_validate_input_score_out_of_range(self):
        engine = _make_engine()
        res = engine.validate_input(province="黑龙江", score=900, category="物理类")
        assert res["valid"] is False
        assert any("分数" in e for e in res["errors"])

    def test_validate_input_valid(self):
        engine = _make_engine()
        res = engine.validate_input(province="黑龙江省", score=600, category="物理类")
        assert res["valid"] is True
        assert res["province"] == "黑龙江"
        assert res["category"] == "物理类"
        assert res["score"] == 600

    def test_generate_plan_non_str_province_no_crash(self):
        engine = _make_engine()
        # 非法省份不应抛未捕获异常，应返回错误字典
        out = engine.generate_plan(province=123, score=600, category="物理类")
        assert isinstance(out, dict)
        assert out.get("error") or out.get("valid") is False or "error" in out

    def test_generate_plan_empty_admission_returns_error(self, monkeypatch):
        engine = _make_engine()
        # 屏蔽外部 JSON 文件加载，确保测试隔离：仅依赖 builtin_data
        monkeypatch.setattr(engine, "_extend_extra_json", lambda *a, **k: None)
        out = engine.generate_plan(province="黑龙江", score=600, category="物理类")
        # 无录取数据 → DataNotFoundError.to_dict()
        assert isinstance(out, dict)
        assert "error" in out


# ────────────── 冲稳保分档 classify_tier 边界 ──────────────

class TestClassifyTierBoundary:
    def test_none_inputs(self):
        assert classify_tier(None) is None
        assert classify_tier(10, safe_upper=None) is None

    def test_nan_float(self):
        assert classify_tier(float("nan")) is None

    def test_inf_float(self):
        assert classify_tier(float("inf")) is None

    def test_basic_tiers(self):
        assert classify_tier(0, rush_th=25, stable_range=20, safe_upper=80)["tier"] == "稳"
        assert classify_tier(50, rush_th=25, stable_range=20, safe_upper=80)["tier"] == "保"
        # 远低于阈值 → 不推荐
        assert classify_tier(-100, rush_th=25, stable_range=20, safe_upper=80) is None
        # 略低于线 → 冲
        assert classify_tier(-10, rush_th=25, stable_range=20, safe_upper=80)["tier"] == "冲"


# ────────────── 参数模型校验 ──────────────

class TestParamModels:
    def test_search_params_non_int_limit(self):
        p = SearchParams(keyword="哈工大", limit="abc")
        errs = p.validate()
        assert any("limit" in e for e in errs)
        assert p.limit is None

    def test_search_params_clean(self):
        p = SearchParams(keyword="  哈工大  ", province="  黑龙江  ", limit="10")
        errs = p.validate()
        assert errs == []
        assert p.keyword == "哈工大"
        assert p.province == "黑龙江"
        assert p.limit == 10

    def test_manual_record_validate(self):
        p = ManualRecordParams(
            year="2026", category="物理类", school_name=" 哈工大 ",
            major_name="计算机", min_score="600", min_section="5000",
        )
        errs = p.validate()
        assert errs == []
        assert p.school_name == "哈工大"
        assert p.min_score == 600
        assert p.min_section == 5000

    def test_manual_record_score_out_of_range(self):
        p = ManualRecordParams(
            year="2026", category="物理类", school_name="哈工大",
            major_name="计算机", min_score="999", min_section="5000",
        )
        errs = p.validate()
        assert any("分数" in e for e in errs)


# ────────────── 纯函数边界 ──────────────

class TestPureFunctions:
    def test_is_valid_school_name(self):
        assert _is_valid_school_name("哈尔滨工业大学")
        assert not _is_valid_school_name("哈")
        assert not _is_valid_school_name("")
        assert not _is_valid_school_name(None)
        assert not _is_valid_school_name("ABC")  # 无汉字
        # NUL 控制字符应被拒绝（TAB/CR/LF 按设计允许，用于容错脏数据）
        assert not _is_valid_school_name("哈工\x00大")

    def test_make_subject_key_skips_non_str(self):
        assert make_subject_key(["物理", None, "化学", 123]) == "物化"

    def test_compute_quality_score(self):
        assert compute_quality_score(True, True, "哈尔滨") > 0
        assert compute_quality_score(False, False, "北京") == 0

    def test_dedup_admission(self):
        data = [
            {"name": "A", "group_code": "1", "major_name": "x", "local_type_name": "物理类"},
            {"name": "A", "group_code": "1", "major_name": "x", "local_type_name": "物理类"},
            {"name": "B", "group_code": "1", "major_name": "x", "local_type_name": "物理类"},
        ]
        assert len(dedup_admission(data)) == 2


# ────────────── LRU 专业索引缓存边界 ──────────────

class TestMajorIndexCache:
    def setup_method(self):
        clear_major_data_cache()

    def teardown_method(self):
        clear_major_data_cache()

    def test_lru_eviction_no_crash(self):
        for i in range(15):  # 超过 _MAJOR_CACHE_MAX(8)
            mt = {str(i): {"物理类": [{"name": f"S{i}", "major_name": "计算机",
                                       "min": 600, "min_section": 5000, "category": "物理类"}]}}
            extract_major_data(f"S{i}", mt)
        # 多次调用不抛异常，且最新键对应的专业索引仍可用
        mt = {"0": {"物理类": [{"name": "S0", "major_name": "计算机",
                                "min": 600, "min_section": 5000, "category": "物理类"}]}}
        assert "计算机" in extract_major_data("S0", mt)

    def test_empty_or_invalid_mt(self):
        assert extract_major_data("X", {}) == {}
        assert extract_major_data("X", None) == {}
