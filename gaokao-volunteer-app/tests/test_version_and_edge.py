"""
高考志愿填报助手 - 版本与边界条件补充测试

覆盖 v3.1.1 新增/强化的内容：
- 版本号格式校验（顺次递增语义化版本）
- utils.format_tier：空列表不崩溃
- utils.extract_major_data：未知院校 / 空数据返回安全空结构
- engine.generate_plan：无录取数据时返回结构化错误而非抛异常
- utils.classify_tier：冲/稳/保边界判定
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaokao_app.config_paths import __version__
from gaokao_app.engine import GaokaoEngine
from gaokao_app.utils import (
    classify_tier,
    clear_major_data_cache,
    extract_major_data,
    format_tier,
)


class TestVersion(unittest.TestCase):
    def test_version_format(self):
        self.assertIsNotNone(
            re.match(r'^\d+\.\d+\.\d+$', __version__),
            f"版本号应为 主.次.修订 形式，当前为 {__version__}",
        )

    def test_version_bumped(self):
        """锁定 v3.11.0 递增（本次改动后版本号顺次递增）。"""
        parts = tuple(int(x) for x in __version__.split('.'))
        self.assertGreaterEqual(
            parts, (3, 11, 0),
            f"版本号应已递增至 >= 3.11.0，当前为 {__version__}",
        )


class TestFormatTierEdge(unittest.TestCase):
    def test_empty_items_no_crash(self):
        out = format_tier("冲", [], "40-60%")
        self.assertIn("冲", out)

    def test_compare_years_branch(self):
        items = [{"school": "测试大学", "school_code": "1001", "diff": 10,
                  "probability": "80-90%", "city": "北京", "nature": "公办",
                  "scores": {"2025": 600, "2024": 590}}]
        out = format_tier("稳", items, "80-90%", compare_years=["2025", "2024"])
        self.assertIn("测试大学", out)


class TestExtractMajorDataEdge(unittest.TestCase):
    def test_unknown_school_returns_empty(self):
        clear_major_data_cache()
        self.assertEqual(extract_major_data("不存在的大学", {}), {})

    def test_empty_mt_data_safe(self):
        clear_major_data_cache()
        self.assertEqual(extract_major_data("X", {}), {})


class TestGeneratePlanEdge(unittest.TestCase):
    def test_no_admission_data_returns_error(self):
        engine = GaokaoEngine({}, None)
        with patch.object(engine, "_extend_extra_json", lambda *a, **k: None):
            with patch.object(engine, "_extend_sample_data", lambda *a, **k: None):
                result = engine.generate_plan(province="黑龙江", score=500, category="物理类")
        self.assertIn("error", result)

    def test_bad_score_returns_validation_error(self):
        engine = GaokaoEngine({}, None)
        result = engine.generate_plan(province="黑龙江", score="不是数字", category="物理类")
        self.assertIn("error", result)


class TestClassifyTierBoundaries(unittest.TestCase):
    def test_safe_upper_exceeded(self):
        self.assertIsNone(classify_tier(85))  # 默认 safe_upper=80

    def test_safe_tier(self):
        self.assertEqual(classify_tier(25)["tier"], "保")

    def test_stable_tier(self):
        self.assertEqual(classify_tier(-5)["tier"], "稳")

    def test_rush_tier(self):
        self.assertEqual(classify_tier(-30)["tier"], "冲")

    def test_below_lowest_rush(self):
        self.assertIsNone(classify_tier(-60))  # 低于 -50 不予推荐


if __name__ == "__main__":
    unittest.main()
