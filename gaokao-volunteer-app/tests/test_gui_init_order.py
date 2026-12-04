"""
GUI 初始化顺序回归测试（无显示环境，mock customtkinter）。

背景：gui.py 重构后，_build_profile_panel 在 region_mode_var 创建之前调用
_load_user_preferences，而后者对 region_mode_var 执行 .set() 导致启动崩溃
（仅在存在 user_preferences.json 时触发）。本测试在无显示器环境下复现该路径，
确保：
  1) _load_user_preferences 在 region_mode_var 尚未创建时不会抛 AttributeError；
  2) 已保存的地域模式在 region_mode_var 建好后能被正确恢复。
"""
import json
import unittest.mock as mock

import pytest


class _Var:
    """极简 tkinter 变量替身，支持 get/set/trace_add。"""

    def __init__(self, value=""):
        self._v = value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v

    def trace_add(self, *a, **k):  # noqa: D401 - 兼容 tkinter 接口
        return None


def _make_fake_ctk():
    """构造一个 customtkinter 替身：StringVar/BooleanVar 返回 _Var，
    其余控件一律返回 MagicMock（支持 .pack/.configure 等链式调用）。"""
    ctk = mock.MagicMock()

    def _strvar(*a, **k):
        return _Var(k.get("value", ""))

    ctk.StringVar.side_effect = _strvar
    ctk.BooleanVar.side_effect = lambda *a, **k: _Var(k.get("value", False))
    ctk.CTkFont.return_value = object()
    return ctk


@pytest.fixture
def patched_gui(tmp_path):
    """patch 掉 ctk / MultiSelectPanel / USER_DATA_DIR，返回 (gui 模块, tmp_path)。"""
    from gaokao_app import gui

    fake_ctk = _make_fake_ctk()
    with mock.patch.object(gui, "ctk", fake_ctk), \
         mock.patch.object(gui, "MultiSelectPanel", mock.MagicMock()), \
         mock.patch.object(gui, "USER_DATA_DIR", tmp_path):
        yield gui, tmp_path


def _make_app(gui):
    """绕过 __init__ 构造实例，仅置空 builtin_data（被测方法不依赖 engine）。"""
    app = gui.GaokaoApp.__new__(gui.GaokaoApp)
    app.builtin_data = {}
    return app


def test_load_prefs_with_region_mode_does_not_require_var(patched_gui):
    """存在含 region_mode 的偏好文件时，_load_user_preferences 不应崩溃。"""
    gui, tmp_path = patched_gui
    (tmp_path / "user_preferences.json").write_text(
        json.dumps({
            "region_mode": "城市圈",
            "provinces": ["黑龙江"],
            "cities": ["哈尔滨"],
            "majors": ["计算机"],
        }),
        encoding="utf-8",
    )

    app = _make_app(gui)
    # 关键断言：region_mode_var 此时尚未创建，调用不得抛 AttributeError
    prefs = app._load_user_preferences()

    assert prefs.get("region_mode") == "城市圈"
    assert prefs.get("provinces") == ["黑龙江"]


def test_build_region_preference_restores_saved_mode(patched_gui):
    """_build_region_preference 在 region_mode_var 建好后应用已保存模式。"""
    gui, tmp_path = patched_gui
    saved = {
        "region_mode": "城市圈",
        "provinces": ["黑龙江"],
        "cities": ["哈尔滨"],
        "majors": ["计算机"],
    }

    app = _make_app(gui)
    # 确保 _apply_region_mode_visibility 内部 getattr 能拿到面板引用
    app.province_panel = mock.MagicMock()
    app._city_panel = mock.MagicMock()

    app._build_region_preference(mock.MagicMock(), saved)

    assert app.region_mode_var.get() == "城市圈"


def test_build_region_preference_default_when_no_saved_mode(patched_gui):
    """无 region_mode 偏好时，默认保持「省份」模式。"""
    gui, tmp_path = patched_gui
    app = _make_app(gui)
    app.province_panel = mock.MagicMock()
    app._city_panel = mock.MagicMock()

    app._build_region_preference(mock.MagicMock(), {})

    assert app.region_mode_var.get() == "省份"


def test_load_prefs_no_file_returns_empty(patched_gui):
    """无偏好文件时返回空字典且不抛异常。"""
    gui, tmp_path = patched_gui
    app = _make_app(gui)
    assert app._load_user_preferences() == {}
