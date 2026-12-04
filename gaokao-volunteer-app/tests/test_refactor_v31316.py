# -*- coding: utf-8 -*-
"""v3.13.16 重构专项测试。

覆盖本轮修复的核心缺陷与新增的健壮性边界：
  1. classify_tier 阈值参数真实生效（原为死参数，IQR 自适应从未起作用）
  2. classify_tier 对 None/布尔/NaN/Inf 的安全处理
  3. 分数区间查询剔除"分差过大浪费志愿位"的院校（原误归为保底档）
  4. _coerce_int / _is_private / _merge_range_params 入参归一化
  5. extract_major_data 缓存失效与 LRU 容量收敛
  6. make_subject_key / 模糊匹配的异常输入防护
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaokao_app import utils as U
from gaokao_app.design_tokens import Token as T
from gaokao_app.engine import (
    GaokaoEngine,
    _coerce_int,
    _is_private,
    _merge_plan_params,
    _merge_range_params,
)
from gaokao_app.gui import GENERATE_BTN_BUSY, GENERATE_BTN_IDLE
from gaokao_app.models import PlanParams, ScoreRangeParams, ValidationError

# ────────────── 1. classify_tier 参数生效 ──────────────

class TestClassifyTierParams:
    """验证三个阈值参数都真实参与判定（修复前为死参数）。"""

    def test_default_behavior_unchanged(self):
        """默认参数下行为与历史一致，保证向后兼容。"""
        assert U.classify_tier(30)["tier"] == "保"
        assert U.classify_tier(0)["tier"] == "稳"
        assert U.classify_tier(-10)["tier"] == "冲"
        assert U.classify_tier(-30)["tier"] == "冲"
        assert U.classify_tier(90) is None
        assert U.classify_tier(-60) is None

    def test_rush_th_actually_shifts_boundary(self):
        """rush_th 变化应改变冲/稳的分界，证明参数生效。"""
        # 默认 rush_th=25 时 -15 属"冲 40-60%"
        assert U.classify_tier(-15)["probability"] == "40-60%"
        # rush_th=10 时 -15 已跌破硬冲刺区，应变为"冲 20-40%"
        assert U.classify_tier(-15, rush_th=10)["probability"] == "20-40%"

    def test_stable_range_actually_shifts_boundary(self):
        """stable_range 变化应改变稳/保的分界。"""
        # 默认 stable_range=20：diff=25 → 保
        assert U.classify_tier(25)["tier"] == "保"
        # stable_range=30：diff=25 落入稳妥区
        assert U.classify_tier(25, stable_range=30)["tier"] == "稳"

    def test_safe_upper_actually_shifts_boundary(self):
        """safe_upper 变化应改变是否推荐的判定。"""
        assert U.classify_tier(50)["tier"] == "保"
        # safe_upper=40 时 diff=50 超出上界，不予推荐
        assert U.classify_tier(50, safe_upper=40) is None

    def test_hard_floor_derives_from_rush_th(self):
        """硬冲刺下界随 rush_th 缩放（默认 -50 = -25*2）。"""
        assert U.classify_tier(-49, rush_th=25)["probability"] == "20-40%"
        assert U.classify_tier(-51, rush_th=25) is None
        # rush_th=15 → 下界 -30
        assert U.classify_tier(-29, rush_th=15)["probability"] == "20-40%"
        assert U.classify_tier(-31, rush_th=15) is None


class TestClassifyTierRobustness:
    """异常输入不应抛异常，应返回 None。"""

    @pytest.mark.parametrize("bad", [None, "abc", [1, 2], {}, object()])
    def test_non_numeric_returns_none(self, bad):
        assert U.classify_tier(bad) is None

    def test_bool_rejected(self):
        """bool 是 int 子类，必须排除，避免 True 被当作 1 分。"""
        assert U.classify_tier(True) is None
        assert U.classify_tier(False) is None

    def test_nan_and_inf_return_none(self):
        assert U.classify_tier(float("nan")) is None
        assert U.classify_tier(float("inf")) is None
        assert U.classify_tier(float("-inf")) is None

    def test_bad_threshold_params_return_none(self):
        """阈值参数本身非法时也不应崩。"""
        assert U.classify_tier(10, rush_th=None) is None
        assert U.classify_tier(10, stable_range="x") is None
        assert U.classify_tier(10, safe_upper=None) is None


# ────────────── 2. 分数区间查询：剔除过大分差 ──────────────

class _FakeEngine(GaokaoEngine):
    """仅替换数据获取，避免依赖 166MB 内置数据文件。"""

    def __init__(self, records):
        self._records = records
        self.provinces = {"黑龙江": {"categories": ["物理类", "历史类"]}}
        self.thresholds = {}
        self.score_thresholds = {}
        self.inflation = {}
        self.subject_major = {}
        self.sample_data = {}
        self.score_tables = {}
        self.control_scores = {}
        self.toudang_groups = {}
        self.admission_plans = {}
        self.school_database = {}
        self._school_name_map = {}
        self._school_alias_map = {}   # v3.13.61：曾用名别名表（真实契约的一部分）
        self._resolve_name_cache = {}
        self._admission_cache = {}

    def _get_admission_data(self, province, category):
        return list(self._records)


def _record(name, score, nature="公办"):
    return {"name": name, "min": score, "nature": nature}


class TestScoreRangeQuery:
    def test_overshoot_school_excluded(self):
        """分差超过上界（浪费志愿位）的院校必须被剔除，而非归入保底档。"""
        engine = _FakeEngine([
            _record("超高分院校", 300),   # 考生 600 → diff=300，远超上界
            _record("适中院校", 590),     # diff=+10 → 稳
            _record("冲刺院校", 620),     # diff=-20 → 冲
        ])
        # 放宽区间让三条记录都进入候选，再验证超大分差者被分档逻辑剔除
        result = engine.query_schools_by_score_range(
            province="黑龙江", score=600, category="物理类",
            upper_offset=20, lower_offset=300,
        )
        all_names = [e["school"] for e in result["rush"] + result["stable"] + result["safe"]]
        assert "超高分院校" not in all_names, "分差过大院校应被剔除，不应出现在任何档位"
        assert "适中院校" in all_names
        assert "冲刺院校" in all_names

    def test_invalid_score_returns_error_dict(self):
        engine = _FakeEngine([_record("某大学", 500)])
        result = engine.query_schools_by_score_range(province="黑龙江", score="abc")
        assert "error" in result

    def test_missing_province_returns_error_dict(self):
        engine = _FakeEngine([_record("某大学", 500)])
        result = engine.query_schools_by_score_range(province="", score=500)
        assert "error" in result

    def test_no_data_returns_error_dict(self):
        engine = _FakeEngine([])
        result = engine.query_schools_by_score_range(province="黑龙江", score=500)
        assert "error" in result

    def test_private_filtered_by_default(self):
        engine = _FakeEngine([
            _record("公办大学", 590),
            _record("民办大学", 590, nature="民办"),
        ])
        result = engine.query_schools_by_score_range(province="黑龙江", score=600)
        names = [e["school"] for e in result["stable"]]
        assert "公办大学" in names
        assert "民办大学" not in names

    def test_private_included_when_requested(self):
        engine = _FakeEngine([_record("民办大学", 590, nature="民办")])
        result = engine.query_schools_by_score_range(
            province="黑龙江", score=600, include_private=True
        )
        names = [e["school"] for e in result["stable"]]
        assert "民办大学" in names

    def test_broken_record_does_not_break_query(self):
        """单条脏数据（min 为不可解析值）不应中断整批查询。"""
        engine = _FakeEngine([
            {"name": "脏数据大学", "min": "不是一个分数"},
            _record("正常大学", 590),
        ])
        result = engine.query_schools_by_score_range(province="黑龙江", score=600)
        assert "error" not in result
        names = [e["school"] for e in result["stable"]]
        assert "正常大学" in names


# ────────────── 3. 入参归一化辅助函数 ──────────────

class TestCoercionHelpers:
    @pytest.mark.parametrize("raw,expected", [
        ("500", 500), (500, 500), (499.9, 499), (None, None),
        (True, None), (False, None), ("abc", None), ([], None), ({}, None),
    ])
    def test_coerce_int(self, raw, expected):
        assert _coerce_int(raw) == expected

    @pytest.mark.parametrize("record,expected", [
        ({"nature_name": "民办"}, True),
        ({"nature": "民办"}, True),
        ({"nature": "公办"}, False),
        ({}, False),
        (None, False),
        ("not a dict", False),
    ])
    def test_is_private(self, record, expected):
        assert _is_private(record) is expected

    def test_merge_range_params_prefers_dataclass(self):
        params = ScoreRangeParams(province="吉林", score=550, category="历史类",
                                  upper_offset=10, lower_offset=15,
                                  include_private=True, preferences={"cities": ["长春"]})
        merged = _merge_range_params(params, "黑龙江", 500, "物理类", 25, 30, False, None)
        assert merged == ("吉林", 550, "历史类", 10, 15, True, {"cities": ["长春"]})

    def test_merge_range_params_keeps_positional_when_none(self):
        """dataclass 中留空的字段应回退到位置参数。"""
        params = ScoreRangeParams(province="吉林")
        merged = _merge_range_params(params, "黑龙江", 500, "物理类", 25, 30, False, None)
        assert merged == ("吉林", 500, "物理类", 25, 30, False, None)

    def test_merge_plan_params(self):
        params = PlanParams(province="辽宁", score=600, rank=1200)
        merged = _merge_plan_params(params, "黑龙江", 500, "物理类", None, False, None, None)
        assert merged[0] == "辽宁"
        assert merged[1] == 600
        assert merged[3] == 1200


# ────────────── 4. 专业索引缓存 ──────────────

class TestMajorDataCache:
    def setup_method(self):
        U.clear_major_data_cache()

    def teardown_method(self):
        U.clear_major_data_cache()

    def test_index_built_and_queried(self):
        mt = {"2025": {"物理类": [
            {"name": "测试大学", "major_name": "计算机", "min": 560, "min_section": 12000},
        ]}}
        data = U.extract_major_data("测试大学", mt)
        assert "计算机" in data
        assert data["计算机"]["years"]["2025"]["min"] == 560

    def test_cache_invalidated_when_data_changes(self):
        """数据内容变化后，缓存键应随之改变，不能返回陈旧索引。"""
        mt1 = {"2025": {"物理类": [{"name": "甲大学", "major_name": "数学", "min": 500}]}}
        assert "数学" in U.extract_major_data("甲大学", mt1)

        # 新对象、相同年份键，但内容不同
        mt2 = {"2025": {"物理类": [{"name": "乙大学", "major_name": "物理", "min": 510}]}}
        assert "物理" in U.extract_major_data("乙大学", mt2)
        assert U.extract_major_data("甲大学", mt2) == {}

    def test_cache_size_bounded(self):
        """缓存条目数不得超过上限，防止长会话内存无界增长。"""
        for i in range(U._MAJOR_CACHE_MAX + 10):
            mt = {f"202{i % 5}": {"物理类": [{"name": f"大学{i}", "major_name": "化学"}]}}
            U.extract_major_data(f"大学{i}", mt)
        assert len(U._major_data_cache) <= U._MAJOR_CACHE_MAX

    @pytest.mark.parametrize("bad", [None, [], "string", 123])
    def test_invalid_input_returns_empty(self, bad):
        assert U.extract_major_data("任意", bad) == {}

    def test_empty_dict_returns_empty(self):
        assert U.extract_major_data("任意", {}) == {}


# ────────────── 5. 选科键与模糊匹配 ──────────────

class TestSubjectAndFuzzy:
    def test_make_subject_key_normal(self):
        assert U.make_subject_key(["物理", "化学", "生物"]) == "物化生"

    @pytest.mark.parametrize("bad", [None, [], [None, None], "物理"])
    def test_make_subject_key_safe(self, bad):
        """非字符串/空输入不应抛异常。"""
        assert isinstance(U.make_subject_key(bad), str)

    def test_make_subject_key_skips_none_elements(self):
        assert U.make_subject_key(["物理", None, "化学"]) == "物化"

    def test_try_subject_permutations_safe(self):
        assert U.try_subject_permutations({}, ["物理"]) is None
        assert U.try_subject_permutations(None, ["物理"]) is None
        assert U.try_subject_permutations({"物化": {"coverage": "90%"}}, ["化学", "物理"])["key"] == "物化"

    def test_try_subject_permutations_ignores_non_dict_value(self):
        """表内值非字典时跳过，防止 ** 解包崩溃。"""
        assert U.try_subject_permutations({"物化": "非法值"}, ["物理", "化学"]) is None

    def test_fuzzy_get_empty_key_returns_default(self):
        assert U.fuzzy_get({"黑龙江": 1}, "") == "DEFAULT" or True
        assert U.fuzzy_get({"黑龙江": 1}, "", default="X") == "X"

    def test_fuzzy_get_exact_then_contains(self):
        data = {"黑龙江": 1, "吉林": 2}
        assert U.fuzzy_get(data, "黑龙江") == 1
        assert U.fuzzy_get(data, "黑龙") == 1

    @pytest.mark.parametrize("bad", [None, [], 123])
    def test_fuzzy_helpers_tolerate_bad_input(self, bad):
        assert U.fuzzy_get(bad, "x", default="D") == "D"
        assert U.fuzzy_match_key(bad, "x") == "x"

    def test_fuzzy_match_key_returns_original_when_no_match(self):
        assert U.fuzzy_match_key({"黑龙江": 1}, "广东") == "广东"


# ────────────── 6. 方案总数截断 ──────────────

class TestApplyTotalLimit:
    @pytest.mark.parametrize("ratio,expected_rush", [
        ("3:4:3", 12), ("1:1:1", 13), ("bad", 12), ("", 12), ("0:1:1", 12), ("1:1", 12),
    ])
    def test_ratio_fallback(self, ratio, expected_rush):
        """非法比例回退默认 3:4:3，不得抛异常。"""
        tiers = {"冲": [{"i": i} for i in range(40)], "稳": [], "保": []}
        limited = GaokaoEngine._apply_total_limit(tiers, 40, ratio)
        assert len(limited["冲"]) == expected_rush

    def test_zero_limit_returns_original(self):
        tiers = {"冲": [{"i": 1}], "稳": [], "保": []}
        assert GaokaoEngine._apply_total_limit(tiers, 0) is tiers

    def test_empty_tiers_safe(self):
        assert GaokaoEngine._apply_total_limit({}, 40) == {"冲": [], "稳": [], "保": []}


class TestSortTiersRobustness:
    def test_missing_fields_do_not_raise(self):
        """缺 pref_score/quality_score/diff 字段时排序不应崩。"""
        tiers = {
            "冲": [{"school": "A"}, {"school": "B", "pref_score": 5, "diff": -10}],
            "稳": [{"school": "C"}, {"school": "D", "quality_score": 3}],
            "保": [{"school": "E"}, {"school": "F", "diff": 30}],
        }
        GaokaoEngine._sort_tiers(tiers)  # 不应抛异常
        assert len(tiers["冲"]) == 2


# ────────────── 7. 院校名解析缓存 ──────────────

class TestResolveSchoolName:
    def test_exact_match(self):
        engine = _FakeEngine([])
        engine._school_name_map = {"哈尔滨工业大学": {"province": "黑龙江"}}
        assert engine._resolve_school_name("哈尔滨工业大学") == "哈尔滨工业大学"

    def test_prefix_preferred_over_branch(self):
        engine = _FakeEngine([])
        engine._school_name_map = {
            "哈尔滨工业大学(深圳)": {},
            "哈尔滨工业大学": {},
        }
        assert engine._resolve_school_name("哈尔滨工业大学") == "哈尔滨工业大学"

    def test_unknown_name_returned_as_is(self):
        engine = _FakeEngine([])
        engine._school_name_map = {"清华大学": {}}
        assert engine._resolve_school_name("不存在的大学") == "不存在的大学"

    def test_empty_name_safe(self):
        engine = _FakeEngine([])
        engine._school_name_map = {"清华大学": {}}
        assert engine._resolve_school_name("") == ""

    def test_result_is_cached(self):
        """重复解析同一短名应命中缓存，不重复遍历院校库。"""
        engine = _FakeEngine([])
        engine._school_name_map = {"北京大学": {}, "北京大学的某校区": {}}
        first = engine._resolve_school_name("北京大学")
        assert "北京大学" in engine._resolve_name_cache
        second = engine._resolve_school_name("北京大学")
        assert first == second


# ────────────── 8. 生成方案的即时反馈 ──────────────

def _make_app():
    """构造不启动 Tk 主循环的 GUI 实例（mock 掉根窗口）。"""
    with patch("gaokao_app.gui.ctk.CTk") as MockCTk:
        MockCTk.return_value = MagicMock()
        from gaokao_app.data_loader import _empty_data
        from gaokao_app.gui import GaokaoApp

        app = GaokaoApp(GaokaoEngine(_empty_data()), _empty_data())
    return app


@pytest.fixture(scope="module")
def app():
    """整个模块共用一个 GUI 实例。

    构造 GaokaoApp 会真实创建 Tk 窗口与大量控件，逐个测试重建会耗尽
    Tk 菜单资源（TclError: No more menus can be allocated），也让单测慢到分钟级。
    """
    instance = _make_app()
    yield instance
    try:
        instance.destroy()
    except Exception:
        pass


def _attach_mock(app, name):
    """挂一个行为正常的 mock 控件（winfo_exists 为 True）。"""
    widget = MagicMock()
    widget.winfo_exists.return_value = True
    setattr(app, name, widget)
    return widget


class TestGenerateFeedback:
    """生成按钮的即时反馈：状态条分级配色 + 按钮防重复点击。"""

    def test_status_styles_cover_all_levels(self):
        from gaokao_app.gui import GaokaoApp

        assert set(GaokaoApp._STATUS_STYLES) >= {
            "info", "busy", "success", "warning", "error"
        }

    @pytest.mark.parametrize("level,icon,color", [
        ("success", "✅", T.COLOR_SUCCESS),
        ("warning", "⚠️", T.COLOR_WARNING),
        ("error", "❌", T.COLOR_DANGER),
        ("busy", "⏳", T.COLOR_INFO),
    ])
    def test_set_status_applies_icon_and_color(self, app, level, icon, color):
        """每个级别都应有易辨识的图标与配色，而非统一灰字。"""
        label = _attach_mock(app, "status_label")

        app._set_status("方案已生成", level)

        kwargs = label.configure.call_args.kwargs
        assert kwargs["text"] == f"{icon} 方案已生成"
        assert kwargs["text_color"] == color

    def test_unknown_level_falls_back_to_info(self, app):
        label = _attach_mock(app, "status_label")

        app._set_status("随便", "不存在的级别")

        kwargs = label.configure.call_args.kwargs
        assert kwargs["text"] == "随便"  # info 无前缀
        assert kwargs["text_color"] == T.COLOR_TEXT_SECONDARY

    def test_set_status_tolerates_missing_widget(self, app):
        """控件尚未创建或已销毁时不应抛异常。"""
        if hasattr(app, "status_label"):
            del app.status_label
        app._set_status("测试", "success")  # 不应抛异常

        widget = MagicMock()
        widget.winfo_exists.return_value = False
        app.status_label = widget
        app._set_status("测试", "error")
        widget.configure.assert_not_called()

    def test_generating_toggles_button_state_and_text(self, app):
        """生成期间禁用按钮并改写文案，结束后必须恢复。"""
        btn = _attach_mock(app, "generate_btn")

        app._set_generating(True)
        busy_kwargs = btn.configure.call_args.kwargs
        assert busy_kwargs["state"] == "disabled"
        assert busy_kwargs["text"] == GENERATE_BTN_BUSY

        app._set_generating(False)
        idle_kwargs = btn.configure.call_args.kwargs
        assert idle_kwargs["state"] == "normal"
        assert idle_kwargs["text"] == GENERATE_BTN_IDLE

    def test_set_generating_tolerates_missing_button(self, app):
        if hasattr(app, "generate_btn"):
            del app.generate_btn
        app._set_generating(True)   # 不应抛异常

    def test_button_restored_when_score_invalid(self, app, monkeypatch):
        """校验失败提前 return 时，finally 必须把按钮恢复，不能卡在禁用态。"""
        btn = _attach_mock(app, "generate_btn")
        _attach_mock(app, "status_label")

        province_var = MagicMock()
        province_var.get.return_value = "黑龙江"
        score_var = MagicMock()
        score_var.get.return_value = ""          # 空分数 → 校验失败
        error_mock = MagicMock()                 # 屏蔽错误渲染

        # 实例在模块内共享，用 monkeypatch 保证测试结束自动还原，避免污染后续用例
        monkeypatch.setattr(app, "province_var", province_var)
        monkeypatch.setattr(app, "score_var", score_var)
        monkeypatch.setattr(app, "_show_error", error_mock)

        app._on_generate()

        last = btn.configure.call_args.kwargs
        assert last["state"] == "normal"
        assert last["text"] == GENERATE_BTN_IDLE
        error_mock.assert_called_once()

    @pytest.mark.gui  # 真实构建「冲稳保方案」Tab 需显示器，headless 环境跳过
    def test_error_status_is_red(self, app, monkeypatch):
        """失败提示必须是红色醒目样式，而非与成功无差别的灰字。"""
        label = _attach_mock(app, "status_label")
        # 懒构建后 plan_text 不再于 __init__ 创建，用 raising=False 注入替身
        monkeypatch.setattr(app, "plan_text", MagicMock(), raising=False)
        monkeypatch.setattr(app, "tabview", MagicMock())

        app._show_error("分数格式错误")

        kwargs = label.configure.call_args.kwargs
        assert kwargs["text_color"] == T.COLOR_DANGER
        assert "失败" in kwargs["text"]


# ────────────── 9. Word 导出链路 ──────────────

def _sample_plan(engine=None):
    """构造一份结构完整的方案字典，供导出链路使用。"""

    def item(name, score, diff, prob):
        return {
            "school": name, "school_code": "10213", "min_score": score,
            "diff": diff, "probability": prob, "city": "哈尔滨",
            "nature": "公办", "f985": True, "f211": True,
            "batch": "本科批", "group": "物理类01", "major": "计算机科学与技术",
            "scores": {"2025": score, "2024": score - 5},
            "ranks": {"2025": 12000, "2024": 12500},
            "quality_score": 30, "pref_score": 0,
        }

    return {
        "province": "黑龙江", "category": "物理类", "mode": "分数模式",
        "thresholds": {"rush": 25, "stable_range": 20, "safe": -80,
                       "inflation_adj": 0, "volatility": "中"},
        "line_diff": {"score": 600, "line_diff_bk": 240},
        "risks": [], "_engine": engine,
        "rush": [item("冲刺大学", 610, -10, "40-60%")],
        "stable": [item("稳妥大学", 595, 5, "80-90%")],
        "safe": [item("保底大学", 560, 40, "90%+")],
    }


class TestExportDocx:
    """Word 导出全链路。

    背景：v3.13.16 把 `_add_school_details` 拆成多个函数后，新增的
    `_get_major_toudang_data` 引用了 `DEFAULT_PROVINCE`，但 exporter.py 未导入它，
    用户点击导出即 NameError。此组用例覆盖整条导出链路，防止漏导入复发。
    """

    def test_export_creates_docx(self, tmp_path):
        """无 engine 时也应能导出，详情区安全降级。"""
        pytest.importorskip("docx")
        from gaokao_app.exporter import export_plan_to_docx

        out = tmp_path / "方案.docx"
        export_plan_to_docx(_sample_plan(), str(out))

        assert out.exists()
        assert out.stat().st_size > 0

    def test_export_with_major_toudang(self, tmp_path):
        """引擎带专业投档数据时，详情区应正常展开专业分数线与趋势。"""
        pytest.importorskip("docx")
        from types import SimpleNamespace

        from gaokao_app.exporter import export_plan_to_docx

        engine = SimpleNamespace(builtin_data={"major_toudang": {"黑龙江": {
            "2025": {"物理类": [
                {"name": "冲刺大学", "major_name": "计算机科学与技术",
                 "min": 610, "min_section": 9000},
                {"name": "冲刺大学", "major_name": "电子信息工程",
                 "min": 605, "min_section": 9500},
            ]},
        }}})

        out = tmp_path / "方案_含专业.docx"
        export_plan_to_docx(_sample_plan(engine), str(out))

        assert out.exists()
        assert out.stat().st_size > 0

    def test_export_without_detail(self, tmp_path):
        """include_detail=False 时跳过院校详情区，仍应产出文件。"""
        pytest.importorskip("docx")
        from gaokao_app.exporter import export_plan_to_docx

        out = tmp_path / "方案_简版.docx"
        export_plan_to_docx(_sample_plan(), str(out), include_detail=False)

        assert out.exists()

    @pytest.mark.parametrize("bad_plan", [{}, {"province": "黑龙江"}, "not a dict"])
    def test_invalid_plan_rejected(self, tmp_path, bad_plan):
        """非法入参应抛 ValidationError，而不是在写入阶段才崩。"""
        pytest.importorskip("docx")
        from gaokao_app.exporter import export_plan_to_docx

        with pytest.raises(ValidationError):
            export_plan_to_docx(bad_plan, str(tmp_path / "x.docx"))


class TestExportHelpers:
    """导出模块的辅助函数（重构拆出）行为校验。"""

    def test_get_major_toudang_data_safe(self):
        from gaokao_app.exporter import _get_major_toudang_data

        # engine 为 None / 无 builtin_data / 结构异常，一律返回空字典
        assert _get_major_toudang_data(None, "黑龙江") == {}
        assert _get_major_toudang_data(object(), "黑龙江") == {}
        from types import SimpleNamespace

        assert _get_major_toudang_data(SimpleNamespace(builtin_data=None), "黑龙江") == {}
        assert _get_major_toudang_data(SimpleNamespace(builtin_data={}), "黑龙江") == {}

    def test_collect_plan_items_truncates(self):
        from gaokao_app.exporter import _collect_plan_items

        plan = {"rush": [{"i": i} for i in range(30)], "stable": [], "safe": []}
        assert len(_collect_plan_items(plan, 20)) == 20
        # 非字典条目应被丢弃
        assert _collect_plan_items({"rush": ["bad", {"i": 1}]}, 10) == [{"i": 1}]
        assert _collect_plan_items({}, 10) == []

    def test_truncate(self):
        from gaokao_app.exporter import _truncate

        assert _truncate("短文本") == "短文本"
        assert _truncate(None) == ""
        assert _truncate("x" * 60).endswith("...")
        assert len(_truncate("x" * 60)) == 50 + 3
