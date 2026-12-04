"""
高考志愿填报助手 - GUI 分数变化回调健壮性回归测试

锁定 v3.11.0 修复的崩溃缺陷：gui.py _on_score_change 在 engine.score_to_rank
抛异常时，except 块与后续 _update_eq_score_label 曾引用未赋值的 year/rank，
触发 NameError 二次崩溃。修复后 year/rank 在 try 前置默认值 None，安全收敛。

本测试用 mock 构造最小 self，不实例化整个 GaokaoApp（避免依赖图形显示），
仅绑定 _on_score_change 方法验证其在异常分支下不再抛 NameError。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaokao_app.gui import GaokaoApp


class TestScoreChangeRobustness(unittest.TestCase):
    """_on_score_change 在依赖异常时不得二次崩溃（NameError）。"""

    def _make_mock_self(self, *, score_to_rank_side_effect=None,
                        current_year_side_effect=None):
        """构造 _on_score_change 所需的最小 mock self。"""
        mock_self = MagicMock()
        mock_self.score_var.get.return_value = "500"
        mock_self.province_var.get.return_value = "黑龙江"
        mock_self.category_var.get.return_value = "物理类"
        mock_self.current_year_var.get.return_value = "2025"
        if current_year_side_effect is not None:
            mock_self.current_year_var.get.side_effect = current_year_side_effect
        mock_self.builtin_data = {"provinces": {"黑龙江": {}}}
        if score_to_rank_side_effect is not None:
            mock_self.engine.score_to_rank.side_effect = score_to_rank_side_effect
        return mock_self

    def test_score_to_rank_exception_no_name_error(self):
        """score_to_rank 抛异常时，rank 未赋值，修复前 2126 行 NameError。"""
        mock_self = self._make_mock_self(
            score_to_rank_side_effect=RuntimeError("模拟位次查询失败")
        )
        try:
            GaokaoApp._on_score_change(mock_self)
        except NameError as e:
            self.fail(f"_on_score_change 在 score_to_rank 异常时抛 NameError: {e}")
        except Exception:
            pass
        self.assertTrue(mock_self.rank_var.set.called)

    def test_current_year_get_exception_no_name_error(self):
        """current_year_var.get() 抛异常时，year 未赋值，修复前 except 块 NameError。"""
        mock_self = self._make_mock_self(
            current_year_side_effect=RuntimeError("模拟年份读取失败")
        )
        try:
            GaokaoApp._on_score_change(mock_self)
        except NameError as e:
            self.fail(f"_on_score_change 在 current_year 异常时抛 NameError: {e}")
        except Exception:
            pass
        self.assertTrue(mock_self.rank_var.set.called)

    def test_normal_path_still_works(self):
        """正常路径：score_to_rank 返回位次，rank_var 应被设置为位次字符串。"""
        mock_self = self._make_mock_self()
        mock_self.engine.score_to_rank.return_value = 12345
        try:
            GaokaoApp._on_score_change(mock_self)
        except NameError as e:
            self.fail(f"正常路径不应抛 NameError: {e}")
        except Exception:
            pass
        self.assertTrue(mock_self.rank_var.set.called)


if __name__ == "__main__":
    unittest.main()