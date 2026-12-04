# -*- coding: utf-8 -*-
"""v3.13.61 专项回归测试 —— 四项遗留修复 + 一项新发现。

覆盖用户本轮点名的四件事：
  ① **启用东北省会 +10 权重**（v3.13.60 曾刻意休眠，因为 city 覆盖率只 51.6%）
  ② **补录 kzhiyuan 有 / 库内无的院校**（含军校，打 ``school_category`` 标）
  ③ **排名覆盖率**：kzy_rank 源侧只有 ~46% → 引入五体系排名（软科/校友会/QS/USNews/教育在线）
  ④ **city / founded_year 覆盖率**：gaokao.cn 详情源批量补齐

外加本轮**新发现**并一并修复的一件事：
  ⑤ **曾用名（old_name / bdold_name）别名机制** —— 权威源只收现名，投档数据横跨多年
     用的是旧名（湖州师范学院→湖州师范大学、华北科技学院→应急管理大学 …），
     旧名查不到院校库任何信息且**静默无提示**。

⚠️ 性能：本文件所有数据/引擎访问都走模块级 ``_DATA_CACHE`` / ``_ENGINE_CACHE`` 单例。
   `builtin_data.json` 约 149MB，每次 ``_load()`` 约 1.7s、每次 ``GaokaoEngine(...)``
   另加数秒（``_get_admission_data`` 首次聚合约 5s/科类）。
   **新写专项测试必须自己做这层缓存**，否则单文件轻松跑掉一分钟。
"""
from __future__ import annotations

import inspect
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import orjson

    def _read(path):
        with open(path, "rb") as f:
            return orjson.loads(f.read().lstrip(b"\xef\xbb\xbf"))
except ImportError:
    import json

    def _read(path):
        with open(path, "rb") as f:
            raw = f.read()
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        return json.loads(raw.decode("utf-8"))


from gaokao_app.config_paths import __version__ as VERSION  # noqa: E402
from gaokao_app.utils import (  # noqa: E402
    ALL_SCHOOL_STATUSES,
    LOCAL_CITIES,
    RANK_SYSTEMS,
    SCHOOL_CATEGORY_MILITARY,
    SCHOOL_STATUS_LABELS,
    SCHOOL_STATUS_NO_SOURCE_ID,
    build_school_facts,
    build_school_tag_symbol,
    build_school_tags,
    city_key,
    compute_quality_score,
    parse_former_names,
    primary_rank,
)

BUILTIN = os.path.join(ROOT, "builtin_data.json")
needs_data = pytest.mark.skipif(not os.path.exists(BUILTIN), reason="需 builtin_data.json")

DATA = {}
ENGINE = {}

# 覆盖率下限（防回归：低于此值说明补数被回退，而权重却仍开着 → 不公平）
MIN_CITY = 0.90
MIN_FOUNDED = 0.90
MIN_RANK = 0.90


def _data():
    """模块级缓存：148MB 数据整份文件只读一次（否则本文件会白读十几次）。"""
    if "d" not in DATA:
        DATA["d"] = _read(BUILTIN)
    return DATA["d"]


def _sdb():
    return _data()["school_database"]["all"]


def _engine():
    if "e" not in ENGINE:
        from gaokao_app.engine import GaokaoEngine
        ENGINE["e"] = GaokaoEngine(_data())
    return ENGINE["e"]


# ══════════════ ① 版本与数据同步 ══════════════

@needs_data
def test_version_synced():
    assert _data().get("version") == VERSION


@needs_data
def test_school_database_total_synced():
    """补录后 ``school_database.total`` 必须等于 ``len(all)``（漏同步是经典缺陷）。"""
    db = _data()["school_database"]
    assert db.get("total") == len(db["all"])


# ══════════════ ② 城市权重：启用 + 前置条件 ══════════════

@pytest.mark.parametrize("city", ["哈尔滨", "哈尔滨市", "长春", "长春市", "沈阳", "沈阳市"])
def test_city_weight_enabled(city):
    """东北三省省会：归一后必须命中 LOCAL_CITIES 并加 QUALITY_LOCAL_CITY(10)。"""
    assert compute_quality_score(False, False, city) == 10
    assert city_key(city) in LOCAL_CITIES


@pytest.mark.parametrize("bad", ["北京市", "上海市", "广州市", "", None, 123, [], {}, "哈尔滨道里区"])
def test_city_weight_scoped(bad):
    """⚠️ 防回归：+10 **只**给 LOCAL_CITIES，别写成"所有城市"或误命中。

    注意 ``"哈尔滨道里区"`` 也应**不**命中 —— ``city_key`` 只剥地级后缀，
    不做子串匹配。若哪天它命中，说明归一函数被改成了模糊匹配。
    """
    assert compute_quality_score(False, False, bad) == 0


def test_city_weight_stacks_with_flags():
    assert compute_quality_score(True, False, "哈尔滨市") == 110
    assert compute_quality_score(False, True, "长春") == 60
    assert compute_quality_score(True, True, "沈阳市") == 160
    assert compute_quality_score(True, True, "北京市") == 150


@needs_data
def test_city_weight_precondition_coverage():
    """★ 本轮最重要的前置条件守卫。

    「启用一个权重」的前提是「该权重的输入字段覆盖率足够」。若 ``city`` 覆盖率
    掉回 v3.13.60 的 51.6%，权重虽仍生效但**只有半边院校拿得到加分**，
    推荐结果会系统性偏向"字段填得全"的院校 —— 这是隐性偏差，界面上看不出来。
    所以把覆盖率也纳入防回归。
    """
    rows = _sdb()
    n = sum(1 for s in rows if s.get("city"))
    assert n / len(rows) >= MIN_CITY, "city 覆盖率 %.1f%% 低于门槛，不应开启城市权重" % (100.0 * n / len(rows))


# ══════════════ ③ 排名：五体系与覆盖率 ══════════════

def test_rank_systems_definition():
    keys = [k for k, _l, _s in RANK_SYSTEMS]
    assert keys == ["rank_ruanke", "rank_xyh", "rank_qs", "rank_us", "rank_eol"]
    # 优先级顺序（越靠前越权威）必须稳定，否则表格「排名」列会莫名变化
    assert RANK_SYSTEMS[0][0] == "rank_ruanke"
    assert RANK_SYSTEMS[-1][0] == "rank_eol"


@pytest.mark.parametrize("case,expected", [
    ({"rank_ruanke": 12, "rank_eol": 5}, ("软科", 12)),
    ({"rank_eol": 2369}, ("教育在线", 2369)),
    ({"rank_xyh": "95"}, ("校友会", 95)),
    ({"rank_ruanke": "0", "rank_xyh": 0, "rank_eol": "0"}, ("", 0)),
    ({}, ("", 0)),
    (None, ("", 0)),
])
def test_primary_rank(case, expected):
    assert primary_rank(case if isinstance(case, dict) else {}) == expected


@needs_data
def test_rank_coverage_covers_vocational():
    """★ 排名覆盖率必须显著高于 kzy_rank 单口径（后者源侧仅约 46%）。

    ``rank_eol``（中国教育在线）是高职/职业本科排名的唯一来源，
    少了它覆盖率就上不去 —— 这是本项修复的**关键**。

    ⚠️ 计数口径必须走 ``primary_rank``（>0）。四个老体系对「无排名」存的是
    **字符串 ``"0"``**，真值判断会虚高 80 所（详见下一条防回归用例）。
    """
    rows = _sdb()
    n_kzy = sum(1 for s in rows if s.get("kzy_rank") not in (None, "", 0))
    n_any = sum(1 for s in rows if primary_rank(s)[1])
    assert n_any / len(rows) >= MIN_RANK, "五体系排名覆盖率 %.1f%% 不足" % (100.0 * n_any / len(rows))
    assert n_any > n_kzy, "五体系排名(%d)必须多于单独的掌上志愿排名(%d)" % (n_any, n_kzy)
    assert sum(1 for s in rows if primary_rank({"rank_eol": s.get("rank_eol")})[1]) > 0, \
        "rank_eol 无数据 → 高职排名会全空"


@needs_data
def test_rank_zero_string_is_not_counted_as_ranked():
    """★★ 防回归：字符串 ``"0"`` 在 Python 里是**真值** —— 绝不能把「无排名」算成「有排名」。

    软科/校友会/QS/USNews 四个体系对无排名院校写入的是字符串 ``"0"``
    （各 861/828/1468/1154 条）。用 ``if s.get(k)`` 统计会把 80 所无排名院校
    计入 ``has_rank``（虚高 2928 vs 真实 2848）。
    这是 ``city_key`` 那类「读永远为假的值」的**对偶形态**，同样是静默偏差。
    """
    # 纯函数行为：字符串 "0" / 整数 0 / 缺字段，一律算「无排名」
    for bad in ({"rank_ruanke": "0"}, {"rank_ruanke": 0, "rank_xyh": "0"},
                {"rank_qs": "0", "rank_us": "0", "rank_eol": "0"}, {}):
        assert primary_rank(bad)[1] == 0, bad
    assert primary_rank({"rank_ruanke": "0", "rank_eol": 100})[1] == 100

    rows = _sdb()
    positive = sum(1 for s in rows if primary_rank(s)[1])
    st = _engine().get_school_stats()
    assert st["has_rank"] == positive, \
        "has_rank=%d 应为 %d（疑似又用回了真值判断）" % (st["has_rank"], positive)

    # 数据侧仍有字符串 "0" 时，两种口径必须**不同** —— 相同即说明口径被改回真值判断
    n_str_zero = sum(1 for s in rows if s.get("rank_ruanke") == "0")
    if n_str_zero:
        truthy = sum(1 for s in rows if any(s.get(k) for k, _l, _st in RANK_SYSTEMS))
        assert st["has_rank"] < truthy, (
            "数据含 %d 条字符串 \"0\"，但 has_rank(%d) 与真值口径(%d) 同值 → 计数口径已回退"
            % (n_str_zero, st["has_rank"], truthy))


@needs_data
def test_rank_qs_not_polluted_by_cn_scale():
    """★★ 防回归：``rank_qs`` 存的是 **QS 世界排名**，不得混入国内口径值。

    gaokao.cn ``info.json`` 的 ``qs_rank`` 是**国内口径**（北大 2 / 清华 1 /
    浙大 5 / 新疆大学 100，**上限 100**），与库内既有 **QS 世界排名**
    （北大 13 / 上海大学 443 / 华东理工 670）**不是同一体系**。混入同一字段
    会让「排名」列出现两套不可比的数值 —— 静默误导，比缺数据更糟。

    v3.13.61 实测曾误采 51 处（32 处覆盖区间带 ``'851-900'`` + 19 处补空），
    已全部回退到 v3.13.60 原值；本用例锁死该回退。

    ⚠️ 判据只能用**类型**，不能用「值 ≤100」—— QS 世界排名里北大 13 /
    清华 14 / 上交 36 本身就是小数值（基线共 8 条 ≤100），阈值判据会误伤。
    其余四套体系（软科/校友会/USNews/教育在线）经抽样核对量纲一致
    （北大 2/1/19、浙大 3/3/35、上海大学 60/67/279 全部吻合），故不纳入守卫。
    """
    rows = _sdb()
    ints = [(s["name"], s["rank_qs"]) for s in rows
            if isinstance(s.get("rank_qs"), int) and not isinstance(s.get("rank_qs"), bool)]
    assert not ints, "rank_qs 出现整数（疑似混入国内口径 qs_rank）：%s" % ints[:5]

    # v3.13.60 基线口径：字符串型正整数 55 条。误采后为 110 条（55 旧 + 55 新）。
    n_pos = sum(1 for s in rows if primary_rank({"rank_qs": s.get("rank_qs")})[1])
    assert n_pos == 55, "rank_qs 正整数条目 %d，基线为 55 —— 疑似又混入了源侧值" % n_pos


@needs_data
def test_build_school_facts_includes_eol_rank():
    facts = dict(build_school_facts({"rank_ruanke": 12, "rank_eol": 100}))
    assert "社会排名" in facts
    assert "软科 第 12" in facts["社会排名"]
    assert "教育在线 第 100" in facts["社会排名"]


# ══════════════ ④ city / founded_year 补足 ══════════════

@needs_data
def test_city_and_founded_year_coverage():
    rows = _sdb()
    n_city = sum(1 for s in rows if s.get("city"))
    n_fy = sum(1 for s in rows if s.get("founded_year"))
    assert n_city / len(rows) >= MIN_CITY, "city 覆盖 %.1f%%" % (100.0 * n_city / len(rows))
    assert n_fy / len(rows) >= MIN_FOUNDED, "founded_year 覆盖 %.1f%%" % (100.0 * n_fy / len(rows))


@needs_data
def test_founded_year_derived_from_create_date():
    """``founded_year`` 必须与 ``create_date`` 同源且年份在合理区间。"""
    rows = [s for s in _sdb() if s.get("founded_year")]
    assert rows
    assert all(1800 <= s["founded_year"] <= 2026 for s in rows)
    bad = [s["name"] for s in rows
           if s.get("create_date") and str(s["create_date"])[:4] != str(s["founded_year"])]
    assert not bad, "founded_year 与 create_date 不一致：%s" % bad[:5]


@needs_data
def test_city_present_in_both_keys():
    """``city`` 与 ``city_name`` 双键并存（历史读点两种都有），值必须一致。"""
    rows = _sdb()
    mismatched = [s["name"] for s in rows
                  if s.get("city") and s.get("city_name")
                  and s["city"].strip() != s["city_name"].strip()]
    assert not mismatched, "city/city_name 不一致：%s" % mismatched[:5]


# ══════════════ ⑤ 曾用名别名机制（本轮新发现） ══════════════

def test_parse_former_names_merges_and_dedupes():
    s = {"name": "应急管理大学", "old_name": "华北科技学院",
         "bdold_name": "防灾科技学院,华北科技学院"}
    got = parse_former_names(s)
    assert got == ["华北科技学院", "防灾科技学院"]


def test_parse_former_names_strips_self_and_separators():
    s = {"name": "天水师范大学", "old_name": "天水师范高等专科学校、天水师范学院",
         "bdold_name": "天水师范大学"}
    got = parse_former_names(s)
    assert "天水师范大学" not in got          # 不把自己当曾用名
    assert "天水师范高等专科学校" in got
    assert "天水师范学院" in got


@pytest.mark.parametrize("bad", [None, {}, {"old_name": None}, {"old_name": 123},
                                 {"old_name": ""}, {"name": None, "bdold_name": []}])
def test_parse_former_names_hardened(bad):
    """任意脏入参不得抛异常（展示层会直接调用）。"""
    assert parse_former_names(bad) == []


def test_build_school_facts_shows_former_names_and_category():
    facts = dict(build_school_facts({
        "name": "湖州师范大学", "old_name": "湖州师范学院",
        "school_category": SCHOOL_CATEGORY_MILITARY,
    }))
    assert facts["曾用名"] == "湖州师范学院"
    assert facts["办学类别"] == SCHOOL_CATEGORY_MILITARY


def test_build_school_tags_category_coexists_with_flags():
    """军事院校与 985/211 **并存**展示（不像 school_status 那样整体顶替）。"""
    assert build_school_tags({"school_category": "军事院校", "f985": "1", "f211": "1"}) == "军事院校/985/211"
    assert build_school_tags({"school_category": "军事院校"}) == "军事院校"
    # 状态仍最高优先
    assert build_school_tags({"school_status": "已停办", "school_category": "军事院校"}) == "已停办"


def test_tag_symbol_priority():
    assert build_school_tag_symbol({"school_status": "已停办"}) == "⚠"
    assert build_school_tag_symbol({"f985": "1"}) == "★"
    assert build_school_tag_symbol({"f211": "1"}) == "◆"
    assert build_school_tag_symbol({"school_category": "军事院校"}) == "✦"
    assert build_school_tag_symbol({}) == " "


@needs_data
def test_former_names_backfilled_in_data():
    rows = _sdb()
    n = sum(1 for s in rows if parse_former_names(s))
    assert n > 200, "曾用名仅 %d 条，gaokao.cn old_name/bdold_name 似未回填" % n
    # 抽查三个已知更名（权威源 old_name 已确认）
    by_name = {s["name"]: s for s in rows}
    for new_name, old_name in (("湖州师范大学", "湖州师范学院"),
                               ("吉林化工大学", "吉林化工学院"),
                               ("应急管理大学", "华北科技学院")):
        assert new_name in by_name, "库内缺 %s" % new_name
        assert old_name in parse_former_names(by_name[new_name]), \
            "%s 的曾用名未含 %s" % (new_name, old_name)


@needs_data
def test_engine_resolves_former_name():
    """★ 旧名必须能解析到库内条目 —— 否则投档数据里用旧名的记录取不到院校信息。"""
    eng = _engine()
    for old_name, expect_new in (("湖州师范学院", "湖州师范大学"),
                                 ("华北科技学院", "应急管理大学"),
                                 ("防灾科技学院", "应急管理大学"),
                                 ("南昌工程学院", "江西水利电力大学")):
        info = eng.get_school_info(old_name)
        assert isinstance(info, dict), "旧名 %s 解析不到院校库条目" % old_name
        assert info.get("name") == expect_new, "%s → %s（期望 %s）" % (old_name, info.get("name"), expect_new)


@needs_data
def test_former_name_carries_full_school_metadata():
    """别名命中后必须能取到城市等元信息（这才是修复的真正目的）。"""
    info = _engine().get_school_info("湖州师范学院")
    assert info and info.get("city"), "旧名命中但取不到 city"


@needs_data
def test_alias_map_never_shadows_present_name():
    """⚠️ 防回归：别名表**不得**覆盖真实现名（同现名 → 现名优先）。"""
    eng = _engine()
    rows = _sdb()
    present = set(s["name"] for s in rows)
    for alias, target in eng.school_alias_map.items():
        assert alias not in present, "别名 %s 其实是库内现名 → 会遮蔽真实条目" % alias
    # 现名查询永远返回自己
    for s in rows:
        if s.get("name") in present:
            got = eng.get_school_info(s["name"])
            assert got is None or got.get("name") == s["name"] or got.get("name") is None


@needs_data
def test_search_schools_matches_former_name():
    """用户按旧名搜索也必须能搜到（投档数据跨年，用户记的是旧名）。"""
    got = _engine().search_schools(keyword="华北科技学院", limit=20)
    names = [s["name"] for s in got]
    assert "应急管理大学" in names, "按旧名搜索未命中：%s" % names[:5]


@needs_data
def test_no_bare_school_name_map_get():
    """★ 静态守卫：**禁止裸用 ``_school_name_map.get(...)``**。

    裸用会漏掉曾用名 → 旧名取不到城市/985/建校年份，且**静默无提示**
    （不报错、不告警、测试全绿）。必须统一走 ``engine._school_info()``。

    用 **AST** 而非文本匹配：文本匹配会被 docstring / 注释里提到的写法误报
    （v3.13.61 实测踩到）。AST 只统计**真实代码**里的属性访问。
    """
    import ast

    import gaokao_app.engine as eng_mod

    src = inspect.getsource(eng_mod)
    tree = ast.parse(src)
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "get":
            inner = node.value
            if isinstance(inner, ast.Attribute) and inner.attr == "_school_name_map":
                hits.append(node.lineno)
    # 允许的唯一一处：`_school_info()` 内部（现名优先查找）
    assert len(hits) == 1, "裸用 _school_name_map.get 的行号：%s" % hits

    # 其它模块不得绕过引擎直接访问该私有索引
    import gaokao_app.data_updater as du_mod
    import gaokao_app.exporter as exp_mod
    import gaokao_app.gui as gui_mod
    import gaokao_app.gui_renderers as gr_mod
    import gaokao_app.utils as utils_mod
    for mod in (exp_mod, gui_mod, gr_mod, utils_mod, du_mod):
        tree = ast.parse(inspect.getsource(mod))
        bad = [n.attr for n in ast.walk(tree)
               if isinstance(n, ast.Attribute) and n.attr == "_school_name_map"]
        assert not bad, "%s 直接访问了 _school_name_map" % mod.__name__


# ══════════════ ⑥ 补录院校的不变量 ══════════════

@needs_data
def test_added_schools_unique_keys():
    rows = _sdb()
    names = [s["name"] for s in rows]
    assert len(names) == len(set(names)), "院校名重复"
    codes = [str(s["kzy_code"]) for s in rows if s.get("kzy_code") is not None]
    assert len(codes) == len(set(codes)), "kzy_code 全局重复"


@needs_data
def test_military_category_only_on_military_names():
    """``school_category`` 只应打给军校/武警院校（避免误标普通院校）。

    判据用**双重**而非单一关键词表：名称命中军警关键词 **或** 权威源
    ``is_military_academy == 1``。只用关键词表会漏掉不带"海/空/陆/武警"字样的
    军种院校（实测漏了 ``联勤保障部队工程大学`` / ``信息支援部队工程大学``）。
    """
    mil_kw = ("中国人民解放军", "解放军", "武警", "武装警察部队",
              "海军", "空军", "陆军", "火箭军", "军事", "国防大学",
              "部队", "军医", "国防")
    rows = [s for s in _sdb() if s.get("school_category")]
    assert rows, "无 school_category 条目 → 军校补录未生效"
    bad = [s["name"] for s in rows
           if not any(k in s["name"] for k in mil_kw)
           and s.get("is_military_academy") not in (1, "1", True)]
    assert not bad, "被误标为军事院校的普通院校：%s" % bad


@needs_data
def test_military_schools_have_no_fabricated_flags():
    """军校补录项不得凭空写 985/211（除非 kzhiyuan 明确给值，如国防科技大学）。"""
    for s in _sdb():
        if s.get("school_category") != SCHOOL_CATEGORY_MILITARY:
            continue
        if s.get("f985"):
            assert s.get("kzy_tags") and "985" in s["kzy_tags"], \
                "%s 有 f985 但无对应 kzy_tags（疑似臆造）" % s["name"]


@needs_data
def test_military_schools_marked_no_campus_info_dead_keys():
    """补录后 ``campus_info`` 仍不得出现（v3.13.60 已把该死键摘除）。"""
    for key in ("campus_info", "discipline_assessment"):
        n = sum(1 for s in _sdb() if s.get(key) not in (None, "", [], {}))
        assert n == 0, "%s 已有 %d 条数据，请同步恢复展示层" % (key, n)


@needs_data
def test_no_source_id_entries_flagged_active():
    """补录的无 ID 院校必须标 ``活跃·源无ID`` —— 不能让「无 ID」等于「来历不明」。

    v3.13.58 立的不变量是「每一所无 ID 院校都解释得清」，本轮补录的 19 所在
    kzhiyuan 投档数据里真实在招，只是权威源 ``list.json`` 未收录。
    """
    noid = [s for s in _sdb() if not s.get("gaokao_school_id")]
    tagged = [s for s in noid if s.get("school_status") == SCHOOL_STATUS_NO_SOURCE_ID]
    assert len(tagged) == 19, "活跃·源无ID 应为 19 所，实际 %d" % len(tagged)
    for s in noid:
        assert s.get("school_status") in ALL_SCHOOL_STATUSES, s.get("name")
        assert s.get("status_note"), s.get("name")
    # 这 19 所全部带 kzy_code（来源可溯），否则说明选错了集合
    assert all(s.get("kzy_code") is not None for s in tagged)


@needs_data
def test_no_source_id_status_is_not_abnormal():
    """该状态必须是**备注型**：不进异常域、不计异常数、不顶替标签、不触发 ⚠。"""
    assert SCHOOL_STATUS_NO_SOURCE_ID not in SCHOOL_STATUS_LABELS
    assert SCHOOL_STATUS_NO_SOURCE_ID in ALL_SCHOOL_STATUSES
    s = {"name": "活校", "school_status": SCHOOL_STATUS_NO_SOURCE_ID,
         "f985": "1", "kzy_tags": ["985"]}
    assert build_school_tag_symbol(s) != "⚠"
    assert build_school_tags(s) == "985"

    st = _engine().get_school_stats()
    assert st["status_counts"].get(SCHOOL_STATUS_NO_SOURCE_ID) == 19
    # 异常计数只算四型 —— 活校不得被算成异常
    assert st["abnormal_count"] == sum(st["status_counts"].get(k, 0)
                                       for k in SCHOOL_STATUS_LABELS)


def test_add_module_helpers_exported():
    import gaokao_app as pkg
    for name in ("parse_former_names", "primary_rank", "RANK_SYSTEMS",
                 "SCHOOL_CATEGORY_MILITARY", "city_key",
                 "SCHOOL_STATUS_NO_SOURCE_ID", "ALL_SCHOOL_STATUSES"):
        assert hasattr(pkg, name), "包未导出 %s" % name
