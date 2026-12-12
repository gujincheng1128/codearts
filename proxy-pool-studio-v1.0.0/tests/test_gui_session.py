"""GUI session-persistence tests: save on close, restore on restart, and
pool operations while idle must not stomp the previous run's summary."""

import contextlib
import tkinter as tk

import pytest

from proxy_pool_studio import persist

pytest.importorskip("tkinter")


def _make_app(monkeypatch, tmp_path):
    from proxy_pool_studio.gui import App

    state_file = tmp_path / "session_state.json"
    monkeypatch.setattr(persist, "state_path", lambda: state_file)
    root = tk.Tk()
    root.withdraw()
    return root, App(root), state_file


def _safe_destroy(root) -> None:
    with contextlib.suppress(tk.TclError):
        root.destroy()


def test_gui_session_roundtrip(tmp_path, monkeypatch):
    root, app, state_file = _make_app(monkeypatch, tmp_path)
    try:
        app.config_var.set(r"F:\CG\my-config.toml")
        app.protocol_var.set("socks5")
        app.level_var.set("匿名")
        app.log_lines.append("11:00:00 INFO 测试日志行")
        app.output_dir = r"F:\CG\out"
        app.output_var.set(f"输出目录：{app.output_dir}")
        app._save_session()
    finally:
        _safe_destroy(root)

    assert state_file.exists()
    data = persist.load_state(state_file)
    assert data["config_path"] == r"F:\CG\my-config.toml"
    assert data["default_protocol"] == "socks5"
    assert data["level"] == "匿名"
    assert data["log_tail"] == ["11:00:00 INFO 测试日志行"]

    # A fresh app restores everything.
    root2, app2, _ = _make_app(monkeypatch, tmp_path)
    try:
        assert app2.config_var.get() == r"F:\CG\my-config.toml"
        assert app2.protocol_var.get() == "socks5"
        assert app2.level_var.get() == "匿名"
        assert "输出目录：F:\\CG\\out" in app2.output_var.get()
        assert "测试日志行" in app2.log_text.get("1.0", "end")
        assert app2._last_run_snapshot is None  # no run happened yet
    finally:
        _safe_destroy(root2)


def test_pool_op_while_idle_keeps_last_run_summary(tmp_path, monkeypatch):
    root, app, state_file = _make_app(monkeypatch, tmp_path)
    try:
        # A run finished; its summary is what must survive later idle saves.
        app.state.finish("Saved 5 proxies to ./out", ok=True)
        app._save_session()
        assert persist.load_state(state_file)["last_run"]["message"] == \
            "Saved 5 proxies to ./out"

        # Now the run is over; a pool operation saves while idle...
        app.state.reset()
        app._save_session()
        data = persist.load_state(state_file)
        # ...and the previous summary is preserved, not stomped with empty counters.
        assert data["last_run"]["message"] == "Saved 5 proxies to ./out"
        assert data["last_run"]["stage"] == "done"
    finally:
        _safe_destroy(root)


def test_restored_banner_survives_idle_polls(tmp_path, monkeypatch):
    root, app, _ = _make_app(monkeypatch, tmp_path)
    try:
        app.state.finish("Saved 5 proxies", ok=True)
        app._save_session()
    finally:
        _safe_destroy(root)

    root2, app2, _ = _make_app(monkeypatch, tmp_path)
    try:
        assert app2._restored_banner is True
        assert "上次：" in app2.stage_var.get()
        # Idle polls keep the banner; a real run clears it.
        assert app2.state.snapshot()["stage"] == "idle"
        app2._update_stage_label(app2.state.snapshot())
        assert "上次：" in app2.stage_var.get()  # banner survives idle polls
        app2.state.set_stage(app2.state.SCRAPING)
        app2._update_stage_label(app2.state.snapshot())
        assert app2._restored_banner is False
        assert "抓取来源中" in app2.stage_var.get()
    finally:
        _safe_destroy(root2)

def test_session_save_uses_geometry_cache(tmp_path, monkeypatch):
    """Saves must read the cached geometry, never call tkinter.

    Worker threads call _save_session() (one save per continuous-scrape
    round), and tkinter is not thread-safe: winfo_geometry() from a worker
    thread is undefined behaviour. The cache is refreshed by the GUI-thread
    poller instead.
    """
    root, app, state_file = _make_app(monkeypatch, tmp_path)
    try:
        app._geometry_cache = "900x700"
        app._save_session()
        data = persist.load_state(state_file)
        assert data["geometry"] == "900x700"
        assert data["ui_layout"] == "compact-v2"
    finally:
        _safe_destroy(root)
