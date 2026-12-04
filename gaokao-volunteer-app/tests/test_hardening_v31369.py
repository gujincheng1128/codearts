# -*- coding: utf-8 -*-
"""
高考志愿填报助手 - 重构加固专项测试（v3.13.69 新增）

聚焦三大任务中"健壮性与边界加固 / 全面测试与缺陷清零"的可自动化验证：
  1. 纯函数深度边界：fuzzy 匹配、format_diff、build_school_facts、
     parse_former_names、build_school_tags、compute_quality_score、analyze_trend
  2. 参数模型 round-trip：SearchParams / PlanParams / ScoreRangeParams /
     ManualRecordParams 的 validate() 清理与错误收集
  3. 引擎算法与异常返回：classify_tier 边界、check_plan_risks 边界、
     分数↔位次互查对称性（合成一分一段表）、错误类型返回
  4. 数据加载容错：损坏/缺失/非字典/非列表输入均不崩溃、返回安全值

设计原则（与项目既有 suite 一致）：
  - 全程离线：不触发真实 socket（conftest 已屏蔽）。
  - 不依赖 174MB 真实数据：引擎用最小合成数据或 _empty_data 构建。
  - 只验证"不崩溃 + 返回安全值 + 关键边界行为"，不固化实现细节。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import gaokao_app.utils as U
from gaokao_app import data_loader
from gaokao_app.data_loader import _empty_data, _extract_matching_records
from gaokao_app.engine import GaokaoEngine
from gaokao_app.models import (
    DataNotFoundError,
    DataSourceError,
    ExportError,
    GaokaoError,
    ManualRecordParams,
    PlanParams,
    ScoreRangeParams,
    SearchParams,
    ValidationError,
)

# ────────────── Fixtures ──────────────

@pytest.fixture(scope="module")
def syn_engine():
    """用最小合成数据构建引擎：内嵌一分一段表 + 投档数据，便于确定性断言。"""
    data = _empty_data()
    # 一分一段表：分数 → 累计位次（dict 形式）
    data["score_tables"] = {
        "黑龙江": {
            "2026": {
                "物理类": {750: 1, 600: 5000, 550: 20000, 500: 45000, 450: 80000, 400: 120000},
                "历史类": {600: 3000, 550: 12000, 500: 35000, 450: 70000},
            }
        }
    }
    # 投档数据：院校 + 历年最低分/位次
    data["provinces"] = {
        "黑龙江": {
            "categories": ["物理类", "历史类"],
            "admission": {
                "物理类": [
                    {"name": "测试大学A", "min_score": 550, "min_section": 20000, "nature": "公办", "f985": "1", "f211": "2", "city": "哈尔滨市"},
                    {"name": "测试大学B", "min_score": 500, "min_section": 45000, "nature": "民办", "f985": "2", "f211": "2", "city": "长春市"},
                ]
            }
        }
    }
    # 院校库（含 985/211/曾用名/建校年份/排名）
    data["school_database"] = {
        "all": [
            {"name": "测试大学A", "f985": "1", "f211": "2", "city": "哈尔滨市", "founded_year": "1952", "old_name": "旧名甲,旧名乙"},
            {"name": "测试大学B", "f985": "2", "f211": "2", "city": "长春市", "rank_eol": "120"},
        ]
    }
    eng = GaokaoEngine(data)
    return eng


# ────────────── 1. 纯函数深度边界 ──────────────

class TestFuzzyMatch:
    def test_empty_key_no_match(self):
        # 空 key 不应命中任意键（防误匹配）
        assert U.fuzzy_get({"黑龙江": 1}, "") is None
        assert U.fuzzy_match_key({"黑龙江": 1}, "") == ""

    def test_non_str_key_safe(self):
        # 非字符串 key 安全返回 default
        assert U.fuzzy_get({"黑龙江省": 1}, 123) is None

    def test_bidirectional_contains(self):
        data = {"黑龙江省": 1, "吉林省": 2}
        assert U.fuzzy_get(data, "黑龙江") == 1
        assert U.fuzzy_get(data, "吉林") == 2

    def test_non_dict_data(self):
        assert U.fuzzy_get(None, "x") is None
        assert U.fuzzy_get("notdict", "x") is None


class TestFormatDiff:
    def test_none(self):
        assert U.format_diff(None) == "-"

    def test_bool_rejected(self):
        # bool 是 int 子类，必须单独排除
        assert U.format_diff(True) == "-"

    def test_int_signed(self):
        assert U.format_diff(12) == "+12"
        assert U.format_diff(-5) == "-5"

    def test_float_one_decimal(self):
        assert U.format_diff(12.34) == "+12.3"

    def test_rank_ratio_compact(self):
        assert U.format_diff(0, 12.34, compact=True) == "R12.3"
        assert U.format_diff(0, 12.345) == "位次比12.35"

    def test_rank_ratio_bad_type(self):
        # rank_ratio 非法类型回退到 diff
        assert U.format_diff(None, "abc") == "-"


class TestSchoolFactsAndTags:
    def test_build_school_facts_empty(self):
        assert U.build_school_facts({}) == []

    def test_build_school_facts_non_dict(self):
        assert U.build_school_facts(None) == []

    def test_parse_former_names(self):
        s = {"name": "测试大学A", "old_name": "旧名甲,旧名乙", "former_names": ["旧名丙"]}
        out = U.parse_former_names(s)
        # 去重 + 剔除现名
        assert "测试大学A" not in out
        assert set(["旧名甲", "旧名乙", "旧名丙"]).issubset(set(out))

    def test_parse_former_names_non_dict(self):
        assert U.parse_former_names(None) == []

    def test_build_school_tags_985(self):
        # f985='1' → 985；f211='2'（权威源"否"）→ 不应出现 211
        s = {"f985": "1", "f211": "2"}
        tag = U.build_school_tags(s)
        assert "985" in tag
        assert "211" not in tag

    def test_build_school_tags_status_override(self):
        s = {"school_status": "已停办", "f985": "1"}
        assert U.build_school_tags(s) == "已停办"

    def test_compute_quality_score_city_bonus(self):
        # 哈尔滨市 → 哈尔滨，命中东北省会城市加分
        score_hrb = U.compute_quality_score(False, False, "哈尔滨市")
        score_other = U.compute_quality_score(False, False, "北京市")
        assert score_hrb > score_other


class TestMiscPure:
    def test_analyze_trend_insufficient(self):
        assert U.analyze_trend([2024], [500], "分数") == "数据不足"
        assert U.analyze_trend([], [], "分数") == "数据不足"

    def test_analyze_trend_with_none(self):
        # 含 None 的中间项不应崩溃
        assert isinstance(U.analyze_trend([2023, 2024, 2025], [500, None, 520], "分数"), str)

    def test_count_plan_records_non_dict(self):
        assert U.count_plan_records(None) == 0
        assert U.count_plan_records("bad") == 0

    def test_city_key_idempotent(self):
        assert U.city_key("哈尔滨市") == "哈尔滨"
        assert U.city_key("哈尔滨") == "哈尔滨"
        assert U.city_key(None) == ""

    def test_is_flag_authoritative_no(self):
        # 权威源 "2" 必须判定为 False
        assert U.is_flag("2") is False
        assert U.is_flag(2) is False
        assert U.is_flag(True) is True


# ────────────── 2. 参数模型 round-trip ──────────────

class TestModelValidation:
    def test_search_params_clean(self):
        p = SearchParams(keyword="  A  ", limit="10")
        errs = p.validate()
        assert p.keyword == "A"
        assert p.limit == 10
        assert errs == []

    def test_search_params_bad_limit(self):
        p = SearchParams(limit=-5)
        errs = p.validate()
        assert any("limit" in e for e in errs)
        assert p.limit is None

    def test_plan_params_score_bound(self):
        p = PlanParams(province="黑龙江", score=800)
        errs = p.validate()
        assert any("分数" in e for e in errs)

    def test_plan_params_default_category(self):
        p = PlanParams(province="黑龙江", score=500, category="")
        p.validate()
        assert p.category == "物理类"

    def test_plan_params_compare_years_filter(self):
        p = PlanParams(province="黑龙江", score=500, compare_years=[2025, 1999, "2024", 99999])
        p.validate()
        # 仅保留 2000-2099 的整数字符串
        assert p.compare_years == ["2025", "2024"]

    def test_score_range_params_offsets(self):
        p = ScoreRangeParams(province="黑龙江", score=500, upper_offset=-1, lower_offset="abc")
        errs = p.validate()
        assert any("upper_offset" in e for e in errs)
        assert any("lower_offset" in e for e in errs)

    def test_manual_record_year_bound(self):
        p = ManualRecordParams(year="1990", school_name="X", major_name="Y", min_score=500)
        errs = p.validate()
        assert any("年份" in e for e in errs)


# ────────────── 3. 引擎算法与异常返回 ──────────────

class TestEngineAlgorithms:
    def test_classify_tier_boundaries(self, syn_engine):
        # 远超 safe_upper → 不推荐
        assert U.classify_tier(200) is None

    def test_check_plan_risks_empty(self):
        eng = GaokaoEngine(_empty_data())
        risks = eng.check_plan_risks({})
        assert isinstance(risks, list)
        # 空方案应报"保底不足"
        assert any("保底" in r for r in risks)

    def test_check_plan_risks_ratio(self):
        eng = GaokaoEngine(_empty_data())
        plan = {"rush": [1], "stable": [], "safe": []}
        risks = eng.check_plan_risks(plan)
        # safe/total = 0 → 低于比例阈值
        assert any("保底比例" in r for r in risks)

    def test_generate_plan_missing_data(self):
        eng = GaokaoEngine(_empty_data())
        res = eng.generate_plan(province="虚构省", score=500, category="物理类")
        # 无数据须返回 DataNotFoundError 字典，而非抛异常
        assert isinstance(res, dict)
        assert res.get("code") == "DATA_NOT_FOUND"

    def test_generate_plan_bad_score(self):
        eng = GaokaoEngine(_empty_data())
        res = eng.generate_plan(province="黑龙江", score="abc", category="物理类")
        # 非法分数须返回 ValidationError 字典
        assert res.get("code") == "VALIDATION"

    def test_score_rank_symmetry(self, syn_engine):
        rank = syn_engine.score_to_rank("黑龙江", "物理类", 550, "2026")
        assert rank == 20000
        score = syn_engine.rank_to_score("黑龙江", "物理类", 20000, "2026")
        # 互查对称性：位次 20000 应反查回 550
        assert score == 550

    def test_rank_to_score_higher_rank(self, syn_engine):
        # 位次更靠后（更差）应得到更低分数或 None
        score = syn_engine.rank_to_score("黑龙江", "物理类", 100000, "2026")
        assert score is not None and score < 550

    def test_score_to_rank_missing(self, syn_engine):
        assert syn_engine.score_to_rank("黑龙江", "历史类", 999, "2026") is None

    def test_get_equivalent_scores_symmetry(self, syn_engine):
        eq = syn_engine.get_equivalent_scores("黑龙江", "物理类", 550, "2026", ["2025"])
        # 无 2025 表 → 空；有容错，不应崩溃
        assert isinstance(eq, dict)

    def test_validate_input_full(self, syn_engine):
        res = syn_engine.validate_input("黑龙江", 550, "物理类")
        assert res["valid"] is True
        assert res["province"] == "黑龙江"
        assert res["score"] == 550
        assert res["category"] == "物理类"

    def test_validate_input_bad_province(self, syn_engine):
        res = syn_engine.validate_input("火星省", 550, "物理类")
        assert res["valid"] is False
        assert any("省份" in e for e in res["errors"])


# ────────────── 4. 数据加载容错 ──────────────

class TestDataLoaderRobust:
    def test_extract_non_list_non_dict(self):
        assert _extract_matching_records("bad", "黑龙江", "物理类", lambda *a: True) == []

    def test_extract_list_with_garbage(self):
        data = ["garbage", None, {"name": "x", "province": "黑龙江", "local_type_name": "物理类"}]
        out = _extract_matching_records(data, "黑龙江", "物理类",
                                         lambda d, p, c: d.get("province") == p and d.get("local_type_name") == c)
        assert len(out) == 1

    def test_extract_dict_nested(self):
        data = {"k": [{"name": "x", "province": "黑龙江", "local_type_name": "物理类"}]}
        out = _extract_matching_records(data, "黑龙江", "物理类",
                                         lambda d, p, c: d.get("province") == p and d.get("local_type_name") == c)
        assert len(out) == 1

    def test_load_extra_json_bad_file(self, tmp_path, monkeypatch):
        bad = tmp_path / "x.json"
        bad.write_text("{损坏}", encoding="utf-8")
        monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
        # 单文件损坏不应崩溃，返回空列表
        out = data_loader.load_extra_json_files("黑龙江", "物理类", lambda *a: True)
        assert out == []

    def test_save_user_data_non_dict(self, tmp_path, monkeypatch):
        monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
        assert data_loader.save_user_data("notdict") is False

    def test_load_user_data_corrupt(self, tmp_path, monkeypatch):
        bad = tmp_path / "user_admission.json"
        bad.write_text("{坏数据", encoding="utf-8")
        monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
        assert data_loader.load_user_data() == {}


# ────────────── 5. 异常类型契约 ──────────────

class TestExceptionContract:
    def test_to_dict(self):
        e = ValidationError("x", hint="h")
        d = e.to_dict()
        assert d["code"] == "VALIDATION"
        assert d["error"] == "x"
        assert d["hint"] == "h"

    def test_hierarchy(self):
        assert issubclass(DataNotFoundError, GaokaoError)
        assert issubclass(ExportError, GaokaoError)
        assert issubclass(DataSourceError, GaokaoError)
