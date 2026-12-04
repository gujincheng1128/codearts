# -*- coding: utf-8 -*-
"""Headless 验证：GaokaoApp 实例化后看门狗专用 updater 真实存在（消除 ctk 代理报错根因）。

与 test_gui_smoke 一致，仅 patch ctk.CTk 以避免真实建窗口；其余 ctk 组件保持真实导入。
"""
from unittest.mock import MagicMock, patch


def test_app_has_watchdog_updater_attr():
    with patch("gaokao_app.gui.ctk.CTk") as MockCTk:
        MockCTk.return_value = MagicMock()
        from gaokao_app.data_loader import _empty_data
        from gaokao_app.data_updater import DataUpdater
        from gaokao_app.engine import GaokaoEngine
        from gaokao_app.gui import GaokaoApp

        app = GaokaoApp(GaokaoEngine(_empty_data()), _empty_data())

        # 关键断言：watchdog_updater 是真实实例属性（不再被 ctk 代理到 tkapp）
        assert hasattr(app, 'watchdog_updater'), "app 缺少 watchdog_updater 属性（根因未消除）"
        assert isinstance(app.watchdog_updater, DataUpdater), "watchdog_updater 不是 DataUpdater 实例"
        assert hasattr(app.watchdog_updater, 'start_watchdog')
        assert hasattr(app.watchdog_updater, 'stop_watchdog')
        assert hasattr(app.watchdog_updater, '_watchdog_log_lines')

        # 模拟点击切换：start 应返回 True，stop 后标志复位
        called = {"started": False}
        orig = app.watchdog_updater._watchdog_loop
        app.watchdog_updater._watchdog_loop = lambda: called.__setitem__("started", True)
        try:
            ok = app.watchdog_updater.start_watchdog(poll_sec=1)
            assert ok is True, "start_watchdog 返回非 True"
            assert app.watchdog_updater.watchdog_running is True
            app.watchdog_updater.stop_watchdog()
            assert app.watchdog_updater.watchdog_running is False
        finally:
            app.watchdog_updater._watchdog_loop = orig
