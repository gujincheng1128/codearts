# -*- coding: utf-8 -*-
"""v3.13.57 数据管理按钮修复专项测试。

承接 2026-09-16 的三项数据治理突破（院校 ID 全量校正回填 2896/2952、
province 字段归一为 31 个省级短名、抓取年份进入 2026），逐条固化「数据管理」
Tab 下各按钮功能链路的修复点：

  - ``_norm_province_key``   省份查表归一（替代历史 ``replace('省','')…`` 暴力剥离）
  - ``_rec_eol_school_id``   EOL 自有院校 ID 更名 ``eol_school_id`` + 双读兼容
  - ``_CRAWL_YEARS``         抓取年份与 2026 对齐
  - ``_auto_supplement_prepare``  排序修正（本科优先 + 无 ID 院校置底）
  - ``get_data_status``      覆盖口径统一 + 院校 ID 齐备度
  - ``get_school_stats``     院校 ID 齐备度
  - ``_format_data_status_lines``  结果弹窗展示口径
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gaokao_app import data_updater as du
from gaokao_app.engine import GaokaoEngine

# ────────────── 省份归一 ──────────────

@pytest.mark.parametrize("raw,expected", [
    ("黑龙江", "黑龙江"),
    ("黑龙江省", "黑龙江"),
    ("北京市", "北京"),
    ("广西壮族自治区", "广西"),
    ("广西", "广西"),
    ("内蒙古自治区", "内蒙古"),
    ("宁夏回族自治区", "宁夏"),
    ("新疆维吾尔自治区", "新疆"),
    (" 山东 ", "山东"),
    ("", ""),
])
def test_norm_province_key(raw, expected):
    """省级全称 / 简称 / 带空白 均归一到 31 个省级短名。"""
    assert du._norm_province_key(raw) == expected


def test_norm_province_key_fallback_strips_city():
    """回退分支：历史脏值（地级市）应剥离行政后缀，不再拼出「三明市省」。"""
    assert du._norm_province_key("三明市") == "三明"


def test_norm_province_key_non_str_safe():
    """非字符串入参不应抛异常（与 utils.normalize_province 口径一致，返回空串）。"""
    assert du._norm_province_key(None) == ""
    assert du._norm_province_key(123) == ""
    assert du._norm_province_key(True) == ""


def test_norm_province_key_covers_all_31():
    """归一表覆盖全部 31 个大陆省级行政区。"""
    for short in ("北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林",
                  "黑龙江", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
                  "湖北", "湖南", "广东", "海南", "四川", "贵州", "云南", "陕西",
                  "甘肃", "青海", "内蒙古", "广西", "西藏", "宁夏", "新疆"):
        assert du._norm_province_key(short) == short


# ────────────── EOL 院校 ID 字段更名 ──────────────

def test_rec_eol_school_id_prefers_new_field():
    assert du._rec_eol_school_id({"eol_school_id": "14546"}) == "14546"
    assert du._rec_eol_school_id({"school_id": "14546"}) == "14546"
    # 新字段优先
    assert du._rec_eol_school_id({"eol_school_id": "A", "school_id": "B"}) == "A"


def test_rec_eol_school_id_safe_on_empty():
    assert du._rec_eol_school_id({}) == ""
    assert du._rec_eol_school_id({"school_id": None}) == ""
    assert du._rec_eol_school_id(None) == ""


# ────────────── 抓取年份对齐 2026 ──────────────

def test_crawl_years_start_2026():
    assert du._CRAWL_YEARS[0] == "2026"
    assert "2026" in du._CRAWL_YEARS
    assert du._DEFAULT_CRAWL_YEAR == "2026"
    assert du._CRAWL_YEARS_FULL[0] == 2026


@pytest.mark.parametrize("method", [
    "fetch_gaokao_cn_supplement",
    "fetch_all_provinces",
    "fetch_eol_national",
    "fetch_eol_special_national",
    "fetch_all_provinces_kzy",
    "fetch_eol_supplement",
])
def test_fetch_defaults_include_2026(method):
    """各按钮默认年份必须包含 2026（此前缺 2026，按钮会跳过当年数据）。"""
    import inspect
    import linecache
    # 源文件若在本进程外被改动，linecache 可能残留旧行号导致读串行 —— 显式刷新
    linecache.clearcache()
    src = inspect.getsource(getattr(du.DataUpdater, method))
    assert "2026" in src, f"{method} 的默认年份未含 2026"


# ────────────── 未覆盖院校排序 ──────────────

def _fake_builtin():
    return {
        "version": "3.13.79",
        "provinces": {},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {},
        "score_tables": {},
        "control_scores": {},
        "admission_plans": {},
        "major_toudang": {"黑龙江": {"2026": {"物理类": [{"name": "已覆盖大学", "min": 500}]}}},
        "toudang_groups": {"黑龙江": {"2026": {"物理类": [{"name": "已覆盖大学", "min": 500}]}}},
        "school_database": {"total": 4, "all": [
            {"name": "已覆盖大学", "province": "黑龙江省", "level": "本科", "gaokao_school_id": 1},
            {"name": "乙学院", "province": "北京市", "level": "专科", "gaokao_school_id": 2},
            {"name": "丙停办学院", "province": "广西壮族自治区", "level": "专科"},
            {"name": "丁大学", "province": "黑龙江", "level": "本科", "gaokao_school_id": 3},
        ]},
    }


def test_auto_supplement_prepare_sorts_undergrad_first():
    """本科必须全部排在专科之前（原实现第三维取反，专科反而优先）。"""
    u = du.DataUpdater(log_callback=lambda m: None)
    b = _fake_builtin()
    mt = b["major_toudang"]["黑龙江"]
    tg = b["toudang_groups"]["黑龙江"]
    sdb, unc = u._auto_supplement_prepare(mt, tg, b)

    assert len(unc) == 3
    levels = [x[2] for x in unc]
    assert levels[0] == "本科"
    assert "本科" not in levels[1:]


def test_auto_supplement_prepare_no_id_sinks_to_bottom():
    """无 gaokao_school_id 的院校（已停办/独立学院）应沉到队尾。"""
    u = du.DataUpdater(log_callback=lambda m: None)
    b = _fake_builtin()
    mt = b["major_toudang"]["黑龙江"]
    tg = b["toudang_groups"]["黑龙江"]
    _sdb, unc = u._auto_supplement_prepare(mt, tg, b)

    assert unc[-1][0] == "丙停办学院"
    # 前两个都带 gaokao_school_id
    id_names = {s["name"] for s in b["school_database"]["all"] if s.get("gaokao_school_id")}
    assert {x[0] for x in unc[:2]} == id_names - {"已覆盖大学"}


def test_auto_supplement_prepare_returns_3_tuples():
    """返回值结构必须保持 3 元组（run_loop 严格解包 (name, prov, level)）。"""
    u = du.DataUpdater(log_callback=lambda m: None)
    b = _fake_builtin()
    for item in u._auto_supplement_prepare(
            b["major_toudang"]["黑龙江"], b["toudang_groups"]["黑龙江"], b)[1]:
        assert len(item) == 3


# ────────────── get_data_status 口径 ──────────────

def test_get_data_status_new_fields(monkeypatch):
    u = du.DataUpdater(log_callback=lambda m: None)
    b = _fake_builtin()
    monkeypatch.setattr(u, "_load_builtin_dict", lambda: b)
    st = u.get_data_status()

    assert st["school_db_total"] == 4
    assert st["gaokao_id_covered"] == 3
    assert st["gaokao_id_missing"] == 1
    # 未覆盖口径 = toudang_groups + major_toudang（已覆盖大学两组里都出现）
    assert st["missing_schools"] == 3
    assert st["missing_queryable"] == 2
    assert st["missing_no_id"] == 1
    assert st["province_count"] == 1


def test_get_data_status_coverage_matches_covered_schools(monkeypatch):
    """未覆盖口径必须与 _get_covered_schools 一致（此前只用 major_toudang 会虚报）。"""
    u = du.DataUpdater(log_callback=lambda m: None)
    b = _fake_builtin()
    monkeypatch.setattr(u, "_load_builtin_dict", lambda: b)
    st = u.get_data_status()
    covered = u._get_covered_schools(b)
    assert st["missing_schools"] == len(b["school_database"]["all"]) - len(covered)


# ────────────── 院校库统计（院校查询 Tab） ──────────────

def test_get_school_stats_id_coverage():
    eng = GaokaoEngine(_fake_builtin())
    stats = eng.get_school_stats()
    assert stats["total"] == 4
    assert stats["has_gaokao_id"] == 3
    assert stats["no_gaokao_id"] == 1


# ────────────── 结果弹窗展示 ──────────────

def test_format_data_status_lines_has_id_and_missing():
    from gaokao_app.gui import _format_data_status_lines
    lines = _format_data_status_lines({
        "version": "3.13.79",
        "total_records": 100,
        "total_schools": 3,
        "toudang_groups_records": 10,
        "school_db_total": 4,
        "gaokao_id_covered": 3,
        "gaokao_id_missing": 1,
        "missing_schools": 3,
        "bk_missing": 1,
        "zk_missing": 2,
        "missing_queryable": 2,
        "missing_no_id": 1,
        "province_count": 31,
        "national_mt_total": 1,
        "national_tg_total": 2,
    })
    text = "\n".join(lines)
    assert "院校ID齐备: 3/4" in text
    assert "无ID 1 所不可按校查询" in text
    assert "可按校查询2" in text
    assert "无ID1" in text


def test_format_data_status_lines_empty_on_error():
    from gaokao_app.gui import _format_data_status_lines
    assert _format_data_status_lines({}) == []
    assert _format_data_status_lines({"error": "x"}) == []
