"""
高考志愿填报助手 - GUI 界面

基于 customtkinter 构建的主窗口，包含：
  - 左侧输入面板：省份/分数/科类/选科/偏好设置
  - 右侧多Tab结果面板：方案展示/院校查询/专业推荐/政策指南/院校对比/数据管理

文本渲染逻辑已提取至 gui_renderers.py，本模块仅保留 UI 构建与事件处理。
"""
from __future__ import annotations


import json
import logging
import threading
from pathlib import Path
from typing import Optional

import customtkinter as ctk

from .config import (
    __version__, __app_name__,
    DEFAULT_RATIO, RATIO_OPTIONS,
    SUBJECT_LIST, DEFAULT_CATEGORIES,
    DEFAULT_312_HISTORY, DEFAULT_312_PHYSICS, DEFAULT_33_SUBJECTS,
    SCHOOL_SEARCH_DISPLAY_LIMIT, SCORE_MIN, SCORE_MAX,
    ZXF_RECOMMEND, PROVINCES_BY_TYPE, MAJOR_CATEGORIES,
    REGION_CITY_GROUPS, USER_DATA_DIR,
    PROVINCE_EXAM_AUTHORITY, PROMISE_BLACKLIST, CHONG_WEN_BAO_K_PARAMS,
)
from .config_paths import (
    DEFAULT_YEAR, DEFAULT_UPPER_OFFSET, DEFAULT_LOWER_OFFSET,
    MAX_COMPARE_SCHOOLS, TIER_COLORS, SELECTED_BG_COLOR, VOL_SELECTED_BG_COLOR,
)
from .engine import GaokaoEngine
from .exporter import export_plan_to_docx
from .data_updater import DataUpdater
from .utils import (
    build_school_tags, build_school_tag_symbol, normalize_province,
    format_subject_result, format_tier, count_user_records, count_plan_records,
    format_diff_str,
)
from .gui_renderers import (
    render_school_detail_text, render_welcome_text, SEPARATOR,
)
from .models import SearchParams, PlanParams, ScoreRangeParams, ManualRecordParams
from .design_tokens import Token as T

logger = logging.getLogger(__name__)


class _CrawlerTask:
    """单次爬虫任务生命周期管理器。

    取代原先每个爬虫 7 个方法（_start/_stop/_run/_log/_safe_log/
    _progress/_safe_progress/_complete）的重复模式。
    每个爬虫只需创建 _CrawlerTask 实例并调用 .start()。
    """

    def __init__(self, parent, title, run_fn, result_dialog_cls=None, post_fn=None):
        self.parent = parent
        self.title = title
        self.run_fn = run_fn
        self.result_dialog_cls = result_dialog_cls
        self.post_fn = post_fn
        self.dialog = None
        self.updater = None
        self.thread = None
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            if self.thread and self.thread.is_alive():
                return
            self.dialog = UpdateProgressDialog(self.parent, cancel_callback=self.cancel)
            self.dialog.title(self.title)
            self.updater = DataUpdater(log_callback=self._on_log)
            self.updater.set_progress_callback(self._on_progress)
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def cancel(self):
        if self.updater:
            self.updater.cancel()

    def _run(self):
        try:
            result = self.run_fn(self.updater)
        except Exception as e:
            result = {'canceled': True, 'error': str(e)}
        self.parent.after(0, self._complete, result)

    def _on_log(self, message):
        self.parent.after(0, self._safe_log, message)

    def _safe_log(self, message):
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.add_log(message)

    def _on_progress(self, current, total, message):
        self.parent.after(0, self._safe_progress, current, total, message)

    def _safe_progress(self, current, total, message):
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.update_progress(current, total, message)

    def _complete(self, result):
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.destroy()
            self.dialog = None

        if not self.parent.winfo_exists():
            return

        self.parent.engine.reload_data()
        self.parent.builtin_data = self.parent.engine.builtin_data
        self.parent._render_data_stats()

        if self.post_fn:
            self.post_fn(result)
        if self.result_dialog_cls:
            self.result_dialog_cls(self.parent, result)


class GaokaoApp(ctk.CTk):
    """高考志愿填报助手主窗口。

    基于 customtkinter 构建的多Tab界面，包含考生画像、冲稳保方案、
    手选志愿、院校详情、院校对比、选科分析、专业推荐、院校查询、
    数据管理、政策指南等面板。
    """

    def __init__(self, engine: GaokaoEngine, builtin_data: dict):
        super().__init__()
        self.engine = engine
        self.builtin_data = builtin_data
        self.current_plan: Optional[dict] = None


        self.title(f"{__app_name__} v{__version__}")
        self.geometry(T.WINDOW_MAIN_SIZE)
        w, h = T.WINDOW_MAIN_MIN.split("x")
        self.minsize(int(w), int(h))

        ctk.set_appearance_mode("System")
        ctk.set_default_color_theme("blue")

        self._init_crawler_tasks()
        self._build_ui()

    # ────────────── 爬虫任务初始化（替代冗余的 8×7 方法模式）──────────────

    def _init_crawler_tasks(self):
        def _with_data_status(result, updater):
            if result and not result.get('canceled'):
                result['data_status'] = updater.get_data_status()
            return result

        def _post_full_update(result):
            if hasattr(self, 'user_data_label'):
                total_user = count_user_records(self.engine.user_data.get("admission", {}))
                self.user_data_label.configure(text=f"用户导入数据: {total_user} 条")

        self._crawlers = {
            'update': _CrawlerTask(self, "联网数据更新",
                lambda u: u.run_full_update(),
                UpdateResultDialog, _post_full_update),
            'supplement': _CrawlerTask(self, "自动数据补全",
                lambda u: u.run_auto_supplement(max_rounds=0, max_per_round=8),
                UpdateResultDialog),
            'national': _CrawlerTask(self, "全国省份录取数据爬取",
                lambda u: u.fetch_all_provinces(years=[2024, 2023]),
                UpdateResultDialog),
            'chsi': _CrawlerTask(self, "学信网数据爬取",
                lambda u: u.fetch_chsi_full(
                    username=self._chsi_username_var.get() if hasattr(self, '_chsi_username_var') else '',
                    password=self._chsi_password_var.get() if hasattr(self, '_chsi_password_var') else ''),
                UpdateResultDialog),
            'gk100': _CrawlerTask(self, "GK100全国数据补全",
                lambda u: _with_data_status(u.fetch_gk100_national(), u),
                Gk100ResultDialog),
            'eol': _CrawlerTask(self, "EOL全国专业分数线",
                lambda u: _with_data_status(u.fetch_eol_national(), u),
                EolResultDialog),
            'eol_special': _CrawlerTask(self, "EOL专业分数线爬取",
                lambda u: _with_data_status(u.fetch_eol_special_national(), u),
                EolSpecialResultDialog),
            'kzy': _CrawlerTask(self, "KZHIYUAN数据补充",
                lambda u: _with_data_status(u.fetch_kzhiyuan_supplement(), u),
                KzyResultDialog),
            'kzy_national': _CrawlerTask(self, "KZHIYUAN全国省份爬取",
                lambda u: _with_data_status(u.fetch_all_provinces_kzy(), u),
                KzyNationalResultDialog),
        }

    # ────────────── 主框架 ──────────────

    def _build_ui(self):
        header = ctk.CTkFrame(self, height=50, corner_radius=T.RADIUS_NONE)
        header.pack(fill="x", padx=0, pady=0)
        header.pack_propagate(False)

        ctk.CTkLabel(header, text=f"{__app_name__} v{__version__}",
                      font=ctk.CTkFont(size=T.FONT_SIZE_HERO, weight="bold")).pack(side="left", padx=T.SPACE_XXL, pady=T.SPACE_LG)
        ctk.CTkLabel(header, text="位次法 · IQR自适应阈值 · 2991所院校库 · 线差分析 · 风险校验",
                      font=ctk.CTkFont(size=T.FONT_SIZE_BODY), text_color=T.COLOR_TEXT_TERTIARY).pack(side="left", padx=T.SPACE_LG, pady=T.SPACE_LG)

        main_frame = ctk.CTkFrame(self, corner_radius=T.RADIUS_NONE)
        main_frame.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_MD)

        self.tabview = ctk.CTkTabview(main_frame, corner_radius=T.RADIUS_LG)
        self.tabview.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        self.profile_tab = self.tabview.add("考生画像")
        self._build_profile_panel(self.profile_tab)

        self.plan_tab = self.tabview.add("冲稳保方案")
        self._build_plan_panel(self.plan_tab)

        self.volunteer_tab = self.tabview.add("手选志愿")
        self._build_volunteer_panel(self.volunteer_tab)

        self.detail_tab = self.tabview.add("院校详情")
        self.detail_text = ctk.CTkTextbox(self.detail_tab, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.detail_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        self.compare_tab = self.tabview.add("院校对比")
        self._build_school_compare(self.compare_tab)

        self.subject_tab = self.tabview.add("选科分析")
        self.subject_text = ctk.CTkTextbox(self.subject_tab, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.subject_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        self.zxf_tab = self.tabview.add("专业推荐")
        self._build_zxf_recommend(self.zxf_tab)


        self.search_tab = self.tabview.add("院校查询")
        self._build_school_search(self.search_tab)

        self.data_tab = self.tabview.add("数据管理")
        self._build_data_management(self.data_tab)

        self.policy_tab = self.tabview.add("政策指南")
        self._build_policy_guide(self.policy_tab)

        self._show_welcome()


    def _toggle_region_panel(self):
        self._region_collapsed = not self._region_collapsed
        if self._region_collapsed:
            self._region_container.pack_forget()
            self._region_toggle_btn.configure(text="▶ 地域偏好（点击展开）")
        else:
            self._region_container.pack(fill="x", padx=T.SPACE_MD, after=self._region_toggle_btn)
            self._region_toggle_btn.configure(text="▼ 地域偏好（点击折叠）")

    def _toggle_major_panel(self):
        self._major_collapsed = not self._major_collapsed
        if self._major_collapsed:
            self._major_container.pack_forget()
            self._major_toggle_btn.configure(text="▶ 专业偏好（点击展开）")
        else:
            self._major_container.pack(fill="x", padx=T.SPACE_MD, after=self._major_toggle_btn)
            self._major_toggle_btn.configure(text="▼ 专业偏好（点击折叠）")

    def _apply_region_mode_visibility(self, value):
        """仅根据地域偏好模式切换省份/城市圈面板的显隐。

        抽离自 _on_region_mode_change，便于在初始化阶段（面板已创建后）
        安全调用，不触发额外的院校池刷新。两个面板的引用若尚未存在则跳过。
        """
        province_panel = getattr(self, "province_panel", None)
        city_panel = getattr(self, "_city_panel", None)
        if province_panel is None or city_panel is None:
            return
        if value == "城市圈":
            province_panel.pack_forget()
            city_panel.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_SM, T.SPACE_XS))
        else:
            city_panel.pack_forget()
            province_panel.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_SM, T.SPACE_XS))

    def _on_region_mode_change(self, value):
        self._apply_region_mode_visibility(value)
        self._schedule_profile_pool_refresh()


    def _build_action_buttons(self, parent):
        ctk.CTkButton(parent, text="生成我的冲稳保方案", font=ctk.CTkFont(size=T.FONT_SIZE_H2, weight="bold"),
                       height=44, fg_color=T.COLOR_TIER_WEN, hover_color=T.COLOR_SUCCESS_DARK,
                       command=self._on_generate).pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))
        ctk.CTkButton(parent, text="查询选科-专业对照", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=32, fg_color=T.COLOR_FOLD_BTN, hover_color=T.COLOR_FOLD_BTN_HOVER,
                       command=self._on_subject_query).pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_SM))

        self.status_label = ctk.CTkLabel(parent, text="就绪",
                                           font=ctk.CTkFont(size=T.FONT_SIZE_XS), text_color=T.COLOR_TEXT_TERTIARY)
        self.status_label.pack(side="bottom", fill="x", padx=T.SPACE_XL, pady=T.SPACE_MD)

    @staticmethod
    def _add_label(parent, text, font_size=T.FONT_SIZE_H3):
        ctk.CTkLabel(parent, text=text, font=ctk.CTkFont(size=font_size, weight="bold"),
                      anchor="w").pack(fill="x", padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_XS))

    # ────────────── 考生画像面板 ──────────────

    def _build_profile_panel(self, parent):
        profile_frame = ctk.CTkFrame(parent)
        profile_frame.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)

        left_scroll = ctk.CTkScrollableFrame(profile_frame, corner_radius=T.RADIUS_NONE)
        left_scroll.pack(fill="both", expand=True, padx=0, pady=0)

        ctk.CTkLabel(left_scroll, text="考生画像",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_MD))

        # === 第一行：省份 + 年份 + 分数/位次 ===
        row1 = ctk.CTkFrame(left_scroll, fg_color="transparent")
        row1.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        # 省份
        col_prov = ctk.CTkFrame(row1, fg_color="transparent")
        col_prov.pack(side="left", fill="y", padx=(0, T.SPACE_LG))
        ctk.CTkLabel(col_prov, text="考生所在省份", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        provinces = sorted(self.builtin_data.get("provinces", {}).keys())
        default_prov = "黑龙江" if "黑龙江" in provinces else (provinces[0] if provinces else "")
        self.province_var = ctk.StringVar(value=default_prov)
        self.province_menu = ctk.CTkOptionMenu(col_prov, variable=self.province_var,
                                                 values=provinces, command=self._on_province_change,
                                                 width=120)
        self.province_menu.pack(anchor="w", pady=(T.SPACE_XS, 0))

        # 年份
        col_year = ctk.CTkFrame(row1, fg_color="transparent")
        col_year.pack(side="left", fill="y", padx=(0, T.SPACE_LG))
        ctk.CTkLabel(col_year, text="当前年份", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        self.current_year_var = ctk.StringVar(value=DEFAULT_YEAR)
        ctk.CTkOptionMenu(col_year, variable=self.current_year_var,
                           values=["2026", "2025", "2024", "2023", "2022", "2021", "2020"],
                           width=100).pack(anchor="w", pady=(T.SPACE_XS, 0))

        # 分数 + 位次
        col_score = ctk.CTkFrame(row1, fg_color="transparent")
        col_score.pack(side="left", fill="y", expand=True)
        ctk.CTkLabel(col_score, text="高考分数（含加分） / 位次",
                     font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        score_inner = ctk.CTkFrame(col_score, fg_color="transparent")
        score_inner.pack(anchor="w", pady=(T.SPACE_XS, 0))
        self.score_var = ctk.StringVar(value="")
        ctk.CTkEntry(score_inner, textvariable=self.score_var, width=90,
                      placeholder_text=f"0-{SCORE_MAX}").pack(side="left", padx=(0, T.SPACE_SM))
        ctk.CTkLabel(score_inner, text="→",
                     font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left", padx=(0, T.SPACE_SM))
        self.rank_var = ctk.StringVar(value="")
        self.rank_entry = ctk.CTkEntry(score_inner, textvariable=self.rank_var, width=120,
                                        placeholder_text="自动补全/可手动输入")
        self.rank_entry.pack(side="left")
        self.score_var.trace_add("write", self._on_score_change)

        self._eq_score_label = ctk.CTkLabel(col_score, text="",
                                              font=ctk.CTkFont(size=T.FONT_SIZE_XS),
                                              text_color=("#1a73e8", "#4fc3f7"))
        self._eq_score_label.pack(anchor="w", pady=(T.SPACE_XXS, 0))

        # === 第二行：科类 + 选科 + 对比年份 ===
        row2 = ctk.CTkFrame(left_scroll, fg_color="transparent")
        row2.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        col_cat = ctk.CTkFrame(row2, fg_color="transparent")
        col_cat.pack(side="left", fill="y", padx=(0, T.SPACE_LG))
        ctk.CTkLabel(col_cat, text="科类", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        self.category_var = ctk.StringVar(value="物理类")
        self.category_var.trace_add("write", self._on_category_change)
        ctk.CTkOptionMenu(col_cat, variable=self.category_var,
                           values=DEFAULT_CATEGORIES, width=110).pack(anchor="w", pady=(T.SPACE_XS, 0))

        col_subj = ctk.CTkFrame(row2, fg_color="transparent")
        col_subj.pack(side="left", fill="y", padx=(0, T.SPACE_LG))
        ctk.CTkLabel(col_subj, text="选科组合", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        subj_inner = ctk.CTkFrame(col_subj, fg_color="transparent")
        subj_inner.pack(anchor="w", pady=(T.SPACE_XS, 0))
        self.subject_vars: dict[str, ctk.BooleanVar] = {}
        for subj in SUBJECT_LIST:
            var = ctk.BooleanVar(value=(subj in DEFAULT_312_PHYSICS))
            self.subject_vars[subj] = var
            ctk.CTkCheckBox(subj_inner, text=subj, variable=var,
                             font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), width=60).pack(side="left", padx=(0, T.SPACE_XS))

        col_compare = ctk.CTkFrame(row2, fg_color="transparent")
        col_compare.pack(side="left", fill="y")
        ctk.CTkLabel(col_compare, text="对比年份", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        compare_inner = ctk.CTkFrame(col_compare, fg_color="transparent")
        compare_inner.pack(anchor="w", pady=(T.SPACE_XS, 0))
        self.compare_years_vars: dict[str, ctk.BooleanVar] = {}
        for y in ["2026", "2025", "2024", "2023", "2022", "2021", "2020"]:
            var = ctk.BooleanVar(value=(y == "2025"))
            self.compare_years_vars[y] = var
            ctk.CTkCheckBox(compare_inner, text=y, variable=var, width=50,
                             font=ctk.CTkFont(size=T.FONT_SIZE_XS)).pack(side="left", padx=(0, T.SPACE_XXS))

        # === 第三行：上浮/下探 + 冲稳保比例 + 民办 ===
        row3 = ctk.CTkFrame(left_scroll, fg_color="transparent")
        row3.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        col_range = ctk.CTkFrame(row3, fg_color="transparent")
        col_range.pack(side="left", fill="y", padx=(0, T.SPACE_LG))
        ctk.CTkLabel(col_range, text="上浮/下探", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        range_inner = ctk.CTkFrame(col_range, fg_color="transparent")
        range_inner.pack(anchor="w", pady=(T.SPACE_XS, 0))
        ctk.CTkLabel(range_inner, text="↑", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.upper_var = ctk.StringVar(value=str(DEFAULT_UPPER_OFFSET))
        ctk.CTkEntry(range_inner, textvariable=self.upper_var, width=50,
                      font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(range_inner, text="↓", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left", padx=(T.SPACE_SM, 0))
        self.lower_var = ctk.StringVar(value=str(DEFAULT_LOWER_OFFSET))
        ctk.CTkEntry(range_inner, textvariable=self.lower_var, width=50,
                      font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=T.SPACE_XS)

        col_ratio = ctk.CTkFrame(row3, fg_color="transparent")
        col_ratio.pack(side="left", fill="y", padx=(0, T.SPACE_LG))
        ctk.CTkLabel(col_ratio, text="冲稳保比例", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL, weight="bold")).pack(anchor="w")
        self.ratio_var = ctk.StringVar(value=DEFAULT_RATIO)
        ctk.CTkOptionMenu(col_ratio, variable=self.ratio_var,
                           values=RATIO_OPTIONS, width=110).pack(anchor="w", pady=(T.SPACE_XS, 0))

        col_private = ctk.CTkFrame(row3, fg_color="transparent")
        col_private.pack(side="left", fill="y")
        self.include_private_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(col_private, text="包含民办院校", variable=self.include_private_var,
                         font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(anchor="w", pady=(T.SPACE_MD, 0))

        # === 分隔线 ===
        ctk.CTkFrame(left_scroll, height=2).pack(fill="x", padx=T.SPACE_LG, pady=T.SPACE_MD)

        # === 第四行：地域偏好 + 专业偏好 并列 ===
        pref_row = ctk.CTkFrame(left_scroll, fg_color="transparent")
        pref_row.pack(fill="both", expand=True, padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        # 地域偏好（左半）
        col_region = ctk.CTkFrame(pref_row, fg_color="transparent")
        col_region.pack(side="left", fill="both", expand=True, padx=(0, T.SPACE_MD))
        ctk.CTkLabel(col_region, text="地域偏好", font=ctk.CTkFont(size=T.FONT_SIZE_H3, weight="bold")).pack(anchor="w", pady=(0, T.SPACE_XS))
        region_mode_frame = ctk.CTkFrame(col_region, fg_color="transparent")
        region_mode_frame.pack(fill="x", pady=(0, T.SPACE_XS))
        ctk.CTkLabel(region_mode_frame, text="模式:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.region_mode_var = ctk.StringVar(value="省份")
        ctk.CTkSegmentedButton(region_mode_frame, variable=self.region_mode_var,
                                values=["省份", "城市圈"],
                                command=self._on_region_mode_change,
                                font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left", padx=T.SPACE_MD)

        saved_prefs = self._load_user_preferences()
        saved_provinces = saved_prefs.get("provinces", [])
        self.province_panel = MultiSelectPanel(
            col_region,
            title="",
            categorized_items=PROVINCES_BY_TYPE,
            default_selected=saved_provinces,
            search_placeholder="省份检索...",
            show_select_all=True,
            bottom_hint="勾选省份仅显示该地区院校",
            on_change=self._schedule_profile_pool_refresh
        )
        self.province_panel.pack(fill="both", expand=True, pady=(T.SPACE_XS, 0))

        saved_cities = saved_prefs.get("cities", [])
        self._city_panel = MultiSelectPanel(
            col_region,
            title="",
            categorized_items=REGION_CITY_GROUPS,
            default_selected=saved_cities if saved_cities else [],
            search_placeholder="城市检索...",
            show_select_all=True,
            bottom_hint="勾选城市圈仅显示该地区院校",
            on_change=self._schedule_profile_pool_refresh
        )
        # 面板均已创建，按当前 region_mode（可能为加载的用户偏好）统一初始化可见性。
        # 不再依赖 _load_user_preferences 提前调用 _on_region_mode_change（那时面板未建），
        # 这里集中处理两种模式的初始显隐，确保与 SegmentedButton 回调行为一致。
        self._apply_region_mode_visibility(self.region_mode_var.get())

        # 专业偏好（右半）
        col_major = ctk.CTkFrame(pref_row, fg_color="transparent")
        col_major.pack(side="right", fill="both", expand=True, padx=(T.SPACE_MD, 0))
        ctk.CTkLabel(col_major, text="专业偏好", font=ctk.CTkFont(size=T.FONT_SIZE_H3, weight="bold")).pack(anchor="w", pady=(0, T.SPACE_XS))

        all_majors = [m["name"] for m in ZXF_RECOMMEND]
        for cat_majors in MAJOR_CATEGORIES.values():
            for m in cat_majors:
                if m not in all_majors:
                    all_majors.append(m)
        saved_majors = saved_prefs.get("majors", all_majors)
        self.major_panel = MultiSelectPanel(
            col_major,
            title="",
            categorized_items=MAJOR_CATEGORIES,
            default_selected=saved_majors,
            search_placeholder="搜索专业名/别名...",
            show_select_all=True,
            bottom_hint="勾选专业仅显示含该专业的院校",
            on_change=self._schedule_profile_pool_refresh
        )
        self.major_panel.pack(fill="both", expand=True, pady=(T.SPACE_XS, 0))

        # === 院校池结果提示（筛选随画像输入自动更新，无需按钮） ===
        ctk.CTkFrame(left_scroll, height=2).pack(fill="x", padx=T.SPACE_LG, pady=T.SPACE_MD)
        self._profile_pool_info = ctk.CTkLabel(left_scroll, text="", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
                                                 text_color=T.COLOR_TEXT_TERTIARY)
        self._profile_pool_info.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_SM))

        # === 画像输入变更 → 自动刷新院校池（替代原"筛选院校池"按钮） ===
        for _var in (self.current_year_var, self.upper_var, self.lower_var, self.include_private_var):
            _var.trace_add("write", lambda *_: self._schedule_profile_pool_refresh())
        for _cv in self.compare_years_vars.values():
            _cv.trace_add("write", lambda *_: (self._schedule_profile_pool_refresh(), self._refresh_eq_score_label()))

        # === 操作按钮 ===
        self._build_action_buttons(left_scroll)

    # ────────────── 冲稳保方案面板 ──────────────

    def _build_plan_panel(self, parent):
        plan_frame = ctk.CTkFrame(parent)
        plan_frame.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)

        plan_header = ctk.CTkFrame(plan_frame, fg_color="transparent")
        plan_header.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_XS))
        ctk.CTkLabel(plan_header, text="冲稳保方案", font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")).pack(side="left")
        self._plan_count_label = ctk.CTkLabel(plan_header, text="", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
                                                text_color=T.COLOR_TEXT_TERTIARY)
        self._plan_count_label.pack(side="left", padx=T.SPACE_SM)

        # 方案显示区域
        self.plan_text = ctk.CTkTextbox(plan_frame, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.plan_text.pack(fill="both", expand=True, padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        # 导出区域
        export_frame = ctk.CTkFrame(plan_frame, fg_color="transparent")
        export_frame.pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_MD)
        self.export_detail_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(export_frame, text="导出含院校详情", variable=self.export_detail_var,
                         font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkButton(export_frame, text="导出志愿表(Word)", font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold"),
                       height=36, fg_color=T.COLOR_SUCCESS, hover_color=T.COLOR_SUCCESS_DARK,
                       command=self._on_export_word).pack(side="left", padx=T.SPACE_LG)

    # ────────────── 志愿面板 ──────────────

    def _build_volunteer_panel(self, parent):
        self.volunteer_items: list[dict] = []
        self.pool_entries: list[dict] = []

        top_frame = ctk.CTkFrame(parent)
        top_frame.pack(fill="x", padx=T.SPACE_LG, pady=(T.SPACE_LG, T.SPACE_MD))
        ctk.CTkLabel(top_frame, text="手选志愿", font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkButton(top_frame, text="添加勾选院校", width=100, height=28,
                       command=self._on_add_pool_to_volunteer).pack(side="left", padx=T.SPACE_LG)
        ctk.CTkButton(top_frame, text="清空志愿", width=80, height=28,
                       fg_color=T.COLOR_DANGER, hover_color=T.COLOR_DANGER_DARK,
                       command=self._on_clear_volunteer).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkButton(top_frame, text="导出志愿", width=80, height=28,
                       fg_color=T.COLOR_PRIMARY, hover_color=T.COLOR_PRIMARY_DARK,
                       command=self._on_export_volunteer).pack(side="left", padx=T.SPACE_MD)

        filter_frame = ctk.CTkFrame(parent)
        filter_frame.pack(fill="x", padx=T.SPACE_LG, pady=(0, T.SPACE_MD))
        ctk.CTkLabel(filter_frame, text="考生分数:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_score_var = ctk.StringVar(value="")
        ctk.CTkEntry(filter_frame, textvariable=self._pool_score_var, width=60,
                      font=ctk.CTkFont(size=T.FONT_SIZE_BODY), placeholder_text="输入分数").pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(filter_frame, text="科类:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_category_var = ctk.StringVar(value="物理类")
        ctk.CTkOptionMenu(filter_frame, variable=self._pool_category_var,
                           values=["物理类", "历史类"], width=80,
                           font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(filter_frame, text="上浮:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_upper_var = ctk.StringVar(value=str(DEFAULT_UPPER_OFFSET))
        ctk.CTkEntry(filter_frame, textvariable=self._pool_upper_var, width=40,
                      font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(filter_frame, text="下探:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_lower_var = ctk.StringVar(value=str(DEFAULT_LOWER_OFFSET))
        ctk.CTkEntry(filter_frame, textvariable=self._pool_lower_var, width=40,
                      font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkButton(filter_frame, text="🔍 筛选院校池", width=100, height=28,
                       fg_color=T.COLOR_SUCCESS, hover_color=T.COLOR_SUCCESS_DARK,
                       command=self._on_filter_pool_by_score).pack(side="left", padx=T.SPACE_LG)
        self._pool_count_label = ctk.CTkLabel(filter_frame, text="", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
                                                text_color=T.COLOR_TEXT_TERTIARY)
        self._pool_count_label.pack(side="left", padx=T.SPACE_MD)

        content = ctk.CTkFrame(parent)
        content.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        pool_frame = ctk.CTkFrame(content)
        pool_frame.pack(side="left", fill="both", expand=True, padx=(0, T.SPACE_SM))
        pool_header = ctk.CTkFrame(pool_frame, fg_color="transparent")
        pool_header.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_XS))
        ctk.CTkLabel(pool_header, text="院校池（点击行选中，再点添加）", font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")).pack(side="left")
        self._pool_vol_count_label = ctk.CTkLabel(pool_header, text="", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
                                                    text_color=T.COLOR_TEXT_TERTIARY)
        self._pool_vol_count_label.pack(side="left", padx=T.SPACE_SM)
        ctk.CTkButton(pool_header, text="全选", width=50, height=24,
                       command=self._on_pool_select_all).pack(side="right", padx=T.SPACE_XS)
        ctk.CTkButton(pool_header, text="全不选", width=50, height=24,
                       command=self._on_pool_deselect_all).pack(side="right", padx=T.SPACE_XS)
        self.pool_text = ctk.CTkTextbox(pool_frame, font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), height=400)
        self.pool_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)
        self.pool_text._textbox.bind("<Button-1>", self._on_pool_click)
        self.pool_selected: set[int] = set()
        self.pool_line_map: dict[int, dict] = {}

        vol_frame = ctk.CTkFrame(content)
        vol_frame.pack(side="right", fill="both", expand=True, padx=(T.SPACE_SM, 0))
        ctk.CTkLabel(vol_frame, text="已选志愿", font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")).pack(side="left", pady=(T.SPACE_MD, T.SPACE_XS), padx=T.SPACE_MD)
        self._vol_count_label = ctk.CTkLabel(vol_frame, text="", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
                                               text_color=T.COLOR_TEXT_TERTIARY)
        self._vol_count_label.pack(side="left", pady=(T.SPACE_MD, T.SPACE_XS))
        vol_btn_frame = ctk.CTkFrame(vol_frame, fg_color="transparent")
        vol_btn_frame.pack(fill="x", padx=T.SPACE_MD)
        ctk.CTkButton(vol_btn_frame, text="删除选中", width=70, height=24,
                       command=self._on_delete_volunteer_selected).pack(side="right", padx=T.SPACE_XS)
        ctk.CTkButton(vol_btn_frame, text="清空全部", width=70, height=24,
                       command=self._on_clear_volunteer).pack(side="right", padx=T.SPACE_XS)
        self.volunteer_text = ctk.CTkTextbox(vol_frame, font=ctk.CTkFont(size=T.FONT_SIZE_BODY), height=400)
        self.volunteer_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)
        self.volunteer_text._textbox.bind("<Button-1>", self._on_volunteer_click)
        self.volunteer_selected: set[int] = set()

    def _fill_pool(self, plan: dict):
        self.pool_text.configure(state="normal")
        self.pool_text.delete("1.0", "end")
        self.pool_selected.clear()
        self.pool_line_map.clear()
        self.pool_entries = plan.get("rush", []) + plan.get("stable", []) + plan.get("safe", [])

        tier_groups = {"冲": [], "稳": [], "保": []}
        for entry in self.pool_entries:
            tier = entry.get("tier", "稳")
            if tier in tier_groups:
                tier_groups[tier].append(entry)

        tier_tags = {"冲": "tier_rush", "稳": "tier_stable", "保": "tier_safe"}
        tier_fg = TIER_COLORS
        self.pool_text._textbox.tag_config("tier_rush", foreground=tier_fg["冲"])
        self.pool_text._textbox.tag_config("tier_stable", foreground=tier_fg["稳"])
        self.pool_text._textbox.tag_config("tier_safe", foreground=tier_fg["保"])
        self.pool_text._textbox.tag_config("selected", background=SELECTED_BG_COLOR, foreground="white")
        self.pool_text._textbox.tag_config("header", foreground="#f0f0f0")

        line_num = 1
        for tier_name, entries in tier_groups.items():
            if not entries:
                continue
            tag = tier_tags[tier_name]
            self.pool_text.insert("end", f"【{tier_name}】{len(entries)}条\n", ("header", tag))
            line_num += 1
            for idx, entry in enumerate(entries):
                school = entry.get("school", "未知")
                major = entry.get("major", "")
                group = entry.get("group", "")
                diff_str = format_diff_str(entry)
                label = f"  {school}"
                if major:
                    label += f" · {major}"
                elif group:
                    label += f" · {group[:15]}"
                label += f" ({diff_str})\n"
                self.pool_text.insert("end", label, tag)
                self.pool_line_map[line_num] = entry
                line_num += 1

        self.pool_text.configure(state="disabled")
        self._pool_vol_count_label.configure(text=f"共{len(self.pool_entries)}所")

    def _on_pool_click(self, event):
        try:
            idx = self.pool_text._textbox.index(f"@{event.x},{event.y}").split(".")[0]
            line = int(idx)
        except (ValueError, TypeError):
            return
        if line not in self.pool_line_map:
            return
        entry = self.pool_line_map[line]
        if line in self.pool_selected:
            self.pool_selected.discard(line)
            if entry in self.volunteer_items:
                self.volunteer_items.remove(entry)
        else:
            self.pool_selected.add(line)
            if entry not in self.volunteer_items:
                self.volunteer_items.append(entry)
        self._refresh_pool_highlight()
        self._refresh_volunteer_display()

    def _refresh_pool_highlight(self):
        self.pool_text.configure(state="normal")
        self.pool_text._textbox.tag_remove("selected", "1.0", "end")
        for line in self.pool_selected:
            start = f"{line}.0"
            end = f"{line}.end"
            self.pool_text._textbox.tag_add("selected", start, end)
        self.pool_text.configure(state="disabled")

    def _on_pool_select_all(self):
        self.pool_selected = set(self.pool_line_map.keys())
        self._refresh_pool_highlight()

    def _on_pool_deselect_all(self):
        self.pool_selected.clear()
        self._refresh_pool_highlight()

    def _fill_pool_from_full_range(self, plan: dict):
        """用分数范围内的全部院校填充院校池（不受冲稳保方案40所截断限制）。"""
        province = plan.get("province", normalize_province(self.province_var.get()))
        category = plan.get("category", self.category_var.get())
        score_str = self.score_var.get().strip()
        if not score_str or not score_str.isdigit():
            self._fill_pool(plan)
            return
        score = int(score_str)

        try:
            upper = int(self.upper_var.get() or str(DEFAULT_UPPER_OFFSET))
        except ValueError:
            upper = DEFAULT_UPPER_OFFSET
        try:
            lower = int(self.lower_var.get() or str(DEFAULT_LOWER_OFFSET))
        except ValueError:
            lower = DEFAULT_LOWER_OFFSET

        compare_years = [y for y, var in self.compare_years_vars.items() if var.get()]
        include_private = self.include_private_var.get()
        preferences = self._build_preferences() if hasattr(self, '_build_preferences') else None

        all_entries = []
        seen_keys = set()

        for year in compare_years:
            eq_score = score
            if year != self.current_year_var.get():
                eq_scores = self.engine.get_equivalent_scores(
                    province, category, score, self.current_year_var.get(), [year])
                eq_score = eq_scores.get(year, score)

            result = self.engine.query_schools_by_score_range(
                province, eq_score, category,
                upper_offset=upper, lower_offset=lower,
                include_private=include_private, preferences=preferences,
            )
            if result.get("error"):
                continue
            for tier_name in ("rush", "stable", "safe"):
                for entry in result.get(tier_name, []):
                    key = f"{entry.get('school','')}|{entry.get('major','')}|{entry.get('group','')}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        entry["compare_year"] = year
                        entry["eq_score"] = eq_score
                        all_entries.append(entry)

        if not all_entries:
            self._fill_pool(plan)
            return

        full_plan = {
            "rush": [e for e in all_entries if e.get("tier") == "冲"],
            "stable": [e for e in all_entries if e.get("tier") == "稳"],
            "safe": [e for e in all_entries if e.get("tier") == "保"],
        }
        self._fill_pool(full_plan)

    def _on_filter_pool_by_score(self):
        score_str = self._pool_score_var.get().strip()
        if not score_str:
            self._pool_count_label.configure(text="请输入分数")
            return
        try:
            score = int(score_str)
        except ValueError:
            self._pool_count_label.configure(text="分数格式错误")
            return

        category = self._pool_category_var.get()
        province = normalize_province(self.province_var.get())

        try:
            upper = int(self._pool_upper_var.get() or str(DEFAULT_UPPER_OFFSET))
        except ValueError:
            upper = DEFAULT_UPPER_OFFSET
        try:
            lower = int(self._pool_lower_var.get() or str(DEFAULT_LOWER_OFFSET))
        except ValueError:
            lower = DEFAULT_LOWER_OFFSET

        include_private = self.include_private_var.get() if hasattr(self, 'include_private_var') else False
        prefs = self._build_preferences() if hasattr(self, '_build_preferences') else None

        result = self.engine.query_schools_by_score_range(
            params=ScoreRangeParams(
                province=province, score=score, category=category,
                upper_offset=upper, lower_offset=lower,
                include_private=include_private, preferences=prefs,
            )
        )

        if result.get("error"):
            self._pool_count_label.configure(text=result["error"])
            return

        plan = {
            "rush": result.get("rush", []),
            "stable": result.get("stable", []),
            "safe": result.get("safe", []),
        }
        self._fill_pool(plan)

        total = result.get("total_in_range", 0)
        rush_n = len(result.get("rush", []))
        stable_n = len(result.get("stable", []))
        safe_n = len(result.get("safe", []))
        self._pool_count_label.configure(
            text=f"共{total}所 (冲{rush_n}/稳{stable_n}/保{safe_n}) 范围:{score-lower}~{score+upper}")

    def _on_add_pool_to_volunteer(self):
        for line in self.pool_selected:
            entry = self.pool_line_map.get(line)
            if entry and entry not in self.volunteer_items:
                self.volunteer_items.append(entry)
        self._refresh_volunteer_display()

    def _on_clear_volunteer(self):
        self.volunteer_items.clear()
        self._refresh_volunteer_display()

    def _on_export_volunteer(self):
        if not self.volunteer_items:
            return
        text = "手选志愿列表\n" + "═" * 50 + "\n\n"
        for i, entry in enumerate(self.volunteer_items, 1):
            school = entry.get("school", "未知")
            tier = entry.get("tier", "")
            diff_str = format_diff_str(entry)
            prob = entry.get("probability", "")
            major = entry.get("major", "")
            group = entry.get("group", "")
            city = entry.get("city", "")
            text += f"{i:2d}. [{tier}] {school}（{diff_str}，{prob}）"
            if major:
                text += f" · {major}"
            elif group:
                text += f" · {group}"
            if city:
                text += f" · {city}"
            text += "\n"
        self.volunteer_text.delete("1.0", "end")
        self.volunteer_text.insert("1.0", text)

    def _refresh_volunteer_display(self):
        if not hasattr(self, 'volunteer_text') or not self.volunteer_text.winfo_exists():
            return
        self.volunteer_selected.clear()
        self.volunteer_text.delete("1.0", "end")
        count_text = f"{len(self.volunteer_items)}条" if self.volunteer_items else "0条"
        if hasattr(self, '_vol_count_label') and self._vol_count_label.winfo_exists():
            self._vol_count_label.configure(text=count_text)
        if not self.volunteer_items:
            self.volunteer_text.insert("1.0", "暂无志愿，请从院校池勾选添加")
            return
        self.volunteer_text._textbox.tag_config("vol_selected", background=VOL_SELECTED_BG_COLOR, foreground="white")
        text = f"已选 {len(self.volunteer_items)} 条志愿（点击行选中，再点删除选中）\n" + "─" * 40 + "\n\n"
        for i, entry in enumerate(self.volunteer_items, 1):
            school = entry.get("school", "未知")
            tier = entry.get("tier", "")
            diff_str = format_diff_str(entry)
            prob = entry.get("probability", "")
            major = entry.get("major", "")
            group = entry.get("group", "")
            city = entry.get("city", "")
            nature = entry.get("nature", "")
            text += f"{i:2d}. [{tier}] {school}（{diff_str}，{prob}）"
            if major:
                text += f" · {major}"
            elif group:
                text += f" · {group}"
            if city:
                text += f" · {city}"
            if nature:
                text += f" · {nature}"
            text += "\n"
        self.volunteer_text.insert("1.0", text)

    def _on_volunteer_click(self, event):
        try:
            idx = self.volunteer_text._textbox.index(f"@{event.x},{event.y}").split(".")[0]
            line = int(idx)
        except (ValueError, TypeError):
            return
        if not self.volunteer_items:
            return
        if line < 4 or line - 3 > len(self.volunteer_items):
            return
        item_idx = line - 4
        if item_idx < 0 or item_idx >= len(self.volunteer_items):
            return
        if item_idx in self.volunteer_selected:
            self.volunteer_selected.discard(item_idx)
        else:
            self.volunteer_selected.add(item_idx)
        self._refresh_volunteer_highlight()

    def _refresh_volunteer_highlight(self):
        self.volunteer_text._textbox.tag_remove("vol_selected", "1.0", "end")
        for item_idx in self.volunteer_selected:
            line = item_idx + 4
            start = f"{line}.0"
            end = f"{line}.end"
            self.volunteer_text._textbox.tag_add("vol_selected", start, end)

    def _on_delete_volunteer_selected(self):
        if not self.volunteer_selected:
            return
        for item_idx in sorted(self.volunteer_selected, reverse=True):
            if 0 <= item_idx < len(self.volunteer_items):
                self.volunteer_items.pop(item_idx)
        self.volunteer_selected.clear()
        self._refresh_volunteer_display()

    def _build_school_search(self, parent):
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_LG, pady=(T.SPACE_LG, T.SPACE_MD))
        ctk.CTkLabel(sf, text="院校查询", font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_MD))

        kw = ctk.CTkFrame(sf, fg_color="transparent")
        kw.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))
        ctk.CTkLabel(kw, text="院校名称:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left")
        self.school_keyword_var = ctk.StringVar()
        ctk.CTkEntry(kw, textvariable=self.school_keyword_var, width=200,
                      placeholder_text="输入院校名称关键词").pack(side="left", padx=T.SPACE_MD)

        ff = ctk.CTkFrame(sf, fg_color="transparent")
        ff.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        all_provinces = sorted(self.engine._province_index.keys())
        ctk.CTkLabel(ff, text="省份:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.school_prov_var = ctk.StringVar(value="全部")
        ctk.CTkOptionMenu(ff, variable=self.school_prov_var, values=["全部"] + all_provinces,
                           width=120).pack(side="left", padx=(T.SPACE_XS, T.SPACE_LG))

        ctk.CTkLabel(ff, text="性质:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.school_nature_var = ctk.StringVar(value="全部")
        ctk.CTkOptionMenu(ff, variable=self.school_nature_var, values=["全部", "公办", "民办"],
                           width=80).pack(side="left", padx=(T.SPACE_XS, T.SPACE_LG))

        ctk.CTkLabel(ff, text="层次:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.school_level_var = ctk.StringVar(value="全部")
        ctk.CTkOptionMenu(ff, variable=self.school_level_var, values=["全部", "普通本科", "专科"],
                           width=100).pack(side="left", padx=(T.SPACE_XS, T.SPACE_LG))

        tf = ctk.CTkFrame(sf, fg_color="transparent")
        tf.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_MD))
        self.school_985_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(tf, text="985", variable=self.school_985_var,
                         font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), width=60).pack(side="left", padx=T.SPACE_MD)
        self.school_211_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(tf, text="211", variable=self.school_211_var,
                         font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), width=60).pack(side="left", padx=T.SPACE_MD)
        self.school_dual_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(tf, text="双一流", variable=self.school_dual_var,
                         font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), width=70).pack(side="left", padx=T.SPACE_MD)

        ctk.CTkButton(sf, text="搜索院校", font=ctk.CTkFont(size=T.FONT_SIZE_H3),
                       command=self._on_school_search).pack(pady=(T.SPACE_MD, T.SPACE_LG))

        self.school_result_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.school_result_text.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=(0, T.SPACE_LG))

        stats = self.engine.get_school_stats()
        kzy_info = f"  掌上志愿码: {stats.get('has_kzy_code',0)} 所 | 掌上志愿排名: {stats.get('has_kzy_rank',0)} 所\n" if stats.get('has_kzy_code') else ""
        self.school_result_text.insert("1.0",
            f"院校数据库统计：\n  总计: {stats['total']} 所院校\n"
            f"  985: {stats['f985']} 所 | 211: {stats['f211']} 所 | 双一流: {stats['dual_class']} 所\n"
            f"  覆盖省份: {stats['provinces']} 个\n"
            f"{kzy_info}"
            f"\n使用上方筛选条件搜索院校。")

    def _build_data_management(self, parent):
        scroll = ctk.CTkFrame(parent)
        scroll.pack(fill="both", expand=True)

        self._data_info_frame = ctk.CTkFrame(scroll)
        self._data_info_frame.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)
        ctk.CTkLabel(self._data_info_frame, text="数据管理",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_MD))

        # 联网补全按钮组（8个按钮并排）
        btm_btns = ctk.CTkFrame(self._data_info_frame, fg_color="transparent")
        btm_btns.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_SM))
        for c in range(8):
            btm_btns.grid_columnconfigure(c, weight=1, uniform="btn")

        btns1 = [("联网更新", T.COLOR_PRIMARY, T.COLOR_PRIMARY_LIGHT, lambda: self._crawlers['update'].start()),
                 ("自动补全", T.COLOR_SUCCESS, T.COLOR_SUCCESS_DARK, lambda: self._crawlers['supplement'].start()),
                 ("全国爬取", T.COLOR_INFO, T.COLOR_INFO_DARK, lambda: self._crawlers['national'].start()),
                 ("GK100爬取", T.COLOR_WARNING, T.COLOR_WARNING_DARK, lambda: self._crawlers['gk100'].start()),
                 ("EOL全国", T.COLOR_INFO_DARK, T.COLOR_INFO, lambda: self._crawlers['eol'].start()),
                 ("EOL专业", T.COLOR_INFO_DARK, T.COLOR_INFO, lambda: self._crawlers['eol_special'].start()),
                 ("KZ补全", T.COLOR_PRIMARY_DARK, T.COLOR_PRIMARY, lambda: self._crawlers['kzy'].start()),
                 ("KZ全国", T.COLOR_PRIMARY_DARK, T.COLOR_PRIMARY, lambda: self._crawlers['kzy_national'].start())]
        for i, (text, fg, hv, cmd) in enumerate(btns1):
            ctk.CTkButton(btm_btns, text=text, font=ctk.CTkFont(size=13, weight="bold"),
                          height=28, fg_color=fg, hover_color=hv,
                          command=cmd).grid(row=0, column=i, padx=2, pady=1, sticky="ew")

        # 学信网行
        chsi_row = ctk.CTkFrame(self._data_info_frame, fg_color="transparent")
        chsi_row.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_SM))
        chsi_row.grid_columnconfigure((0,1,2,3), weight=1, uniform="chsi")
        ctk.CTkLabel(chsi_row, text="学信网", font=ctk.CTkFont(size=13, weight="bold")).grid(row=0, column=0, sticky="w")
        self._chsi_username_var = ctk.StringVar(value="")
        ctk.CTkEntry(chsi_row, textvariable=self._chsi_username_var, width=100,
                     placeholder_text="手机号", font=ctk.CTkFont(size=12)).grid(row=0, column=1, sticky="ew", padx=(2,2))
        self._chsi_password_var = ctk.StringVar(value="")
        ctk.CTkEntry(chsi_row, textvariable=self._chsi_password_var, width=80,
                     placeholder_text="密码", show="*", font=ctk.CTkFont(size=12)).grid(row=0, column=2, sticky="ew", padx=(0,2))
        ctk.CTkButton(chsi_row, text="学信网爬取", font=ctk.CTkFont(size=13, weight="bold"),
                       height=28, fg_color=T.COLOR_DANGER, hover_color=T.COLOR_DANGER_DARK,
                       command=lambda: self._crawlers['chsi'].start()).grid(row=0, column=3, sticky="ew")

        # 分隔线
        ctk.CTkFrame(self._data_info_frame, height=2).pack(fill="x", padx=T.SPACE_LG, pady=T.SPACE_SM)

        # 数据管理文字信息
        self._stats_labels: list[ctk.CTkLabel] = []
        self._render_data_stats()

        from .data_loader import USER_DATA_DIR
        total_user = count_user_records(self.engine.user_data.get("admission", {}))
        self.user_data_label = ctk.CTkLabel(self._data_info_frame, text=f"用户导入数据: {total_user} 条",
                                              font=ctk.CTkFont(size=T.FONT_SIZE_BODY), anchor="w")
        self.user_data_label.pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_XS)
        ctk.CTkLabel(self._data_info_frame, text=f"数据目录: {USER_DATA_DIR}",
                      font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY, anchor="w").pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_XS)
        ctk.CTkLabel(self._data_info_frame, text="支持格式: province_classified.json / multi_province/格式 JSON",
                      font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY, anchor="w").pack(fill="x", padx=T.SPACE_XL, pady=(T.SPACE_XS, T.SPACE_SM))

        # 数据导入说明
        guide = ctk.CTkTextbox(self._data_info_frame, height=150, font=ctk.CTkFont(size=T.FONT_SIZE_SMALL))
        guide.pack(fill="both", expand=True, padx=T.SPACE_XL, pady=(0, T.SPACE_LG))
        guide.insert("1.0",
            "数据导入说明：\n\n1. 从省考试院官网或阳光高考平台获取投档线数据\n"
            "2. 保存为 JSON 格式，放到数据目录中\n3. JSON 字段说明：\n"
            "   - name: 院校名称\n   - province: 省份（如\"黑龙江\"）\n"
            "   - local_type_name: 科类（如\"历史类\"/\"物理类\"）\n"
            "   - min: 最低录取分数\n   - min_section: 最低录取位次\n"
            "   - nature_name: 办学性质（\"公办\"/\"民办\"）\n"
            "   - f985: 985标识（1=是）\n   - f211: 211标识（1=是）\n"
            "   - city_name: 所在城市\n4. 也可使用左侧\"导入录取数据\"按钮选择文件")
        guide.configure(state="disabled")


    def _build_zxf_recommend(self, parent):
        """张雪峰专业推荐面板（v1.23 大幅扩充，多子Tab）"""
        self.zxf_tabview = ctk.CTkTabview(parent)
        self.zxf_tabview.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)

        # 子Tab1: 热门推荐
        self.zxf_hot_tab = self.zxf_tabview.add("热门推荐")
        self._build_zxf_hot(self.zxf_hot_tab)

        # 子Tab2: 天坑专业
        self.zxf_avoid_tab = self.zxf_tabview.add("避坑指南")
        self._build_zxf_avoid(self.zxf_avoid_tab)

        # 子Tab3: 行业缺口
        self.zxf_gap_tab = self.zxf_tabview.add("行业缺口")
        self._build_zxf_gap(self.zxf_gap_tab)

        # 子Tab4: 决策矩阵
        self.zxf_matrix_tab = self.zxf_tabview.add("决策矩阵")
        self._build_zxf_matrix(self.zxf_matrix_tab)

    def _build_zxf_hot(self, parent):
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))

        ctk.CTkLabel(sf, text="张雪峰专业推荐（按分类筛选）",
                      font=ctk.CTkFont(size=T.FONT_SIZE_H2, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_SM))

        ff = ctk.CTkFrame(sf, fg_color="transparent")
        ff.pack(fill="x", padx=T.SPACE_LG, pady=(0, T.SPACE_MD))
        ctk.CTkLabel(ff, text="科类:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.zxf_category_var = ctk.StringVar(value="全部")
        ctk.CTkOptionMenu(ff, variable=self.zxf_category_var,
                           values=["全部", "物理类", "理科", "历史类", "文科", "综合"],
                           width=100, command=self._refresh_zxf_hot).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkLabel(ff, text="分类:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left", padx=(T.SPACE_LG, 0))
        self.zxf_tier_var = ctk.StringVar(value="全部")
        ctk.CTkOptionMenu(ff, variable=self.zxf_tier_var,
                           values=["全部", "十大热门", "高就业率", "文科推荐", "高薪专业", "实用专业"],
                           width=120, command=self._refresh_zxf_hot).pack(side="left", padx=T.SPACE_MD)

        self.zxf_hot_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.zxf_hot_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))
        self._refresh_zxf_hot()

    def _refresh_zxf_hot(self, *_):
        category = self.zxf_category_var.get()
        tier_map = {"全部": "", "十大热门": "top10", "高就业率": "high_employment",
                    "文科推荐": "liberal_arts", "高薪专业": "high_salary", "实用专业": "practical"}
        tier = tier_map.get(self.zxf_tier_var.get(), "")
        cat_map = {"全部": "", "物理类": "物理类", "理科": "理科", "历史类": "历史类", "文科": "文科", "综合": "综合"}
        cat = cat_map.get(category, "")

        results = self.engine.query_zxf_recommend(category=cat, tier=tier)
        self.zxf_hot_text.delete("1.0", "end")
        if not results:
            self.zxf_hot_text.insert("1.0", "当前筛选条件暂无推荐\n")
            return

        text = "═" * 56 + "\n"
        text += f"  张雪峰专业推荐（共 {len(results)} 个）\n"
        text += "═" * 56 + "\n\n"

        for i, item in enumerate(results, 1):
            stars = "★" * item.get("stars", 0) + "☆" * (5 - item.get("stars", 0))
            text += f"【{i}】{item['name']}  {stars}\n"
            if item.get("salary") and item["salary"] != "-":
                text += f"    月均收入：{item['salary']}\n"
            if item.get("employment_rate") and item["employment_rate"] != "-":
                text += f"    就业率：{item['employment_rate']}\n"
            text += f"    推荐理由：{item.get('reason', '')}\n"
            if item.get("direction"):
                text += f"    就业方向：{item['direction']}\n"
            if item.get("top_schools"):
                text += f"    顶尖院校：{'、'.join(item['top_schools'][:5])}\n"
            if item.get("warning"):
                text += f"    ⚠ 注意事项：{item['warning']}\n"
            if item.get("tags"):
                text += f"    标签：{' | '.join(item['tags'])}\n"
            text += "\n"

        text += "═" * 56 + "\n"
        text += "数据来源：张雪峰历年讲座 + 2024-2025 就业蓝皮书\n"
        text += "仅供参考，专业选择请结合个人兴趣和实际情况\n"
        text += "═" * 56 + "\n"
        self.zxf_hot_text.insert("1.0", text)

    def _build_zxf_avoid(self, parent):
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))
        ctk.CTkLabel(sf, text="张雪峰劝退的 7 个天坑专业",
                      font=ctk.CTkFont(size=T.FONT_SIZE_H2, weight="bold"),
                      text_color=T.COLOR_DANGER_LIGHT).pack(pady=(T.SPACE_LG, T.SPACE_SM))
        ctk.CTkLabel(sf, text="填报时请慎重考虑，除非有特殊资源或强烈兴趣",
                      font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY).pack(pady=(0, T.SPACE_MD))

        self.zxf_avoid_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.zxf_avoid_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

        avoid_list = self.engine.query_zxf_avoid()
        text = "═" * 56 + "\n"
        text += "  张雪峰劝退专业清单（避坑指南）\n"
        text += "═" * 56 + "\n\n"
        for i, item in enumerate(avoid_list, 1):
            text += f"【{i}】❌ {item['name']}\n"
            text += f"    劝退原因：{item['reason']}\n"
            text += f"    就业现实：{item['reality']}\n"
            text += f"    报考建议：{item['suggestion']}\n\n"
        text += "═" * 56 + "\n"
        text += "提示：专业冷热是动态的，结合自身情况最重要\n"
        text += "═" * 56 + "\n"
        self.zxf_avoid_text.insert("1.0", text)

    def _build_zxf_gap(self, parent):
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))
        ctk.CTkLabel(sf, text="行业人才缺口预测（2025-2030）",
                      font=ctk.CTkFont(size=T.FONT_SIZE_H2, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_SM))
        ctk.CTkLabel(sf, text="选择朝阳行业，职业发展更有前景",
                      font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY).pack(pady=(0, T.SPACE_MD))

        self.zxf_gap_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.zxf_gap_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

        gap_list = self.engine.query_industry_gap()
        text = "═" * 56 + "\n"
        text += "  未来 5 年人才缺口最大的行业\n"
        text += "═" * 56 + "\n\n"
        for i, item in enumerate(gap_list, 1):
            text += f"【{i}】🚀 {item['industry']}\n"
            text += f"    人才缺口：{item['gap']}\n"
            text += f"    预测周期：{item['period']}\n"
            text += f"    说明：{item['note']}\n\n"
        text += "═" * 56 + "\n"
        text += "对口专业参考：\n"
        text += "  人工智能 → 计算机、人工智能、软件工程\n"
        text += "  新能源汽车 → 车辆工程、电气工程、机械\n"
        text += "  芯片半导体 → 微电子、电子信息、集成电路\n"
        text += "  电力能源 → 电气工程、能源与动力工程\n"
        text += "  医疗器械 → 生物医学工程、机械、电子\n"
        text += "═" * 56 + "\n"
        self.zxf_gap_text.insert("1.0", text)

    def _build_zxf_matrix(self, parent):
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))
        ctk.CTkLabel(sf, text="选专业决策矩阵（按分数段推荐）",
                      font=ctk.CTkFont(size=T.FONT_SIZE_H2, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_SM))
        ctk.CTkLabel(sf, text="根据你的分数快速定位推荐方向",
                      font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY).pack(pady=(0, T.SPACE_MD))

        self.zxf_matrix_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.zxf_matrix_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

        matrix = self.engine.query_decision_matrix()
        text = "═" * 56 + "\n"
        text += "  分数段 → 专业方向 → 院校层次\n"
        text += "═" * 56 + "\n\n"
        for item in matrix:
            text += f"📊 {item['level']}\n"
            text += f"   推荐专业：{item['majors']}\n"
            text += f"   院校层次：{item['schools']}\n"
            text += f"   报考建议：{item['tips']}\n\n"
        text += "═" * 56 + "\n"
        text += "选专业决策五步法：\n"
        text += "  1. 评估个人条件（分数/选科/家庭/身体）\n"
        text += "  2. 明确职业偏好（稳定/高薪/创业/自由）\n"
        text += "  3. 参考热门推荐，避开天坑专业\n"
        text += "  4. 查询院校数据和专业实力\n"
        text += "  5. 制定冲稳保志愿方案\n"
        text += "═" * 56 + "\n"
        self.zxf_matrix_text.insert("1.0", text)


    # ────────────── 政策指南面板 ──────────────

    def _build_policy_guide(self, parent):
        """政策与指南面板（多子Tab）"""
        self.policy_tabview = ctk.CTkTabview(parent)
        self.policy_tabview.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)

        self.policy_admission_tab = self.policy_tabview.add("招生政策")
        self._build_policy_admission(self.policy_admission_tab)

        self.policy_volunteer_tab = self.policy_tabview.add("志愿填报")
        self._build_policy_volunteer(self.policy_volunteer_tab)

        self.policy_university_tab = self.policy_tabview.add("院校分析")
        self._build_policy_university(self.policy_university_tab)

        self.policy_exam_tab = self.policy_tabview.add("备考心理")
        self._build_policy_exam(self.policy_exam_tab)

        self.policy_authority_tab = self.policy_tabview.add("考试院官网")
        self._build_policy_authority(self.policy_authority_tab)

        self.policy_compliance_tab = self.policy_tabview.add("合规与流程")
        self._build_policy_compliance(self.policy_compliance_tab)

        self.policy_consult_tab = self.policy_tabview.add("咨询规范")
        self._build_policy_consult(self.policy_consult_tab)

    def _build_policy_admission(self, parent):
        self.policy_admission_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.policy_admission_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_admission_policies()
        text = "═" * 60 + "\n"
        text += "  高考招生政策大全\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 一、专项计划 ━━━\n\n"
        for p in data.get("special_programs", []):
            text += f"★ {p['name']}\n"
            text += f"  报考条件：{'；'.join(p['conditions'])}\n"
            text += f"  招生院校：{'、'.join(p['schools'])}\n"
            text += f"  录取政策：{p['policy']}\n"
            text += f"  申报流程：{p['process']}\n\n"

        text += "━━━ 二、特殊类型招生 ━━━\n\n"
        for s in data.get("special_admission", []):
            text += f"★ {s['name']}\n"
            if s.get("schools"):
                text += f"  招生院校：{s['schools']}\n"
            if s.get("majors"):
                text += f"  招生专业：{s['majors']}\n"
            if s.get("model"):
                text += f"  录取模式：{s['model']}\n"
            if s.get("process"):
                text += f"  选拔流程：{s['process']}\n"
            if s.get("features"):
                text += f"  培养特点：{'、'.join(s['features'])}\n"
            if s.get("fit_for"):
                text += f"  适合人群：{s['fit_for']}\n"
            if s.get("advantage"):
                text += f"  优势：{s['advantage']}\n"
            if s.get("culture_req"):
                text += f"  文化课要求：{s['culture_req']}\n"
            text += "\n"

        text += "━━━ 三、加分政策 ━━━\n\n"
        bp = data.get("bonus_points", {})
        text += "【全国性加分】\n"
        for b in bp.get("national", []):
            pt = str(b['points'])
            text += f"  • {b['name']}：+{pt}分（{b['scope']}）\n"
        text += "\n【加分使用原则】\n"
        for p in bp.get("principles", []):
            text += f"  • {p}\n"
        text += "\n"

        text += "━━━ 四、身体条件限制 ━━━\n\n"
        for pr in data.get("physical_requirements", []):
            text += f"  • {pr['item']}"
            if pr.get("requirement"):
                text += f"：{pr['requirement']}"
            if pr.get("majors"):
                text += f" —— 受限专业：{pr['majors']}"
            text += "\n"
        text += "\n"

        text += "━━━ 五、单科成绩要求 ━━━\n\n"
        for sr in data.get("subject_requirements", []):
            text += f"  • {sr['major']}：{sr['subject']} {sr['score']}\n"
        text += "\n"

        text += "═" * 60 + "\n"
        text += "⚠ 政策每年可能调整，以当年官方发布为准\n"
        text += "查询渠道：阳光高考平台 gaokao.chsi.com.cn\n"
        text += "═" * 60 + "\n"

        self.policy_admission_text.insert("1.0", text)

    def _build_policy_volunteer(self, parent):
        self.policy_volunteer_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.policy_volunteer_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_volunteer_policies()
        text = "═" * 60 + "\n"
        text += "  志愿填报政策指南\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 一、平行志愿四大原则 ━━━\n\n"
        for p in data.get("parallel_volunteer_principles", []):
            text += f"  ✓ {p}\n"
        text += "\n"

        text += "━━━ 二、三种志愿模式对比 ━━━\n\n"
        for m in data.get("volunteer_modes", []):
            text += f"  ▸ {m['mode']}\n"
            text += f"    院校数：{m['schools']}，专业数：{m['majors']}\n"
            text += f"    特点：{m['feature']}\n\n"

        text += "━━━ 三、录取批次详解 ━━━\n\n"
        for b in data.get("admission_batches", []):
            text += f"  ▸ {b['batch']}\n"
            text += f"    院校类型：{b['types']}\n"
            text += f"    填报建议：{b['tip']}\n\n"

        text += "━━━ 四、专业录取三大规则 ━━━\n\n"
        for r in data.get("major_admission_rules", []):
            text += f"  ▸ {r['rule']}：{r['desc']}\n"
            text += f"    风险：{r['risk']}\n\n"

        text += "━━━ 五、常见误区避坑 ━━━\n\n"
        for m in data.get("common_mistakes", []):
            text += f"  {m}\n"
        text += "\n"

        text += "═" * 60 + "\n"
        text += "本软件核心算法：位次法 + IQR自适应阈值 + 冲稳保分层\n"
        text += "═" * 60 + "\n"

        self.policy_volunteer_text.insert("1.0", text)

    def _build_policy_university(self, parent):
        self.policy_university_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.policy_university_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_university_analysis()
        text = "═" * 60 + "\n"
        text += "  院校与专业深度分析\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 一、985 院校类型分析 ━━━\n\n"
        for t in data.get("985_types", []):
            text += f"★ {t['type']}\n"
            text += "  学科优势：\n"
            for a in t["advantages"]:
                text += f"    • {a}\n"
            text += f"  适合人群：{t['fit_for']}\n"
            text += f"  代表院校：{'、'.join(t['examples'])}\n\n"

        text += "━━━ 二、行业特色院校 ━━━\n\n"
        for s in data.get("industry_schools", []):
            text += f"★ {s['industry']}院校\n"
            for a in s["advantages"]:
                text += f"  • {a}\n"
            text += f"  代表院校：{'、'.join(s['examples'])}\n\n"

        text += "━━━ 三、热门专业深度解析 ━━━\n\n"
        for m in data.get("hot_majors_detail", []):
            text += f"★ {m['major']}\n"
            if m.get("courses"):
                text += "  课程体系：\n"
                for c in m["courses"]:
                    text += f"    • {c}\n"
            if m.get("core"):
                text += "  核心内容：\n"
                for c in m["core"]:
                    text += f"    • {c}\n"
            if m.get("careers"):
                text += "  就业方向：\n"
                for c in m["careers"]:
                    text += f"    • {c}\n"
            if m.get("diff_from_cs"):
                text += "  与计科区别：\n"
                for d in m["diff_from_cs"]:
                    text += f"    • {d}\n"
            if m.get("advantages"):
                text += "  专业优势：\n"
                for a in m["advantages"]:
                    text += f"    • {a}\n"
            if m.get("advice"):
                text += "  发展建议：\n"
                for a in m["advice"]:
                    text += f"    • {a}\n"
            text += "\n"

        text += "═" * 60 + "\n"
        text += "院校选择建议：城市 > 学校 > 专业（普遍规律）\n"
        text += "═" * 60 + "\n"

        self.policy_university_text.insert("1.0", text)

    def _build_policy_exam(self, parent):
        self.policy_exam_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.policy_exam_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_exam_prep_tips()
        text = "═" * 60 + "\n"
        text += "  高考备考与心理健康指南\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 一、考前一个月备考策略 ━━━\n\n"
        for s in data.get("last_month_strategy", []):
            text += f"  ✓ {s}\n"
        text += "\n"

        text += "━━━ 二、心理健康调节 ━━━\n\n"
        for m in data.get("mental_health", []):
            text += f"  💚 {m}\n"
        text += "\n"

        text += "━━━ 三、考试当天注意事项 ━━━\n\n"
        for t in data.get("exam_day_tips", []):
            text += f"  📌 {t}\n"
        text += "\n"

        text += "═" * 60 + "\n"
        text += "保持平常心，发挥正常水平就是胜利 💪\n"
        text += "═" * 60 + "\n"

        self.policy_exam_text.insert("1.0", text)

    def _build_policy_authority(self, parent):
        """全国31省教育考试院官网映射（来自 gaokao-zhiyuan-assistant）。"""
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))
        ctk.CTkLabel(sf, text="全国31省教育考试院官网映射",
                      font=ctk.CTkFont(size=T.FONT_SIZE_H2, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_SM))
        ctk.CTkLabel(sf, text="免责声明按用户所在省份动态渲染；志愿填报须以本省考试院当年公告为准",
                      font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY).pack(pady=(0, T.SPACE_MD))

        self.policy_authority_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.policy_authority_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

        authority = self.engine.get_province_exam_authority()
        text = "═" * 60 + "\n"
        text += "  全国31省（自治区/直辖市）教育考试院官网\n"
        text += "═" * 60 + "\n\n"
        text += f"{'省份':<6} {'官方机构名称':<28} {'官网URL'}\n"
        text += "-" * 60 + "\n"
        for prov, info in authority.items():
            text += f"{prov:<6} {info['name']:<26} {info['url']}\n"
        text += "\n" + "═" * 60 + "\n"
        text += "使用说明：\n"
        text += "  • 报告免责声明中的 {考试院全称}/{考试院URL} 按用户省份自动替换\n"
        text += "  • URL 偶有调整，使用前如可联网应做一次有效性校验\n"
        text += "  • 若链接失效：以搜索引擎检索到的最新官网为准，切勿编造 URL\n"
        text += "═" * 60 + "\n"
        self.policy_authority_text.insert("1.0", text)

    def _build_policy_compliance(self, parent):
        """合规与5阶段流程面板（来自 gaokao-zhiyuan-pro / gaokao-zhiyuan-assistant）。"""
        self.policy_compliance_tabview = ctk.CTkTabview(parent)
        self.policy_compliance_tabview.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        # 子Tab1: 5阶段闭环流程
        t1 = self.policy_compliance_tabview.add("5阶段流程")
        self._build_compliance_workflow(t1)

        # 子Tab2: 法务声明文案
        t2 = self.policy_compliance_tabview.add("法务声明")
        self._build_compliance_disclaimer(t2)

        # 子Tab3: 合规黑名单
        t3 = self.policy_compliance_tabview.add("合规黑名单")
        self._build_compliance_blacklist(t3)

        # 子Tab4: k值算法与数据规范
        t4 = self.policy_compliance_tabview.add("算法与数据规范")
        self._build_compliance_algo(t4)

    def _build_compliance_workflow(self, parent):
        self.workflow_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.workflow_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        stages = self.engine.get_five_stage_workflow()
        text = "═" * 60 + "\n"
        text += "  五阶段闭环引导流程（来自 gaokao-zhiyuan-pro v3.1.1）\n"
        text += "═" * 60 + "\n\n"
        for s in stages:
            text += f"━━━ 阶段{s['stage']}：{s['name']} ━━━\n"
            text += f"  目标：{s['desc']}\n"
            if s.get("fields_a"):
                text += f"  A卡字段：{' / '.join(s['fields_a'])}\n"
            if s.get("fields_b"):
                text += f"  B卡字段：{' / '.join(s['fields_b'])}\n"
            if s.get("t1_fields"):
                text += f"  T1字段：{' / '.join(s['t1_fields'])}\n"
            if s.get("t2_groups"):
                text += f"  T2分组：{' / '.join(s['t2_groups'])}\n"
            if s.get("analysis"):
                text += f"  三大穿透：{' / '.join(s['analysis'])}\n"
            if s.get("pipeline"):
                text += f"  推荐流水线：{' → '.join(s['pipeline'])}\n"
            if s.get("default_ratio"):
                text += f"  默认配比：{s['default_ratio']}\n"
            if s.get("candidate_min"):
                text += f"  候选下限：{s['candidate_min']}\n"
            if s.get("report_sections"):
                text += f"  报告章节：{' / '.join(s['report_sections'])}\n"
            if s.get("practical_columns"):
                text += f"  实操表列：{' / '.join(s['practical_columns'])}\n"
            text += f"  产出：{s['output']}\n\n"

        text += "═" * 60 + "\n"
        text += "三大穿透分析框架：\n"
        tp = self.engine.get_three_piercing_analysis()
        for key, item in tp.items():
            text += f"\n★ {item['name']}\n"
            for d in item["dimensions"]:
                text += f"  • {d}\n"
            text += f"  数据来源：{item['data_source']}\n"
        text += "\n" + "═" * 60 + "\n"
        self.workflow_text.insert("1.0", text)

    def _build_compliance_disclaimer(self, parent):
        sf = ctk.CTkFrame(parent)
        sf.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))
        ctk.CTkLabel(sf, text="法务声明文案集（逐字使用）",
                      font=ctk.CTkFont(size=T.FONT_SIZE_H3, weight="bold")).pack(pady=(T.SPACE_LG, T.SPACE_SM))

        ff = ctk.CTkFrame(sf, fg_color="transparent")
        ff.pack(fill="x", padx=T.SPACE_LG, pady=(0, T.SPACE_MD))
        ctk.CTkLabel(ff, text="预览省份:", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="left")
        self.disclaimer_province_var = ctk.StringVar(value="黑龙江")

        ctk.CTkOptionMenu(ff, variable=self.disclaimer_province_var,
                           values=list(PROVINCE_EXAM_AUTHORITY.keys()),
                           width=120, command=self._refresh_disclaimer).pack(side="left", padx=T.SPACE_MD)

        self.disclaimer_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.disclaimer_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))
        self._refresh_disclaimer()

    def _refresh_disclaimer(self, *_):
        province = self.disclaimer_province_var.get()
        self.disclaimer_text.delete("1.0", "end")
        text = "═" * 60 + "\n"
        text += f"  法务声明文案（按 {province} 省份渲染）\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 声明B：个人信息处理授权 ━━━\n"
        text += self.engine.render_legal_disclaimer("B_personal_info", province) + "\n\n"

        text += "━━━ 声明C：志愿表免责声明（首屏+交付）━━━\n"
        text += self.engine.render_legal_disclaimer("C_volunteer_disclaimer", province) + "\n\n"

        text += "━━━ 声明D：表头简短版 ━━━\n"
        text += self.engine.render_legal_disclaimer("D_table_header", province) + "\n\n"

        text += "━━━ 最终结论性声明 ━━━\n"
        text += self.engine.render_legal_disclaimer("final_conclusion", province) + "\n\n"

        text += "═" * 60 + "\n"
        text += "使用规范：\n"
        text += "  • 仅允许替换 {省份}/{考试院全称}/{考试院URL} 三个占位符\n"
        text += "  • 其他文字、标点、emoji 不得改动、删减或重排\n"
        text += "  • 凡需给出\"最终结论性提示\"的位置必须逐字使用最终结论声明\n"
        text += "═" * 60 + "\n"
        self.disclaimer_text.insert("1.0", text)

    def _build_compliance_blacklist(self, parent):
        self.blacklist_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.blacklist_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)


        text = "═" * 60 + "\n"
        text += "  承诺性词汇黑名单（合规自检）\n"
        text += "═" * 60 + "\n\n"
        text += "以下词汇在所有产物（对话/草表/报告）中禁止出现：\n\n"
        for i, w in enumerate(PROMISE_BLACKLIST, 1):
            text += f"  {i:>2}. ❌ {w}\n"
        text += "\n" + "═" * 60 + "\n"
        text += "替代口径：\n"
        text += "  凡涉及录取结果/法律效力的表述，统一改为：\n"
        text += "  \"AI 辅助生成 + 综合判断\"\n"
        text += "  \"仅供参考，不构成任何填报、录取或决策的承诺与建议\"\n\n"
        text += "═" * 60 + "\n"
        text += "合规自检调用示例：\n"
        text += "  engine.compliance_check(text) →\n"
        text += "    {'passed': bool, 'hits': [...], 'suggestion': str}\n"
        text += "═" * 60 + "\n"
        self.blacklist_text.insert("1.0", text)

    def _build_compliance_algo(self, parent):
        self.algo_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.algo_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)


        text = "═" * 60 + "\n"
        text += "  k 值位次比冲稳保算法 + 数据来源规范\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 一、k 值算法（IQR 的补充方法）━━━\n\n"
        text += f"  定义：{CHONG_WEN_BAO_K_PARAMS['definition']}\n\n"
        text += "  档位区间：\n"
        for tier, info in CHONG_WEN_BAO_K_PARAMS["ranges"].items():
            kmax = "∞" if info["k_max"] == float("inf") else info["k_max"]
            text += f"    • {tier}: k ∈ [{info['k_min']}, {kmax}) — {info['desc']}\n"
        text += "\n  默认配比：\n"
        r = CHONG_WEN_BAO_K_PARAMS["ratio_default"]
        text += f"    冲:稳:保 = {r['chong']}:{r['wen']}:{r['bao']}\n"
        text += f"  保守型配比：{CHONG_WEN_BAO_K_PARAMS['ratio_conservative']['chong']}:4:4\n"
        text += f"  候选系数：×{CHONG_WEN_BAO_K_PARAMS['candidate_coefficient']}\n"
        text += "\n  可接受亏分 → 冲档下界：\n"
        for k, v in CHONG_WEN_BAO_K_PARAMS["loss_tolerance_adjust"].items():
            text += f"    • {k}: k_chong_low = {v}\n"
        text += "\n  近3年位次加权：\n"
        w = CHONG_WEN_BAO_K_PARAMS["weight_recent_3y"]
        text += f"    近1年:{w['y1']} / 近2年:{w['y2']} / 近3年:{w['y3']}\n"
        text += "\n  调用示例：\n"
        text += "    engine.classify_by_k_ratio(user_rank=10000, school_rank=8500, loss_tolerance='适中')\n"
        text += "    → {'tier': 'chong', 'k': 0.85, 'desc': '...', 'uncertainty_note': '...'}\n\n"

        text += "━━━ 二、数据来源标注规范 ━━━\n\n"
        std = self.engine.get_data_source_standards()
        text += "  硬数据来源：\n"
        for s in std["hard_data_sources"]:
            text += f"    • {s}\n"
        text += "\n  主观数据来源：\n"
        for s in std["subjective_data_sources"]:
            text += f"    • {s}\n"
        text += f"\n  标注格式：{std['format']}\n\n"
        text += "  红线规则：\n"
        for r in std["rules"]:
            text += f"    ✓ {r}\n"

        text += "\n" + "═" * 60 + "\n"
        text += "本软件核心算法：IQR自适应阈值（主） + k值位次比（辅）\n"
        text += "═" * 60 + "\n"
        self.algo_text.insert("1.0", text)

    def _build_policy_consult(self, parent):
        """咨询规范面板（来自 dumate-gaokao-assistant + zhangxuefeng-skill）。"""
        self.consult_tabview = ctk.CTkTabview(parent)
        self.consult_tabview.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        t1 = self.consult_tabview.add("温暖语气")
        self._build_consult_tone(t1)

        t2 = self.consult_tabview.add("信源分级")
        self._build_consult_sources(t2)

        t3 = self.consult_tabview.add("输出模板")
        self._build_consult_templates(t3)

        t4 = self.consult_tabview.add("语录精选")
        self._build_consult_quotes(t4)

    def _build_consult_tone(self, parent):
        self.tone_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.tone_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_warm_tone_guidelines()
        text = "═" * 60 + "\n"
        text += "  温暖语气输出规范（来自 dumate-gaokao-assistant）\n"
        text += "═" * 60 + "\n\n"

        text += "━━━ 六大原则 ━━━\n\n"
        for i, p in enumerate(data["principles"], 1):
            text += f"【{i}】{p['rule']}\n"
            text += f"  ❌ 反面：{p['bad']}\n"
            text += f"  ✅ 正面：{p['good']}\n"
            text += f"  💡 要点：{p['tip']}\n\n"

        text += "━━━ 语气词汇黑名单（{n}个）━━━\n\n".format(n=len(data["vocab_blacklist"]))
        text += "  " + "、".join(data["vocab_blacklist"]) + "\n\n"

        text += "━━━ 常用替换建议 ━━━\n\n"
        for word, repl in data["replacement_map"].items():
            text += f"  ❌ {word}  →  ✅ {repl}\n"
        text += "\n"

        text += "═" * 60 + "\n"
        text += "核心：不评价考生，只描述局面；给专业判断，附理由；\n"
        text += "讲风险的同时给安全感；用具体动作代替口号。\n"
        text += "═" * 60 + "\n"
        self.tone_text.insert("1.0", text)

    def _build_consult_sources(self, parent):
        self.sources_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.sources_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_source_trust_levels()
        rules = self.engine.get_cross_verification_rules()

        text = "═" * 60 + "\n"
        text += "  权威信源分级体系 + 交叉验证规则\n"
        text += "═" * 60 + "\n\n"

        color_map = {"green": "🟢", "yellow": "🟡", "gray": "⚪"}
        for key, level in data.items():
            color_icon = color_map.get(level.get("color", "gray"), "⚪")
            text += f"{color_icon} {level['level']}\n"
            text += "   信源：\n"
            for s in level["sources"]:
                text += f"     • {s}\n"
            text += f"   用法：{level['usage']}\n\n"

        text += "━━━ 交叉验证五条铁律 ━━━\n\n"
        for i, r in enumerate(rules, 1):
            text += f"  {i}. {r}\n"
        text += "\n"

        text += "═" * 60 + "\n"
        text += "百度高考阿拉丁卡片使用要点：\n"
        text += "  • 顶部结构化卡片，数据接入自阳光高考与各省考试院\n"
        text += "  • 抓官方字段：学校隶属、办学层次、招生计划、分数线表等\n"
        text += "  • 必须与A极源交叉校验，不一致以官方为准\n"
        text += "  • 卡片下方的百家号/推广内容严禁采用\n"
        text += "  • 当年数据未公布 → 如实说明，不用去年冒充今年\n"
        text += "═" * 60 + "\n"
        self.sources_text.insert("1.0", text)

    def _build_consult_templates(self, parent):
        self.templates_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.templates_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        data = self.engine.get_consultation_templates()
        text = "═" * 60 + "\n"
        text += "  咨询输出模板（来自 dumate-gaokao-assistant）\n"
        text += "═" * 60 + "\n\n"

        # 志愿报告结构
        vr = data["volunteer_report_structure"]
        text += f"━━━ 一、{vr['name']} ━━━\n"
        text += f"  核心原则：{vr['principle']}\n\n"
        for layer in vr["layers"]:
            text += f"  【{layer['layer']}】\n"
            for item in layer["items"]:
                text += f"    • {item}\n"
            text += "\n"

        # 院校信息卡
        sc = data["school_info_card"]
        text += f"━━━ 二、{sc['name']} ━━━\n"
        for i, f in enumerate(sc["fields"], 1):
            text += f"  {i}. {f}\n"
        text += "\n"

        # 专业信息卡
        mc = data["major_info_card"]
        text += f"━━━ 三、{mc['name']} ━━━\n"
        for i, f in enumerate(mc["fields"], 1):
            text += f"  {i}. {f}\n"
        text += "\n"

        # 院校对比
        scr = data["school_compare"]
        text += f"━━━ 四、{scr['name']} ━━━\n"
        text += "  对比维度：\n"
        for d in scr["dimensions"]:
            text += f"    • {d}\n"
        text += f"  结论方式：{scr['conclusion']}\n\n"

        # 专业对比
        mcr = data["major_compare"]
        text += f"━━━ 五、{mcr['name']} ━━━\n"
        text += "  对比维度：\n"
        for d in mcr["dimensions"]:
            text += f"    • {d}\n"
        text += f"  结论方式：{mcr['conclusion']}\n\n"

        text += "═" * 60 + "\n"
        text += "通用要求：结论先行、不展示计算过程、来源标签克制、格式规范\n"
        text += "═" * 60 + "\n"
        self.templates_text.insert("1.0", text)

    def _build_consult_quotes(self, parent):
        self.quotes_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.quotes_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        quotes = self.engine.get_zhangxuefeng_quotes()
        style = self.engine.get_zhangxuefeng_style_dna()

        text = "═" * 60 + "\n"
        text += "  张雪峰经典语录精选（教育类积极内容）\n"
        text += "  来源：zhangxuefeng-skill 研究资料\n"
        text += "═" * 60 + "\n\n"

        category_names = {
            "education_value": "一、学历与就业价值",
            "major_choice": "二、专业选择",
            "life_truth": "三、人生现实",
            "encouragement": "四、鼓励与奋斗",
        }
        for key, title in category_names.items():
            text += f"━━━ {title} ━━━\n\n"
            for item in quotes.get(key, []):
                text += f"  \"{item['quote']}\"\n"
                text += f"      —— {item['context']}\n\n"

        text += "━━━ 表达风格 DNA（分析参考）━━━\n\n"
        text += "  核心特征：\n"
        for f in style["core_features"]:
            text += f"    • {f}\n"
        text += "\n  常见句式：\n"
        for s in style["sentence_patterns"]:
            text += f"    • {s}\n"
        text += "\n"

        text += "═" * 60 + "\n"
        text += f"⚠ {style['note']}\n"
        text += "═" * 60 + "\n"
        self.quotes_text.insert("1.0", text)

    # ────────────── 共享辅助方法 ──────────────


    # ────────────── 欢迎信息 ──────────────

    def _build_school_compare(self, parent):
        self.compare_tabview = ctk.CTkTabview(parent)
        self.compare_tabview.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)

        self.compare_school_tab = self.compare_tabview.add("院校对比")
        self._build_school_vs_school(self.compare_school_tab)

        self.compare_major_tab = self.compare_tabview.add("同专业对比")
        self._build_major_vs_school(self.compare_major_tab)

    def _build_school_vs_school(self, parent):
        search_frame = ctk.CTkFrame(parent)
        search_frame.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))

        ctk.CTkLabel(search_frame, text="选择要对比的院校（输入名称后按回车添加）", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="top", fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_XS))

        self.school_compare_entry = ctk.CTkEntry(search_frame, placeholder_text="输入院校名称")
        self.school_compare_entry.pack(side="left", fill="x", expand=True, padx=(T.SPACE_MD, T.SPACE_MD), pady=T.SPACE_MD)
        self.school_compare_entry.bind("<Return>", self._on_add_school_to_compare)

        ctk.CTkButton(search_frame, text="添加", command=self._on_add_school_to_compare, width=60).pack(side="left", padx=(0, T.SPACE_MD), pady=T.SPACE_MD)
        ctk.CTkButton(search_frame, text="清空", command=self._on_clear_school_compare, width=60).pack(side="left", padx=(0, T.SPACE_MD), pady=T.SPACE_MD)

        self.compare_school_list = ctk.CTkScrollableFrame(search_frame, height=80)
        self.compare_school_list.pack(fill="x", padx=T.SPACE_MD, pady=(0, T.SPACE_MD))
        self.compare_school_items = []

        self.compare_school_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_SMALL))
        self.compare_school_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

    def _rebuild_compare_list(self):
        for widget in self.compare_school_list.winfo_children():
            widget.destroy()
        for item in self.compare_school_items:
            frame = ctk.CTkFrame(self.compare_school_list)
            frame.pack(fill="x", padx=T.SPACE_XS, pady=T.SPACE_XXS)
            ctk.CTkLabel(frame, text=item, font=ctk.CTkFont(size=T.FONT_SIZE_XS)).pack(side="left", padx=T.SPACE_MD)
            ctk.CTkButton(frame, text="×", width=20, height=20,
                          command=lambda name=item: self._on_remove_school_from_compare(name)).pack(side="right", padx=T.SPACE_XS)

    def _on_add_school_to_compare(self, event=None):
        school_name = self.school_compare_entry.get().strip()
        if not school_name:
            return

        if school_name not in self.compare_school_items and len(self.compare_school_items) < MAX_COMPARE_SCHOOLS:
            self.compare_school_items.append(school_name)
            self._rebuild_compare_list()
            self.school_compare_entry.delete(0, ctk.END)
            self._update_school_compare()

    def _on_clear_school_compare(self):
        self.compare_school_items = []
        for widget in self.compare_school_list.winfo_children():
            widget.destroy()
        self.compare_school_text.delete("1.0", ctk.END)

    def _on_remove_school_from_compare(self, school_name):
        if school_name in self.compare_school_items:
            self.compare_school_items.remove(school_name)
            self._rebuild_compare_list()
            self._update_school_compare()

    def _update_school_compare(self):
        schools = self.compare_school_items
        if len(schools) < 2:
            self._set_text(self.compare_school_text, "请至少选择2所院校进行对比")
            return

        school_name_map = self.engine.school_name_map
        mt_data = self.engine.builtin_data.get("major_toudang", {}).get(
            normalize_province(self.province_var.get()), {})

        text = f"院校对比分析（共{len(schools)}所）\n{SEPARATOR}\n\n"

        for i, school_name in enumerate(schools, 1):
            school_info = school_name_map.get(school_name, {})
            tags = []
            if school_info.get('f985'):
                tags.append('985')
            if school_info.get('f211'):
                tags.append('211')
            if school_info.get('double_first'):
                tags.append('双一流')
            kzy_tags = school_info.get('kzy_tags', [])
            if kzy_tags and not tags:
                tags.extend(kzy_tags[:3])
            tag_str = '/'.join(tags) if tags else '普通'
            kzy_rank = school_info.get('kzy_rank')
            rank_str = f'  |  排名: 第{kzy_rank}名' if kzy_rank and kzy_rank > 0 else ''
            founded = school_info.get('founded_year')
            founded_str = f'  |  建校: {founded}年' if founded else ''
            assess = school_info.get('discipline_assessment', [])
            assess_str = f'  |  学科评估: {len(assess)}个' if assess else ''
            
            text += f"{i}. {school_name}\n"
            text += f"   ├─ 所在地：{school_info.get('city', '未知')}  |  性质：{school_info.get('nature', '未知')}{rank_str}{founded_str}\n"
            text += f"   ├─ 标签：{tag_str}{assess_str}\n"
            text += f"   ├─ 招生官网：{school_info.get('website', '未收录')}\n"
            text += f"   └─ 招生电话：{school_info.get('phone', '未收录')}\n\n"

        text += "历年分数对比：\n"
        years = set()
        for school_name in schools:
            school_info = school_name_map.get(school_name, {})
            if school_info.get("scores"):
                years.update(school_info["scores"].keys())
        sorted_years = sorted(years, reverse=True)[:5]

        if sorted_years:
            text += f"   年份：{' | '.join(sorted_years)}\n"
            for school_name in schools:
                school_info = school_name_map.get(school_name, {})
                scores = school_info.get("scores", {})
                score_parts = []
                for y in sorted_years:
                    score_parts.append(f"{scores.get(y, '-')}分")
                text += f"   {school_name}：{' | '.join(score_parts)}\n"

        text += "\n历年位次对比：\n"
        if sorted_years:
            text += f"   年份：{' | '.join(sorted_years)}\n"
            for school_name in schools:
                school_info = school_name_map.get(school_name, {})
                ranks = school_info.get("ranks", {})
                rank_parts = []
                for y in sorted_years:
                    rank_parts.append(f"{ranks.get(y, '-')}")
                text += f"   {school_name}：{' | '.join(rank_parts)}\n"

        text += "\n开设专业对比：\n"
        max_majors = 0
        school_majors = {}
        for school_name in schools:
            majors = set()
            for year in mt_data:
                for cat in mt_data.get(year, {}):
                    for item in mt_data[year].get(cat, []):
                        if item.get("name") == school_name:
                            majors.add(item.get("major_name", ""))
            school_majors[school_name] = sorted(list(majors))
            max_majors = max(max_majors, len(majors))

        for i in range(min(max_majors, 10)):
            row_parts = []
            for school_name in schools:
                majors = school_majors.get(school_name, [])
                row_parts.append(majors[i] if i < len(majors) else "")
            text += f"   {row_parts[0]:<20} | {' | '.join(row_parts[1:])}\n"

        self._set_text(self.compare_school_text, text)

    def _build_major_vs_school(self, parent):
        search_frame = ctk.CTkFrame(parent)
        search_frame.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_MD))

        ctk.CTkLabel(search_frame, text="选择要对比的专业（输入专业名称后按回车）", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(side="top", fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_XS))

        self.major_compare_entry = ctk.CTkEntry(search_frame, placeholder_text="输入专业名称（如：计算机科学与技术）")
        self.major_compare_entry.pack(side="left", fill="x", expand=True, padx=(T.SPACE_MD, T.SPACE_MD), pady=T.SPACE_MD)
        self.major_compare_entry.bind("<Return>", self._on_search_major_compare)

        ctk.CTkButton(search_frame, text="搜索", command=self._on_search_major_compare, width=60).pack(side="left", padx=(0, T.SPACE_MD), pady=T.SPACE_MD)

        self.compare_major_text = ctk.CTkTextbox(parent, font=ctk.CTkFont(size=T.FONT_SIZE_SMALL))
        self.compare_major_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=(0, T.SPACE_MD))

    def _on_search_major_compare(self, event=None):
        major_name = self.major_compare_entry.get().strip()
        if not major_name:
            return

        province = normalize_province(self.province_var.get())
        major_info = self.engine.query_major_schools(major_name, province)
        school_name_map = self.engine.school_name_map

        if not major_info:
            self._set_text(self.compare_major_text, f"未找到开设「{major_name}」专业的院校数据")
            return

        text = f"同专业对比分析 - 「{major_name}」\n{'═'*60}\n\n"
        text += f"共找到 {len(major_info)} 所院校开设此专业\n\n"

        years = set()
        for school_name, info in major_info.items():
            years.update(info["years"].keys())
        sorted_years = sorted(years, reverse=True)[:5]

        if sorted_years:
            text += "历年录取分数对比：\n"
            header = f"   院校名称{'':<20} | {' | '.join(sorted_years)} | 科类\n"
            text += header
            text += "   " + "-" * len(header.strip()) + "\n"

            for school_name in sorted(major_info.keys()):
                info = major_info[school_name]
                school_info = school_name_map.get(school_name, {})
                name_padded = f"{school_name}({school_info.get('city','')})"[:28]
                year_parts = []
                for y in sorted_years:
                    year_data = info["years"].get(y, {})
                    year_parts.append(f"{year_data.get('min', '-')}分")
                categories = "/".join(info["categories"])
                text += f"   {name_padded:<30} | {' | '.join(year_parts):<50} | {categories}\n"

        if sorted_years and len(sorted_years) >= 2:
            text += "\n同比变化分析（最近两年）：\n"
            this_year = sorted_years[0]
            last_year = sorted_years[1]

            for school_name in sorted(major_info.keys()):
                info = major_info[school_name]
                this_data = info["years"].get(this_year, {})
                last_data = info["years"].get(last_year, {})
                this_min = this_data.get("min", 0)
                last_min = last_data.get("min", 0)

                if this_min > 0 and last_min > 0:
                    diff = this_min - last_min
                    change_icon = "↑" if diff > 0 else "↓" if diff < 0 else "→"
                    rate = (diff / last_min * 100) if last_min > 0 else 0
                    text += f"   {school_name}：{last_year}年{last_min}分 → {this_year}年{this_min}分 {change_icon} {abs(diff)}分 ({rate:+.1f}%)\n"

        self._set_text(self.compare_major_text, text)

    def _show_welcome(self):
        self.plan_text.insert("1.0", render_welcome_text())

    # ────────────── 事件处理 ──────────────

    def _on_province_change(self, province: str):
        prov_config = self.builtin_data.get("provinces", {}).get(province, {})
        categories = prov_config.get("categories", ["物理类", "历史类"])
        self.category_menu.configure(values=categories)
        if categories:
            self.category_var.set(categories[0])
        self._update_subjects_for_mode(prov_config.get("mode", ""), self.category_var.get())
        self._schedule_profile_pool_refresh()

    def _update_subjects_for_mode(self, mode: str, category: str = ""):
        defaults = set()
        if mode == "3+1+2":
            defaults = DEFAULT_312_HISTORY if category == "历史类" else DEFAULT_312_PHYSICS
        elif mode == "3+3":
            defaults = DEFAULT_33_SUBJECTS
        for s, v in self.subject_vars.items():
            v.set(s in defaults)

    def _on_category_change(self, *_):
        """科类变化时更新选科组合默认勾选并刷新位次。"""
        self._on_score_change()
        category = self.category_var.get()
        defaults = DEFAULT_312_HISTORY if category == "历史类" else DEFAULT_312_PHYSICS
        for s, v in self.subject_vars.items():
            v.set(s in defaults)
        self._schedule_profile_pool_refresh()

    def _on_score_change(self, *_):
        """分数变化时自动查询位次并回填。"""
        score_str = self.score_var.get().strip()
        if not score_str or not score_str.isdigit():
            self.rank_var.set("")
            self._schedule_profile_pool_refresh()
            return
        score = int(score_str)
        if score < SCORE_MIN or score > SCORE_MAX:
            self.rank_var.set("")
            self._schedule_profile_pool_refresh()
            return

        province = normalize_province(self.province_var.get())
        if province not in self.builtin_data.get("provinces", {}):
            self.rank_var.set("")
            self._schedule_profile_pool_refresh()
            return

        year = None
        rank = None
        try:
            year = self.current_year_var.get()
            rank = self.engine.score_to_rank(province, self.category_var.get(), score, year)
            self.rank_var.set(str(rank) if rank else "")
        except Exception:
            logger.warning("位次自动查询失败: province=%s category=%s score=%s year=%s",
                           province, self.category_var.get(), score, year, exc_info=True)
            self.rank_var.set("")

        self._update_eq_score_label(province, score, rank)
        self._schedule_profile_pool_refresh()

    def _update_eq_score_label(self, province: str, score: int, rank: Optional[int]):
        """更新左侧面板的等效分显示标签。"""
        if not hasattr(self, '_eq_score_label'):
            return
        try:
            if not rank or not score:
                self._eq_score_label.configure(text="")
                return
            compare_years = [y for y, v in self.compare_years_vars.items() if v.get()]
            if not compare_years:
                self._eq_score_label.configure(text="")
                return
            current_year = self.current_year_var.get()
            category = self.category_var.get()
            eq_scores = self.engine.get_equivalent_scores(province, category, score, current_year, compare_years)
            if eq_scores:
                parts = [f"{y}年≈{s}分" for y, s in sorted(eq_scores.items(), reverse=True)]
                self._eq_score_label.configure(text=f"对比年折算：{'  '.join(parts)}")
            else:
                self._eq_score_label.configure(text="")
        except Exception:
            self._eq_score_label.configure(text="")

    def _refresh_eq_score_label(self):
        """对比年份变化时刷新等效分标签。"""
        try:
            score_str = self.score_var.get().strip()
            if not score_str or not score_str.isdigit():
                return
            score = int(score_str)
            province = normalize_province(self.province_var.get())
            rank_str = self.rank_var.get().strip()
            rank = int(rank_str) if rank_str and rank_str.isdigit() else None
            self._update_eq_score_label(province, score, rank)
        except Exception:
            pass

    # ────────────── 数据统计（合并 _compute/_render/_refresh）──────────────

    def _render_data_stats(self):
        if not hasattr(self, '_data_info_frame'):
            return
        for lbl in self._stats_labels:
            lbl.destroy()
        self._stats_labels.clear()
        builtin = self.builtin_data
        provinces = builtin.get("provinces", {})
        iqr = builtin.get("iqr_thresholds", {})
        td_groups = builtin.get("toudang_groups", {})
        school_db = builtin.get("school_database", {})
        plans = builtin.get("admission_plans", {})
        score_tables = builtin.get("score_tables", {})
        mt = builtin.get("major_toudang", {})

        td_count, td_provinces, td_years = 0, [], set()
        for prov, years in td_groups.items():
            if not isinstance(years, dict):
                continue
            for year, cats in years.items():
                td_years.add(year)
                if not isinstance(cats, dict):
                    continue
                for items in cats.values():
                    if isinstance(items, list):
                        td_count += len(items)
                        if prov not in td_provinces:
                            td_provinces.append(prov)

        mt_count, mt_schools, mt_with_rank = 0, set(), 0
        mt_years = set()
        for prov, years in mt.items():
            if not isinstance(years, dict):
                continue
            for year, cats in years.items():
                mt_years.add(year)
                if not isinstance(cats, dict):
                    continue
                for items in cats.values():
                    if isinstance(items, list):
                        mt_count += len(items)
                        for item in items:
                            if isinstance(item, dict):
                                mt_schools.add(item.get("name", ""))
                                if item.get("min_section") or item.get("ranks"):
                                    mt_with_rank += 1

        school_list = school_db.get("all", [])
        bk_count = sum(1 for s in school_list if isinstance(s, dict) and s.get("level") == "本科")
        zk_count = sum(1 for s in school_list if isinstance(s, dict) and s.get("level") == "专科")
        school_level_map = {s.get("name"): s.get("level", "") for s in school_list if isinstance(s, dict)}
        mt_bk = sum(1 for s in mt_schools if school_level_map.get(s) == "本科")
        mt_zk = len(mt_schools) - mt_bk

        info_lines = [
            f"内置省份配置: {len(provinces)} 省",
            f"IQR阈值数据: {len(iqr)} 省",
            f"内置投档线(专业组): {td_count} 条 ({'/'.join(td_provinces)}, {'-'.join(sorted(td_years))}年)" if td_years else "内置投档线: 无",
            f"专业投档线: {mt_count} 条, {len(mt_schools)} 所院校, {mt_with_rank} 条有位次 ({'-'.join(sorted(mt_years))}年)" if mt_years else "专业投档线: 无",
            f"院校数据库: {school_db.get('total', 0)} 所 (本科{bk_count}所 + 专科{zk_count}所)",
            f"本科覆盖: {mt_bk}/{bk_count} (未覆盖{bk_count - mt_bk}所)",
            f"专科覆盖: {mt_zk}/{zk_count} (未覆盖{zk_count - mt_zk}所)",
        ]

        for text in info_lines:
            lbl = ctk.CTkLabel(self._data_info_frame, text=text,
                               font=ctk.CTkFont(size=T.FONT_SIZE_BODY), anchor="w")
            lbl.pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_XS)
            self._stats_labels.append(lbl)

        plan_count = count_plan_records(plans)
        if plan_count:
            lbl = ctk.CTkLabel(self._data_info_frame, text=f"招生计划: {plan_count} 条",
                               font=ctk.CTkFont(size=T.FONT_SIZE_BODY), anchor="w")
            lbl.pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_XS)
            self._stats_labels.append(lbl)

        st_items = [
            f"{prov}{year}{cat}({len(table)}段)"
            for prov, years in score_tables.items()
            for year, cats in years.items() if isinstance(cats, dict)
            for cat, table in cats.items() if isinstance(table, (list, dict))
        ]
        if st_items:
            lbl = ctk.CTkLabel(self._data_info_frame,
                               text=f"一分段表: {'; '.join(st_items[:3])}",
                               font=ctk.CTkFont(size=T.FONT_SIZE_BODY), anchor="w")
            lbl.pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_XS)
            self._stats_labels.append(lbl)

    def _schedule_profile_pool_refresh(self):
        """画像任意输入变化后，防抖触发院校池筛选（替代原"筛选院校池"按钮）。

        用 350ms 防抖合并连续的输入/勾选事件，避免每次击键都跑一次全量筛选。
        """
        timer = getattr(self, "_pool_refresh_timer", None)
        if timer is not None:
            try:
                self.after_cancel(timer)
            except Exception:
                pass
        self._pool_refresh_timer = self.after(350, lambda: self._on_filter_profile_pool(switch_tab=False))

    def _on_filter_profile_pool(self, switch_tab: bool = True):
        """考生画像核心逻辑：当年位次→折算对比年分数→区间筛选→填充院校池

        switch_tab=False 用于"输入自动刷新"场景，只更新院校池数据、不切换标签页。
        """
        score_str = self.score_var.get().strip()
        if not score_str or not score_str.isdigit():
            self._profile_pool_info.configure(text="请输入有效分数")
            return
        score = int(score_str)
        province = normalize_province(self.province_var.get())
        category = self.category_var.get()
        current_year = self.current_year_var.get()

        try:
            upper = int(self.upper_var.get() or str(DEFAULT_UPPER_OFFSET))
        except ValueError:
            upper = DEFAULT_UPPER_OFFSET
        try:
            lower = int(self.lower_var.get() or str(DEFAULT_LOWER_OFFSET))
        except ValueError:
            lower = DEFAULT_LOWER_OFFSET

        compare_years = [y for y, var in self.compare_years_vars.items() if var.get()]
        if not compare_years:
            self._profile_pool_info.configure(text="请至少选择一个对比年份")
            return

        rank = self.engine.score_to_rank(province, category, score, current_year)
        if not rank:
            rank_str = self.rank_var.get().strip()
            rank = int(rank_str) if rank_str and rank_str.isdigit() else None
        if not rank:
            self._profile_pool_info.configure(text="无法获取位次，请手动输入或检查数据")
            return

        eq_scores = self.engine.get_equivalent_scores(province, category, score, current_year, compare_years)

        include_private = self.include_private_var.get()
        preferences = self._build_preferences()

        all_entries = []
        seen_keys = set()

        for year, eq_score in eq_scores.items():
            result = self.engine.query_schools_by_score_range(
                params=ScoreRangeParams(
                    province=province, score=eq_score, category=category,
                    upper_offset=upper, lower_offset=lower,
                    include_private=include_private, preferences=preferences,
                )
            )
            if result.get("error"):
                continue
            for tier_name in ("rush", "stable", "safe"):
                for entry in result.get(tier_name, []):
                    key = f"{entry.get('school','')}|{entry.get('major','')}|{entry.get('group','')}"
                    if key not in seen_keys:
                        seen_keys.add(key)
                        entry["compare_year"] = year
                        entry["eq_score"] = eq_score
                        all_entries.append(entry)

        for year in compare_years:
            if year not in eq_scores:
                result = self.engine.query_schools_by_score_range(
                    params=ScoreRangeParams(
                        province=province, score=score, category=category,
                        upper_offset=upper, lower_offset=lower,
                        include_private=include_private, preferences=preferences,
                    )
                )
                if result.get("error"):
                    continue
                for tier_name in ("rush", "stable", "safe"):
                    for entry in result.get(tier_name, []):
                        key = f"{entry.get('school','')}|{entry.get('major','')}|{entry.get('group','')}"
                        if key not in seen_keys:
                            seen_keys.add(key)
                            entry["compare_year"] = year
                            entry["eq_score"] = None
                            all_entries.append(entry)

        plan = {
            "rush": [e for e in all_entries if e.get("tier") == "冲"],
            "stable": [e for e in all_entries if e.get("tier") == "稳"],
            "safe": [e for e in all_entries if e.get("tier") == "保"],
        }
        self._fill_pool(plan)

        rush_n = len(plan["rush"])
        stable_n = len(plan["stable"])
        safe_n = len(plan["safe"])
        eq_info = "  ".join(f"{y}年≈{s}分" for y, s in eq_scores.items())
        self._profile_pool_info.configure(
            text=f"共{len(all_entries)}所 (冲{rush_n}/稳{stable_n}/保{safe_n})  {eq_info}")

        if switch_tab:
            self.tabview.set("手选志愿")

    def _on_generate(self):
        try:
            province = normalize_province(self.province_var.get())
            score_str = self.score_var.get().strip()
            if not score_str or not score_str.isdigit():
                self._show_error("请输入有效的分数（0-750之间的整数）")
                return
            score = int(score_str)
            category = self.category_var.get()
            rank_str = self.rank_var.get().strip()
            rank = int(rank_str) if rank_str and rank_str.isdigit() else None
            include_private = self.include_private_var.get()

            validation = self.engine.validate_input(province, score, category, rank)
            if not validation["valid"]:
                self._show_error("\n".join(validation["errors"]))
                return

            rank = self._try_auto_rank(province, category, score, rank, validation)
            self._check_control_score(province, category, score, validation)

            preferences = self._build_preferences()

            compare_years = [y for y, var in self.compare_years_vars.items() if var.get()]

            self.status_label.configure(text="正在生成方案...")
            self.update()

            plan = self.engine.generate_plan(
                params=PlanParams(
                    province=province, score=score, category=category,
                    rank=rank, include_private=include_private, preferences=preferences,
                    compare_years=compare_years,
                )
            )

            if "error" in plan:
                error_msg = plan.get("error", "未知错误")
                hint = plan.get("hint", "")
                self._show_error(f"{error_msg}\n\n{hint}" if hint else error_msg)
                return

            self.current_plan = plan
            self.current_plan["_score"] = str(score)
            self.current_plan["_rank"] = str(rank) if rank else "无"
            self.current_plan["_engine"] = self.engine
            compare_years = [y for y, v in self.compare_years_vars.items() if v.get()]
            self.current_plan["_compare_years"] = compare_years
            if rank:
                eq_scores = self.engine.get_equivalent_scores(
                    plan.get("province", ""), plan.get("category", ""),
                    score, self.current_year_var.get(), compare_years)
                if eq_scores:
                    self.current_plan["_eq_scores"] = eq_scores
            # 注入偏好信息供导出使用
            if preferences.get("cities"):
                if self.region_mode_var.get() == "城市圈":
                    self.current_plan["_region_prefs"] = f"城市圈：{'、'.join(preferences['cities'][:8])}"
                else:
                    self.current_plan["_region_prefs"] = f"省份：{'、'.join(preferences['cities'][:8])}"
            if preferences.get("majors"):
                self.current_plan["_major_prefs"] = "、".join(preferences["majors"][:8])
            self._display_plan(plan, score, rank)

            pref_summary = ""
            if preferences.get("cities"):
                pref_summary += f" 地域:{','.join(preferences['cities'][:5])}"
                if len(preferences['cities']) > 5:
                    pref_summary += f"等{len(preferences['cities'])}项"
            if preferences.get("majors"):
                pref_summary += f" 专业:{','.join(preferences['majors'][:3])}"
                if len(preferences['majors']) > 3:
                    pref_summary += f"等{len(preferences['majors'])}项"
            msg = "; ".join(validation["warnings"]) + pref_summary
            self.status_label.configure(text=(f"⚠️ {msg}" if validation["warnings"] else f"方案生成成功{pref_summary}"))

            self._save_user_preferences()

        except ValueError as e:
            self._show_error(f"输入格式错误: {e}")
        except Exception as e:
            logger.exception("生成方案失败")
            self._show_error(f"生成失败: {e}")

    def _try_auto_rank(self, province: str, category: str, score: int,
                       rank: Optional[int], validation: dict) -> Optional[int]:
        if not rank:
            year = self.current_year_var.get()
            auto_rank = self.engine.score_to_rank(province, category, score, year)
            if auto_rank:
                self.rank_var.set(str(auto_rank))
                validation["warnings"].append(f"已从一分段表自动查询位次: {auto_rank}")
                return auto_rank
        return rank

    def _check_control_score(self, province: str, category: str,
                             score: int, validation: dict):
        year = self.current_year_var.get()
        control_bk = self.engine.get_control_score(province, category, "本科批", year)
        if control_bk:
            label = f"分数达本科批线({control_bk}分)"
            if score < control_bk:
                label = f"分数低于本科批线({control_bk}分)，建议关注专科批"
            validation["warnings"].append(label)

    def _build_preferences(self) -> dict:
        prefs = {}
        subjects = [s for s, v in self.subject_vars.items() if v.get()]
        if subjects:
            prefs["subjects"] = subjects
        if self.ratio_var.get():
            prefs["ratio"] = self.ratio_var.get()

        if self.region_mode_var.get() == "城市圈":
            selected_cities = self._city_panel.get_selected()
            if selected_cities:
                prefs["cities"] = selected_cities
        else:
            selected_provinces = self.province_panel.get_selected()
            if selected_provinces:
                prefs["cities"] = selected_provinces

        selected_majors = self.major_panel.get_selected()
        if selected_majors:
            prefs["majors"] = selected_majors

        return prefs

    def _save_user_preferences(self):
        prefs = {
            "provinces": self.province_panel.get_selected(),
            "cities": self._city_panel.get_selected(),
            "region_mode": self.region_mode_var.get(),
            "majors": self.major_panel.get_selected(),
        }
        pref_file = USER_DATA_DIR / "user_preferences.json"
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(pref_file, "w", encoding="utf-8") as f:
                json.dump(prefs, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logger.warning("保存用户偏好失败: %s", e)

    def _load_user_preferences(self) -> dict:
        pref_file = USER_DATA_DIR / "user_preferences.json"
        if pref_file.exists():
            try:
                with open(pref_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                region_mode = data.get("region_mode", "省份")
                self.region_mode_var.set(region_mode)
                # 注意：此处仅设置变量值，不立即调用 _on_region_mode_change。
                # 该回调依赖 province_panel / _city_panel，二者在 _build_profile_panel
                # 中晚于本调用创建；由 _build_profile_panel 在面板建好后统一应用模式，
                # 避免初始化顺序导致的 AttributeError（详见下方初始化块）。
                return data
            except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
                logger.warning("加载用户偏好失败: %s", e)
        return {}

    def _on_import(self):
        from tkinter import filedialog
        file_path = filedialog.askopenfilename(
            title="选择录取数据文件",
            filetypes=[("JSON文件", "*.json"), ("所有文件", "*.*")],
        )
        if not file_path:
            return

        result = self.engine.import_data(file_path)
        if result["success"]:
            self.status_label.configure(text=f"导入成功: {result['count']} 条数据")
            total = count_user_records(self.engine.user_data.get("admission", {}))
            self.user_data_label.configure(text=f"用户导入数据: {total} 条")
        else:
            self.status_label.configure(text=f"导入失败: {result['message']}")

    def _on_manual_add(self):
        province = normalize_province(self.province_var.get())
        ManualAddDialog(self, self.engine, province=province, on_saved=self._on_manual_saved)

    def _on_manual_saved(self):
        self.engine.reload_data()
        self.builtin_data = self.engine.builtin_data
        self.status_label.configure(text="手动添加数据已保存")

    def _on_subject_query(self):
        subjects = [s for s, v in self.subject_vars.items() if v.get()]
        if not subjects:
            self._set_text(self.subject_text, "请先选择科目组合")
            return

        result = self.engine.query_subject_major(subjects)
        if "error" in result:
            self._set_text(self.subject_text, result["error"])
            return

        self._set_text(self.subject_text, format_subject_result(subjects, result))
        self.tabview.set("选科分析")

    def _on_export_word(self):
        if not self.current_plan:
            self._show_error("请先生成冲稳保方案")
            return

        from tkinter import filedialog, messagebox
        default_name = f"志愿方案_{self.current_plan['province']}_{self.current_plan['category']}.docx"
        file_path = filedialog.asksaveasfilename(
            title="导出志愿表", defaultextension=".docx",
            initialfile=default_name,
            filetypes=[("Word文档", "*.docx"), ("所有文件", "*.*")],
        )
        if not file_path:
            return

        try:
            export_plan_to_docx(self.current_plan, file_path,
                                include_detail=self.export_detail_var.get())
            self.status_label.configure(text=f"已导出: {Path(file_path).name}")
            messagebox.showinfo("导出成功", f"志愿方案已导出到：\n{file_path}")
        except Exception as e:
            logger.exception("导出Word失败")
            self._show_error(f"导出失败: {e}")

    def _on_school_search(self):
        results = self.engine.search_schools(
            params=SearchParams(
                keyword=self.school_keyword_var.get().strip(),
                province="" if self.school_prov_var.get() == "全部" else self.school_prov_var.get(),
                nature="" if self.school_nature_var.get() == "全部" else self.school_nature_var.get(),
                level="" if self.school_level_var.get() == "全部" else self.school_level_var.get(),
                f985=self.school_985_var.get(), f211=self.school_211_var.get(),
                dual_class=self.school_dual_var.get(),
                limit=SCHOOL_SEARCH_DISPLAY_LIMIT,
            )
        )

        self.school_result_text.delete("1.0", "end")
        if not results:
            self.school_result_text.insert("1.0", "未找到匹配院校，请调整筛选条件")
            return

        text = f"找到 {len(results)} 所院校\n\n"
        text += "┌────┬────────────────────────────┬────────┬────────┬──────┬──────┬────────┐\n"
        text += "│ #  │ 院校名称                  │ 省份   │ 城市   │ 性质 │ 层次 │ 标签   │\n"
        text += "├────┼────────────────────────────┼────────┼────────┼──────┼──────┼────────┤\n"
        for i, s in enumerate(results, 1):
            tags = build_school_tags(s, include_dual=True)
            text += (f"│{i:3d} │ {s['name'][:24].ljust(24)}│ "
                     f"{s.get('province','')[:6].ljust(6)}│ {s.get('city','')[:6].ljust(6)}│ "
                     f"{s.get('nature','')[:4].ljust(4)}│ {s.get('level','')[:4].ljust(4)}│ {tags.ljust(6)}│\n")
        text += "└────┴────────────────────────────┴────────┴────────┴──────┴──────┴────────┘\n"
        self.school_result_text.insert("1.0", text)

    # ────────────── 方案展示 ──────────────

    def _display_plan(self, plan: dict, user_score: int, user_rank: Optional[int] = None):
        self.plan_text.delete("1.0", "end")

        rank_str = f"位次 {user_rank}" if user_rank else "无位次数据"
        ctrl_bk = self.engine.get_control_score(plan.get("province", ""), plan.get("category", ""), "本科批", self.current_year_var.get())
        ctrl_zk = self.engine.get_control_score(plan.get("province", ""), plan.get("category", ""), "专科批", self.current_year_var.get())
        ctrl_info = ""
        if ctrl_bk:
            ctrl_info = f"\n  控制线：本科批 {ctrl_bk}分 | 专科批 {ctrl_zk}分"
            ctrl_info += "  ⚠️ 未达本科线" if user_score < ctrl_bk else "  ✅ 达本科线"

        eq_text = ""
        if user_rank:
            eq = self.engine.get_equivalent_scores(plan.get("province", ""), plan.get("category", ""), user_score, self.current_year_var.get())
            if eq:
                eq_parts = [f"{y}等同 {s}分" for y, s in sorted(eq.items(), reverse=True)]
                eq_text = f"\n  同比等分（位次 {user_rank}）：{' | '.join(eq_parts)}"

        line_diff_text = ""
        ld = plan.get("line_diff", {})
        if ld.get("line_diff_bk") is not None:
            diff_bk = ld["line_diff_bk"]
            line_diff_text = f"\n  线差：超本科线 {diff_bk}分" if diff_bk >= 0 else f"\n  线差：低于本科线 {abs(diff_bk)}分"

        fallback_text = ""
        fb = plan.get("thresholds", {}).get("fallback_province", "")
        if fb:
            fallback_text = f"\n  ⚠️ 本省无IQR阈值，已借用「{fb}」省参数"

        pref_text = ""
        try:
            preferences = self._build_preferences()
            if self.region_mode_var.get() == "城市圈":
                if preferences.get("cities"):
                    pref_text += f"\n  偏好城市圈：{'、'.join(preferences['cities'][:6])}"
            else:
                if preferences.get("cities"):
                    pref_text += f"\n  偏好省份：{'、'.join(preferences['cities'][:6])}"
            if preferences.get("majors"):
                pref_text += f"\n  偏好专业：{'、'.join(preferences['majors'][:6])}"
        except Exception:
            logger.debug("偏好信息构建失败", exc_info=True)

        thresholds = plan.get("thresholds", {})
        text = (
            f"═══════════════════════════════════════════════════\n"
            f"  星空有你人生规划师 · 志愿填报分析报告\n"
            f"═══════════════════════════════════════════════════\n"
            f"考生信息：\n  省份：{plan.get('province', '')}  |  科类：{plan.get('category', '')}\n"
            f"  分数：{user_score}  |  {rank_str}{eq_text}{line_diff_text}\n"
            f"  模式：{plan.get('mode', '')}  |  波动性：{thresholds.get('volatility', '')}{ctrl_info}{fallback_text}{pref_text}\n\n"
            f"阈值参数（IQR自适应）：\n"
            f"  冲：分数 > 去年线 +{thresholds.get('rush', 25)}分\n"
            f"  稳：分数在去年线 ±{thresholds.get('stable_range', 20)}分\n"
            f"  保：分数 < 去年线 {thresholds.get('safe', -25)}分\n"
            f"  通胀校正：+{thresholds.get('inflation_adj', 0)}分\n\n"
            f"───────────────────────────────────────────────────\n"
        )
        for tier_name, tier_key, prob_range in [
            ("冲刺志愿", "rush", "40-60%"),
            ("稳妥志愿", "stable", "70-85%"),
            ("保底志愿", "safe", "90%+"),
        ]:
            text += format_tier(tier_name, plan.get(tier_key, []), prob_range,
                                tag_builder=build_school_tag_symbol,
                                compare_years=plan.get("compare_years"))

        # 风险提示（来自 gaokao-volunteer-plus）
        risks = plan.get("risks", [])
        if risks:
            text += "⚠️ 风险提示：\n"
            for r in risks:
                text += f"  ● {r}\n"
            text += "\n"

        text += (
            "───────────────────────────────────────────────────\n综合建议：\n"
            "  1. 建议把可填志愿位全部用满，梯度按20%位次差拉开\n"
            "  2. 保底志愿是兜底安全垫，不可省略\n"
            "  3. 服从专业调剂可降低退档风险\n"
            "  4. 查阅目标院校最新招生章程（专业级差/单科要求）\n"
            "  5. 最终以省考试院官方系统为准\n\n"
            "数据来源：内置院校数据(2991所) + lzk.hl.cn投档线 + 用户导入数据\n"
            "标注：★=985  ◆=211  分差=考生分数-院校线（正=高于院校线）\n"
            "═══════════════════════════════════════════════════\n"
            "\n祝你金榜题名，前程似锦！ 🎓\n"
        )
        self.plan_text.insert("1.0", text)
        rush_n = len(plan.get("rush", []))
        stable_n = len(plan.get("stable", []))
        safe_n = len(plan.get("safe", []))
        total_n = rush_n + stable_n + safe_n
        if hasattr(self, '_plan_count_label') and self._plan_count_label.winfo_exists():
            self._plan_count_label.configure(text=f"冲{rush_n}/稳{stable_n}/保{safe_n} = 共{total_n}所")
        self._fill_detail_tab(plan)
        self._auto_subject_analysis(plan)
        self._fill_pool_from_full_range(plan)

    def _fill_detail_tab(self, plan: dict):
        self.detail_text.delete("1.0", "end")
        all_items = plan.get("rush", []) + plan.get("stable", []) + plan.get("safe", [])
        if not all_items:
            self.detail_text.insert("1.0", "暂无方案数据")
            return

        school_name_map = self.engine.school_name_map
        mt_data = self.engine.builtin_data.get("major_toudang", {}).get(
            normalize_province(self.province_var.get()), {})

        text = f"方案中共 {len(all_items)} 所院校详情\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        for i, s in enumerate(all_items, 1):
            school_name = s.get('school', '')
            nature_tag = " [公办]" if s.get("nature") == "公办" else ""
            text += f"{i:2d}. {school_name}{nature_tag}\n"
            text += render_school_detail_text(s, school_name_map, mt_data)
            text += "\n"
        self.detail_text.insert("1.0", text)

    def _auto_subject_analysis(self, plan: dict):
        subjects = [s for s, v in self.subject_vars.items() if v.get()]
        if not subjects:
            return
        result = self.engine.query_subject_major(subjects)
        if not result or "error" in result:
            return
        self._set_text(self.subject_text, format_subject_result(subjects, result))

    @staticmethod
    def _set_text(widget, text: str):
        widget.delete("1.0", "end")
        widget.insert("1.0", text)

    def _show_error(self, message: str):
        self._set_text(self.plan_text, f"❌ 错误\n\n{message}")
        self.status_label.configure(text="生成失败")



class ManualAddDialog(ctk.CTkToplevel):
    """手动添加院校专业录取数据对话框。

    用于补充在招生计划中但联网未能抓取到数据的院校，让用户从院校官网查询后录入。
    """

    def __init__(self, parent, engine, province="黑龙江", on_saved=None):
        super().__init__(parent)
        self.engine = engine
        self.province = province
        self.on_saved = on_saved

        self.title("手动添加院校数据")
        self.geometry(T.WINDOW_DIALOG_MANUAL_ADD)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="手动添加院校专业录取数据",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))
        ctk.CTkLabel(self,
                     text=f"用于补充联网未抓取到数据的院校。请访问院校本科招生网查找{self.province}各专业录取分数与位次，然后录入。",
                     font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY,
                     wraplength=660).pack(pady=(0, T.SPACE_LG))

        self._build_form()
        self._build_existing_list()

        ctk.CTkButton(self, text="保存记录", font=ctk.CTkFont(size=T.FONT_SIZE_H3, weight="bold"),
                       height=36, fg_color=T.COLOR_SUCCESS, hover_color=T.COLOR_SUCCESS_DARK,
                       command=self._on_save).pack(pady=(T.SPACE_LG, T.SPACE_MD))
        ctk.CTkButton(self, text="关闭", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, fg_color=T.COLOR_FOLD_BTN, hover_color=T.COLOR_FOLD_BTN_HOVER,
                       command=self.destroy).pack(pady=(0, T.SPACE_XL))

    def _build_form(self):
        form_frame = ctk.CTkFrame(self, fg_color="transparent")
        form_frame.pack(fill="x", padx=T.SPACE_XXL, pady=(0, T.SPACE_MD))

        row1 = ctk.CTkFrame(form_frame, fg_color="transparent")
        row1.pack(fill="x", pady=(0, T.SPACE_MD))

        ctk.CTkLabel(row1, text="院校名称:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=80, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.school_entry = ctk.CTkEntry(row1, width=300,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                                          placeholder_text="如：广州医科大学")
        self.school_entry.pack(side="left", padx=(0, T.SPACE_LG))

        ctk.CTkLabel(row1, text="科类:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=50, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.category_var = ctk.StringVar(value="物理类")
        ctk.CTkOptionMenu(row1, variable=self.category_var,
                          values=["物理类", "历史类"],
                          width=120, font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left")

        row2 = ctk.CTkFrame(form_frame, fg_color="transparent")
        row2.pack(fill="x", pady=(0, T.SPACE_MD))

        ctk.CTkLabel(row2, text="专业名称:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=80, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.major_entry = ctk.CTkEntry(row2, width=300,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                                          placeholder_text="如：临床医学 / 普通类")
        self.major_entry.pack(side="left", padx=(0, T.SPACE_LG))

        ctk.CTkLabel(row2, text="年份:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=50, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.year_var = ctk.StringVar(value="2025")
        ctk.CTkOptionMenu(row2, variable=self.year_var,
                          values=["2026", "2025", "2024", "2023", "2022", "2021", "2020"],
                          width=120, font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left")

        row3 = ctk.CTkFrame(form_frame, fg_color="transparent")
        row3.pack(fill="x", pady=(0, T.SPACE_MD))

        ctk.CTkLabel(row3, text="最低分:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=80, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.score_entry = ctk.CTkEntry(row3, width=120,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                                          placeholder_text="如：514")
        self.score_entry.pack(side="left", padx=(0, T.SPACE_XL))

        ctk.CTkLabel(row3, text="最低位次:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=70, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.rank_entry = ctk.CTkEntry(row3, width=120,
                                         font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                                         placeholder_text="如：27485")
        self.rank_entry.pack(side="left", padx=(0, T.SPACE_XL))

        ctk.CTkLabel(row3, text="批次:", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                     width=40, anchor="e").pack(side="left", padx=(0, T.SPACE_MD))
        self.batch_var = ctk.StringVar(value="本科批")
        ctk.CTkOptionMenu(row3, variable=self.batch_var,
                          values=["本科批", "本科提前批", "本科一批", "本科二批", "专科批"],
                          width=120, font=ctk.CTkFont(size=T.FONT_SIZE_BODY)).pack(side="left")

    def _build_existing_list(self):
        list_frame = ctk.CTkFrame(self, fg_color="transparent")
        list_frame.pack(fill="both", expand=True, padx=T.SPACE_XXL, pady=(T.SPACE_MD, 0))

        ctk.CTkLabel(list_frame, text="已手动添加的记录:",
                     font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold"),
                     anchor="w").pack(fill="x", pady=(0, T.SPACE_MD))

        self.existing_text = ctk.CTkTextbox(list_frame, height=200,
                                              font=ctk.CTkFont(size=T.FONT_SIZE_SMALL))
        self.existing_text.pack(fill="both", expand=True)
        self._refresh_existing_list()

    def _refresh_existing_list(self):
        self.existing_text.configure(state="normal")
        self.existing_text.delete("1.0", "end")

        records = self.engine.query_manual_schools(self.province)
        if not records:
            self.existing_text.insert("1.0", "暂无手动添加的记录")
        else:
            lines = [f"共 {len(records)} 条手动添加记录：\n"]
            for r in sorted(records, key=lambda x: (x.get("year", ""), x.get("category", ""), x.get("name", "")), reverse=True):
                line = (f"  {r['year']}年 {r['category']} | {r['name']} - {r['major_name']} | "
                        f"分数:{r['min']} 位次:{r['min_section']} | {r['batch']}\n")
                lines.append(line)
            self.existing_text.insert("1.0", "".join(lines))

        self.existing_text.configure(state="disabled")

    def _on_save(self):
        school = self.school_entry.get().strip()
        major = self.major_entry.get().strip()
        score_str = self.score_entry.get().strip()
        rank_str = self.rank_entry.get().strip()
        category = self.category_var.get()
        year = self.year_var.get()
        batch = self.batch_var.get()

        if not school:
            self._show_warning("请输入院校名称")
            return
        if not major:
            self._show_warning("请输入专业名称")
            return
        if not score_str:
            self._show_warning("请输入最低分")
            return
        if not rank_str:
            self._show_warning("请输入最低位次")
            return

        try:
            score = int(score_str)
            rank = int(rank_str)
        except ValueError:
            self._show_warning("分数和位次必须为整数")
            return

        if score < 0 or score > 750:
            self._show_warning("分数应在 0-750 之间")
            return

        if rank < 1:
            self._show_warning("位次应大于 0")
            return

        result = self.engine.add_manual_toudang_record(
            params=ManualRecordParams(
                province=self.province,
                year=year, category=category,
                school_name=school, major_name=major,
                min_score=score, min_section=rank,
                batch=batch,
            )
        )

        if result.get("success"):
            self.school_entry.delete(0, "end")
            self.major_entry.delete(0, "end")
            self.score_entry.delete(0, "end")
            self.rank_entry.delete(0, "end")
            self._refresh_existing_list()
            if self.on_saved:
                self.on_saved()
        else:
            self._show_warning(result.get("message", "保存失败"))

    def _show_warning(self, msg):
        from tkinter import messagebox
        messagebox.showwarning("提示", msg, parent=self)


class UpdateProgressDialog(ctk.CTkToplevel):
    def __init__(self, parent, cancel_callback=None):
        super().__init__(parent)
        self.title("联网数据更新")
        self.geometry(T.WINDOW_DIALOG_UPDATE_PROGRESS)
        self.resizable(False, False)
        self.grab_set()

        self.cancel_callback = cancel_callback

        ctk.CTkLabel(self, text="联网补全数据 - 多源数据整合", font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))
        ctk.CTkLabel(self, text="正在从 kzhiyuan.com 抓取分数线，gaokao.cn 验证校验...", font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY).pack(pady=(0, T.SPACE_XL))

        self.progress = ctk.CTkProgressBar(self, width=450, height=20)
        self.progress.pack(pady=(0, T.SPACE_LG))
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(self, text="准备开始...", font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.status_label.pack(pady=(0, T.SPACE_LG))

        self.log_text = ctk.CTkTextbox(self, width=500, height=220, font=ctk.CTkFont(size=T.FONT_SIZE_SMALL))
        self.log_text.pack(padx=T.SPACE_XL, pady=(0, T.SPACE_LG))
        self.log_text.configure(state="disabled")

        self.cancel_btn = ctk.CTkButton(self, text="取消", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                                         height=30, fg_color=T.COLOR_DANGER_LIGHT, hover_color=T.COLOR_DANGER,
                                         command=self.on_cancel)
        self.cancel_btn.pack(pady=(0, T.SPACE_XL))

    def on_cancel(self):
        if self.cancel_callback:
            self.cancel_callback()

    def update_progress(self, current, total, message):
        if total > 0:
            self.progress.set(current / total)
        else:
            self.progress.set(0)
        self.status_label.configure(text=f"{message} ({current}/{total})")
        self.update()

    def add_log(self, message):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        self.update()


class UpdateResultDialog(ctk.CTkToplevel):
    def __init__(self, parent, result):
        super().__init__(parent)
        self.title("数据补全完成")
        self.geometry(T.WINDOW_DIALOG_UPDATE_RESULT)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="联网数据补全结果", font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))

        sources = result.get('sources', [])
        source_str = " + ".join(sources) if sources else "未知"
        update_time = result.get('update_time', '')

        text = "═══════════════════════════════════════════\n"
        text += "  数据补全补齐情况通报\n"
        text += "═══════════════════════════════════════════\n\n"

        if result.get('canceled'):
            text += "❌ 更新已取消\n\n"
        else:
            text += "✅ 数据补全完成\n\n"
            if update_time:
                text += f"更新时间: {update_time}\n\n"
            text += f"数据源: {source_str}\n\n"

            crawl_results = result.get('crawl_results', [])
            if crawl_results:
                text += "【抓取数据统计】\n"
                gaokao_items = []
                kzy_items = []
                for r in crawl_results:
                    src = r.get('source', '')
                    ft = r.get('filter_type', '')
                    ft_str = f' ({ft})' if ft else ''
                    line = f"  {r['year']}年{ft_str}: {r['record_count']}条记录, {r['school_count']}所院校"
                    if 'kzhiyuan' in src:
                        kzy_items.append(line)
                    else:
                        gaokao_items.append(line)

                if gaokao_items:
                    text += "  [gaokao.cn 阳光高考]\n"
                    text += "\n".join(gaokao_items) + "\n"
                if kzy_items:
                    text += "  [kzhiyuan.com 快志愿]\n"
                    text += "\n".join(kzy_items) + "\n"
                text += "\n"

            integrate = result.get('integrate_result', {})
            if integrate and not integrate.get('canceled'):
                text += "【整合结果】\n"
                text += f"  使用数据文件: {integrate.get('files_used', 0)} 个\n"
                text += f"  新增记录: {integrate.get('added_records', 0)} 条\n"
                text += f"  总记录数: {integrate.get('total_records', 0)} 条\n"
                text += f"  文件大小: {integrate.get('file_size_mb', 0):.1f} MB\n"

                # 补全前后对比
                before_total = integrate.get('before_total', 0)
                after_total = integrate.get('after_total', 0)
                before_schools = integrate.get('before_schools', 0)
                after_schools = integrate.get('after_schools', 0)
                before_rank = integrate.get('before_with_rank', 0)
                after_rank = integrate.get('after_with_rank', 0)

                if after_total != before_total or after_schools != before_schools:
                    text += "\n【补全前后对比】\n"
                    text += f"  总记录数: {before_total} → {after_total} (+{after_total - before_total})\n"
                    text += f"  院校数量: {before_schools} → {after_schools} (+{after_schools - before_schools})\n"
                    text += f"  有位次记录: {before_rank} → {after_rank} (+{after_rank - before_rank})\n"

                # 按年份科类的增量明细
                delta_detail = integrate.get('delta_by_year_cat', {})
                if delta_detail:
                    text += "\n【各年份科类增量明细】\n"
                    for key in sorted(delta_detail.keys(), reverse=True):
                        d = delta_detail[key]
                        text += f"  {key}: {d['before']} → {d['after']} (+{d['delta']})\n"

                schools = integrate.get('schools_by_year', {})
                if schools:
                    text += "\n【院校覆盖情况】\n"
                    for year in sorted(schools.keys(), reverse=True):
                        text += f"  {year}年: {schools[year]} 所院校\n"

                cats = integrate.get('category_by_year', {})
                if cats:
                    text += "\n【科类记录分布】\n"
                    for year in sorted(cats.keys(), reverse=True):
                        cat_info = cats[year]
                        parts = [f"{k}:{v}条" for k, v in cat_info.items()]
                        text += f"  {year}年: {', '.join(parts)}\n"

            text += "\n═══════════════════════════════════════════\n"
            text += "数据来源: gaokao.cn（阳光高考平台） + kzhiyuan.com（快志愿）\n"
            text += "已自动补全位次信息 / 院校信息\n"
            text += "═══════════════════════════════════════════\n"

        self.result_text = ctk.CTkTextbox(self, width=570, height=440, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.result_text.pack(padx=T.SPACE_XL, pady=(T.SPACE_LG, T.SPACE_LG))
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

        ctk.CTkButton(self, text="确定", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class UpdateHistoryDialog(ctk.CTkToplevel):
    def __init__(self, parent, history):
        super().__init__(parent)
        self.title("数据更新历史")
        self.geometry(T.WINDOW_DIALOG_UPDATE_HISTORY)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="数据更新历史记录", font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))
        ctk.CTkLabel(self, text=f"共 {len(history)} 次更新记录（最近50次）", 
                     font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), text_color=T.COLOR_TEXT_TERTIARY).pack(pady=(0, T.SPACE_LG))

        self.history_text = ctk.CTkTextbox(self, width=600, height=420, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.history_text.pack(padx=T.SPACE_XL, pady=(0, T.SPACE_LG))

        text = ""
        if not history:
            text = "暂无更新记录\n\n点击\"联网补全数据\"按钮开始第一次数据更新吧！"
        else:
            for idx, record in enumerate(history):
                update_time = record.get('update_time', record.get('timestamp', '未知'))
                sources = record.get('sources', [])
                source_str = " + ".join(sources) if sources else "未知"
                canceled = record.get('canceled', False)
                
                text += "═══════════════════════════════════════\n"
                text += f"【第 {idx + 1} 次更新】\n"
                text += f"更新时间: {update_time}\n"
                text += f"数据源: {source_str}\n"
                
                if canceled:
                    text += "状态: ❌ 已取消\n"
                else:
                    text += "状态: ✅ 成功\n"
                    integrate = record.get('integrate', {})
                    if integrate:
                        text += "\n【本次更新内容】\n"
                        added = integrate.get('added_records', 0)
                        text += f"  新增记录: {added} 条\n"
                        text += f"  总记录数: {integrate.get('total_records', 0)} 条\n"
                        text += f"  文件大小: {integrate.get('file_size_mb', 0):.1f} MB\n"
                        
                        before_schools = integrate.get('before_schools', 0)
                        after_schools = integrate.get('after_schools', 0)
                        before_total = integrate.get('before_total', 0)
                        after_total = integrate.get('after_total', 0)
                        
                        if after_total != before_total or after_schools != before_schools:
                            text += "\n【更新前后对比】\n"
                            text += f"  总记录数: {before_total} → {after_total} (+{after_total - before_total})\n"
                            text += f"  院校数量: {before_schools} → {after_schools} (+{after_schools - before_schools})\n"
                        
                        delta_detail = integrate.get('delta_by_year_cat', {})
                        if delta_detail:
                            text += "\n【各年份科类增量】\n"
                            for key in sorted(delta_detail.keys(), reverse=True):
                                d = delta_detail[key]
                                delta = d.get('delta', 0)
                                if delta != 0:
                                    text += f"  {key}: +{delta} 条\n"
                        
                        crawl_summary = record.get('crawl_summary', [])
                        if crawl_summary:
                            text += "\n【抓取详情】\n"
                            for item in crawl_summary:
                                src = item.get('source', '')
                                year = item.get('year', '')
                                ft = item.get('filter_type', '')
                                ft_str = f' ({ft})' if ft else ''
                                text += f"  {src} {year}年{ft_str}: {item.get('record_count', 0)}条, {item.get('school_count', 0)}所院校\n"
                
                text += "═══════════════════════════════════════\n\n"

        self.history_text.insert("1.0", text)
        self.history_text.configure(state="disabled")

        ctk.CTkButton(self, text="关闭", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class EolResultDialog(ctk.CTkToplevel):
    def __init__(self, parent, result):
        super().__init__(parent)
        self.title("EOL数据补全结果")
        self.geometry(T.WINDOW_DIALOG_UPDATE_RESULT)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="EOL (gaokao.cn) 数据补全结果",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))

        canceled = result.get('canceled', False)
        error = result.get('error')

        lines = []
        lines.append("═══════════════════════════════════════════")
        lines.append("  EOL 数据补全补齐情况通报")
        lines.append("═══════════════════════════════════════════\n")

        if canceled:
            lines.append("❌ 已取消")
            if error:
                lines.append(f"错误: {error}")
        else:
            lines.append("✅ EOL 数据补全完成\n")
            new_items = result.get('new_items', 0)
            new_mt_items = result.get('new_mt_items', 0)
            new_school_items = result.get('new_school_items', 0)
            tg_rebuilt = result.get('tg_rebuilt', 0)
            api_calls = result.get('api_calls', 0)
            rate_limits = result.get('rate_limits', 0)
            lines.append(f"新增记录: {new_items} 条")
            if new_mt_items:
                lines.append(f"  专业分数线: {new_mt_items} 条")
            if new_school_items:
                lines.append(f"  院校分数线: {new_school_items} 条")
            if tg_rebuilt:
                lines.append(f"  投档组重建: {tg_rebuilt} 条")
            lines.append(f"API调用: {api_calls} 次")
            if rate_limits:
                lines.append(f"触发限速: {rate_limits} 次 (已自动等待)")

        lines.append("")
        data_status = result.get('data_status', {})
        if data_status and not data_status.get('error'):
            lines.append("【现有数据情况】")
            lines.append(f"  数据版本: {data_status.get('version', '?')}")
            lines.append(f"  总记录数: {data_status.get('total_records', 0)} 条")
            lines.append(f"  院校数量: {data_status.get('total_schools', 0)} 所")
            lines.append(f"  投档组分记录: {data_status.get('toudang_groups_records', 0)} 条")
            lines.append(f"  院校库总数: {data_status.get('school_db_total', 0)} 所")
            missing = data_status.get('missing_schools', 0)
            bk_m = data_status.get('bk_missing', 0)
            zk_m = data_status.get('zk_missing', 0)
            lines.append(f"  缺失院校: {missing} 所 (本科{bk_m} + 专科{zk_m})")

            src_counts = data_status.get('source_counts', {})
            if src_counts:
                lines.append("\n  数据来源分布:")
                for src, cnt in sorted(src_counts.items(), key=lambda x: -x[1]):
                    lines.append(f"    {src}: {cnt} 条")

            year_cats = data_status.get('year_cat_counts', {})
            if year_cats:
                lines.append("\n  各年份科类记录分布:")
                for yr in sorted(year_cats.keys(), reverse=True):
                    cats = year_cats[yr]
                    parts = [f"{k}={v}条" for k, v in sorted(cats.items())]
                    lines.append(f"    {yr}年: {', '.join(parts)}")

        lines.append("\n═══════════════════════════════════════════")
        lines.append("数据来源: api.eol.cn (中国教育在线/gaokao.cn)")
        lines.append("═══════════════════════════════════════════")

        text = "\n".join(lines)

        self.result_text = ctk.CTkTextbox(self, width=570, height=420,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.result_text.pack(padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_LG))
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

        ctk.CTkButton(self, text="确定", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class EolSpecialResultDialog(ctk.CTkToplevel):
    def __init__(self, parent, result):
        super().__init__(parent)
        self.title("EOL专业分数线爬取结果")
        self.geometry(T.WINDOW_DIALOG_UPDATE_RESULT)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="EOL 专业分数线爬取结果",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))

        canceled = result.get('canceled', False)
        error = result.get('error')

        lines = []
        lines.append("═══════════════════════════════════════════")
        lines.append("  EOL 专业分数线爬取补齐情况通报")
        lines.append("═══════════════════════════════════════════\n")

        if canceled:
            lines.append("❌ 已取消")
            if error:
                lines.append(f"错误: {error}")
        else:
            lines.append("✅ EOL 专业分数线爬取完成\n")
            added = result.get('eol_special_added', 0)
            duplicates = result.get('eol_special_duplicates', 0)
            pages = result.get('eol_special_pages', 0)
            errors = result.get('eol_special_errors', 0)
            completed = result.get('eol_special_completed', 0)
            total = result.get('eol_special_total', 31)
            lines.append(f"新增记录: {added} 条")
            lines.append(f"重复跳过: {duplicates} 条")
            lines.append(f"爬取页数: {pages} 页")
            if errors:
                lines.append(f"请求错误: {errors} 次")
            lines.append(f"省份进度: {completed}/{total} 省")

            prov_results = result.get('provinces', {})
            if prov_results:
                lines.append("\n  各省详情:")
                for prov_name, prov_data in prov_results.items():
                    pa = prov_data.get('added', 0)
                    pd = prov_data.get('duplicates', 0)
                    pp = prov_data.get('pages', 0)
                    lines.append(f"    {prov_name}: +{pa}条 (dup={pd}, {pp}页)")

        lines.append("")
        data_status = result.get('data_status', {})
        if data_status and not data_status.get('error'):
            lines.append("【现有数据情况】")
            lines.append(f"  数据版本: {data_status.get('version', '?')}")
            lines.append(f"  总记录数: {data_status.get('total_records', 0)} 条")
            lines.append(f"  院校数量: {data_status.get('total_schools', 0)} 所")
            lines.append(f"  投档组分记录: {data_status.get('toudang_groups_records', 0)} 条")

            src_counts = data_status.get('source_counts', {})
            if src_counts:
                lines.append("\n  数据来源分布:")
                for src, cnt in sorted(src_counts.items(), key=lambda x: -x[1]):
                    lines.append(f"    {src}: {cnt} 条")

        lines.append("\n═══════════════════════════════════════════")
        lines.append("数据来源: api.eol.cn score/special (专业分数线)")
        lines.append("═══════════════════════════════════════════")

        text = "\n".join(lines)

        self.result_text = ctk.CTkTextbox(self, width=570, height=420,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.result_text.pack(padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_LG))
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

        ctk.CTkButton(self, text="确定", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class KzyResultDialog(ctk.CTkToplevel):
    def __init__(self, parent, result):
        super().__init__(parent)
        self.title("KZ+EOL数据补充结果")
        self.geometry(T.WINDOW_DIALOG_UPDATE_RESULT)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="KZ+EOL 数据补充结果",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))

        canceled = result.get('canceled', False)
        error = result.get('error')

        lines = []
        lines.append("═══════════════════════════════════════════")
        lines.append("  KZHIYUAN 数据补全补齐情况通报")
        lines.append("═══════════════════════════════════════════\n")

        if canceled:
            lines.append("❌ 已取消")
            if error:
                lines.append(f"错误: {error}")
        else:
            lines.append("✅ KZ+EOL 数据补充完成\n")
            kzy_new_records = result.get('kzy_new_records', 0)
            eol_special_added = result.get('eol_special_added', 0)
            eol_school_added = result.get('eol_school_added', 0)
            tg_rebuilt = result.get('tg_rebuilt', 0)
            new_records = result.get('new_records', 0)
            new_schools = result.get('new_schools', 0)
            total_probed = result.get('total_probed', 0)
            found_data = result.get('found_data', 0)
            api_errors = result.get('api_errors', 0)
            eol_api_calls = result.get('eol_api_calls', 0)
            eol_rate_limits = result.get('eol_rate_limits', 0)
            bk_cov = result.get('bk_covered', 0)
            zk_cov = result.get('zk_covered', 0)
            bk_total = result.get('bk_total', 0)
            zk_total = result.get('zk_total', 0)

            lines.append(f"总新增记录: {new_records} 条")
            lines.append(f"  ├─ kzhiyuan新增: {kzy_new_records} 条 ({new_schools}所院校)")
            lines.append(f"  ├─ EOL专业级新增: {eol_special_added} 条")
            lines.append(f"  └─ EOL院校级新增: {eol_school_added} 条")
            lines.append(f"投档组重建: {tg_rebuilt} 条")
            lines.append(f"kzhiyuan探测: {total_probed}所, 有数据{found_data}所")
            if api_errors:
                lines.append(f"kzhiyuan错误: {api_errors} 次")
            if eol_api_calls:
                lines.append(f"EOL API调用: {eol_api_calls} 次, 限速{eol_rate_limits} 次")
            lines.append(f"当前覆盖: 本科{bk_cov}/{bk_total}, 专科{zk_cov}/{zk_total}")

        lines.append("")
        data_status = result.get('data_status', {})
        if data_status and not data_status.get('error'):
            lines.append("【现有数据情况】")
            lines.append(f"  数据版本: {data_status.get('version', '?')}")
            lines.append(f"  总记录数: {data_status.get('total_records', 0)} 条")
            lines.append(f"  院校数量: {data_status.get('total_schools', 0)} 所")
            lines.append(f"  投档组分记录: {data_status.get('toudang_groups_records', 0)} 条")
            lines.append(f"  院校库总数: {data_status.get('school_db_total', 0)} 所")
            missing = data_status.get('missing_schools', 0)
            bk_m = data_status.get('bk_missing', 0)
            zk_m = data_status.get('zk_missing', 0)
            lines.append(f"  缺失院校: {missing} 所 (本科{bk_m} + 专科{zk_m})")

            src_counts = data_status.get('source_counts', {})
            if src_counts:
                lines.append("\n  数据来源分布:")
                for src, cnt in sorted(src_counts.items(), key=lambda x: -x[1]):
                    lines.append(f"    {src}: {cnt} 条")

            year_cats = data_status.get('year_cat_counts', {})
            if year_cats:
                lines.append("\n  各年份科类记录分布:")
                for yr in sorted(year_cats.keys(), reverse=True):
                    cats = year_cats[yr]
                    parts = [f"{k}={v}条" for k, v in sorted(cats.items())]
                    lines.append(f"    {yr}年: {', '.join(parts)}")

        lines.append("\n═══════════════════════════════════════════")
        lines.append("数据来源: kzhiyuan.com + api.eol.cn")
        lines.append("═══════════════════════════════════════════")

        text = "\n".join(lines)

        self.result_text = ctk.CTkTextbox(self, width=570, height=500,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.result_text.pack(padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_LG))
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

        ctk.CTkButton(self, text="确定", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class KzyNationalResultDialog(ctk.CTkToplevel):
    def __init__(self, parent, result):
        super().__init__(parent)
        self.title("KZHIYUAN全国省份爬取结果")
        self.geometry(T.WINDOW_DIALOG_UPDATE_RESULT)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="KZHIYUAN 全国省份爬取结果",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))

        canceled = result.get('canceled', False)
        error = result.get('error')

        lines = []
        lines.append("═══════════════════════════════════════════")
        lines.append("  KZHIYUAN 全国省份数据补全补齐情况通报")
        lines.append("═══════════════════════════════════════════\n")

        if canceled:
            lines.append("❌ 已取消")
            if error:
                lines.append(f"错误: {error}")
        else:
            lines.append("✅ KZHIYUAN 全国省份爬取完成\n")
            new_items = result.get('new_items', 0)
            new_schools = result.get('new_schools', 0)
            provinces = result.get('provinces', {})

            lines.append(f"总新增记录: {new_items} 条")
            lines.append(f"新增院校: {new_schools} 所")
            lines.append(f"覆盖省份: {len(provinces)} 个\n")

            if provinces:
                lines.append("各省份补全情况:")
                for prov_name, prov_data in sorted(provinces.items(), key=lambda x: -x[1].get('added', 0)):
                    added = prov_data.get('added', 0)
                    schools = prov_data.get('schools', 0)
                    if added > 0:
                        lines.append(f"  {prov_name}: +{added}条, +{schools}所院校")
                    else:
                        lines.append(f"  {prov_name}: 无新增")

        lines.append("")
        data_status = result.get('data_status', {})
        if data_status and not data_status.get('error'):
            lines.append("【现有数据情况】")
            lines.append(f"  数据版本: {data_status.get('version', '?')}")
            lines.append(f"  全国总记录(major_toudang): {data_status.get('national_mt_total', 0)} 条")
            lines.append(f"  全国总记录(toudang_groups): {data_status.get('national_tg_total', 0)} 条")
            lines.append(f"  覆盖省份: {data_status.get('province_count', 0)} 个")
            lines.append(f"  黑龙江记录: {data_status.get('total_records', 0)} 条")
            lines.append(f"  院校数量: {data_status.get('total_schools', 0)} 所")
            lines.append(f"  投档组分记录: {data_status.get('toudang_groups_records', 0)} 条")
            lines.append(f"  院校库总数: {data_status.get('school_db_total', 0)} 所")
            missing = data_status.get('missing_schools', 0)
            bk_m = data_status.get('bk_missing', 0)
            zk_m = data_status.get('zk_missing', 0)
            lines.append(f"  缺失院校: {missing} 所 (本科{bk_m} + 专科{zk_m})")

            province_stats = data_status.get('province_stats', {})
            if province_stats:
                lines.append("\n  各省数据量:")
                for prov_name, ps in sorted(province_stats.items(), key=lambda x: -x[1].get('major_toudang', 0)):
                    mt_cnt = ps.get('major_toudang', 0)
                    cats = ps.get('categories', [])
                    years = ps.get('years', [])
                    cat_str = '/'.join(cats) if cats else '?'
                    year_str = f'{years[0]}-{years[-1]}' if years else '?'
                    lines.append(f"    {prov_name}: {mt_cnt}条 ({cat_str}, {year_str})")

        lines.append("\n═══════════════════════════════════════════")
        lines.append("数据来源: kzhiyuan.com")
        lines.append("═══════════════════════════════════════════")

        text = "\n".join(lines)

        self.result_text = ctk.CTkTextbox(self, width=570, height=600,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.result_text.pack(padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_LG))
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

        ctk.CTkButton(self, text="确定", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class Gk100ResultDialog(ctk.CTkToplevel):
    def __init__(self, parent, result):
        super().__init__(parent)
        self.title("GK100全国数据补全结果")
        self.geometry(T.WINDOW_DIALOG_UPDATE_RESULT)
        self.resizable(False, False)
        self.grab_set()

        ctk.CTkLabel(self, text="GK100 全国数据补全结果",
                     font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")).pack(pady=(T.SPACE_XL, T.SPACE_MD))

        canceled = result.get('canceled', False)
        error = result.get('error')

        lines = []
        lines.append("═══════════════════════════════════════════")
        lines.append("  GK100 全国数据补全补齐情况通报")
        lines.append("═══════════════════════════════════════════\n")

        if canceled:
            lines.append("❌ 已取消")
            if error:
                lines.append(f"错误: {error}")
        else:
            lines.append("✅ GK100 全国数据补全完成\n")
            gk100_added = result.get('gk100_added', 0)
            gk100_pages = result.get('gk100_pages', 0)
            gk100_errors = result.get('gk100_errors', 0)

            lines.append(f"GK100新增记录: {gk100_added} 条")
            lines.append(f"爬取页面: {gk100_pages} 页")
            if gk100_errors:
                lines.append(f"爬取错误: {gk100_errors} 次")

            provinces = result.get('provinces', {})
            if provinces:
                lines.append(f"\n覆盖省份: {len(provinces)} 个")
                lines.append("各省份补全情况:")
                for prov_name, prov_data in sorted(provinces.items(), key=lambda x: -x[1].get('added', 0)):
                    added = prov_data.get('added', 0)
                    if added > 0:
                        lines.append(f"  {prov_name}: +{added}条")
                    else:
                        lines.append(f"  {prov_name}: 无新增")

        lines.append("")
        data_status = result.get('data_status', {})
        if data_status and not data_status.get('error'):
            lines.append("【现有数据情况】")
            lines.append(f"  数据版本: {data_status.get('version', '?')}")
            lines.append(f"  全国总记录(major_toudang): {data_status.get('national_mt_total', 0)} 条")
            lines.append(f"  全国总记录(toudang_groups): {data_status.get('national_tg_total', 0)} 条")
            lines.append(f"  覆盖省份: {data_status.get('province_count', 0)} 个")
            lines.append(f"  黑龙江记录: {data_status.get('total_records', 0)} 条")
            lines.append(f"  院校数量: {data_status.get('total_schools', 0)} 所")
            lines.append(f"  投档组分记录: {data_status.get('toudang_groups_records', 0)} 条")
            lines.append(f"  院校库总数: {data_status.get('school_db_total', 0)} 所")
            missing = data_status.get('missing_schools', 0)
            bk_m = data_status.get('bk_missing', 0)
            zk_m = data_status.get('zk_missing', 0)
            lines.append(f"  缺失院校: {missing} 所 (本科{bk_m} + 专科{zk_m})")

        lines.append("\n═══════════════════════════════════════════")
        lines.append("数据来源: www.gk100.com (高考100)")
        lines.append("═══════════════════════════════════════════")

        text = "\n".join(lines)

        self.result_text = ctk.CTkTextbox(self, width=570, height=600,
                                          font=ctk.CTkFont(size=T.FONT_SIZE_BODY))
        self.result_text.pack(padx=T.SPACE_XL, pady=(T.SPACE_MD, T.SPACE_LG))
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

        ctk.CTkButton(self, text="确定", font=ctk.CTkFont(size=T.FONT_SIZE_BODY),
                       height=30, command=self.destroy).pack(pady=(0, T.SPACE_XL))


class MultiSelectPanel(ctk.CTkFrame):
    def __init__(self, parent, title="", items=None, categorized_items=None,
                 default_selected=None, search_placeholder="搜索...",
                 show_select_all=True, bottom_hint="", on_change=None):
        super().__init__(parent, fg_color="transparent")

        self.title = title
        self.all_items = []
        self.item_vars = {}
        self.categorized_items = categorized_items or {}
        self.bottom_hint = bottom_hint
        self.expanded_groups = {}
        self.on_change = on_change
        
        if items:
            self.all_items = items
        elif categorized_items:
            for cat, its in categorized_items.items():
                self.all_items.extend(its)
                self.expanded_groups[cat] = True
        
        default_selected = default_selected or []
        
        for item in self.all_items:
            self.item_vars[item] = ctk.BooleanVar(value=(item in default_selected))
        
        self._build_ui(search_placeholder, show_select_all)
    
    def _build_ui(self, search_placeholder, show_select_all):
        title_frame = ctk.CTkFrame(self, fg_color="transparent")
        title_frame.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_SM, T.SPACE_XXS))
        
        if self.title:
            ctk.CTkLabel(title_frame, text=self.title, 
                         font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")).pack(side="left", padx=(T.SPACE_MD, 0))
        
        if show_select_all:
            btn_frame = ctk.CTkFrame(title_frame, fg_color="transparent")
            btn_frame.pack(side="right")
            
            ctk.CTkButton(btn_frame, text="全选", font=ctk.CTkFont(size=T.FONT_SIZE_XS),
                          height=22, width=42, command=self._select_all).pack(side="left", padx=(0, T.SPACE_SM))
            ctk.CTkButton(btn_frame, text="清空", font=ctk.CTkFont(size=T.FONT_SIZE_XS),
                          height=22, width=42, command=self._clear_all).pack(side="left")
        
        search_frame = ctk.CTkFrame(self, fg_color="transparent")
        search_frame.pack(fill="x", padx=T.SPACE_MD, pady=(0, T.SPACE_XS))
        
        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._filter_items())
        ctk.CTkEntry(search_frame, textvariable=self.search_var, 
                     placeholder_text=search_placeholder,
                     font=ctk.CTkFont(size=T.FONT_SIZE_SMALL)).pack(fill="x", padx=(T.SPACE_MD, T.SPACE_MD))
        
        self.scroll_frame = ctk.CTkScrollableFrame(self, corner_radius=T.RADIUS_MD, height=180)
        self.scroll_frame.pack(fill="x", padx=T.SPACE_MD, pady=(0, T.SPACE_XXS))
        
        self._render_items()
        
        if self.bottom_hint:
            ctk.CTkLabel(self, text=self.bottom_hint, 
                         font=ctk.CTkFont(size=T.FONT_SIZE_XS), text_color=T.COLOR_TEXT_TERTIARY).pack(anchor="w", padx=T.SPACE_LG, pady=(T.SPACE_XS, T.SPACE_SM))
    
    def _render_items(self, filter_text=""):
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()
        
        filter_text = filter_text.lower().strip()
        
        if self.categorized_items:
            for cat, items in self.categorized_items.items():
                filtered = [i for i in items if filter_text in i.lower()]
                if not filtered:
                    continue
                
                group_frame = ctk.CTkFrame(self.scroll_frame, fg_color=T.COLOR_BG_GROUP, corner_radius=T.RADIUS_SM)
                group_frame.pack(fill="x", padx=(0, 0), pady=(T.SPACE_SM, 0))
                
                header_frame = ctk.CTkFrame(group_frame, fg_color="transparent")
                header_frame.pack(fill="x", padx=(T.SPACE_MD, T.SPACE_MD), pady=(T.SPACE_XS, 0))
                
                arrow = "▼" if self.expanded_groups.get(cat, True) else "▶"
                label = ctk.CTkLabel(header_frame, text=f"{arrow} {cat}", 
                                     font=ctk.CTkFont(size=T.FONT_SIZE_XS, weight="bold"),
                                     text_color=T.COLOR_FOLD_BTN_TEXT, cursor="hand2")
                label.bind("<Button-1>", lambda e, c=cat: self._toggle_group(c))
                label.pack(side="left", anchor="w")
                
                select_btn = ctk.CTkButton(header_frame, text="全选", font=ctk.CTkFont(size=T.FONT_SIZE_XXS),
                                           height=18, width=35, command=lambda c=cat: self._select_group(c))
                select_btn.pack(side="right", padx=(T.SPACE_XS, 0))
                
                clear_btn = ctk.CTkButton(header_frame, text="清空", font=ctk.CTkFont(size=T.FONT_SIZE_XXS),
                                          height=18, width=35, command=lambda c=cat: self._clear_group(c))
                clear_btn.pack(side="right", padx=(T.SPACE_XS, 0))
                
                if self.expanded_groups.get(cat, True):
                    items_frame = ctk.CTkFrame(group_frame, fg_color="transparent")
                    items_frame.pack(fill="x", padx=(T.SPACE_LG, T.SPACE_MD), pady=(0, T.SPACE_SM))

                    col_count = 0
                    for item in filtered:
                        if col_count % 3 == 0:
                            row_frame = ctk.CTkFrame(items_frame, fg_color="transparent")
                            row_frame.pack(fill="x", pady=(0, T.SPACE_XXS))

                        var = self.item_vars[item]
                        chk = ctk.CTkCheckBox(row_frame, text=item, variable=var,
                                              font=ctk.CTkFont(size=T.FONT_SIZE_XS), width=95,
                                              command=self._notify_change)
                        chk.pack(side="left", padx=(0, T.SPACE_SM), pady=0)
                        col_count += 1
        else:
            filtered = [i for i in self.all_items if filter_text in i.lower()]
            items_frame = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
            items_frame.pack(fill="x")
            
            col_count = 0
            for item in filtered:
                if col_count % 3 == 0:
                    row_frame = ctk.CTkFrame(items_frame, fg_color="transparent")
                    row_frame.pack(fill="x", pady=(0, T.SPACE_XXS))
                
                var = self.item_vars[item]
                chk = ctk.CTkCheckBox(row_frame, text=item, variable=var,
                                      font=ctk.CTkFont(size=T.FONT_SIZE_XS), width=85,
                                      command=self._notify_change)
                chk.pack(side="left", padx=(0, T.SPACE_SM), pady=0)
                col_count += 1

    def _notify_change(self):
        """偏好勾选变化后通知外部（用于自动刷新院校池）。"""
        if callable(self.on_change):
            self.on_change()

    def _toggle_group(self, group_name):
        self.expanded_groups[group_name] = not self.expanded_groups.get(group_name, True)
        self._render_items(self.search_var.get())

    def _select_group(self, group_name):
        items = self.categorized_items.get(group_name, [])
        for item in items:
            self.item_vars[item].set(True)
        self._notify_change()

    def _clear_group(self, group_name):
        items = self.categorized_items.get(group_name, [])
        for item in items:
            self.item_vars[item].set(False)
        self._notify_change()

    def _filter_items(self):
        self._render_items(self.search_var.get())

    def _select_all(self):
        for item in self.all_items:
            self.item_vars[item].set(True)
        self._notify_change()

    def _clear_all(self):
        for item in self.all_items:
            self.item_vars[item].set(False)
        self._notify_change()
    
    def get_selected(self):
        return [item for item, var in self.item_vars.items() if var.get()]
    
    def set_selected(self, items):
        for item in self.all_items:
            self.item_vars[item].set(item in items)

