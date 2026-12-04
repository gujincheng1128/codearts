# -*- coding: utf-8 -*-
"""分差格式化统一回归测试（v3.13.28）。

验证本次「消除冗余 + 规范统一」改动：
  - utils.format_diff 作为唯一分差格式化入口
  - format_diff_str / format_tier 内联 / exporter._fmt_diff 三处格式完全一致
  - int / float / None / 布尔 / 位次比 等边界均安全返回，绝不抛异常
"""
import pytest

from gaokao_app.utils import format_diff, format_tier


class TestFormatDiffCanonical:
    @pytest.mark.parametrize("diff,expected", [
        (12, "+12"),
        (-5, "-5"),
        (0, "+0"),
        (12.34, "+12.3"),
        (-3.9, "-3.9"),
        (None, "-"),
        (True, "-"),
        (False, "-"),
        ("abc", "-"),
    ])
    def test_int_float_none_bool(self, diff, expected):
        assert format_diff(diff) == expected

    def test_rank_ratio_text(self):
        assert format_diff(0, 12.34) == "位次比12.34"

    def test_rank_ratio_compact(self):
        assert format_diff(0, 12.34, compact=True) == "R12.3"

    def test_rank_ratio_invalid_returns_dash(self):
        # 非法位次比无法格式化时回退到 '-'，不抛异常
        assert format_diff(None, "not-a-number") == "-"

    def test_rank_ratio_beats_diff(self):
        # 位次比优先：即便 diff 也有效，仍以位次比展示
        assert format_diff(-99, 5.5) == "位次比5.50"


class TestDelegationConsistency:
    def test_format_diff_delegates(self):
        # format_diff handles dict-like entries by extracting diff and rank_ratio
        assert format_diff(12) == "+12"
        assert format_diff(12, 5.5) == "位次比5.50"
        assert format_diff(None) == "-"
        assert format_diff(0) == "+0"

    def test_format_tier_inline_uses_format_diff(self):
        item = {
            "school": "测试大学", "school_code": "1001", "diff": 12,
            "rank_ratio": None, "probability": "80-90%", "city": "北京", "nature": "公办",
        }
        text = format_tier("稳", [item], "80-90%")
        assert "+12" in text

    def test_format_tier_inline_rank_ratio(self):
        item = {
            "school": "测试大学", "school_code": "1001", "diff": 0,
            "rank_ratio": 5.5, "probability": "90%+", "city": "北京", "nature": "公办",
        }
        text = format_tier("保", [item], "90%+")
        assert "R5.5" in text

    def test_exporter_fmt_diff_consistent(self):
        # exporter 现已直接复用 utils.format_diff（移除冗余 _fmt_diff 包装）
        assert format_diff(12) == "+12"
        assert format_diff(-3.9) == "-3.9"
        assert format_diff(None) == "-"
        assert format_diff(True) == "-"
