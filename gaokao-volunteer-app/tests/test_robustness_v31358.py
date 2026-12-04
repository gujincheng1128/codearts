# -*- coding: utf-8 -*-
"""v3.13.58 院校库分级打标 + 权威库缺口补录专项测试。

承接 2026-09-16 院校库治理（两项均获用户确认）：
  1. 56 所无 gaokao_school_id 条目**全保留 + 分级打标**
     （已停办 / 已更名 / 无数据 / 活校·待拆分），不做删除；
  2. 补入权威源 static-data.gaokao.cn 真缺 81 所
     + 13 所独立招生分校区/港校本体（名称变体），院校库 2952 → 3046。

v3.13.61 口径更新：补录的 19 所（kzhiyuan 有、权威源 list.json 无）**同样无 ID**，
无 ID 桶 56 → 75；它们**在招**，故标 ``活跃·源无ID``（不属于四型异常），
`abnormal_count` 因此仍为 56。

设计原则：**能用动态口径断言就不用魔数**，版本号按项目约定硬编码一处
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
from gaokao_app.utils import (  # noqa: E402
    ALL_SCHOOL_STATUSES,
    SCHOOL_STATUS_LABELS,
    SCHOOL_STATUS_NO_SOURCE_ID,
    build_school_tag_symbol,
    build_school_tags,
)

needs_data = pytest.mark.skipif(not os.path.exists(BUILTIN), reason="需 builtin_data.json")

# ── 本轮治理的权威口径（用户已确认） ──
EXPECTED_STATUS = {
    "无数据": 37,
    "已停办": 16,
    "已更名": 2,
    "活校·待拆分": 1,
}
LEGACY_TOTAL = 56          # 治理前无 ID 条目数（一所不删，全部属四型异常）
NO_SOURCE_ID_TOTAL = 19    # v3.13.61 补录进来但权威源无 ID 的在招院校
NOID_TOTAL = LEGACY_TOTAL + NO_SOURCE_ID_TOTAL   # 75
NEW_SCHOOLS_MIN = 94       # 本轮补入下限
RENAMED = {
    "安徽公安职业学院": ("安徽公安学院", "3688"),
    "河北石油职业技术学院": ("河北石油职业技术大学", "689"),
}
SPOT_CHECK_NEW = [
    "北京大学医学部", "上海交通大学医学院", "复旦大学上海医学院", "浙江大学医学院",
    "中国人民解放军国防科技大学", "海军军医大学", "东北大学秦皇岛分校",
    "华北电力大学（北京）", "华北电力大学（保定）",
    "哈尔滨工业大学（威海）", "山东大学（威海）", "香港大学", "澳门大学",
]


@pytest.fixture(scope="module")
def builtin():
    return _load(BUILTIN)


@pytest.fixture(scope="module")
def sdb(builtin):
    return builtin["school_database"]


@pytest.fixture(scope="module")
def sdb_all(sdb):
    return sdb["all"]


# ══════════════ 1. 数据版本 ══════════════

@needs_data
def test_data_version(builtin):
    assert builtin.get("version") == __version__


# ══════════════ 2. 院校库规模 ══════════════

@needs_data
def test_school_db_total_consistent(sdb, sdb_all):
    """total 必须与 all 实际长度一致（曾出现 total 与实际脱节）。"""
    assert sdb["total"] == len(sdb_all)
    assert len(sdb_all) >= 2952 + NEW_SCHOOLS_MIN


@needs_data
def test_names_unique(sdb_all):
    """院校名全局唯一——补录不得引入重名条目。"""
    names = [s.get("name") for s in sdb_all if isinstance(s, dict)]
    assert len(names) == len(set(names))


@needs_data
def test_gaokao_id_unique(sdb_all):
    """院校库主键 gaokao_school_id 全局唯一（v3.13.55 校正成果不得回退）。"""
    ids = [str(s.get("gaokao_school_id")) for s in sdb_all
           if isinstance(s, dict) and s.get("gaokao_school_id")]
    assert len(ids) == len(set(ids))
    assert len(ids) >= 2990


# ══════════════ 3. 无 ID 条目：一所不删 + 全部打标 ══════════════

@needs_data
def test_no_id_entries_kept(sdb_all):
    """一所不删：无 ID 条目 = Legacy 56 + v3.13.61 补录 19 = 75 所。"""
    noid = [s for s in sdb_all if isinstance(s, dict) and not s.get("gaokao_school_id")]
    assert len(noid) == NOID_TOTAL, f"无 ID 条目 {len(noid)} 所，应为 {NOID_TOTAL}"


@needs_data
def test_all_no_id_entries_tagged(sdb_all):
    """75 所无 ID 条目必须**全部**带 school_status 与 status_note。

    v3.13.61 起取值域扩到 ``ALL_SCHOOL_STATUSES``：四型异常 + 「活跃·源无ID」。
    不变量本意是「用户看到的每一所无 ID 院校都解释得清来历」。
    """
    noid = [s for s in sdb_all if isinstance(s, dict) and not s.get("gaokao_school_id")]
    for s in noid:
        assert s.get("school_status") in ALL_SCHOOL_STATUSES, s.get("name")
        assert s.get("status_note"), s.get("name")


@needs_data
def test_split_legacy_vs_no_source_id(sdb_all):
    """无 ID 条目必须恰好二分：Legacy 四型异常 56 所 + 「活跃·源无ID」19 所。"""
    noid = [s for s in sdb_all if isinstance(s, dict) and not s.get("gaokao_school_id")]
    abnormal = [s for s in noid if s.get("school_status") in SCHOOL_STATUS_LABELS]
    active = [s for s in noid if s.get("school_status") == SCHOOL_STATUS_NO_SOURCE_ID]
    assert len(abnormal) == LEGACY_TOTAL, f"四型异常 {len(abnormal)} ≠ {LEGACY_TOTAL}"
    assert len(active) == NO_SOURCE_ID_TOTAL, f"活跃·源无ID {len(active)} ≠ {NO_SOURCE_ID_TOTAL}"
    assert len(abnormal) + len(active) == len(noid), "存在既非异常也非活跃·源无ID 的无 ID 条目"


@needs_data
def test_no_source_id_entries_are_genuinely_active(sdb_all, builtin):
    """⚠️ 语义守卫：标「活跃·源无ID」的院校必须**真在招**。

    否则就是拿它给「无数据」的院校洗白 —— 那会让该标签变成垃圾桶。
    判据：必须被投档数据（toudang_groups / major_toudang）**实际引用**，
    或带有 kzhiyuan 侧排名/招生标记（说明源侧确实在招它）。
    """
    active = {s["name"] for s in sdb_all
              if isinstance(s, dict) and s.get("school_status") == SCHOOL_STATUS_NO_SOURCE_ID}
    assert active, "无「活跃·源无ID」条目，断言失效"

    cited = set()

    def _scan(node):
        if isinstance(node, dict):
            if isinstance(node.get("name"), str):
                cited.add(node["name"])
            for v in node.values():
                _scan(v)
        elif isinstance(node, list):
            for it in node:
                _scan(it)

    for top in ("toudang_groups", "major_toudang"):
        _scan(builtin.get(top, {}))

    idx = {s["name"]: s for s in sdb_all if isinstance(s, dict) and s.get("name")}
    bad = []
    for n in active:
        s = idx[n]
        if n in cited:
            continue
        # 未被投档数据引用的（本轮 8 所军校）必须仍带 kzhiyuan 招生标记
        if s.get("kzy_code") is None and not s.get("kzy_rank"):
            bad.append(n)
    assert not bad, f"标活跃却既无投档引用也无源侧招生标记: {sorted(bad)}"


@needs_data
def test_no_source_id_not_treated_as_abnormal(sdb_all):
    """「活跃·源无ID」**不得**触发 ⚠、不得顶替 985/211 标签。"""
    for s in sdb_all:
        if isinstance(s, dict) and s.get("school_status") == SCHOOL_STATUS_NO_SOURCE_ID:
            assert build_school_tag_symbol(s) != "⚠", s.get("name")
            assert build_school_tags(s) != SCHOOL_STATUS_NO_SOURCE_ID, s.get("name")


@needs_data
def test_status_distribution(sdb_all):
    """四型异常分级计数仍精确匹配：无数据 37 / 已停办 16 / 已更名 2 / 活校·待拆分 1。"""
    got = {}
    for s in sdb_all:
        if isinstance(s, dict) and s.get("school_status") in SCHOOL_STATUS_LABELS:
            got[s["school_status"]] = got.get(s["school_status"], 0) + 1
    assert got == EXPECTED_STATUS, got


@needs_data
def test_renamed_entries_link_successor(sdb_all):
    """更名校必须给出新校名与权威 gaokao_school_id 指向。"""
    idx = {s["name"]: s for s in sdb_all if isinstance(s, dict) and s.get("name")}
    for old, (new, sid) in RENAMED.items():
        s = idx.get(old)
        assert s is not None, f"缺少更名校 {old}"
        assert s["school_status"] == "已更名"
        assert s["renamed_to"] == new
        assert str(s["successor_gaokao_school_id"]) == sid
        # 新校名同时存在于库内（补录后）
        assert new in idx, f"新任校名 {new} 未入库"


@needs_data
def test_stopped_schools_are_cited(sdb_all, builtin):
    """「已停办」条目必须确有历史投档数据（否则应归入「无数据」）。"""
    stopped = {s["name"] for s in sdb_all
               if isinstance(s, dict) and s.get("school_status") == "已停办"}
    assert len(stopped) == 16

    cited = set()

    def _scan(node):
        if isinstance(node, dict):
            if isinstance(node.get("name"), str):
                cited.add(node["name"])
            for v in node.values():
                _scan(v)
        elif isinstance(node, list):
            for it in node:
                _scan(it)

    for top in ("toudang_groups", "major_toudang"):
        _scan(builtin.get(top, {}))
    missing = stopped - cited
    assert not missing, f"标记已停办却无数据引用: {sorted(missing)[:5]}"


@needs_data
def test_nodata_schools_are_uncited(sdb_all, builtin):
    """「无数据」条目必须确实无任何投档数据引用。"""
    nodata = {s["name"] for s in sdb_all
              if isinstance(s, dict) and s.get("school_status") == "无数据"}
    assert len(nodata) == 37

    cited = set()

    def _scan(node):
        if isinstance(node, dict):
            if isinstance(node.get("name"), str):
                cited.add(node["name"])
            for v in node.values():
                _scan(v)
        elif isinstance(node, list):
            for it in node:
                _scan(it)

    for top in ("toudang_groups", "major_toudang"):
        _scan(builtin.get(top, {}))
    overlap = nodata & cited
    assert not overlap, f"标记无数据却有引用: {sorted(overlap)[:5]}"


@needs_data
def test_huadian_kept_as_active(sdb_all):
    """华北电力大学是 211 活校（黑龙江 2026 有投档），绝不能按停办处理。"""
    idx = {s["name"]: s for s in sdb_all if isinstance(s, dict) and s.get("name")}
    hd = idx.get("华北电力大学")
    assert hd is not None
    assert hd["school_status"] == "活校·待拆分"
    assert set(hd.get("split_ids") or []) == {"831", "591"}


# ══════════════ 4. 缺口补录 ══════════════

@needs_data
def test_missing_schools_added(sdb_all):
    """权威库真缺院校已补入（抽查）——含军医大、医学部、分校区、港澳。"""
    present = {s["name"] for s in sdb_all if isinstance(s, dict) and s.get("name")}
    missing = [n for n in SPOT_CHECK_NEW if n not in present]
    assert not missing, f"未补入: {missing}"


@needs_data
def test_new_schools_have_required_fields(sdb_all):
    """新增条目必须字段完整（旧条目 style: name/province/level/website 非空）。"""
    present = {s["name"] for s in sdb_all if isinstance(s, dict) and s.get("name")}
    added = [s for s in sdb_all if isinstance(s, dict) and s.get("name") in set(SPOT_CHECK_NEW)]
    assert len(added) >= 10
    for s in added:
        for f in ("name", "province", "level", "gaokao_school_id"):
            assert s.get(f), f"{s.get('name')} 缺 {f}"
        assert s["level"] in ("本科", "专科"), s["name"]
        assert s.get("school_nature_name") in ("公办", "民办", "中外合作办学",
                                              "内地与港澳台地区合作办学",
                                              "独立学院", "境外高校独立办学"), s["name"]


@needs_data
def test_medical_and_military_schools_present(sdb_all):
    """原缺的 12 所 985 / 军医大必须可查。"""
    present = {s["name"] for s in sdb_all if isinstance(s, dict) and s.get("name")}
    for n in ("北京大学医学部", "上海交通大学医学院", "复旦大学上海医学院",
              "浙江大学医学院", "中国人民解放军国防科技大学",
              "海军军医大学", "中国人民解放军空军军医大学",
              "中国人民解放军陆军军医大学"):
        assert n in present, n


@needs_data
def test_hk_macao_included(sdb_all):
    """港澳院校已入库（权威库口径：中国香港/中国澳门）。"""
    provs = {s.get("province") for s in sdb_all if isinstance(s, dict)}
    assert "香港" in provs
    assert "澳门" in provs
    names = {s["name"] for s in sdb_all if isinstance(s, dict) and s.get("name")}
    for n in ("香港大学", "香港中文大学", "澳门大学", "澳门科技大学"):
        assert n in names, n


# ══════════════ 5. 标签渲染（纯函数，无数据依赖） ══════════════

def test_tags_status_priority():
    """状态优先：已停办/已更名/无数据院校不展示 985/211 招生标签。"""
    for st in ("已停办", "已更名", "无数据", "活校·待拆分"):
        assert build_school_tags({"school_status": st, "f985": "1"}) == st


def test_tags_normal_unchanged():
    """正常条目行为不变（回归保护）。"""
    assert build_school_tags({}) == "普通"
    assert build_school_tags({"f985": "1"}) == "985"
    assert build_school_tags({"f211": "1"}) == "211"
    assert build_school_tags({"f985": "1", "f211": "1"}) == "985/211"
    assert build_school_tags({"f985": "1", "dual_class": "1"}, include_dual=True) == "双一流/985"
    # 非标签字符串的状态值不应触发短路
    assert build_school_tags({"school_status": "正常"}) == "普通"


def test_tag_symbol_abnormal():
    """异常状态院校用 ⚠ 代替 985/211 星级符号。"""
    assert build_school_tag_symbol({"school_status": "已停办"}) == "⚠"
    assert build_school_tag_symbol({"school_status": "无数据"}) == "⚠"
    assert build_school_tag_symbol({"f985": "1"}) == "★"
    assert build_school_tag_symbol({"f211": "1"}) == "◆"
    assert build_school_tag_symbol({}) == " "


def test_status_labels_constant():
    assert set(SCHOOL_STATUS_LABELS) == {"已停办", "已更名", "无数据", "活校·待拆分"}
    # 「活跃·源无ID」是**备注型**状态：在总取值域内，但不属四型异常
    assert SCHOOL_STATUS_NO_SOURCE_ID in ALL_SCHOOL_STATUSES
    assert SCHOOL_STATUS_NO_SOURCE_ID not in SCHOOL_STATUS_LABELS


# ══════════════ 6. 引擎统计 ══════════════

@needs_data
def test_engine_status_counts(builtin):
    """引擎统计须暴露状态分级计数（供数据管理面板展示）。"""
    from gaokao_app.engine import GaokaoEngine
    st = GaokaoEngine(builtin).get_school_stats()
    assert st["total"] == len(builtin["school_database"]["all"])
    assert st["status_counts"] == dict(EXPECTED_STATUS,
                                       **{SCHOOL_STATUS_NO_SOURCE_ID: NO_SOURCE_ID_TOTAL})
    # abnormal_count 只算四型异常 —— 「活跃·源无ID」是活校，不得计入
    assert st["abnormal_count"] == LEGACY_TOTAL
    assert st["no_gaokao_id"] == NOID_TOTAL
    assert st["has_gaokao_id"] + st["no_gaokao_id"] == st["total"]
