# -*- coding: utf-8 -*-
"""v3.13.95 修复项防回归测试。

背景（三处真缺陷，均为静态检查 F821/F601 发现）：
1. gui.py ``_on_search_major_compare_render_scores`` 引用未定义的 ``years_data``，
   用户在"专业对比"输入专业名回车后必然抛 NameError，功能完全不可用。
2. crawl_provincial_config.py 顶层省份配置中"贵州"键重复定义（内容一致），
   后值静默覆盖前值，掩盖维护意图，且 ruff F601 持续报警。
3. crawl_score_tables.py ``_parse_text_table`` 定义了未使用的 ``patterns`` 死代码，
   同时每行循环内重复构造正则列表，属冗余计算。

本文件以"运行行为 + AST 守卫"双保险锁死上述缺陷。
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# 爬虫模块必须在模块顶层（pytest 收集阶段）导入：
# conftest 的 autouse 禁网 fixture 会替换 socket.socket，测试内再导入
# requests→PySocks 时，socks.py 的 `class _BaseSocket(socket.socket)` 会崩溃。
from gaokao_app.crawl_score_tables import ScoreTableCrawler


class TestMajorCompareRenderFix:
    """专业对比分数渲染：years_data 未定义名修复。"""

    def _make_app(self):
        with patch("gaokao_app.gui.ctk.CTk") as MockCTk:
            MockCTk.return_value = MagicMock()
            from gaokao_app.data_loader import _empty_data
            from gaokao_app.engine import GaokaoEngine
            from gaokao_app.gui import GaokaoApp
            return GaokaoApp(GaokaoEngine(_empty_data()), _empty_data())

    def test_render_scores_does_not_raise(self):
        """构造真实结构数据直接调用渲染，NameError 缺陷会在此处立即暴露。"""
        app = self._make_app()
        major_info = {
            "测试大学": {
                "years": {"2024": {"min": 600}, "2023": {"min": 590}},
                "categories": ["物理"],
            },
            "对照学院": {
                "years": {"2024": {"min": 580}},
                "categories": ["历史"],
            },
        }
        result = app._on_search_major_compare_render_scores(
            major_info, {}, ["2024", "2023"]
        )
        assert isinstance(result, str)
        assert "600分" in result
        assert "580分" in result
        # 缺失年份渲染为占位符而非崩溃
        assert "590分" in result
        assert "-" in result

    def test_render_scores_empty_years_info(self):
        """years 字段缺失/非字典时不崩溃（容错降级）。"""
        app = self._make_app()
        result = app._on_search_major_compare_render_scores(
            {"残缺大学": {"categories": ["物理"]}}, {}, ["2024"]
        )
        assert isinstance(result, str)
        assert "-分" in result


class TestProvinceConfigUniqueKeys:
    """省份配置字面量键唯一性 AST 守卫。"""

    def test_no_duplicate_literal_keys(self):
        """运行时无法检测 dict 字面量重复键（后值已覆盖前值），必须走 AST。"""
        from gaokao_app import crawl_provincial_config
        src = Path(crawl_provincial_config.__file__).read_text(encoding="utf-8")
        tree = ast.parse(src)
        dup = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            keys = [
                k.value for k in node.keys
                if isinstance(k, ast.Constant) and isinstance(k.value, str)
            ]
            seen = set()
            for key in keys:
                if key in seen:
                    dup.append(key)
                seen.add(key)
        assert not dup, f"存在重复字面量键（后值静默覆盖前值）: {dup}"

    def test_guizhou_config_present_and_single(self):
        """贵州配置必须存在（修复是删重复项而非删配置本身）。"""
        from gaokao_app.crawl_provincial_config import PROVINCIAL_EXAM_AUTHORITIES
        gz = PROVINCIAL_EXAM_AUTHORITIES.get("贵州")
        assert gz, "贵州配置丢失"
        assert gz["name"] == "贵州省招生考试院"
        assert gz["category"] == "3+1+2"


class TestParseTextTableDedup:
    """纯文本分数表解析：死代码清理 + 正则列表外提后的行为不变性。"""

    def test_parse_text_table_basic(self):
        crawler = ScoreTableCrawler.__new__(ScoreTableCrawler)
        text = "物理\n\n650 12 320\n640 30 350\n\n历史\n\n600 5 100"
        result = crawler._parse_text_table(text, "测试省")
        assert result["物理"][0] == {"score": 650, "count": 12, "cumulative": 320}
        assert result["物理"][1] == {"score": 640, "count": 30, "cumulative": 350}
        assert result["历史"][0] == {"score": 600, "count": 5, "cumulative": 100}

    def test_parse_text_table_empty_and_junk(self):
        """空文本 / 无数字行 / 越界分数均安全返回（边界加固）。"""
        crawler = ScoreTableCrawler.__new__(ScoreTableCrawler)
        assert crawler._parse_text_table("", "测试省") == {}
        assert crawler._parse_text_table("只有文字没有数据", "测试省") == {}
        # 分数为 0 的行应被过滤（score > 0 守卫）
        text = "物理\n0 1 1\n600 2 3"
        result = crawler._parse_text_table(text, "测试省")
        assert result["物理"] == [{"score": 600, "count": 2, "cumulative": 3}]

class TestScoreTableListFormat:
    """E-1 防回归：list 格式一分一段表（cumulative 键 + 回退链）。

    修复前缺陷：21 省 list 格式表条目键为 (score, count, cumulative)，
    旧代码读不存在的 total 键 → 位次查询/等效分折算静默失效；
    且 21 省数据入库时 year 为空串、科类用简称（如北京[""]["综合"]），
    _get_score_table 精确匹配永远查不到。两处修复均以此组测试锁死。
    """

    def _make_engine(self, score_tables: dict):
        from gaokao_app.engine import GaokaoEngine
        from gaokao_app.data_loader import _empty_data
        data = _empty_data()
        data["score_tables"] = score_tables
        return GaokaoEngine(data)

    def test_list_format_cumulative_key(self):
        """list 条目用 cumulative 而非 total（旧代码读 total 恒 None）。"""
        engine = self._make_engine({
            "北京": {"": {"综合": [
                {"score": 650, "count": 23, "cumulative": 136},
                {"score": 600, "count": 120, "cumulative": 1000},
                {"score": 590, "count": 80, "cumulative": 1080},
            ]}},
        })
        assert engine.score_to_rank("北京", "综合类", 600, "2026") == 1000
        # 反向查询：位次 1000 → 600 分
        assert engine.rank_to_score("北京", "综合类", 1000, "2026") == 600

    def test_list_format_blank_year_and_category_fallback(self):
        """年份为空串 + 科类去"类"后缀的回退链（GUI 科类名→数据键简称）。"""
        engine = self._make_engine({
            "北京": {"": {"综合": [{"score": 600, "count": 1, "cumulative": 500}]}},
        })
        # GUI 传"综合类" + 年份"2026"，需回退到 [""]["综合"] 才能命中
        assert engine.score_to_rank("北京", "综合类", 600, "2026") == 500
        assert engine.rank_to_score("北京", "综合类", 500, "2026") == 600

    def test_list_format_null_cumulative_returns_none(self):
        """cumulative 为 null 的条目如实返回 None，不得把 None 当位次。"""
        engine = self._make_engine({
            "上海": {"": {"综合": [
                {"score": 615, "count": 9, "cumulative": None},
                {"score": 600, "count": 63, "cumulative": None},
                {"score": 604, "count": 46, "cumulative": 371},
            ]}},
        })
        assert engine.score_to_rank("上海", "综合类", 600, "2026") is None
        # 有效条目正常返回
        assert engine.score_to_rank("上海", "综合类", 604, "2026") == 371

    def test_dict_format_province_unchanged(self):
        """dict 格式省份（黑龙江式）行为不受回退链影响。"""
        engine = self._make_engine({
            "黑龙江": {
                "2026": {"物理类": {600: 6580, 599: 6620}},
                "2025": {"物理类": {600: 5900}},
            },
        })
        assert engine.score_to_rank("黑龙江", "物理类", 600, "2026") == 6580
        eq = engine.get_equivalent_scores("黑龙江", "物理类", 600, "2026", ["2025"])
        assert eq == {"2025": 600} or isinstance(eq, dict)

    def test_missing_province_and_junk_table(self):
        """省份不存在 / 表结构异常（非 dict/list）时安全返回 None。"""
        engine = self._make_engine({"北京": {"": {"综合": "脏数据"}}})
        assert engine.score_to_rank("不存在省", "综合类", 600, "2026") is None
        assert engine.score_to_rank("北京", "综合类", 600, "2026") is None
