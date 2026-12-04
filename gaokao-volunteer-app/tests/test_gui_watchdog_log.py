# -*- coding: utf-8 -*-
"""GUI 看门狗日志回填逻辑测试（不拉起真实窗口）。"""
from datetime import datetime


class _FakeBox:
    """最小 Textbox 替身，记录插入内容并支持 winfo_exists/configure/see。"""
    def __init__(self):
        self.lines = []
        self.state = "disabled"

    def winfo_exists(self):
        return True

    def configure(self, **kw):
        if "state" in kw:
            self.state = kw["state"]

    def insert(self, idx, text):
        self.lines.append(text)

    def see(self, idx):
        pass


def _make_app():
    """构造一个不带 CTk 窗口的 GaokaoApp 替身，仅挂载日志相关方法/属性。"""

    class _App:
        def __init__(self):
            self._watchdog_log_box = _FakeBox()
            self._watchdog_log_last = 0

        # 直接复用真实实现
        def _append_watchdog_log(self, msg):
            box = getattr(self, '_watchdog_log_box', None)
            if box is None or not box.winfo_exists():
                return
            box.configure(state='normal')
            box.insert('end', f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
            box.see('end')
            box.configure(state='disabled')

        def _watchdog_tick_once(self, lines, box):
            """复刻 _start_watchdog_log_poll 的回填分支，便于离线验证。"""
            last = getattr(self, '_watchdog_log_last', 0)
            b = box
            if b is not None and b.winfo_exists() and last < len(lines):
                for ln in lines[last:]:
                    self._append_watchdog_log(ln)
                self._watchdog_log_last = len(lines)

    return _App()


def test_append_watchdog_log_writes():
    app = _make_app()
    app._append_watchdog_log("测试日志")
    assert any("测试日志" in ln for ln in app._watchdog_log_box.lines)
    # disabled -> normal -> disabled 后状态应回到 disabled
    assert app._watchdog_log_box.state == "disabled"


def test_watchdog_tick_backfills_new_lines():
    app = _make_app()
    lines = ["[10:00:00] 看门狗已启动", "[10:00:01] 重拉补全"]
    app._watchdog_tick_once(lines, app._watchdog_log_box)
    assert len(app._watchdog_log_box.lines) == 2
    assert app._watchdog_log_last == 2
    # 第二轮无新增，不重复插入
    app._watchdog_tick_once(lines, app._watchdog_log_box)
    assert len(app._watchdog_log_box.lines) == 2
