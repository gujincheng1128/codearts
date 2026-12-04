# -*- coding: utf-8 -*-
"""v3.13.100 修复防回归测试。

本版本源自四路深度代码审查（GUI / 引擎 / 数据层 / 更新器），共修复 30+ 处
真实缺陷。本文件锁定「修复后行为」，每类测试的 docstring 写明缺陷背景：

- G1  联网更新结果弹窗 r['record_count'] KeyError + grab_set 残窗假死
- F2  PlanParams.validate 默认填充破坏 category 位置参数回退（历史类被按物理类）
- F3  _pref_score 写穿录取缓存，排序被历史偏好劫持
- F4  import_data 不清 _admission_cache，导入数据静默不生效
- F5  rank_to_score dict 分支不归一字符串位次值，折算静默失效
- F7  年份键为 int 时 y.isdigit() 抛 AttributeError
- F1  GEPA 基因从未参与适应度（假进化）+ F12 熔断无终止信号
- F17 GEPAEngine population_size/generations 无下界校验
- F13 compare_versions 去重键双算（性能）
- DL1 load_extra_json_files 把 224MB builtin_data.json 当导入数据反复解析
- DL4 persistence.snapshot 保存失败仍返回假路径
- CP  USER_DATA_DIR 锚定 exe/项目目录（C 盘红线）
- D1  chsi opener.open 传 context（OpenerDirector.open 无此参数）必 TypeError
- D3  integrate_data 基线源用 DATA_FILE，phase1 增量被覆盖丢失
- D4  gk100 判重键 int/str 不一致，重复数据累积
- D5  _gaokao_cn_fetch_pages 请求失败重试无上限（线程假死）
- D14 phase1 顶层无 dict 校验
- W   watchdog 停止竞态（_stop_requested）
"""
from __future__ import annotations

import ast
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# 注意：conftest 的禁网 fixture 会在测试运行前替换 socket.socket；
# 涉及 requests/urllib 的模块导入必须放在模块顶层（收集阶段，fixture 生效前）。
from gaokao_app import data_loader, persistence
from gaokao_app.data_updater import DataUpdater
from gaokao_app.engine import GaokaoEngine, _merge_plan_params
from gaokao_app.evolution import GEPAEngine, evaluate_fitness
from gaokao_app.models import PlanParams, ScoreRangeParams
from gaokao_app.data_loader import _empty_data

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "gaokao_app"


# ────────────── G1：结果弹窗渲染字段兼容 + grab 顺序 ──────────────

class TestUpdateResultDialogRender:
    def test_render_crawl_total_records_compatible(self):
        """爬虫条目字段实为 total_records，渲染不得硬取 record_count 抛 KeyError。"""
        from gaokao_app.gui import UpdateResultDialog

        entries = [
            {"source": "kzhiyuan.com", "year": "2025", "total_records": 120, "school_count": 30},
            {"source": "gaokao.cn", "year": "2026", "record_count": 5, "school_count": 2},
            {"year": "2026"},  # 全缺字段也要能渲染
        ]
        # 渲染方法不依赖实例状态，直接以 None 绑定调用
        text = UpdateResultDialog._build_text_render_crawl(None, entries)
        assert "120条记录" in text
        assert "5条记录" in text
        assert "0条记录" in text

    def test_grab_set_after_build(self):
        """grab_set 必须在文本构建成功之后执行（防残窗持有 grab 假死）。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        init_src = src[src.index("class ResultDialog"):]
        init_src = init_src[:init_src.index("def _build_text", 1)]
        grab_pos = init_src.index("self.grab_set()")
        build_pos = init_src.index("self._build_text(result)")
        assert grab_pos > build_pos, "grab_set() 必须位于 _build_text(result) 之后"


# ────────────── F2：科类合并回退 ──────────────

class TestMergeCategoryFallback:
    def test_plan_params_category_fallback(self):
        """params 未填科类时必须回退位置参数，不得被 validate 的默认值劫持。"""
        p = PlanParams(province="黑龙江", score=560)
        (prov, _score, cat, *_rest) = _merge_plan_params(
            p, "黑龙江", 560, "历史类", None, None, None, None)
        assert cat == "历史类", "空科类 params 应回退位置参数（修复前被填充为物理类）"

    def test_plan_params_category_explicit_wins(self):
        """params 显式指定科类时优先生效。"""
        p = PlanParams(province="黑龙江", score=560, category="物理类")
        (_p, _s, cat, *_r) = _merge_plan_params(
            p, "黑龙江", 560, "历史类", None, None, None, None)
        assert cat == "物理类"

    def test_score_range_params_category_fallback(self):
        """ScoreRangeParams 同样必须回退位置参数科类。"""
        from gaokao_app.engine import _merge_range_params
        p = ScoreRangeParams(province="黑龙江", score=560)
        (_prov, _score, cat, *_r) = _merge_range_params(
            p, "黑龙江", 560, "历史类", None, None, None, None)
        assert cat == "历史类"


# ────────────── F3：偏好分不得写穿录取缓存 ──────────────

class TestPrefScoreCacheIsolation:
    def test_apply_preferences_no_cache_pollution(self):
        """_apply_preferences 后原始缓存条目不得被写入 _pref_score。

        缺陷背景：数据链是 _admission_cache 缓存引用 → dedup（只过滤不拷贝）
        → _apply_preferences 原地打分。第二次不带 preferences 的查询读到
        残留偏好分，冲稳保排序被上一次的偏好劫持。
        """
        engine = GaokaoEngine(_empty_data())
        cache_entry = {
            "name": "测试大学",
            "school": "测试大学",
            "min": 500,
            "city": "哈尔滨",
            "city_name": "哈尔滨",
        }
        data = [cache_entry]
        prefs = {"cities": ["哈尔滨"]}
        result = engine._apply_preferences(data, prefs, "黑龙江", "物理类")
        assert len(result) == 1
        # 副本带偏好分，缓存条目必须干净
        assert "_pref_score" in result[0]
        assert "_pref_score" not in cache_entry, "偏好分写穿了缓存条目（F-3 回归）"

    def test_second_call_without_prefs_clean(self):
        """先带偏好再不带偏好，排序依据不得残留。"""
        engine = GaokaoEngine(_empty_data())
        entry = {"name": "测试大学", "min": 500, "city": "哈尔滨"}
        engine._apply_preferences([entry], {"cities": ["哈尔滨"]}, "黑龙江", "物理类")
        # 第二次查询直接读缓存条目：不应有 _pref_score 残留
        assert "_pref_score" not in entry


# ────────────── F4：import_data 清录取缓存 ──────────────

class TestImportDataCacheClear:
    def test_import_clears_admission_cache(self, tmp_path, monkeypatch):
        """导入数据成功后必须清空 _admission_cache（修复前静默不生效）。"""
        monkeypatch.setattr("gaokao_app.engine.save_user_data", lambda *a, **k: None)
        engine = GaokaoEngine(_empty_data())
        engine._admission_cache["黑龙江|物理类|3"] = [{"name": "旧数据"}]

        import_file = tmp_path / "import.json"
        import_file.write_text(
            json.dumps([{"province": "黑龙江", "category": "物理类", "name": "新校", "min": 600}],
                       ensure_ascii=False),
            encoding="utf-8")
        result = engine.import_data(str(import_file))
        assert result["success"] is True
        assert result["count"] == 1
        assert len(engine._admission_cache) == 0, "import_data 后缓存未清空（F-4 回归）"

    def test_import_dict_count_real_records(self, tmp_path, monkeypatch):
        """dict 格式导入的 count 必须递归统计实际记录数（修复前嵌套 dict 计 1）。"""
        monkeypatch.setattr("gaokao_app.engine.save_user_data", lambda *a, **k: None)
        engine = GaokaoEngine(_empty_data())
        import_file = tmp_path / "import_dict.json"
        import_file.write_text(json.dumps({
            "admission": {"黑龙江": {"物理类": [
                {"name": "校A", "min": 600}, {"name": "校B", "min": 590}]}}
        }, ensure_ascii=False), encoding="utf-8")
        result = engine.import_data(str(import_file))
        assert result["success"] is True
        assert result["count"] == 2, "嵌套 dict 结构的计数必须递归统计"


# ────────────── F5：rank_to_score dict 分支字符串位次 ──────────────

class TestRankToScoreDictStrValues:
    def test_dict_table_str_rank_values(self):
        """dict 格式一分一段表的位次值为字符串时折算不得静默失效。

        位次语义：600 分累计 100 人、500 分累计 2000 人；考生位次 50
        （< 100）应折算为 600 分。
        """
        engine = GaokaoEngine(_empty_data())
        engine.score_tables["测试省"] = {"2025": {"物理类": {"600": "100", "500": "2000"}}}
        eq = engine.rank_to_score("测试省", "物理类", 50, "2025")
        assert eq == 600, "位次值 '100' 应归一为 int 参与判定（F-5 回归）"

    def test_dict_table_int_values_still_work(self):
        engine = GaokaoEngine(_empty_data())
        engine.score_tables["测试省"] = {"2025": {"物理类": {600: 100, 500: 2000}}}
        assert engine.rank_to_score("测试省", "物理类", 50, "2025") == 600


# ────────────── F7：年份键 int 防护 ──────────────

class TestYearKeyGuard:
    def test_merge_major_toudang_int_year_keys(self):
        """年份键为 int（orjson OPT_NON_STR_KEYS 允许）时不得 AttributeError。"""
        engine = GaokaoEngine(_empty_data())
        engine.builtin_data["major_toudang"] = {
            "测试省": {2026: {"物理类": [{"name": "测试大学", "min": 600}]}}
        }
        seen = {}
        # 修复前 y.isdigit() 对 int 抛 AttributeError
        engine._merge_major_toudang(seen, "测试省", "物理类")
        assert len(seen) == 1

    def test_merge_toudang_groups_int_year_keys(self):
        engine = GaokaoEngine(_empty_data())
        # _merge_toudang_groups 读 self.toudang_groups 属性（非 builtin_data 节点）
        engine.toudang_groups = {
            "测试省": {2026: {"物理类": [{"name": "测试大学", "min": 600}]}}
        }
        seen = {}
        engine._merge_toudang_groups(seen, "测试省", "物理类")
        assert len(seen) == 1


# ────────────── F1/F12：GEPA 基因接线 + 熔断信号 ──────────────

class TestGEPAGeneWiring:
    def test_fitness_passes_gene_to_engine(self):
        """适应度评估必须把染色体基因传给引擎（修复前基因完全不生效）。"""
        engine = MagicMock()
        engine.generate_plan.return_value = {"rush": [], "stable": [], "safe": []}
        fitness = evaluate_fitness([0.9], engine)
        assert fitness >= 0
        _args, kwargs = engine.generate_plan.call_args
        assert kwargs.get("rank_ratio_override") == 0.9, "基因未接入引擎（F-1 假进化回归）"

    def test_circuit_breaker_raises_stop_signal(self):
        """I/O 熔断必须抛 RuntimeError 终止进化（修复前折叠为 fitness=0 无提示）。"""
        engine = MagicMock()
        engine.generate_plan.return_value = {
            "error": "系统熔断", "code": "CIRCUIT_BREAKER_OPEN"}
        with pytest.raises(RuntimeError):
            evaluate_fitness([1.0], engine)

    def test_engine_population_size_lower_bound(self):
        """population_size/generations 无下界时 evolve 会 IndexError/ValueError。"""
        eng = GEPAEngine(population_size=0, generations=0)
        assert eng.population_size >= 1
        assert eng.generations >= 1

    def test_engine_generate_plan_accepts_override(self):
        """generate_plan 必须接受 rank_ratio_override 参数（GEPA 接线入口）。"""
        engine = GaokaoEngine(_empty_data())
        result = engine.generate_plan(
            province="不存在省", score=500, rank_ratio_override=1.1)
        # 省份无数据返回错误 dict，但不得抛 TypeError（签名未接线的表现）
        assert isinstance(result, dict)


# ────────────── DL1：load_extra_json_files 排除系统文件 ──────────────

class TestLoadExtraJsonExclude:
    def test_system_files_excluded(self, tmp_path, monkeypatch):
        """224MB builtin_data.json 等系统文件不得被当作用户导入数据解析。"""
        monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
        (tmp_path / "builtin_data.json").write_text(
            json.dumps({"huge": "x" * 100}, ensure_ascii=False), encoding="utf-8")
        (tmp_path / "master_schools.json").write_text("{}", encoding="utf-8")
        (tmp_path / "user_preferences.json").write_text("{}", encoding="utf-8")
        (tmp_path / "user_admission.json").write_text("[]", encoding="utf-8")
        # 真正的用户导入文件：值层为 list（_extract_matching_records 只提取
        # 值为 list 的层级），含可匹配记录
        (tmp_path / "my_import.json").write_text(
            json.dumps({"records": [{"name": "匹配校", "min": 600}]},
                       ensure_ascii=False), encoding="utf-8")
        (tmp_path / "builtin_data.json.tmp").write_text("{}", encoding="utf-8")

        results = data_loader.load_extra_json_files("测试省", "物理类", lambda d, p, c: True)
        names = [r.get("name") for r in results]
        assert "匹配校" in names
        assert len(results) == 1, "系统文件必须被排除（修复前 224MB 文件被反复全量解析）"


# ────────────── DL4：persistence.snapshot 假成功 ──────────────

class TestSnapshotHonesty:
    def test_snapshot_failure_returns_empty(self, monkeypatch):
        """save_data 失败时 snapshot 必须返回空串而非假路径。"""
        monkeypatch.setattr(persistence, "save_data", lambda *a, **k: False)
        assert persistence.snapshot({"a": 1}) == ""

    def test_snapshot_success_returns_path(self, monkeypatch):
        monkeypatch.setattr(persistence, "save_data", lambda *a, **k: True)
        result = persistence.snapshot({"a": 1}, filename="snap_test.json")
        assert result != ""


# ────────────── CP：USER_DATA_DIR 锚定 exe/项目目录 ──────────────

class TestUserDataDirAnchor:
    def test_not_in_appdata(self):
        """USER_DATA_DIR 不得锚定 %APPDATA%（C 盘红线）。"""
        from gaokao_app import config_paths
        appdata = Path.home()
        assert not str(config_paths.USER_DATA_DIR).startswith(str(appdata)), \
            "USER_DATA_DIR 锚定回 C 盘用户目录（红线回归）"
        assert config_paths.USER_DATA_DIR == config_paths.APP_DIR / "data_user"


# ────────────── D1：chsi opener.open 不得传 context（AST 守卫） ──────────────

class TestChsiOpenContextGuard:
    def test_no_context_kwarg_on_opener_open(self):
        """OpenerDirector.open 无 context 参数（必 TypeError）。

        AST 检查：Attribute 调用且方法名为 open 的 Call 不得带 context
        关键字参数（urlopen 是 Name 调用，不在此列，天然不误报）。
        """
        src = (APP / "data_updater_chsi.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        bad = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not (isinstance(node.func, ast.Attribute) and node.func.attr == "open"):
                continue
            for kw in node.keywords:
                if kw.arg == "context":
                    bad.append((node.lineno, ast.dump(node.func.value)[:40]))
        assert not bad, f"OpenerDirector.open 不得传 context 参数: {bad}"


# ────────────── D3：integrate_data 基线源与 phase1 一致 ──────────────

class TestIntegrateDataBaseline:
    def test_baseline_prefers_user_data(self, tmp_path, monkeypatch):
        """integrate_data 必须优先读 USER_DATA_DIR 基线（修复前读 APP_DIR 旧数据
        导致 phase1 增量被覆盖丢失）。"""
        monkeypatch.setattr("gaokao_app.data_updater_core.USER_DATA_DIR", tmp_path)
        baseline = {
            "version": "test",
            "major_toudang": {"黑龙江": {"2025": {"物理类": [
                {"name": "基线校", "min": 600}]}}},
        }
        (tmp_path / "builtin_data.json").write_text(
            json.dumps(baseline, ensure_ascii=False), encoding="utf-8")

        updater = DataUpdater(log_callback=None)
        result = updater.integrate_data()
        # 无 webfetch 文件 → 新增 0 条，但 total 必须来自用户基线（1 条）
        assert result.get("error") is None or result.get("error") == ""
        assert result.get("total_records") == 1, \
            "基线必须取自 USER_DATA_DIR（D3：phase1 增量被覆盖丢失的回归）"


# ────────────── D4：gk100 判重键类型一致（AST 守卫） ──────────────

class TestGk100DedupKeyType:
    def test_mt_dup_key_fixed_form_exists(self):
        """mt 判重键必须存在与播种侧一致的「min 原样（无 str()）」写法。

        缺陷背景：播种集合（data_updater_core._seed_dedup_caches）中已有
        记录的 min 是 int 原样，修复前判重键却把 min 做了 str()——
        '600' != 600，判重恒失效，同一批 gk100 记录每次运行重复追加。
        注意：文件中另一处 852 行的 str(min_score) 其判重集合构建处同样
        str 化（自洽），不属于本缺陷。
        """
        src = (APP / "data_updater_gk100.py").read_text(encoding="utf-8")
        assert "(school_name, '院校分数线', min_score, batch)" in src, \
            "未找到与播种侧类型一致的判重键写法（D4 回归）"


# ────────────── D5：_gaokao_cn_fetch_pages 重试上限（AST 守卫） ──────────────

class TestGaokaoCnRetryCap:
    def test_consecutive_error_cap_exists(self):
        """请求失败重试必须有连续失败上限（修复前网络故障线程假死）。"""
        src = (APP / "data_updater_core.py").read_text(encoding="utf-8")
        fn_start = src.index("def _gaokao_cn_fetch_pages")
        fn_end = src.index("def _gaokao_cn_merge", fn_start)
        body = src[fn_start:fn_end]
        assert "consecutive_errors" in body, "_gaokao_cn_fetch_pages 缺少连续失败计数（D5 回归）"
        assert ">= 3" in body, "连续失败上限必须为 3（与 eol Step1 模式一致）"


# ────────────── D14：phase1 顶层 dict 校验 ──────────────

class TestPhase1TopLevelGuard:
    def test_builtin_dict_guard_exists(self):
        src = (APP / "data_updater_core.py").read_text(encoding="utf-8")
        fn_start = src.index("def _run_full_update_phase1")
        fn_end = src.index("def _run_full_update_phase2", fn_start)
        body = src[fn_start:fn_end]
        assert "isinstance(builtin, dict)" in body, \
            "phase1 加载后必须校验顶层 dict（D14 回归）"


# ────────────── W：watchdog 停止标志 ──────────────

class TestWatchdogStopRequested:
    def test_stop_watchdog_sets_flag(self):
        """stop_watchdog 必须第一时间置位 _stop_requested（停止竞态修复）。"""
        updater = DataUpdater(log_callback=None)
        updater.stop_watchdog()
        assert updater._stop_requested is True, "停止后必须置位 _stop_requested（D7 回归）"

    def test_start_watchdog_clears_flag(self):
        updater = DataUpdater(log_callback=None)
        updater._stop_requested = True
        updater.start_watchdog(poll_sec=60)
        assert updater._stop_requested is False
        # 清理：避免测试残留后台线程
        updater.stop_watchdog()

    def test_safe_crawl_wrapper_exists(self):
        """重拉线程必须有异常包装（修复前无限重拉刷屏）。"""
        updater = DataUpdater(log_callback=None)
        assert hasattr(updater, "_safe_crawl_wrapper"), "缺少 _safe_crawl_wrapper（D8 回归）"


# ────────────── F13：compare_versions 去重键单次计算 ──────────────

class TestCompareVersionsPerf:
    def test_compare_versions_works(self):
        """行为回归：compare_versions 在单次 key 计算实现下结果正确。"""
        from gaokao_app.statistics import compare_versions
        old = [{"name": "校A", "min": 600, "year": "2025", "category": "物理类"}]
        new = [
            {"name": "校A", "min": 600, "year": "2025", "category": "物理类"},
            {"name": "校B", "min": 590, "year": "2025", "category": "物理类"},
        ]
        result = compare_versions(old, new)
        # 返回结构：{"new": {"count": 新增数}, "deleted": {...}, "unchanged": {...}}
        assert result["new"]["count"] == 1, \
            "新增 1 条（校B）必须被识别（重构后行为不回归）"
        assert result["unchanged"]["count"] == 1, "未变 1 条（校A）必须被识别"


# ────────────── GUI：爬虫全局互斥 + Tab 重试上限（静态守卫） ──────────────

class TestGuiStaticGuards:
    def test_crawler_global_semaphore_defined(self):
        """8 个爬虫按钮任务必须全局互斥（修复前并行写同一文件互相覆盖）。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        assert "_CRAWLER_GLOBAL_SEMAPHORE" in src
        assert "_release_global_slot" in src

    def test_tab_retry_cap_defined(self):
        """Tab 后台构建失败必须有重试上限（修复前每 60ms 无限重试）。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        assert "_tab_retry_counts" in src
        assert "_TAB_MAX_RETRIES" in src

    def test_chsi_credentials_read_on_main_thread(self):
        """StringVar 凭证读取必须在主线程回调中（工作线程不得触碰 Tcl 变量）。"""
        src = (APP / "gui_chsi.py").read_text(encoding="utf-8")
        assert "_on_chsi_click" in src, "缺少主线程凭证读取回调"
        # 工作线程入口不得再出现 StringVar 的 get/set
        fetch_start = src.index("def _fetch_chsi_with_credential_clear")
        fetch_body = src[fetch_start:]
        fetch_body = fetch_body[:fetch_body.index("\ndef ", 1) if "\ndef " in fetch_body else len(fetch_body)]
        assert "_chsi_username_var.get()" not in fetch_body
        assert "_chsi_password_var.get()" not in fetch_body
        assert "_chsi_password_var.set(" not in fetch_body


# ────────────── 引擎 null 字段归一（F-9） ──────────────

class TestSchoolSearchNullGuard:
    def test_search_schools_with_null_fields(self):
        """院校条目显式 null 字段（city/kzy_tags/name）不得使搜索崩溃。"""
        engine = GaokaoEngine(_empty_data())
        engine.school_database = {"all": [
            {"name": None, "city": None, "city_name": None, "kzy_tags": None},
            {"name": "正常大学", "city": "哈尔滨", "kzy_tags": ["985"]},
        ]}
        results = engine.search_schools(keyword="大学")
        assert any(r.get("name") == "正常大学" for r in results)

    def test_get_school_stats_with_null_fields(self):
        engine = GaokaoEngine(_empty_data())
        engine.school_database = {"all": [{"name": "校", "kzy_tags": None, "city": None}]}
        stats = engine.get_school_stats()
        assert isinstance(stats, dict)