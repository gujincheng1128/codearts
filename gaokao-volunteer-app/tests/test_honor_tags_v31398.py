# -*- coding: utf-8 -*-
"""v3.13.98 特色标签（强基/101计划/C9/机械五虎/电气四虎/建筑老八校）防回归测试。

验证三层：
  1. config_tags 权威名单的完整性与别名归一（多源核实的固定集合）
  2. build_honor_tags 的读取优先级与边界健壮性
  3. build_school_facts 展示条目（含截图中的清华大学全标签）
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from gaokao_app.config_tags import (
    ARCHITECTURE_OLD_EIGHT,
    C9_LEAGUE,
    ELECTRICAL_FOUR_TIGERS,
    HONOR_TAG_SETS,
    HONOR_TAGS_ORDER,
    MECHANICAL_FIVE_TIGERS,
    QIANGJI_39,
    honor_tags_for,
)
from gaokao_app.utils import build_honor_tags, build_school_facts, build_school_tags


# ── 1. 权威名单完整性 ──────────────────────────────────────────────────

def test_list_sizes_match_authoritative_counts():
    """各名单成员数须与权威来源一致（防误删/误加）。"""
    assert len(QIANGJI_39) == 39          # 教育部 2022 起 39 所
    assert len(C9_LEAGUE) == 9
    assert len(MECHANICAL_FIVE_TIGERS) == 5
    assert len(ELECTRICAL_FOUR_TIGERS) == 4
    assert len(ARCHITECTURE_OLD_EIGHT) == 8
    assert len(HONOR_TAG_SETS["101计划"]) == 79


def test_order_matches_screenshot():
    """标签顺序须与用户截图一致。"""
    assert HONOR_TAGS_ORDER == ("强基", "101计划", "C9", "机械五虎", "电气四虎", "建筑老八校")


@pytest.mark.parametrize("name,expected", [
    ("清华大学", ("强基", "101计划", "C9", "机械五虎", "电气四虎", "建筑老八校")),
    ("北京大学", ("强基", "101计划", "C9")),
    ("西安建筑科技大学", ("建筑老八校",)),
    ("湖南大学", ("强基", "101计划")),
    ("普通地方院校", ()),
])
def test_qiangji_membership(name, expected):
    assert honor_tags_for(name) == expected


def test_alias_normalization():
    """简称须归一到库中现校名。"""
    assert honor_tags_for("中国科技大学") == honor_tags_for("中国科学技术大学")
    assert honor_tags_for("国防科技大学") == honor_tags_for("中国人民解放军国防科技大学")
    # 历史校名映射到承接现校
    assert "建筑老八校" in honor_tags_for("重庆建筑大学")
    assert "建筑老八校" in honor_tags_for("重庆大学")


def test_non_string_input_safe():
    assert honor_tags_for(None) == ()
    assert honor_tags_for(123) == ()
    assert honor_tags_for("  ") == ()


# ── 2. build_honor_tags 读取优先级与边界 ───────────────────────────────

def test_build_honor_tags_reads_stored_first():
    """已打标字段优先，且不被名单覆盖。"""
    s = {"name": "普通校", "honor_tags": ["强基"]}
    assert build_honor_tags(s) == ("强基",)


def test_build_honor_tags_falls_back_to_name():
    """未打标时按名单实时兜底（用户导入/未收录院校）。"""
    assert build_honor_tags({"name": "清华大学"}) == honor_tags_for("清华大学")


@pytest.mark.parametrize("bad", [None, "string", 42, []])
def test_build_honor_tags_non_dict_safe(bad):
    assert build_honor_tags(bad) == ()


# ── 3. 展示层 ──────────────────────────────────────────────────────────

def test_school_facts_contains_honor_tags_row():
    """build_school_facts 须产出"特色标签"条目，含截图全部 6 项。"""
    qinghua = {"name": "清华大学", "founded_year": 1911}
    facts = dict(build_school_facts(qinghua))
    assert "特色标签" in facts
    for tag in HONOR_TAGS_ORDER:
        assert tag in facts["特色标签"]


def test_school_facts_no_empty_honor_row():
    """无标签院校不得显示空壳"特色标签"行。"""
    plain = {"name": "某地方院校"}
    assert "特色标签" not in dict(build_school_facts(plain))


def test_short_tags_unchanged():
    """短标签串（表格列用）不受影响，仍为 985/211/双一流 口径。"""
    qinghua = {"name": "清华大学", "f985": "1", "f211": "1", "dual_class": "1"}
    assert build_school_tags(qinghua, include_dual=True) == "双一流/985/211"
