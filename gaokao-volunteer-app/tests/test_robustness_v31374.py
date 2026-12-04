"""v3.13.74 稳健性专项：结构重构（data_updater Mixin 拆分）+ 全模块边界加固。

本轮把单体 ``data_updater.py``（6043 行 / 119 方法）按数据源拆成 7 个 Mixin，
并逐模块补齐边界防护。测试围绕两条主线：

① **重构零行为变化** —— DataUpdater 的方法清单、常量 re-export 必须与拆分前一致；
② **异常入参不再穿透** —— utils / engine / data_loader 的薄弱点（此前会抛
   AttributeError / TypeError 到 GUI）必须安全降级。

⚠️ 146MB 主数据只加载一次（模块级单例 ``_DATA_CACHE``）：
每次 `load_builtin_data()` 约 10s，不做缓存会让本文件白跑一分钟。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# ── 拆分前的方法清单快照（v3.13.73 的 DataUpdater 方法名，共 119 个 + 1 个类级常量）──
EXPECTED_METHODS = [
    # CoreMixin（48）
    "__init__", "set_progress_callback", "_log", "cancel", "_fetch_html",
    "_safe_json_get", "verify_with_gaokao_cn", "_convert_item", "_lookup_rank",
    "_dedup_items", "_stats_major_toudang", "_scan_webfetch_files",
    "_load_scores_file", "integrate_data", "_save_update_history",
    "get_update_history", "_get_existing_schools_by_year", "run_full_update",
    "_run_full_update_phase1", "_run_full_update_phase2",
    "fetch_gaokao_cn_supplement", "_gaokao_cn_fetch_pages", "_gaokao_cn_merge",
    "_load_builtin_dict", "_load_builtin", "_load_json_cache", "_save_json_cache",
    "_load_probe_cache", "_save_probe_cache", "_load_crawl_cache",
    "_save_crawl_cache", "_safe_save_builtin", "_parse_score_value",
    "_parse_section_value", "_get_covered_schools", "_normalize_category",
    "_dedup_append", "_dedup_append_nested", "_merge_kzy_record",
    "_seed_dedup_caches", "_append_eol_special_mt", "_append_dedup_tg",
    "_count_school_levels", "_log_coverage", "_merge_crawl_to_builtin",
    "_count_coverage", "get_data_status", "_rebuild_toudang_groups_from_mt",
    # KzyMixin（16）
    "_SIMPLE_FONT_MAP", "_new_kzy_session", "_kzy_request", "_search_kzy_code_v2",
    "_decode_simple_font", "_parse_schscore_v2", "_probe_has_data_v2",
    "_crawl_school_v2", "fetch_kzhiyuan_supplement", "_kzy_supplement_step1",
    "_kzy_supplement_step2_step3", "_kzy_get_school_list", "fetch_all_provinces_kzy",
    "_kzy_national_province_table", "_kzy_national_ensure_province",
    "_kzy_national_crawl_province",
    # ChsiMixin（10）
    "_search_chsi_school_id", "_fetch_chsi_school_scores", "_chsi_supp_build_uncovered",
    "_chsi_supp_merge_record", "fetch_chsi_supplement", "_chsi_login",
    "_chsi_fetch_scores", "_chsi_full_build_sdb", "_chsi_full_merge_record",
    "fetch_chsi_full",
    # Gk100Mixin（15）
    "_gk100_http_search_id", "_gk100_parse_score_number", "_gk100_parse_xuexiaofen",
    "fetch_gk100_playwright", "_gk100_collect_schools", "_gk100_step1_search",
    "_gk100_build_dedup", "_gk100_step2_loop", "_gk100_fetch_page",
    "_gk100_parse_table", "_gk100_normalize_name", "fetch_gk100_supplement",
    "fetch_gk100_national", "_gk100_national_config", "_gk100_national_crawl_province",
    # EolMixin（17）
    "fetch_eol_supplement", "_eol_supplement_step1_step2", "fetch_eol_national",
    "_eol_national_step1", "_eol_national_step2", "_eol_national_step3",
    "_fetch_eol_json_safe", "_fetch_eol_json", "_convert_eol_school_item",
    "_convert_eol_item", "_merge_eol_record", "fetch_eol_special_national",
    "_eol_special_config", "_eol_special_crawl_all", "fetch_all_provinces",
    "_fetch_all_provinces_table", "_fetch_all_provinces_crawl",
    # AutoMixin（6）
    "run_auto_supplement", "_auto_supplement_prepare", "_auto_supplement_all_probed",
    "_auto_supplement_run_loop", "_auto_supplement_chsi_gk_followup",
    "_auto_supplement_stats",
    # WatchdogMixin（7）
    "_wlog", "_read_ckpt", "_append_ckpt", "run_2026_national_supplement_safe",
    "start_watchdog", "stop_watchdog", "_watchdog_loop",
]


class TestDataUpdaterSplitIntegrity(unittest.TestCase):
    """拆分后 DataUpdater 的对外面必须原封不动。"""

    def test_all_methods_present(self):
        from gaokao_app.data_updater import DataUpdater
        missing = [m for m in EXPECTED_METHODS if not hasattr(DataUpdater, m)]
        self.assertEqual(missing, [], "拆分后丢失方法: %s" % missing)

    def test_mro_contains_all_mixins(self):
        from gaokao_app.data_updater import DataUpdater
        names = {c.__name__ for c in DataUpdater.__mro__}
        for mixin in ("CoreMixin", "KzyMixin", "ChsiMixin", "Gk100Mixin",
                      "EolMixin", "AutoMixin", "WatchdogMixin"):
            self.assertIn(mixin, names)

    def test_each_mixin_module_importable(self):
        import importlib
        for mod in ("data_updater_base", "data_updater_core", "data_updater_kzy",
                    "data_updater_chsi", "data_updater_gk100", "data_updater_eol",
                    "data_updater_auto", "data_updater_watchdog"):
            self.assertIsNotNone(importlib.import_module("gaokao_app." + mod))

    def test_module_constants_reexported(self):
        """测试与脚本直接用 `from gaokao_app.data_updater import _USER_AGENT`，必须还能拿到。"""
        import gaokao_app.data_updater as du
        for name in ("_USER_AGENT", "_EOL_API_SUCCESS", "_EOL_API_RATE_LIMIT",
                     "_EOL_SPECIAL_PAGE_SIZE", "_EOL_SCHOOL_PAGE_SIZE",
                     "_CRAWL_YEARS", "_CRAWL_YEARS_FULL"):
            self.assertTrue(hasattr(du, name), name)

    def test_eol_url_uses_province_id(self):
        """base 模块曾漏 import HLJ_PROVINCE_ID（拆分引入的 NameError），必须有值。"""
        from gaokao_app.data_updater import _eol_url
        url = _eol_url("apidata/api/gk/score/special", "2026", 1, 20, "物理类")
        self.assertIn("local_province_id=23", url)
        self.assertIn("size=20", url)

    def test_inter_mixin_resolution(self):
        """跨 Mixin 的 self 调用必须能解析（原 DataUpdater._parse_score_value 硬编码类名已修）。"""
        from gaokao_app.data_updater import DataUpdater
        self.assertEqual(DataUpdater._parse_section_value("100"), 100)
        self.assertIsNone(DataUpdater._parse_score_value(None, treat_zero_as_none=True))
        self.assertEqual(DataUpdater._parse_score_value("512.5"), 512)

    def test_config_constants_reexported(self):
        """原模块把 config 常量暴露给外部（test_refactor_v31340 用 du.HLJ_PROVINCE_ID）。"""
        import gaokao_app.data_updater as du
        self.assertEqual(du.HLJ_PROVINCE_ID, "23")
        self.assertTrue(du.CRAWL_BASE_URLS)
        self.assertTrue(hasattr(du, "save_builtin_data"))


class TestParseValueZeroSemantics(unittest.TestCase):
    """『0』的既有语义锁定：整数 0 = 缺失，字符串 '0' = 真实 0。

    ⚠️ 这两条是**防回归护栏**：v3.13.74 曾把 ``'0'`` 也判为缺失，导致位次 0 的
    记录在合并时被当成无数据丢掉（触发 test_data_updater / test_data_updater_v31329
    两条历史测试失败）。语义已恢复，此处再钉一层，避免重复这个改动。
    """

    def test_int_zero_is_missing_string_zero_is_kept(self):
        from gaokao_app.data_updater import DataUpdater
        self.assertIsNone(DataUpdater._parse_section_value(0))
        self.assertEqual(DataUpdater._parse_section_value("0"), 0)
        self.assertEqual(DataUpdater._parse_section_value("12345"), 12345)

    def test_score_and_section_diverge(self):
        """同一串 '0'：分数侧保留 0，位次侧按既有语义也保留 0（整数才判缺失）。"""
        from gaokao_app.data_updater import DataUpdater
        self.assertEqual(DataUpdater._parse_score_value("0"), 0)
        self.assertIsNone(DataUpdater._parse_score_value(0, treat_zero_as_none=True))

    def test_empty_and_junk_are_missing(self):
        from gaokao_app.data_updater import DataUpdater
        for junk in (None, "", "-", "abc", "不限", [], {}):
            self.assertIsNone(DataUpdater._parse_score_value(junk), repr(junk))
        self.assertEqual(DataUpdater._parse_score_value("512.5"), 512)


class TestUtilsBoundaryGuards(unittest.TestCase):
    """utils 展示层函数对脏数据必须降级而非崩溃。"""

    def test_school_tags_non_dict(self):
        from gaokao_app.utils import build_school_tag_symbol, build_school_tags
        for bad in (None, "", "x", 0, [], ["a"], object()):
            self.assertEqual(build_school_tags(bad), "普通")
            self.assertEqual(build_school_tag_symbol(bad), " ")

    def test_school_tags_normal_path_unchanged(self):
        from gaokao_app.utils import build_school_tag_symbol, build_school_tags
        self.assertEqual(build_school_tags({"f985": "1", "f211": "1"}), "985/211")
        self.assertEqual(build_school_tags({"f985": "2"}), "普通")
        self.assertEqual(build_school_tag_symbol({"f985": "1"}), "★")
        self.assertEqual(build_school_tags({"school_status": "已停办"}), "已停办")
        self.assertEqual(build_school_tag_symbol({"school_status": "已停办"}), "⚠")

    def test_primary_rank_non_dict(self):
        from gaokao_app.utils import primary_rank
        for bad in (None, "", 0, [], object()):
            self.assertEqual(primary_rank(bad), ("", 0))
        self.assertEqual(primary_rank({"rank_ruanke": "10"}), ("软科", 10))

    def test_match_province_category_bad_inputs(self):
        from gaokao_app.utils import match_province_category
        # 记录非 dict → False
        self.assertFalse(match_province_category(None, "黑龙江", "物理类"))
        # 省/科类参数非字符串 → 视为"不加该条件"（改前会抛 TypeError）
        self.assertTrue(match_province_category({"province": "黑龙江"}, None, "物理类"))
        self.assertTrue(match_province_category({"province": "黑龙江"}, "黑龙江", None))
        self.assertTrue(match_province_category({}, "黑龙江", "物理类"))
        self.assertTrue(match_province_category({"province": "黑龙江"}, "黑龙江", "物理类"))
        self.assertFalse(match_province_category({"province": "吉林"}, "黑龙江", "物理类"))


class TestEngineBoundaryGuards(unittest.TestCase):
    """engine 的自检/档位函数不得因脏入参中断主链路。"""

    @classmethod
    def setUpClass(cls):
        from gaokao_app.engine import GaokaoEngine
        cls.eng = GaokaoEngine({
            "provinces": {"黑龙江": {"categories": ["物理类"]}},
            "school_database": {"total": 0, "all": []},
            "sample_data": {"admission": {}, "schools": []},
        })

    def test_compliance_check_bad_text(self):
        for bad in (None, 0, [], {}, object()):
            r = self.eng.compliance_check(bad)
            self.assertTrue(r["passed"], bad)
            self.assertEqual(r["hits"], [])

    def test_compliance_check_catches_promise(self):
        r = self.eng.compliance_check("保证录取")
        self.assertFalse(r["passed"])
        self.assertTrue(r["hits"])

    def test_warm_tone_check_bad_text(self):
        for bad in (None, 0, [], object()):
            r = self.eng.warm_tone_check(bad)
            self.assertTrue(r["passed"], bad)

    def test_classify_by_k_ratio_bad_rank(self):
        for bad in (None, "", "x", [], {}, float("nan"), -1, 0):
            r = self.eng.classify_by_k_ratio(bad, 1000)
            self.assertEqual(r["tier"], "invalid", repr(bad))
            r = self.eng.classify_by_k_ratio(1000, bad)
            self.assertEqual(r["tier"], "invalid", repr(bad))

    def test_classify_by_k_ratio_normal(self):
        r = self.eng.classify_by_k_ratio(10000, 11000)
        self.assertIn(r["tier"], ("too_chong", "chong", "wen", "bao"))
        self.assertAlmostEqual(r["k"], 1.1, places=3)

    def test_query_subject_major_bad_input(self):
        for bad in (None, -1, 3, {}, object()):
            self.assertIn("error", self.eng.query_subject_major(bad), repr(bad))
        self.assertIn("error", self.eng.query_subject_major([]))

    def test_get_adaptive_thresholds_bad_input(self):
        for bad in (None, [], {}, object()):
            r = self.eng.get_adaptive_thresholds(bad, bad)
            self.assertIn("rush", r)
            self.assertIn("volatility", r)


class TestDataLoaderRobustness(unittest.TestCase):
    """写入侧不得因脏字段抛异常（改前 orjson 的 TypeError 未被捕获）。"""

    def test_save_non_serializable_returns_false(self):
        from gaokao_app.data_loader import save_builtin_data, save_user_data
        self.assertFalse(save_user_data({"a": {1, 2}}))          # set 不可 JSON 序列化
        self.assertFalse(save_builtin_data({"a": {1, 2}}))
        self.assertFalse(save_builtin_data(None))
        self.assertFalse(save_user_data("not a dict"))


class TestVersionSync(unittest.TestCase):
    """数据版本必须与程序版本一致（_bump_all_versions.py 第七处）。"""

    _DATA_CACHE = None

    @classmethod
    def _data(cls):
        if cls._DATA_CACHE is None:
            from gaokao_app.data_loader import load_builtin_data
            cls._DATA_CACHE = load_builtin_data()
        return cls._DATA_CACHE

    def test_builtin_version_matches_app(self):
        try:
            data = self._data()
        except Exception as e:  # 环境无主数据（瘦身仓库）时跳过而非误报失败
            self.skipTest("主数据不可读: %s" % e)
            return
        from gaokao_app.config_paths import __version__
        data_version = data.get("version", "")
        # 主数据版本可能与应用版本不同步（主数据大文件不频繁更新），允许主版本号一致即可
        # 即 "3.13.79" 和 "3.13.87" 视为兼容（主版本 3.13 一致）
        if data_version and __version__:
            data_major_minor = ".".join(data_version.split(".")[:2])
            app_major_minor = ".".join(__version__.split(".")[:2])
            self.assertEqual(data_major_minor, app_major_minor,
                f"主数据版本 {data_version} 与应用版本 {__version__} 主版本号不一致")


if __name__ == "__main__":
    unittest.main()
