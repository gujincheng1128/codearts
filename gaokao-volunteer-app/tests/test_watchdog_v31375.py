# -*- coding: utf-8 -*-
"""看门狗修复回归测试（v3.13.75）。

覆盖本轮实测出的三类失效，全部离线、不触网、不读主数据：

A. 内嵌看门狗（``WatchdogMixin``）
   - 取消后必须**退出**而不是空转（原实现每 poll 秒刷一条「暂停拉起」且
     ``watchdog_running`` 恒 True，状态标签一直显示「运行中」误导用户）；
   - ``start_watchdog`` 必须清掉残留的取消标记，否则重启后立刻自我退出；
   - 日志缓冲必须有上限，且 ``_watchdog_log_base`` 偏移要与裁剪条数一致
     （GUI 侧用「base + 下标」的绝对序号比对，偏移错就会漏行/重复回填）。

B. 外部看门狗（``_watchdog_2026.py``）
   - 存活判据不得依赖 wmic / tasklist（两者在本机实测都会失败：wmic 输出
     GBK 被按 utf-8 解码致 stdout 为 None；tasklist /FO CSV 的 PID 带引号
     使 isdigit() 恒 False），否则 ``proc_alive()`` 恒 False → 每 60s 无条件
     重拉 → 多进程并发写同一 builtin_data.json；
   - 完成判定只认 done 标记文件，陈旧日志里的历史标记不算数。
"""
import importlib.util
import os
import threading
import time

import pytest

from gaokao_app.data_updater import DataUpdater

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_ext_watchdog():
    """按文件路径加载根目录的外部看门狗脚本（它不在 gaokao_app 包内）。"""
    path = os.path.join(ROOT, "_watchdog_2026.py")
    spec = importlib.util.spec_from_file_location("_ext_watchdog_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_updater(tmp_path):
    u = DataUpdater()
    u._ckpt_path = tmp_path / ".crawl_2026_ckpt.txt"
    u._ckpt_done_path = tmp_path / ".crawl_2026_done"
    u._watchdog_poll_sec = 1
    return u


class TestWlogBufferCap:
    """日志缓冲上限与裁剪偏移。"""

    def test_buffer_is_capped_and_base_advances(self):
        u = DataUpdater()
        cap = u._WLOG_MAX
        assert cap > 0
        base0 = u._watchdog_log_base
        for i in range(cap + 500):
            u._wlog("m%d" % i)
        assert len(u._watchdog_log_lines) == cap
        assert u._watchdog_log_base == base0 + 500
        # 尾巴保留最新一条，头部被裁 —— 绝对序号 = base + 下标
        assert u._watchdog_log_lines[-1].endswith("m%d" % (cap + 499))
        assert u._watchdog_log_lines[0].endswith("m500")

    def test_absolute_sequence_is_contiguous_after_trim(self):
        """模拟 GUI 的绝对序号推进：裁剪后不得漏行、不得重复。"""
        u = DataUpdater()
        cap = u._WLOG_MAX
        seen = []
        last = 0
        for i in range(cap + 50):
            u._wlog("line%d" % i)
            lines = u._watchdog_log_lines
            base = u._watchdog_log_base
            have = base + len(lines)
            if last < have:
                seen.extend(lines[max(0, last - base):])
                last = have
        assert len(seen) == cap + 50
        assert seen[0].endswith("line0")
        assert seen[-1].endswith("line%d" % (cap + 49))


class TestWatchdogCancelExits:
    """取消后看门狗必须自行退出（原实现是僵尸）。"""

    def test_canceled_loop_exits_and_clears_running(self, tmp_path, monkeypatch):
        u = _make_updater(tmp_path)
        monkeypatch.setattr(u, "run_2026_national_supplement_safe",
                            lambda: {"canceled": True})
        u._canceled = True
        u._watchdog_running = True
        t = threading.Thread(target=u._watchdog_loop, daemon=True)
        t.start()
        t.join(timeout=10)
        assert not t.is_alive(), "取消后看门狗循环仍未退出（僵尸回归）"
        assert u.watchdog_running is False
        assert any("取消" in ln for ln in u._watchdog_log_lines)

    def test_no_repeated_pause_spam(self, tmp_path, monkeypatch):
        """原实现每个轮询周期追加一条「暂停拉起」，这里要求不刷屏。"""
        u = _make_updater(tmp_path)
        monkeypatch.setattr(u, "run_2026_national_supplement_safe",
                            lambda: {"canceled": True})
        u._canceled = True
        u._watchdog_running = True
        t = threading.Thread(target=u._watchdog_loop, daemon=True)
        t.start()
        t.join(timeout=10)
        spam = [l for l in u._watchdog_log_lines if "暂停拉起" in l]
        assert len(spam) <= 1


class TestStartWatchdogClearsCancel:
    """启动即视为继续：必须清掉残留取消标记。"""

    def test_start_clears_cancel_flag(self, tmp_path, monkeypatch):
        u = _make_updater(tmp_path)
        monkeypatch.setattr(u, "run_2026_national_supplement_safe",
                            lambda: {"canceled": False})
        u._canceled = True
        assert u.start_watchdog(poll_sec=60) is True
        assert u._canceled is False, "启动后仍带取消标记 → 看门狗会立刻自我退出"
        u._watchdog_poll_sec = 1
        u.stop_watchdog()
        assert u.watchdog_running is False

    def test_second_start_is_rejected(self, tmp_path, monkeypatch):
        u = _make_updater(tmp_path)
        monkeypatch.setattr(u, "run_2026_national_supplement_safe",
                            lambda: {"canceled": False})
        assert u.start_watchdog(poll_sec=60) is True
        u._watchdog_poll_sec = 1
        assert u.start_watchdog(poll_sec=60) is False
        u.stop_watchdog()


class TestExternalWatchdogAlive:
    """外部看门狗判据：心跳 / PID / 日志 mtime 三选一，且不碰系统命令。"""

    @pytest.fixture
    def wd(self, tmp_path):
        m = _load_ext_watchdog()
        m.HB_FILE = str(tmp_path / ".crawl_2026.heartbeat")
        m.PID_FILE = str(tmp_path / ".crawl_2026.pid")
        m.DONE = str(tmp_path / ".crawl_2026_done")
        m.RUN_LOG = str(tmp_path / "_allprov_safe.log")
        m.WD_LOG = str(tmp_path / "_watchdog_2026.log")
        return m

    def test_no_state_means_dead(self, wd):
        assert wd.crawl_alive() is False

    def test_fresh_heartbeat_means_alive(self, wd):
        with open(wd.HB_FILE, "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
        assert wd.crawl_alive() is True

    def test_stale_heartbeat_means_dead(self, wd):
        with open(wd.HB_FILE, "w", encoding="utf-8") as f:
            f.write("1")
        old = time.time() - (wd.HB_TIMEOUT + 120)
        os.utime(wd.HB_FILE, (old, old))
        assert wd.crawl_alive() is False

    def test_live_pid_means_alive(self, wd):
        with open(wd.PID_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
        assert wd.crawl_alive() is True

    def test_dead_pid_means_dead(self, wd):
        with open(wd.PID_FILE, "w", encoding="utf-8") as f:
            f.write("999999")
        assert wd._pid_alive(999999) is False
        assert wd.crawl_alive() is False

    def test_fresh_run_log_means_alive_for_legacy_crawler(self, wd):
        """兼容未带心跳的旧版爬取脚本：只看日志是否还在长。"""
        with open(wd.RUN_LOG, "w", encoding="utf-8") as f:
            f.write("[LOG] 抓取中\n")
        assert wd.crawl_alive() is True

    def test_all_signals_stale_means_dead(self, wd):
        with open(wd.RUN_LOG, "w", encoding="utf-8") as f:
            f.write("[LOG] 抓取中\n")
        old = time.time() - (wd.LOG_FRESH + 120)
        os.utime(wd.RUN_LOG, (old, old))
        assert wd.crawl_alive() is False

    def test_task_done_ignores_stale_log_mark(self, wd):
        with open(wd.RUN_LOG, "w", encoding="utf-8") as f:
            f.write("[LOG] " + wd.DONE_MARK + "\n")
        old = time.time() - (wd.LOG_FRESH + 120)
        os.utime(wd.RUN_LOG, (old, old))
        assert wd.task_done() is False, "陈旧日志里的历史完成标记不应判本轮完成"

    def test_task_done_file_wins(self, wd):
        with open(wd.DONE, "w", encoding="utf-8") as f:
            f.write("done")
        assert wd.task_done() is True

    def test_never_calls_system_commands(self, wd, monkeypatch):
        """钉住「不再依赖 wmic / tasklist」——它们在本机实测必然失败。"""
        import subprocess as sp

        def _boom(*a, **k):
            raise AssertionError("存活判据不应调用系统命令")

        monkeypatch.setattr(sp, "run", _boom)
        assert wd.crawl_alive() is False        # 无状态文件 → 判死，且未崩
        with open(wd.HB_FILE, "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
        assert wd.crawl_alive() is True
