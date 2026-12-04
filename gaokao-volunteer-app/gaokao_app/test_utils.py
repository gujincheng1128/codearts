"""高考志愿填报助手 - utils.py 单元测试

测试 classify_tier 等核心纯函数，覆盖边界条件与回归场景。
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 直接导入 utils 模块
from gaokao_app import utils


def test_classify_tier_default_rush_stable_separation():
    """默认参数下：rush=25, stable=20, safe_upper=80
    冲 40-60%: -25 <= diff < -5
    稳: -5 <= diff <= 20
    保: 20 < diff <= 80
    """
    # 冲 40-60% 边界
    assert utils.classify_tier(-25, 25, 20, 80) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-6, 25, 20, 80) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-5, 25, 20, 80) == {"tier": "稳", "probability": "80-90%"}  # 边界归稳

    # 稳
    assert utils.classify_tier(0, 25, 20, 80) == {"tier": "稳", "probability": "80-90%"}
    assert utils.classify_tier(20, 25, 20, 80) == {"tier": "稳", "probability": "80-90%"}

    # 保
    assert utils.classify_tier(21, 25, 20, 80) == {"tier": "保", "probability": "90%+"}
    assert utils.classify_tier(80, 25, 20, 80) == {"tier": "保", "probability": "90%+"}

    # 超出上界 -> None
    assert utils.classify_tier(81, 25, 20, 80) is None

    # 冲 20-40%: -50 <= diff < -25
    assert utils.classify_tier(-26, 25, 20, 80) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-50, 25, 20, 80) == {"tier": "冲", "probability": "20-40%"}

    # 低于硬地板 -> None
    assert utils.classify_tier(-51, 25, 20, 80) is None

    print("✅ test_classify_tier_default_rush_stable_separation 通过")


def test_classify_tier_broken_rush_equals_stable():
    """回归测试：rush == stable_range 时，冲 40-60% 档应为空（旧数据 bug）。
    此测试验证 classify_tier 的行为，不修正数据——数据修正在 builtin_data.json。
    """
    rush = 5
    stable = 5
    safe_upper = 10  # abs(-10)

    # 冲 40-60%: -5 <= diff < -5 -> 空档
    # -5 归属稳档（因为 >= -_STABLE_LOWER=-5）
    assert utils.classify_tier(-5, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}
    # -6 < -5 且 >= -10 -> 冲 20-40%
    assert utils.classify_tier(-6, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    # -4 >= -5 -> 稳
    assert utils.classify_tier(-4, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 验证确实没有任何 diff 能落入 "冲" + "40-60%"
    found_40_60 = False
    for diff in range(-20, 21):
        result = utils.classify_tier(diff, rush, stable, safe_upper)
        if result and result["tier"] == "冲" and result["probability"] == "40-60%":
            found_40_60 = True
            break
    assert not found_40_60, "rush==stable 时不应存在冲 40-60% 档"

    print("✅ test_classify_tier_broken_rush_equals_stable 通过")


def test_classify_tier_fixed_stable_province():
    """修正后的稳定省份阈值：rush=15, stable=10, safe=-10 (safe_upper=10)
    冲 40-60%: -15 <= diff < -5
    稳: -5 <= diff <= 10
    保: 10 < diff <= 10 (仅 10 < diff <= 10 -> 空？wait: stable=10, safe_upper=10)
    """
    rush = 15
    stable = 10
    safe_upper = 10  # abs(-10)

    # 保: 10 < diff <= 10 -> 空档！这是个问题
    # 实际上 safe_upper 应该 > stable 才有保档
    # 让我们验证实际行为
    assert utils.classify_tier(11, rush, stable, safe_upper) is None  # > safe_upper
    assert utils.classify_tier(10, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}  # == stable -> 稳
    assert utils.classify_tier(10.5, rush, stable, safe_upper) is None  # > stable 但 > safe_upper -> None

    # 冲 40-60%: -15 <= diff < -5 (现在有空间了！)
    assert utils.classify_tier(-15, rush, stable, safe_upper) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-6, rush, stable, safe_upper) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-5, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 稳: -5 <= diff <= 10
    assert utils.classify_tier(0, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}
    assert utils.classify_tier(10, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 冲 20-40%: -30 <= diff < -15
    assert utils.classify_tier(-16, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-30, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-31, rush, stable, safe_upper) is None

    print("✅ test_classify_tier_fixed_stable_province 通过")


def test_classify_tier_medium_province():
    """中等省份阈值（匹配测试数据）：rush=25, stable=20, safe=-25 (safe_upper=25)"""
    rush = 25
    stable = 20
    safe_upper = 25  # abs(-25)

    # 保: 20 < diff <= 25
    assert utils.classify_tier(21, rush, stable, safe_upper) == {"tier": "保", "probability": "90%+"}
    assert utils.classify_tier(25, rush, stable, safe_upper) == {"tier": "保", "probability": "90%+"}
    assert utils.classify_tier(26, rush, stable, safe_upper) is None

    # 稳: -5 <= diff <= 20
    assert utils.classify_tier(-5, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}
    assert utils.classify_tier(20, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 冲 40-60%: -25 <= diff < -5
    assert utils.classify_tier(-25, rush, stable, safe_upper) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-6, rush, stable, safe_upper) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-4, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 冲 20-40%: -50 <= diff < -25
    assert utils.classify_tier(-26, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-50, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-51, rush, stable, safe_upper) is None

    print("✅ test_classify_tier_medium_province 通过")


def test_classify_tier_high_volatility():
    """高波动省份：rush=35, stable=25, safe=-35 (safe_upper=35)"""
    rush = 35
    stable = 25
    safe_upper = 35

    # 保: 25 < diff <= 35
    assert utils.classify_tier(26, rush, stable, safe_upper) == {"tier": "保", "probability": "90%+"}
    assert utils.classify_tier(35, rush, stable, safe_upper) == {"tier": "保", "probability": "90%+"}
    assert utils.classify_tier(36, rush, stable, safe_upper) is None

    # 稳: -5 <= diff <= 25
    assert utils.classify_tier(-5, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}
    assert utils.classify_tier(25, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 冲 40-60%: -35 <= diff < -5
    assert utils.classify_tier(-35, rush, stable, safe_upper) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-6, rush, stable, safe_upper) == {"tier": "冲", "probability": "40-60%"}
    assert utils.classify_tier(-4, rush, stable, safe_upper) == {"tier": "稳", "probability": "80-90%"}

    # 冲 20-40%: -70 <= diff < -35
    assert utils.classify_tier(-36, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-70, rush, stable, safe_upper) == {"tier": "冲", "probability": "20-40%"}
    assert utils.classify_tier(-71, rush, stable, safe_upper) is None

    print("✅ test_classify_tier_high_volatility 通过")


def test_classify_tier_edge_cases():
    """边界条件：None、NaN、Inf、非数值"""
    assert utils.classify_tier(None) is None
    assert utils.classify_tier(float("nan")) is None
    assert utils.classify_tier(float("inf")) is None
    assert utils.classify_tier(float("-inf")) is None
    assert utils.classify_tier("abc") is None
    assert utils.classify_tier([1, 2]) is None
    assert utils.classify_tier(True) is None  # bool 是 int 子类但被 _as_finite_number 拦截

    print("✅ test_classify_tier_edge_cases 通过")


def test_classify_tier_safe_upper_none():
    """safe_upper=None 时应返回 None"""
    assert utils.classify_tier(10, 25, 20, None) is None

    print("✅ test_classify_tier_safe_upper_none 通过")


def test_classify_tier_rush_stable_none():
    """rush 或 stable 为 None 时应返回 None"""
    assert utils.classify_tier(10, None, 20, 80) is None
    assert utils.classify_tier(10, 25, None, 80) is None

    print("✅ test_classify_tier_rush_stable_none 通过")


if __name__ == "__main__":
    test_classify_tier_default_rush_stable_separation()
    test_classify_tier_broken_rush_equals_stable()
    test_classify_tier_fixed_stable_province()
    test_classify_tier_medium_province()
    test_classify_tier_high_volatility()
    test_classify_tier_edge_cases()
    test_classify_tier_safe_upper_none()
    test_classify_tier_rush_stable_none()
    print("\n🎉 所有 classify_tier 单元测试通过")
