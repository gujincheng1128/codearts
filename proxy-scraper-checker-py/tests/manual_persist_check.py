"""Functional test: the GUI App saves and restores its session state.

Runs the real App against a hidden root, simulates a close (save), then
starts a fresh App and verifies everything came back.
"""

import json
import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, r"G:\CodeArts\gz\proxy-scraper-checker-py")

WORK = Path(__file__).parent / "session-work"


def main() -> int:
    import os

    os.makedirs(WORK, exist_ok=True)
    os.chdir(WORK)  # state file lands here (cwd for non-frozen)
    from proxy_scraper_checker import persist
    from proxy_scraper_checker.gui import App

    # --- first session: tweak the choices, log a line, close -------------
    root = tk.Tk()
    root.withdraw()
    app = App(root)
    app.config_var.set(r"F:\CG\my-config.toml")
    app.protocol_var.set("socks5")
    app.level_var.set("匿名")
    app.log_lines.append("11:00:00 INFO 测试日志行")
    app.output_dir = r"F:\CG\out"
    app.output_var.set(f"输出目录：{app.output_dir}")
    app._save_session()
    root.destroy()

    saved = persist.load_state()
    assert saved["config_path"] == r"F:\CG\my-config.toml", saved
    assert saved["default_protocol"] == "socks5"
    assert saved["level"] == "匿名"
    assert saved["log_tail"] == ["11:00:00 INFO 测试日志行"]
    assert saved["output_dir"] == r"F:\CG\out"
    print("session 1 saved:", json.dumps({k: saved[k] for k in
          ("config_path", "default_protocol", "level", "output_dir")}, ensure_ascii=False))

    # --- second session: a fresh App restores everything -----------------
    root2 = tk.Tk()
    root2.withdraw()
    app2 = App(root2)
    assert app2.config_var.get() == r"F:\CG\my-config.toml"
    assert app2.protocol_var.get() == "socks5"
    assert app2.level_var.get() == "匿名"
    assert "输出目录：F:\\CG\\out" in app2.output_var.get()
    log_text = app2.log_text.get("1.0", "end").strip()
    assert "测试日志行" in log_text, log_text
    print("session 2 restored: config/protocol/level/output/log all back")
    root2.destroy()
    print("PERSIST OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
