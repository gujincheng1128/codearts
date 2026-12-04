"""v1.2.0 tests: continuous-scrape flag persistence + manual save."""

import contextlib
import tkinter as tk

import pytest

from proxy_pool_studio import persist
from proxy_pool_studio.gui import _sleep_until, SCRAPE_ROUND_GAP_SECONDS

pytest.importorskip("tkinter")


def _make_app(monkeypatch, tmp_path):
    import asyncio

    from proxy_pool_studio.gui import App

    state_file = tmp_path / "session_state.json"
    monkeypatch.setattr(persist, "state_path", lambda: state_file)
    root = tk.Tk()
    root.withdraw()
    return root, App(root), state_file


def _safe_destroy(root) -> None:
    with contextlib.suppress(tk.TclError):
        root.destroy()


def test_continuous_flag_and_save_button_roundtrip(tmp_path, monkeypatch):
    root, app, state_file = _make_app(monkeypatch, tmp_path)
    try:
        app.continuous_var.set(False)
        app._save_session()
    finally:
        _safe_destroy(root)

    data = persist.load_state(state_file)
    assert data["continuous"] is False

    root2, app2, _ = _make_app(monkeypatch, tmp_path)
    try:
        assert app2.continuous_var.get() is False
        # 手动保存按钮的核心路径：写盘成功且不抛异常
        app2._save_now()
        assert persist.load_state(state_file).get("continuous") is False
    finally:
        _safe_destroy(root2)


def test_sleep_until_returns_early_on_cancel():
    async def scenario():
        import asyncio

        event = asyncio.Event()
        loop = asyncio.get_running_loop()
        loop.call_later(0.05, event.set)
        start = loop.time()
        await _sleep_until(event, SCRAPE_ROUND_GAP_SECONDS)
        return loop.time() - start

    import asyncio

    elapsed = asyncio.run(scenario())
    # 5 秒的间隔在 0.05 秒事件触发后立即返回
    assert elapsed < 1.0


def test_default_continuous_is_on(tmp_path, monkeypatch):
    root, app, _ = _make_app(monkeypatch, tmp_path)
    try:
        assert app.continuous_var.get() is True
    finally:
        _safe_destroy(root)
