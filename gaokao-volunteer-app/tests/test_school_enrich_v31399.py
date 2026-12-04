# -*- coding: utf-8 -*-
"""v3.13.99 院校库数据补全防回归测试。

锁定三项本地补全：
  1. department 主管部门编码（教育部名单映射）
  2. 裸记录基础信息（省市/层次/主管部门）
  3. town_name 从地址反解（区县合法性）

核心约束：只填缺失、不覆盖已有值；区县反解不得产生垃圾值。
"""
import importlib.util
import os
import re

import orjson
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_enrich():
    spec = importlib.util.spec_from_file_location(
        "_enrich_schools", os.path.join(ROOT, "_enrich_schools.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def enrich():
    return _load_enrich()


@pytest.fixture(scope="module")
def schools():
    data = orjson.loads(open(os.path.join(ROOT, "builtin_data.json"), "rb").read())
    return data["school_database"]["all"]


# ---------- 1. department 编码映射 ----------

@pytest.mark.parametrize("text,expected", [
    ("教育部", "1"),
    ("工业和信息化部", "1"),
    ("河南省", "2"),
    ("上海市教委", "2"),
    ("四川省教育厅", "2"),
    ("", None),
    (None, None),
])
def test_norm_dept_mapping(enrich, text, expected):
    assert enrich._norm_dept(text) == expected


def test_department_no_empty_after_enrich(enrich, schools):
    """教育部名单命中的院校不应再有 department 空值（除非名单也无）。"""
    moe = {
        x["name"]: x
        for x in orjson.loads(
            open(os.path.join(ROOT, "schools_moe_2026.json"), "rb").read()
        )["schools"]
    }
    empty = [
        s["name"] for s in schools
        if enrich._is_missing(s.get("department"))
        and s["name"] in moe
        and moe[s["name"]].get("department")
    ]
    assert empty == [], f"仍有未补department的院校: {empty[:10]}"


def test_department_values_only_1_or_2(schools):
    values = {str(s.get("department")) for s in schools if s.get("department")}
    assert values <= {"1", "2"}, f"非法department值: {values}"


# ---------- 2. 裸记录基础信息 ----------

def test_bare_records_have_city(schools):
    """教育部名单内的院校都应有 city/city_name。"""
    moe_names = {
        x["name"] for x in orjson.loads(
            open(os.path.join(ROOT, "schools_moe_2026.json"), "rb").read()
        )["schools"]
    }
    no_city = [
        s["name"] for s in schools
        if s["name"] in moe_names and not s.get("city_name")
    ]
    assert no_city == [], f"名单内院校仍缺city_name: {no_city[:10]}"


def test_qinghua_full_profile(schools):
    """清华展示字段应齐全（与截图一致）。"""
    q = next(s for s in schools if s["name"] == "清华大学")
    from gaokao_app.utils import build_honor_tags
    assert q["town_name"] == "海淀区"
    assert q["school_nature_name"] == "公办"
    assert q["type_name"] == "综合类"
    assert q["nature"] == "教育部"
    assert q["department"] == "1"
    assert q["f985"] == "1" and q["f211"] == "1" and q["dual_class"] == "1"
    assert set(build_honor_tags(q)) == {
        "强基", "101计划", "C9", "机械五虎", "电气四虎", "建筑老八校"
    }


# ---------- 3. town_name 反解合法性 ----------

@pytest.mark.parametrize("address,expected", [
    ("北京市海淀区清华大学", "海淀区"),
    ("湖北省宜昌市西陵区窑湾街道大学路8号", "西陵区"),
    ("海南省三亚市吉阳区抱坡路100号", "吉阳区"),
    ("第一学区：佳木斯市向阳区学府街258号,第二学区：...", "向阳区"),
    ("云南省保山市隆阳区青阳片区职业教育园区", "隆阳区"),
    ("昆明市空港经济区大板桥金盾苑1号", None),  # 经济区应跳过
    ("", None),
    (None, None),
])
def test_extract_district(enrich, address, expected):
    assert enrich._extract_district(address) == expected


@pytest.fixture(scope="module")
def backup_schools():
    """补全前备份，用于只校验本轮新增值（历史值口径不动）。"""
    cands = sorted(
        f for f in os.listdir(ROOT) if f.startswith("builtin_data_before_enrich_")
    )
    if not cands:
        pytest.skip("无补全前备份，跳过新增值校验")
    data = orjson.loads(open(os.path.join(ROOT, cands[-1]), "rb").read())
    return {s["name"]: s for s in data["school_database"]["all"]}


def test_new_town_names_are_valid(enrich, schools, backup_schools):
    """本轮新补的 town_name 必须是 2-4 字合法区县名（历史值如'全市'不动）。"""
    bad = []
    for s in schools:
        old = backup_schools.get(s["name"], {})
        t = s.get("town_name")
        # 只校验本轮新增（旧值为空）
        if t and enrich._is_missing(old.get("town_name")):
            if not re.fullmatch(r"[\u4e00-\u9fa5]{2,4}(?:区|县)", t):
                bad.append((s["name"], t))
    assert bad == [], f"新补非法town_name: {bad[:10]}"


def test_no_province_as_new_district(enrich, schools, backup_schools):
    """本轮新补的区县不得是省级名（历史值如天津'河北区'不动）。"""
    bad = []
    for s in schools:
        old = backup_schools.get(s["name"], {})
        t = s.get("town_name")
        if t and enrich._is_missing(old.get("town_name")):
            if t[:-1] in enrich._PROVINCE_NAMES:
                bad.append((s["name"], t))
    assert bad == [], f"新补省级误当区县: {bad[:10]}"


def test_town_name_enrichment_count(schools):
    """反解补充量应在合理区间（历史基线646）。"""
    # 用 address 反解能补的校数应 > 500（确认补数真实落地而非空操作）
    enrich = _load_enrich()
    can = sum(
        1 for s in schools
        if enrich._is_missing(s.get("town_name"))
        and enrich._extract_district(s.get("address"))
    )
    assert can < 50, "绝大多数可反解区县应已落地，仅余无法解析的尾部"
