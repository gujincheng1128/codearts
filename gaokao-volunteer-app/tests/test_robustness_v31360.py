# -*- coding: utf-8 -*-
"""v3.13.60 院校库「死读字段」修复专项测试。

承接 v3.13.59 通报第三节「遗留（未做，待你定）」：

① **`has_kzy_code` / `has_kzy_rank` 覆盖 0** →「掌上志愿码 / 掌上志愿排名」恒空
   - 根因不是"没数据源"，而是**从未采集**：kzhiyuan.com 的
     ``/mobile/school/get_sch_list`` 明确返回 ``kzy_code`` 与 ``rank``（全国 3004 所）。
   - 本轮全量采集（31 省 / 301 请求）→ 回填覆盖 **2979 / 1400**。

② **`founded_year` / `discipline_assessment` 是死读**
   - ``founded_year``：真实建校年在详情字段 ``create_date`` ——▶ 回填 **1572**；
   - ``discipline_assessment``：**全项目 0/3046 且无任何可采集源** →
     判定为历史死键，**明确不引入**，学科实力改用真实的
     ``num_doctor`` / ``num_master`` / ``num_subject``。

③ 顺带一并清掉的同族死读（同一「读不存在的键」缺陷类）：
   - ``city``（0/3046，实际值在 ``city_name``，1581 所）→ 回填 + 多处读取加兜底；
   - ``campus_info``（0/3046）→ 移除读取，改展示真实事实；
   - ``majors``（0/3046，院校库内）→ 移除读取；
   - 院校对比面板的 ``scores`` / ``ranks``（0/3046）→ 改由
     ``engine.get_school_history()`` 从**录取区**真实聚合。

设计原则：能用**动态口径**断言就不用魔数；跨源一致性用「命中集合内必须零冲突」表达；
版本号按项目约定硬编码一处（`_bump_all_versions.py` 随版本递增自动改写）。
"""
import os

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PKG = os.path.join(ROOT, "gaokao_app")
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
from gaokao_app.utils import (  # noqa: E402
    LOCAL_CITIES,
    build_school_facts,
    build_school_tag_symbol,
    build_school_tags,
    city_key,
    compute_quality_score,
    is_flag,
)

needs_data = pytest.mark.skipif(not os.path.exists(BUILTIN), reason="需 builtin_data.json")

_DATA_CACHE: dict = {}
_ENGINE_CACHE: dict = {}


def _data():
    """模块级缓存：148MB 数据每轮只读一次（否则本文件会白读 ~10 次）。"""
    if "d" not in _DATA_CACHE:
        _DATA_CACHE["d"] = _load(BUILTIN)
    return _DATA_CACHE["d"]


def _engine():
    """模块级共享引擎：`_get_admission_data` 的按科类聚合很贵（~5s/科类），
    共享后整份文件只付一次代价。"""
    if "e" not in _ENGINE_CACHE:
        from gaokao_app.engine import GaokaoEngine
        _ENGINE_CACHE["e"] = GaokaoEngine(_data())
    return _ENGINE_CACHE["e"]

# ── 本轮治理口径（kzhiyuan.com 采集 + gaokao.cn 详情源回填结果，2026-09-16）──
EXPECTED_KZY_CODE = 2998
EXPECTED_KZY_RANK = 1416
EXPECTED_KZY_TAGS = 165
EXPECTED_FOUNDED_YEAR = 2946
EXPECTED_CITY = 3046  # v3.13.99 教育部名单补全 56 校 city（2990+56）
EXPECTED_TOTAL = 3065
KZY_TAG_VOCAB = {"985", "211", "双一流"}


# ══════════════ ① city_key：城市名归一（去后缀） ══════════════

@pytest.mark.parametrize("raw,expected", [
    ("哈尔滨市", "哈尔滨"),
    ("长春市", "长春"),
    ("沈阳市", "沈阳"),
    ("哈尔滨", "哈尔滨"),          # 幂等
    ("黔南布依族苗族自治州", "黔南布依族苗族"),   # 剥离末三字「自治州」
    ("重庆", "重庆"),
])
def test_city_key_strips_suffix(raw, expected):
    assert city_key(raw) == expected


@pytest.mark.parametrize("bad", [None, "", 123, [], {}, False])
def test_city_key_hardened(bad):
    """非字符串/空入参一律安全返回空串（不得穿透 GUI）。"""
    assert city_key(bad) == ""


def test_city_key_feeds_local_cities():
    """归一后必须能命中 LOCAL_CITIES —— 这是城市权重唯一的比对口径。"""
    assert city_key("哈尔滨市") in LOCAL_CITIES
    assert city_key("长春市") in LOCAL_CITIES
    assert city_key("沈阳市") in LOCAL_CITIES
    assert city_key("北京市") not in LOCAL_CITIES


def test_city_weight_was_dormant_pending_product_decision():
    """⚠️ 防回归（**v3.13.61 已正式启用** —— 本用例改为记录历史与前置条件）。

    该 +10 项曾长期休眠，原因是 ``LOCAL_CITIES`` 是无后缀短名（「哈尔滨」）而库内
    ``city`` 是规范全称（「哈尔滨市」）→ 直接比对恒为 False（"读永远为假的值"）。
    v3.13.60 引入 ``city_key()`` 归一后技术上可用，但当时 ``city`` 覆盖率只有
    51.6%，启用会导致**半边院校拿不到加分**（不公平），故刻意保持休眠并上报。

    v3.13.61 先把 ``city`` 覆盖率补到 ~95%+，用户拍板启用 → 本用例随之改为
    断言「已启用」。**启用一个权重的前提是该权重的输入字段覆盖率足够。**
    """
    # 归一后必须能命中（唯一比对口径）
    assert city_key("哈尔滨市") in LOCAL_CITIES
    # 启用后的行为：东北省会 +10
    assert compute_quality_score(False, False, "哈尔滨市") == 10
    assert compute_quality_score(False, False, "哈尔滨") == 10
    assert compute_quality_score(False, False, "沈阳市") == 10
    # 非东北省会不加分（回归防护：别把 +10 加成"所有城市"）
    assert compute_quality_score(False, False, "北京市") == 0
    assert compute_quality_score(False, False, "") == 0
    assert compute_quality_score(False, False, None) == 0
    # 985/211 与城市项可叠加
    assert compute_quality_score(True, False, "哈尔滨市") == 110
    assert compute_quality_score(True, True, "") == 150


# ══════════════ ② build_school_facts：只产出「真有数据」的条目 ══════════════

def test_build_school_facts_empty_for_empty_input():
    assert build_school_facts({}) == []


def test_build_school_facts_includes_founded_year():
    facts = dict(build_school_facts({"founded_year": 1952}))
    assert facts.get("建校年份") == "1952 年"


def test_build_school_facts_includes_kzy_code_and_rank():
    facts = dict(build_school_facts({"kzy_code": 20958, "kzy_rank": 10}))
    assert "掌上志愿码 20958" in facts["院校编号"]
    assert "掌上志愿排名 第 10 名" in facts["院校编号"]


def test_build_school_facts_omits_zero_valued_fields():
    """字段为 0 / 空 / None 时**不得**产出条目（"无数据"不应显示成"0"）。"""
    facts = dict(build_school_facts({
        "founded_year": 0, "kzy_code": "", "kzy_rank": None,
        "num_doctor": "0", "num_master": "", "area": None,
        "city": "", "postcode": "", "email": "",
    }))
    assert facts == {}


def test_build_school_facts_includes_discipline_scale():
    facts = dict(build_school_facts({"num_doctor": 31, "num_master": 46}))
    assert "博士点 31" in facts["学科规模"]
    assert "硕士点 46" in facts["学科规模"]


def test_build_school_facts_never_emits_discipline_assessment():
    """★ 核心防回归：学科评估（discipline_assessment）是**死键**，永不出现在展示里。

    该字段全项目 0/3046，且 kzhiyuan / gaokao.cn 均不提供，无可采集源。
    若将来有人补上，请同时改本测试与 `utils.build_school_facts` 的文档。
    """
    facts = build_school_facts({"discipline_assessment": ["A+ 法学"], "founded_year": 1898})
    labels = [label for label, _ in facts]
    assert "学科评估" not in labels
    assert all("学科评估" not in label for label in labels)
    assert "A+ 法学" not in str(facts)


def test_build_school_facts_handles_garbage_types():
    """任意脏类型不得抛异常。"""
    facts = build_school_facts({
        "founded_year": "1952-10-25", "kzy_code": "20958",
        "num_doctor": "abc", "area": [], "city": 12345, "postcode": None,
    })
    assert isinstance(facts, list)
    assert dict(facts).get("建校年份") == "1952 年"


# ══════════════ ③ 数据侧：回填结果 + 零脏值 ══════════════

@needs_data
def test_version_synced():
    assert _data().get("version") == __version__


@needs_data
def test_kzy_fields_backfilled():
    """掌上志愿码 / 排名 / 标签覆盖（原 0 / 0 / 0）。"""
    sdb = _data()["school_database"]["all"]
    assert len(sdb) == EXPECTED_TOTAL
    assert sum(1 for s in sdb if s.get("kzy_code")) == EXPECTED_KZY_CODE
    assert sum(1 for s in sdb if s.get("kzy_rank")) == EXPECTED_KZY_RANK
    assert sum(1 for s in sdb if s.get("kzy_tags")) == EXPECTED_KZY_TAGS


@needs_data
def test_kzy_code_globally_unique():
    """⚠️ 核心防回归：掌上志愿码是院校主键之一，**全局不得重复**。

    （历史教训：`gaokao_school_id` 曾出现 59 个 ID 被多校共用，见 v3.13.55。）
    """
    sdb = _data()["school_database"]["all"]
    codes = [s["kzy_code"] for s in sdb if s.get("kzy_code")]
    assert len(codes) == len(set(codes)), "掌上志愿码存在重复"


@needs_data
def test_kzy_tags_vocab_and_consistency():
    """标签值域受限；且**命中 kzhiyuan 的院校**其标签必须与库内标识逐位一致。"""
    sdb = _data()["school_database"]["all"]
    for s in sdb:
        tags = s.get("kzy_tags")
        if tags:
            assert set(tags) <= KZY_TAG_VOCAB, f"{s.get('name')} 标签越界: {tags}"

    mismatch = []
    for s in sdb:
        if not s.get("kzy_code"):
            continue                      # 未命中 kzhiyuan 的院校不做跨源比对
        tags = set(s.get("kzy_tags") or [])
        for field, tag in (("f985", "985"), ("f211", "211"), ("dual_class", "双一流")):
            if is_flag(s.get(field)) != (tag in tags):
                mismatch.append((s.get("name"), field))
    assert mismatch == [], f"跨源标识冲突: {mismatch[:5]}"


@needs_data
def test_founded_year_backfilled_and_in_range():
    sdb = _data()["school_database"]["all"]
    years = [s["founded_year"] for s in sdb if s.get("founded_year")]
    assert len(years) == EXPECTED_FOUNDED_YEAR
    assert all(isinstance(y, int) for y in years)
    assert min(years) >= 1800 and max(years) <= 2026


@needs_data
def test_city_backfilled_from_city_name():
    sdb = _data()["school_database"]["all"]
    rows = [s for s in sdb if s.get("city")]
    assert len(rows) == EXPECTED_CITY
    # `city` 必须与 `city_name` 同源（回填规则），且不得是裸地级脏值
    assert all(s.get("city") == (s.get("city_name") or "").strip() for s in rows)
    stripped = sum(1 for s in rows if city_key(s["city"]) and city_key(s["city"]) != s["city"])
    assert stripped / len(rows) > 0.9


@needs_data
def test_dead_keys_still_absent_in_data():
    """`campus_info` / `majors` / `discipline_assessment` 在院校库中仍无数据 ——
    这正是把它们从展示层摘掉的理由；若哪天有数据了，本测试会失败并提醒改回。"""
    sdb = _data()["school_database"]["all"]
    for key in ("campus_info", "majors", "discipline_assessment"):
        n = sum(1 for s in sdb if s.get(key) not in (None, "", [], {}))
        assert n == 0, f"{key} 已有 {n} 条数据，请同步恢复展示层"


@needs_data
def test_school_stats_new_coverage_keys():
    st = _engine().get_school_stats()
    assert st["has_kzy_code"] == EXPECTED_KZY_CODE
    assert st["has_kzy_rank"] == EXPECTED_KZY_RANK
    assert st["has_kzy_tags"] == EXPECTED_KZY_TAGS
    assert st["has_founded_year"] == EXPECTED_FOUNDED_YEAR
    assert st["has_city"] == EXPECTED_CITY
    assert st["total"] == EXPECTED_TOTAL
    # 标签计数与逐条统计一致
    assert st["kzy_tag_counts"].get("985") == 51
    assert st["kzy_tag_counts"].get("双一流") == EXPECTED_KZY_TAGS


# ══════════════ ④ 展示/查询链路：原来恒空的地方现在必须有内容 ══════════════

@needs_data
def test_school_info_carries_new_fields():
    eng = _engine()
    info = eng.get_school_info("哈尔滨工业大学")
    assert info, "哈尔滨工业大学 应在院校库中"
    assert info.get("kzy_code") and info.get("kzy_rank")
    assert info.get("founded_year")
    assert info.get("city")
    facts = dict(build_school_facts(info))
    assert "建校年份" in facts
    assert "院校编号" in facts and "掌上志愿码" in facts["院校编号"]


@needs_data
def test_search_schools_city_filter_matches_full_city_name():
    """城市筛选此前只比 `city`（空）→ 恒无结果；现应按规范全称「哈尔滨市」命中。"""
    eng = _engine()
    hits = eng.search_schools(city="哈尔滨", province="黑龙江", limit=200)
    assert hits, "按城市「哈尔滨」检索不得为空"
    assert all("哈尔滨" in (s.get("city") or s.get("city_name") or "") for s in hits)


@needs_data
def test_school_history_aggregates_from_admission_data():
    """院校对比面板的历年分数/位次 —— 原读院校库 `scores`/`ranks`（0/3046）恒空。"""
    eng = _engine()
    h = eng.get_school_history("哈尔滨工业大学", "黑龙江", "物理类")
    assert h["scores"], "哈工大应有历年投档分"
    assert h["ranks"], "哈工大应有历年位次"
    assert set(h["ranks"]) <= set(h["scores"])
    for y, sc in h["scores"].items():
        assert y.isdigit() and 0 < sc <= 750
        assert h["ranks"].get(y) is None or h["ranks"][y] > 0
    # 同一年取的必须是「校最低投档分」——不得高于任何单组分数
    rows = eng._get_admission_data("黑龙江", "物理类")
    for y, sc in h["scores"].items():
        group_scores = [int((r.get("scores") or {})[y]) for r in rows
                        if r.get("name") == "哈尔滨工业大学" and (r.get("scores") or {}).get(y)]
        assert sc == min(group_scores), f"{y} 年未取到最低投档分"


@needs_data
@pytest.mark.parametrize("args", [
    ("不存在的假院校XYZ", "黑龙江"),
    ("哈尔滨工业大学", ""),
    ("", "黑龙江"),
    (None, "黑龙江"),
])
def test_school_history_handles_empty_input(args):
    eng = _engine()
    h = eng.get_school_history(*args)
    assert h == {"scores": {}, "ranks": {}, "categories": []}


@needs_data
def test_school_history_all_categories_when_unspecified():
    eng = _engine()
    h = eng.get_school_history("哈尔滨工业大学", "黑龙江")
    assert h["scores"], "不指定科类时应遍历该省全部科类"


@needs_data
def test_render_school_detail_text_shows_new_facts_and_no_campus():
    """院校详情：必须出现建校年份；不得再渲染校区信息（数据源不存在）。"""
    from gaokao_app.gui_renderers import render_school_detail_text
    eng = _engine()
    info = eng.get_school_info("哈尔滨工业大学")
    entry = {"school": "哈尔滨工业大学", "city": info.get("city", ""), "scores": {}, "ranks": {}}
    text = render_school_detail_text(entry, {"哈尔滨工业大学": info}, {})
    assert "建校年份" in text
    assert "掌上志愿码" in text
    assert "校区" not in text


@needs_data
def test_build_school_tags_uses_kzy_tags_fallback():
    """kzy_tags 回填后，「双一流但非 985/211」的院校不再显示「普通」。"""
    sdb = _data()["school_database"]["all"]
    dual_only = [s for s in sdb if s.get("kzy_tags") == ["双一流"]]
    assert dual_only, "应存在「仅双一流」的院校"
    for s in dual_only[:20]:
        assert build_school_tags(s, include_dual=True) != "普通"
        assert build_school_tag_symbol(s) in (" ", "★", "◆", "⚠")


# ══════════════ ⑤ 静态守卫：死读模式不得复活 ══════════════

FORBIDDEN_READ_PATTERNS = (
    'school_info.get("majors"',
    "school_info.get('majors'",
    'school_info.get("campus_info"',
    "school_info.get('campus_info'",
    '.get("discipline_assessment"',
    ".get('discipline_assessment'",
    'school_info.get("scores"',
    "school_info.get('scores'",
    'school_info.get("ranks"',
    "school_info.get('ranks'",
)


def test_no_dead_field_reads_in_package():
    """★ 静态守卫：`gaokao_app/` 内不得再出现「读一个数据里不存在的键」的写法。

    这类缺陷的共同特征：**不报错、不告警，界面上静默不显示** ——
    读一个不存在的键与读一个永远为假的值，用户看到的表现完全一样。
    """
    bad = []
    for fn in sorted(os.listdir(PKG)):
        if not fn.endswith(".py"):
            continue
        with open(os.path.join(PKG, fn), encoding="utf-8") as f:
            src = f.read()
        for pat in FORBIDDEN_READ_PATTERNS:
            if pat in src:
                bad.append(f"{fn}: {pat}")
    assert bad == [], f"发现死读写法: {bad}"


def test_exporter_facts_helper_exists_and_legacy_gone():
    """导出器：`_add_school_facts` 存在、旧 `_add_school_campuses` 已移除、
    `_truncate` 保留（仍被既有测试引用）。"""
    from gaokao_app import exporter
    assert hasattr(exporter, "_add_school_facts")
    assert not hasattr(exporter, "_add_school_campuses")
    assert hasattr(exporter, "_truncate")


def test_utils_exports_new_helpers():
    from gaokao_app import utils
    for name in ("city_key", "build_school_facts", "is_flag"):
        assert hasattr(utils, name), name
        assert callable(getattr(utils, name))
