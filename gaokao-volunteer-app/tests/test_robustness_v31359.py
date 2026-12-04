# -*- coding: utf-8 -*-
"""v3.13.59 院校标识回填 + 省份全称修复专项测试。

承接 2026-09-16 两件遗留（用户确认「全量生效」）：

① **全库 `f985`/`f211`/`dual_class` 回填**（原覆盖 0/3046）
   - 修好「985/211/双一流」筛选**恒空**（院校查询 + 方案偏好两条链路）；
   - 修好名校标签恒显示「普通」；
   - `get_school_stats` 由 0/0/0 → 50/132/164。
   - ⚠️ 权威源用字符串 ``"1"`` / ``"2"`` 表示是/否，裸 truthy 判断会把「否」当「是」
     → 引入唯一判定入口 ``utils.is_flag``，全项目收敛。

② **`get_province_full_name` 港澳拼出「香港省」**
   - 港澳 → 「香港特别行政区」/「澳门特别行政区」；
   - 顺带修：自治区民族名（「广西」原拼成「广西自治区」）、幂等（「北京市省」）、
     非字符串入参加固。

设计原则：**能用动态口径断言就不用魔数**；版本号按项目约定硬编码一处
（`_bump_all_versions.py` 会随版本递增自动改写）。
"""
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILTIN = os.path.join(ROOT, "builtin_data.json")

try:
    import orjson

    def _load(p):
        with open(p, "rb") as f:
            return orjson.loads(f.read().lstrip(b"\xef\xbb\xbf"))
except ImportError:
    import json

    def _load(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)

from gaokao_app.config_paths import __version__  # noqa: E402
from gaokao_app.config_region import (  # noqa: E402
    ALL_PROVINCES,
    AUTONOMOUS_FULL_NAMES,
    PROVINCES_BY_TYPE,
    get_province_full_name,
)
from gaokao_app.utils import (  # noqa: E402
    build_school_tag_symbol,
    build_school_tags,
    is_flag,
    normalize_province,
)

needs_data = pytest.mark.skipif(not os.path.exists(BUILTIN), reason="需 builtin_data.json")

# ── 本轮治理口径（权威源 static-data.gaokao.cn 回填结果）──
EXPECTED_F985 = 51
EXPECTED_F211 = 135
EXPECTED_DUAL_CLASS = 167
# 白名单省份数（含台湾，不含港澳）→ 见 PROVINCES_BY_TYPE
EXPECTED_PROVINCE_WHITELIST = 34


# ══════════════ ① is_flag：唯一判定入口 ══════════════

@pytest.mark.parametrize("value,expected", [
    ("1", True), ("2", False), ("0", False),
    (1, True), (0, False), (1.0, True), (0.0, False),
    (True, True), (False, False), (None, False),
    ("是", True), ("否", False), ("true", True), ("TRUE", False),
    ("", False), ("  1  ", True), ("01", False), (2, False), (-1, False),
])
def test_is_flag_semantics(value, expected):
    """``"2"`` / ``"0"``（权威源的「否」）必须为 False —— 这是本轮的核心防回归点。"""
    assert is_flag(value) is expected


def test_is_flag_rejects_unknown_types_safely():
    """任意类型入参都不得抛异常。"""
    for weird in ([], {}, (), object(), b"1", float("nan")):
        assert is_flag(weird) is False


def test_engine_is_flag_delegates_to_utils():
    """engine 的判定必须与 utils.is_flag 同一口径（不得各写一份）。"""
    from gaokao_app import engine as eng_mod
    for v in ("1", "2", 0, 1, True, False, None, "是", "否"):
        assert eng_mod._is_flag(v) is is_flag(v)


# ══════════════ ① 标签函数：不得被 "2" 骗 ══════════════

def test_build_school_tags_ignores_false_literal():
    """``f985="2"`` 不得被判成 985（裸 truthy 会在此翻车）。"""
    assert build_school_tags({"name": "x", "f985": "2"}) == "普通"
    assert build_school_tags({"name": "x", "f211": "2"}) == "普通"
    assert build_school_tag_symbol({"f985": "2", "f211": "2"}) == " "


def test_build_school_tags_reads_true_literal():
    assert build_school_tags({"f985": "1"}) == "985"
    assert build_school_tags({"f211": 1}) == "211"
    assert build_school_tags({"dual_class": "1"}, include_dual=True) == "双一流"
    assert build_school_tag_symbol({"f985": "1"}) == "★"
    assert build_school_tag_symbol({"f211": "1"}) == "◆"


def test_school_status_still_wins_over_flags():
    """状态优先语义（上一轮引入）不得被本轮改坏。"""
    s = {"name": "停办校", "f985": "1", "school_status": "已停办"}
    assert build_school_tags(s, include_dual=True) == "已停办"
    assert build_school_tag_symbol(s) == "⚠"


# ══════════════ ② get_province_full_name ══════════════

@pytest.mark.parametrize("short,full", [
    # 港澳：本轮修复点（原拼成「香港省」）
    ("香港", "香港特别行政区"),
    ("澳门", "澳门特别行政区"),
    # 直辖市 / 省
    ("北京", "北京市"), ("天津", "天津市"), ("上海", "上海市"), ("重庆", "重庆市"),
    ("黑龙江", "黑龙江省"),
    # ★ 中国大陆省级行政区的规范全称 —— 台湾是中国的一部分
    ("台湾", "台湾省"),
    # 自治区：必须带民族名（原实现拼成「广西自治区」）
    ("内蒙古", "内蒙古自治区"),
    ("广西", "广西壮族自治区"),
    ("西藏", "西藏自治区"),
    ("宁夏", "宁夏回族自治区"),
    ("新疆", "新疆维吾尔自治区"),
])
def test_get_province_full_name(short, full):
    assert get_province_full_name(short) == full


@pytest.mark.parametrize("already_full", [
    "北京市", "广西壮族自治区", "内蒙古自治区", "宁夏回族自治区",
    "新疆维吾尔自治区", "西藏自治区", "香港特别行政区", "澳门特别行政区",
    "黑龙江省", "台湾省",
])
def test_get_province_full_name_is_idempotent(already_full):
    """已是全称时必须原样返回（旧实现会拼出「北京市省」）。"""
    assert get_province_full_name(already_full) == already_full


@pytest.mark.parametrize("bad", [None, 123, 1.5, True, [], {}, object()])
def test_get_province_full_name_hardened(bad):
    """非字符串入参安全返回空串（避免 ``123 + "省"`` 抛 TypeError 穿透 GUI）。"""
    assert get_province_full_name(bad) == ""


def test_get_province_full_name_blank():
    assert get_province_full_name("") == ""
    assert get_province_full_name("   ") == ""


def test_get_province_full_name_dirty_city_value():
    """历史 province 脏值（地级市名）不得再拼出「三明市省」。"""
    assert get_province_full_name("三明市") == "三明市"
    assert get_province_full_name("黔南布依族苗族自治州").endswith("州")


def test_province_whitelist_size_and_full_name_roundtrip():
    """白名单省份数固定，且「简称 → 全称 → 归一」必须往返一致。"""
    total = sum(len(v) for v in PROVINCES_BY_TYPE.values())
    assert total == EXPECTED_PROVINCE_WHITELIST
    assert len(ALL_PROVINCES) == EXPECTED_PROVINCE_WHITELIST

    bad = [p for p in ALL_PROVINCES if normalize_province(get_province_full_name(p)) != p]
    assert bad == [], f"往返不一致的省份: {bad}"
    assert "香港" not in AUTONOMOUS_FULL_NAMES and "澳门" not in AUTONOMOUS_FULL_NAMES


# ══════════════ ① 数据侧：回填结果与「零脏值」 ══════════════

@needs_data
def test_version_synced():
    assert _load(BUILTIN).get("version") == __version__


@needs_data
def test_flags_backfilled():
    """标识回填结果（原覆盖 0/3046）。"""
    sdb = _load(BUILTIN)["school_database"]["all"]
    assert sum(1 for s in sdb if is_flag(s.get("f985"))) == EXPECTED_F985
    assert sum(1 for s in sdb if is_flag(s.get("f211"))) == EXPECTED_F211
    assert sum(1 for s in sdb if is_flag(s.get("dual_class"))) == EXPECTED_DUAL_CLASS


@needs_data
def test_flags_contain_no_false_literal():
    """⚠️ 核心防回归：三个标识字段只允许出现真值 ``"1"`` 或缺省，
    **绝不允许写入 ``"2"``/``"0"``**（那会让全库皆 985）。"""
    sdb = _load(BUILTIN)["school_database"]["all"]
    dirty = [
        (s.get("name"), f, s.get(f))
        for s in sdb if isinstance(s, dict)
        for f in ("f985", "f211", "dual_class")
        if s.get(f) not in (None, "1")
    ]
    assert dirty == [], f"标识字段出现非真值字面量: {dirty[:5]}"


@needs_data
def test_school_stats_flags():
    from gaokao_app.engine import GaokaoEngine
    st = GaokaoEngine(_load(BUILTIN)).get_school_stats()
    assert st["f985"] == EXPECTED_F985
    assert st["f211"] == EXPECTED_F211
    assert st["dual_class"] == EXPECTED_DUAL_CLASS


# ══════════════ ① 筛选链路：原「恒空」现在必须非空 ══════════════

@needs_data
def test_search_schools_flag_filters_not_empty():
    """院校查询的 985/211/双一流 筛选原先恒返回空。"""
    from gaokao_app.engine import GaokaoEngine
    eng = GaokaoEngine(_load(BUILTIN))

    r985 = eng.search_schools(f985=True, limit=500)
    r211 = eng.search_schools(f211=True, limit=500)
    rdual = eng.search_schools(dual_class=True, limit=500)

    assert len(r985) == EXPECTED_F985
    assert len(r211) == EXPECTED_F211
    assert len(rdual) == EXPECTED_DUAL_CLASS
    assert all(is_flag(s.get("f985")) for s in r985)
    assert all(is_flag(s.get("f211")) for s in r211)
    assert all(is_flag(s.get("dual_class")) for s in rdual)


@needs_data
def test_plan_flag_preference_falls_back_to_school_db():
    """方案的 985/211 偏好：原始录取记录几乎不带标识
    （`toudang_groups` 20.4 万条中 0 条带 `f985`），
    必须回退院校库，否则「只看 985」恒返回空。"""
    from gaokao_app.engine import GaokaoEngine
    eng = GaokaoEngine(_load(BUILTIN))

    plan = eng.generate_plan("黑龙江", 550, "物理类",
                             preferences={"school_types": ["985"]})
    rows = (plan.get("rush") or []) + (plan.get("stable") or []) + (plan.get("safe") or [])
    assert rows, "985 偏好方案不应为空"
    assert all(is_flag(r.get("f985")) for r in rows), "结果中混入了非 985 院校"


@needs_data
def test_school_has_flag_helper_handles_unknown_school():
    """未知校名 / 非字典条目一律安全返回 False。"""
    from gaokao_app.engine import GaokaoEngine
    eng = GaokaoEngine(_load(BUILTIN))
    assert eng._school_has_flag("不存在的院校名称XYZ", "f985") is False
    assert eng._school_has_flag("", "f211") is False


# ══════════════ ① 导出侧：标签与界面同源 ══════════════

def test_exporter_uses_shared_tag_helpers():
    """导出器必须复用 utils 的标签函数（不得再各写一份 truthy 判断）。"""
    import inspect

    from gaokao_app import exporter
    src = inspect.getsource(exporter)
    assert "build_school_tags" in src
    assert "build_school_tag_symbol" in src
    assert 's.get("f985")' not in src
    assert 'item.get("f985")' not in src
