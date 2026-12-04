"""
高考志愿填报助手 - GUI：方案面板逻辑 Mixin

将 gui.py 中与「冲稳保方案」/「手选志愿」相关的界面构建与
事件处理逻辑提取至此模块，降低 gui.py 单文件复杂度。

由 GaokaoApp 通过多重继承混入使用：
    class GaokaoApp(..., PlanPanelMixin, ctk.CTk): ...
"""
from __future__ import annotations

import customtkinter as ctk

from .config_paths import (
    DEFAULT_LOWER_OFFSET,
    DEFAULT_UPPER_OFFSET,
    SELECTED_BG_COLOR,
    TIER_COLORS,
    VOL_SELECTED_BG_COLOR,
)
from .design_tokens import Token as T
from .models import ScoreRangeParams
from .utils import format_diff, normalize_province


class PlanPanelMixin:
    """冲稳保方案面板与手选志愿面板的 UI 构建及事件处理。"""

    # ────────────── 方案面板构建 ──────────────

    def _build_plan_panel(self, parent):
        plan_frame = ctk.CTkFrame(parent)
        plan_frame.pack(fill="both", expand=True, padx=T.SPACE_LG, pady=T.SPACE_LG)

        plan_header = ctk.CTkFrame(plan_frame, fg_color="transparent")
        plan_header.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_XS))
        ctk.CTkLabel(
            plan_header, text="冲稳保方案",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")
        ).pack(side="left")
        # 方案条数摘要：切页后第一眼要看到结果规模，故用正文粗体主色而非小号灰字
        self._plan_count_label = ctk.CTkLabel(
            plan_header, text="",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold"),
            text_color=T.COLOR_TEXT_PRIMARY,
        )
        self._plan_count_label.pack(side="left", padx=T.SPACE_SM)

        # 方案显示区域
        self.plan_text = ctk.CTkTextbox(
            plan_frame, font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        )
        self.plan_text.pack(fill="both", expand=True, padx=T.SPACE_XL, pady=(0, T.SPACE_MD))

        # 导出区域
        export_frame = ctk.CTkFrame(plan_frame, fg_color="transparent")
        export_frame.pack(fill="x", padx=T.SPACE_XL, pady=T.SPACE_MD)
        self.export_detail_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            export_frame, text="导出含院校详情", variable=self.export_detail_var,
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkButton(
            export_frame, text="导出志愿表(Word)",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold"),
            height=36, fg_color=T.COLOR_SUCCESS, hover_color=T.COLOR_SUCCESS_DARK,
            command=self._on_export_word
        ).pack(side="left", padx=T.SPACE_LG)

        # 方案 Tab 由懒构建机制创建，欢迎文本在此补写（原 _build_ui 末尾调用）
        self._show_welcome()

    # ────────────── 志愿面板构建 ──────────────

    def _build_volunteer_panel(self, parent):
        self.volunteer_items: list[dict] = []
        self.pool_entries: list[dict] = []

        top_frame = ctk.CTkFrame(parent)
        top_frame.pack(fill="x", padx=T.SPACE_LG, pady=(T.SPACE_LG, T.SPACE_MD))
        ctk.CTkLabel(
            top_frame, text="手选志愿",
            font=ctk.CTkFont(size=T.FONT_SIZE_H1, weight="bold")
        ).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkButton(
            top_frame, text="添加勾选院校", width=100, height=28,
            command=self._on_add_pool_to_volunteer
        ).pack(side="left", padx=T.SPACE_LG)
        ctk.CTkButton(
            top_frame, text="清空志愿", width=80, height=28,
            fg_color=T.COLOR_DANGER, hover_color=T.COLOR_DANGER_DARK,
            command=self._on_clear_volunteer
        ).pack(side="left", padx=T.SPACE_MD)
        ctk.CTkButton(
            top_frame, text="导出志愿", width=80, height=28,
            fg_color=T.COLOR_PRIMARY, hover_color=T.COLOR_PRIMARY_DARK,
            command=self._on_export_volunteer
        ).pack(side="left", padx=T.SPACE_MD)

        filter_frame = ctk.CTkFrame(parent)
        filter_frame.pack(fill="x", padx=T.SPACE_LG, pady=(0, T.SPACE_MD))
        ctk.CTkLabel(
            filter_frame, text="考生分数:",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_score_var = ctk.StringVar(value="")
        ctk.CTkEntry(
            filter_frame, textvariable=self._pool_score_var, width=60,
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY), placeholder_text="输入分数"
        ).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(
            filter_frame, text="科类:",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_category_var = ctk.StringVar(value="物理类")
        ctk.CTkOptionMenu(
            filter_frame, variable=self._pool_category_var,
            values=["物理类", "历史类"], width=80,
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(
            filter_frame, text="上浮:",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_upper_var = ctk.StringVar(value=str(DEFAULT_UPPER_OFFSET))
        ctk.CTkEntry(
            filter_frame, textvariable=self._pool_upper_var, width=40,
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkLabel(
            filter_frame, text="下探:",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=(T.SPACE_LG, T.SPACE_XS))
        self._pool_lower_var = ctk.StringVar(value=str(DEFAULT_LOWER_OFFSET))
        ctk.CTkEntry(
            filter_frame, textvariable=self._pool_lower_var, width=40,
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY)
        ).pack(side="left", padx=T.SPACE_XS)
        ctk.CTkButton(
            filter_frame, text="🔍 筛选院校池", width=100, height=28,
            fg_color=T.COLOR_SUCCESS, hover_color=T.COLOR_SUCCESS_DARK,
            command=self._on_filter_pool_by_score
        ).pack(side="left", padx=T.SPACE_LG)
        self._pool_count_label = ctk.CTkLabel(
            filter_frame, text="",
            font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
            text_color=T.COLOR_TEXT_TERTIARY
        )
        self._pool_count_label.pack(side="left", padx=T.SPACE_MD)

        content = ctk.CTkFrame(parent)
        content.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)

        pool_frame = ctk.CTkFrame(content)
        pool_frame.pack(side="left", fill="both", expand=True, padx=(0, T.SPACE_SM))
        pool_header = ctk.CTkFrame(pool_frame, fg_color="transparent")
        pool_header.pack(fill="x", padx=T.SPACE_MD, pady=(T.SPACE_MD, T.SPACE_XS))
        ctk.CTkLabel(
            pool_header, text="院校池（点击行选中，再点添加）",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")
        ).pack(side="left")
        self._pool_vol_count_label = ctk.CTkLabel(
            pool_header, text="",
            font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
            text_color=T.COLOR_TEXT_TERTIARY
        )
        self._pool_vol_count_label.pack(side="left", padx=T.SPACE_SM)
        ctk.CTkButton(
            pool_header, text="全选", width=50, height=24,
            command=self._on_pool_select_all
        ).pack(side="right", padx=T.SPACE_XS)
        ctk.CTkButton(
            pool_header, text="全不选", width=50, height=24,
            command=self._on_pool_deselect_all
        ).pack(side="right", padx=T.SPACE_XS)
        self.pool_text = ctk.CTkTextbox(
            pool_frame, font=ctk.CTkFont(size=T.FONT_SIZE_SMALL), height=400
        )
        self.pool_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)
        self.pool_text._textbox.bind("<Button-1>", self._on_pool_click)
        self.pool_selected: set[int] = set()
        self.pool_line_map: dict[int, dict] = {}

        vol_frame = ctk.CTkFrame(content)
        vol_frame.pack(side="right", fill="both", expand=True, padx=(T.SPACE_SM, 0))
        ctk.CTkLabel(
            vol_frame, text="已选志愿",
            font=ctk.CTkFont(size=T.FONT_SIZE_BODY, weight="bold")
        ).pack(side="left", pady=(T.SPACE_MD, T.SPACE_XS), padx=T.SPACE_MD)
        self._vol_count_label = ctk.CTkLabel(
            vol_frame, text="",
            font=ctk.CTkFont(size=T.FONT_SIZE_SMALL),
            text_color=T.COLOR_TEXT_TERTIARY
        )
        self._vol_count_label.pack(side="left", pady=(T.SPACE_MD, T.SPACE_XS))
        vol_btn_frame = ctk.CTkFrame(vol_frame, fg_color="transparent")
        vol_btn_frame.pack(fill="x", padx=T.SPACE_MD)
        ctk.CTkButton(
            vol_btn_frame, text="删除选中", width=70, height=24,
            command=self._on_delete_volunteer_selected
        ).pack(side="right", padx=T.SPACE_XS)
        ctk.CTkButton(
            vol_btn_frame, text="清空全部", width=70, height=24,
            command=self._on_clear_volunteer
        ).pack(side="right", padx=T.SPACE_XS)
        self.volunteer_text = ctk.CTkTextbox(
            vol_frame, font=ctk.CTkFont(size=T.FONT_SIZE_BODY), height=400
        )
        self.volunteer_text.pack(fill="both", expand=True, padx=T.SPACE_MD, pady=T.SPACE_MD)
        self.volunteer_text._textbox.bind("<Button-1>", self._on_volunteer_click)
        self.volunteer_selected: set[int] = set()

    # ────────────── 院校池填充与筛选 ──────────────

    def _fill_pool(self, plan: dict):
        if "手选志愿" not in getattr(self, "_built_tabs", set()):
            return  # Tab 未构建（后台分批中），构建时会用当前方案回填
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
            for _idx, entry in enumerate(entries):
                school = entry.get("school", "未知")
                major = entry.get("major", "")
                group = entry.get("group", "")
                diff_str = format_diff(entry.get('diff'), entry.get('rank_ratio'))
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

    # ────────────── 院校池点击与选择 ──────────────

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
        if "手选志愿" not in getattr(self, "_built_tabs", set()):
            return  # Tab 未构建，无高亮可刷新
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

    # ────────────── 已选志愿操作 ──────────────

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
            diff_str = format_diff(entry.get('diff'), entry.get('rank_ratio'))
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
            diff_str = format_diff(entry.get('diff'), entry.get('rank_ratio'))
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
