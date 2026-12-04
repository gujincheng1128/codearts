# -*- coding: utf-8 -*-
"""
v3.13.97 防回归：位次模式方案须与分数模式返回一致的完整字段。

缺陷背景：
  _generate_by_rank 旧实现直接 return 字面量字典，遗漏 line_diff / risks。
  GUI（gui.py 线差展示 3055 行、风险提示 3105 行）对分数/位次两种模式
  均读取这两个键，导致位次模式下：
    - 线差文本恒为空（plan.get("line_diff", {}) 取到空字典）
    - 风险提示永不显示（plan.get("risks", []) 取到空列表）
  且 generate_plan 调用层直接透传，无任何补充。

验证策略：构造含位次数据的最小合成数据集，强制走位次分支，
断言返回字典含 line_diff（dict）与 risks（list），且两模式键集合一致。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from gaokao_app.data_loader import _empty_data
from gaokao_app.engine import GaokaoEngine


@pytest.fixture(scope="module")
def rank_engine():
    """含一分一段表 + 位次投档数据的最小引擎，确保 generate_plan 走位次分支。"""
    data = _empty_data()
    data["score_tables"] = {
        "黑龙江": {
            "2026": {
                "物理类": {750: 1, 600: 5000, 550: 20000, 500: 45000, 450: 80000, 400: 120000},
            }
        }
    }
    # 录取数据走 _get_admission_data → major_toudang[省][年][科类]
    records = [
        {"name": "测试大学A", "group_code": "001", "major_name": "计算机", "major_code": "01",
         "min": 550, "min_section": 20000, "year": "2026",
         "nature": "公办", "f985": "1", "f211": "2", "city": "哈尔滨市"},
        {"name": "测试大学B", "group_code": "002", "major_name": "软件工程", "major_code": "02",
         "min": 500, "min_section": 45000, "year": "2026",
         "nature": "公办", "f985": "2", "f211": "2", "city": "长春市"},
        {"name": "测试大学C", "group_code": "003", "major_name": "自动化", "major_code": "03",
         "min": 450, "min_section": 80000, "year": "2026",
         "nature": "公办", "f985": "2", "f211": "2", "city": "沈阳市"},
    ]
    data["major_toudang"] = {"黑龙江": {"2026": {"物理类": records}}}
    data["provinces"] = {
        "黑龙江": {
            "name": "黑龙江",
            "categories": ["物理类"],
        }
    }
    data["school_database"] = {
        "all": [
            {"name": "测试大学A", "f985": "1", "f211": "2"},
            {"name": "测试大学B", "f985": "2", "f211": "2"},
            {"name": "测试大学C", "f985": "2", "f211": "2"},
        ]
    }
    return GaokaoEngine(data)


def test_rank_mode_returns_line_diff_and_risks(rank_engine):
    """位次模式方案须含 line_diff(dict) 与 risks(list)，与分数模式字段对齐。"""
    plan = rank_engine.generate_plan("黑龙江", 550, "物理类", rank=20000)

    # 确认确实走了位次分支（若回退分数模式则本测试失去意义）
    assert "error" not in plan, plan
    assert plan["mode"] == "位次模式"

    assert "line_diff" in plan, "位次模式方案缺失 line_diff 字段"
    assert isinstance(plan["line_diff"], dict), "line_diff 须为字典"

    assert "risks" in plan, "位次模式方案缺失 risks 字段"
    assert isinstance(plan["risks"], list), "risks 须为列表"


def test_score_and_rank_plans_have_same_keys(rank_engine):
    """同输入下分数模式与位次模式的方案键集合须一致（排除 mode 值差异）。"""
    score_plan = rank_engine.generate_plan("黑龙江", 550, "物理类", rank=None)
    rank_plan = rank_engine.generate_plan("黑龙江", 550, "物理类", rank=20000)

    assert "error" not in score_plan and "error" not in rank_plan
    assert set(score_plan.keys()) == set(rank_plan.keys()), (
        f"两模式键集合不一致：分数独有={set(score_plan) - set(rank_plan)}，"
        f"位次独有={set(rank_plan) - set(score_plan)}"
    )


def test_rank_mode_line_diff_uses_real_score_not_equivalent(rank_engine):
    """线差基准须为考生真实分数，而非位次折算的等效分。"""
    real_score = 550
    plan = rank_engine.generate_plan("黑龙江", real_score, "物理类", rank=20000)

    expected = rank_engine.compute_line_difference("黑龙江", real_score, "物理类")
    assert plan["line_diff"] == expected
