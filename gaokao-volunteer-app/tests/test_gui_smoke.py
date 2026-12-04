"""
高考志愿填报助手 - GUI / 打包冒烟测试

在无显示环境下验证 GUI 模块可被正确导入、类可实例化（不实际创建 Tk 窗口），
以及版本号已正确递增。确保打包后运行环境的基础正确性。
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))



class TestGuiImportSmoke:
    def test_gui_module_imports(self):
        # GUI 依赖 customtkinter，导入不触发 Tk 主循环即可
        import gaokao_app.gui as gui
        assert hasattr(gui, "GaokaoApp")

    def test_app_class_instantiable_without_mainloop(self):
        # 用 mock 替换 customtkinter.CTk 避免真实创建窗口
        with patch("gaokao_app.gui.ctk.CTk") as MockCTk:
            MockCTk.return_value = MagicMock()
            from gaokao_app.data_loader import _empty_data
            from gaokao_app.engine import GaokaoEngine
            from gaokao_app.gui import GaokaoApp
            app = GaokaoApp(GaokaoEngine(_empty_data()), _empty_data())
            assert app is not None

    def test_version_incremented(self):
        """版本号须为合法语义化版本，且不低于下方 MIN_VERSION 基线。

        旧写法硬编码精确版本，每次递增若漏跑同步脚本，断言就永久落后于
        真实版本（曾在版本差多个补丁号后才被发现）。改为「最低版本 +
        格式校验」，既不阻断正常递增，又能拦住版本回退与格式破坏。
        """
        import re

        from gaokao_app.config_paths import __version__
        MIN_VERSION = (3, 13, 94)  # 递增基线：仅允许 ≥ 此版本，勿随每次发版改动
        assert re.fullmatch(r"\d+\.\d+\.\d+", __version__), f"版本号格式非法: {__version__}"
        cur = tuple(int(x) for x in __version__.split("."))
        assert cur >= MIN_VERSION, f"版本号过低（可能回退）: {__version__}"

    def test_data_updater_safe_json_get_exists(self):
        from gaokao_app.data_loader import _empty_data
        from gaokao_app.data_updater import DataUpdater
        u = DataUpdater(_empty_data())
        assert callable(getattr(u, "_safe_json_get", None))
