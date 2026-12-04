"""
针对 _apply_total_limit 加固与引擎边界的回归测试。

背景：旧实现 `parts = [int(x) for x in ratio.split(":")]` 在 ratio 非法
（非数字 / 不足三段 / 含非正数）时会抛 ValueError / IndexError，导致
generate_plan 崩溃。本次加固为非法比例自动回退默认 "3:4:3"。
"""
from __future__ import annotations

from gaokao_app.engine import GaokaoEngine


def _tiers(n):
    return {"冲": list(range(n)), "稳": list(range(n)), "保": list(range(n))}


def test_default_ratio_split():
    out = GaokaoEngine._apply_total_limit(_tiers(100), 40)
    assert len(out["冲"]) == 12
    assert len(out["稳"]) == 16
    assert len(out["保"]) == 12


def test_custom_valid_ratio():
    # 2:5:3 -> 总计 10 -> 40*2/10=8, 40*5/10=20, 40*3/10=12
    out = GaokaoEngine._apply_total_limit(_tiers(100), 40, ratio="2:5:3")
    assert len(out["冲"]) == 8
    assert len(out["稳"]) == 20
    assert len(out["保"]) == 12


def test_invalid_ratio_two_parts_falls_back():
    out = GaokaoEngine._apply_total_limit(_tiers(100), 40, ratio="3:4")
    assert len(out["冲"]) == 12 and len(out["稳"]) == 16 and len(out["保"]) == 12


def test_invalid_ratio_non_numeric_falls_back():
    out = GaokaoEngine._apply_total_limit(_tiers(100), 40, ratio="a:b:c")
    assert len(out["冲"]) == 12 and len(out["稳"]) == 16 and len(out["保"]) == 12


def test_invalid_ratio_zero_part_falls_back():
    out = GaokaoEngine._apply_total_limit(_tiers(100), 40, ratio="1:0:2")
    assert len(out["冲"]) == 12 and len(out["稳"]) == 16 and len(out["保"]) == 12


def test_invalid_ratio_extra_colon_falls_back():
    out = GaokaoEngine._apply_total_limit(_tiers(100), 40, ratio="3:4:3:5")
    assert len(out["冲"]) == 12 and len(out["稳"]) == 16 and len(out["保"]) == 12


def test_total_limit_zero_returns_same_object():
    t = _tiers(5)
    out = GaokaoEngine._apply_total_limit(t, 0)
    assert out is t


def test_empty_tiers_returns_empty_dict():
    out = GaokaoEngine._apply_total_limit({"冲": [], "稳": [], "保": []}, 40)
    assert out == {"冲": [], "稳": [], "保": []}


def test_generate_plan_bad_score_returns_error_not_crash():
    """非法分数不得抛异常，应返回结构化错误。"""
    eng = GaokaoEngine({})
    res = eng.generate_plan(province="黑龙江", score="不是分数", category="物理类")
    assert isinstance(res, dict)
    assert "error" in res


def test_classify_by_k_ratio_invalid_rank():
    """位次无效时返回 invalid 而非抛异常。"""
    eng = GaokaoEngine({})
    res = eng.classify_by_k_ratio(0, 100)
    assert res["tier"] == "invalid"
    res2 = eng.classify_by_k_ratio(100, 0)
    assert res2["tier"] == "invalid"
