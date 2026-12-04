"""
高考志愿填报助手 - GUI：学信网 (CHSI) 相关 UI 逻辑 Mixin

将 gui.py 中与学信网数据爬取相关的界面构建与凭证处理逻辑
提取至此模块，降低 gui.py 单文件复杂度。

由 GaokaoApp 通过多重继承混入使用：
    class GaokaoApp(CHSIMixin, ctk.CTk): ...
"""
from __future__ import annotations

import customtkinter as ctk

from .design_tokens import Token as T


class CHSIMixin:
    """学信网数据源相关 UI 构建与凭证安全处理。"""

    # ────────────── 学信网 UI 行构建 ──────────────

    def _build_chsi_row(self, parent) -> None:
        """构建「数据管理」面板中的学信网爬取行。

        包含：用户名输入框、密码输入框（show="*" 遮掩）、爬取按钮。
        调用方需在 parent 中已有 self._data_info_frame 等上下文。
        """
        chsi_row = ctk.CTkFrame(parent, fg_color="transparent")
        chsi_row.pack(fill="x", padx=T.SPACE_XL, pady=(0, T.SPACE_SM))
        chsi_row.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="chsi")

        ctk.CTkLabel(
            chsi_row, text="学信网", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, sticky="w")

        self._chsi_username_var = ctk.StringVar(value="")
        ctk.CTkEntry(
            chsi_row,
            textvariable=self._chsi_username_var,
            width=100,
            placeholder_text="手机号",
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=1, sticky="ew", padx=(2, 2))

        self._chsi_password_var = ctk.StringVar(value="")
        ctk.CTkEntry(
            chsi_row,
            textvariable=self._chsi_password_var,
            width=80,
            placeholder_text="密码",
            show="*",
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=2, sticky="ew", padx=(0, 2))

        ctk.CTkButton(
            chsi_row,
            text="学信网爬取",
            font=ctk.CTkFont(size=13, weight="bold"),
            height=28,
            fg_color=T.COLOR_DANGER,
            hover_color=T.COLOR_DANGER_DARK,
            command=lambda: self._crawlers["chsi"].start(),
        ).grid(row=0, column=3, sticky="ew")

    # ────────────── 学信网凭证安全处理 ──────────────

    def _fetch_chsi_with_credential_clear(self, updater) -> None:
        """获取学信网凭证并立即清零，避免明文长期驻留内存。

        用户名/密码仅在本次请求期间保留，调用完成后立即将密码
        StringVar 置空，降低内存泄漏或意外转储时的明文暴露风险。
        """
        username = (
            self._chsi_username_var.get()
            if hasattr(self, "_chsi_username_var")
            else ""
        )
        password = (
            self._chsi_password_var.get()
            if hasattr(self, "_chsi_password_var")
            else ""
        )
        # 使用后立即清零密码
        if hasattr(self, "_chsi_password_var"):
            self._chsi_password_var.set("")
        updater.fetch_chsi_full(username=username, password=password)
