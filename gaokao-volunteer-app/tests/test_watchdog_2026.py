# -*- coding: utf-8 -*-
"""看门狗 / 2026 安全补全逻辑测试（离线，无真实网络）。"""
import threading
import time

import pytest

from gaokao_app.data_loader import USER_DATA_DIR
from gaokao_app.data_updater import DataUpdater


@pytest.fixture
def updater(tmp_path, monkeypatch):
    # 让检查点/完成标记落在临时目录，避免污染真实用户数据
    monkeypatch.setattr(USER_DATA_DIR.__class__, "mkdir", lambda self, *a, **k: None)
    u = DataUpdater(builtin_file=str(tmp_path / "builtin.json"))
    # 重定向检查点路径到 tmp
    u._ckpt_path = tmp_path / ".crawl_2026_ckpt.txt"
    u._ckpt_done_path = tmp_path / ".crawl_2026_done"
    return u


def _fake_builtin():
    # 黑龙江/辽宁 已有 2026 -> 应被预跳；其余无
    return {
        "major_toudang": {
            "黑龙江": {"2026": {"物理类": [{"name": "x"}]}},
            "辽宁": {"2026": {"物理类": [{"name": "y"}]}},
        }
    }


def test_safe_supplement_skip_covered_and_ckpt(updater, monkeypatch):
    """已覆盖省预跳、其余省调用爬取并写检查点、每省落盘。"""
    updater._load_builtin_dict = lambda: _fake_builtin()
    saved = {"n": 0}

    def fake_save(b):
        saved["n"] += 1

    updater._safe_save_builtin = fake_save

    called = {}

    def fake_crawl(builtin, years, pinfo, pid, idx, total):
        called[pinfo["name"]] = True
        # 模拟新增 5 条
        builtin.setdefault("major_toudang", {}).setdefault(
            pinfo["name"], {}).setdefault("2026", []).append({"name": "z"})
        return idx + 1, 5, 5

    updater._fetch_all_provinces_crawl = fake_crawl

    res = updater.run_2026_national_supplement_safe()

    # 黑龙江/辽宁 被预跳，不应调用 crawl
    assert "黑龙江" not in called
    assert "辽宁" not in called
    # 至少调用了一个未覆盖省
    assert called
    # 检查点文件记录了已处理省（含预跳的）
    ckpt = updater._ckpt_path.read_text(encoding="utf-8").splitlines()
    assert "黑龙江" in ckpt and "辽宁" in ckpt
    # 有新增的省触发落盘
    assert saved["n"] >= 1
    # 全部完成后写 done
    assert updater._ckpt_done_path.exists()


def test_safe_supplement_ckpt_resume(updater, monkeypatch):
    """检查点已存在的省直接跳过，不调用 crawl。"""
    updater._load_builtin_dict = lambda: _fake_builtin()
    updater._safe_save_builtin = lambda b: None
    # 预置检查点：河北已完成
    updater._ckpt_path.write_text("河北\n", encoding="utf-8")

    called = {}

    def fake_crawl(builtin, years, pinfo, pid, idx, total):
        called[pinfo["name"]] = True
        return idx + 1, 0, 0

    updater._fetch_all_provinces_crawl = fake_crawl
    updater.run_2026_national_supplement_safe()
    assert "河北" not in called  # 跳过


def test_watchdog_restarts_dead_thread(updater, monkeypatch):
    """看门狗在补全线程死亡且无 done 标记时自动重拉一次。"""
    updater._ckpt_done_path.write_text("", encoding="utf-8")  # 确保不存在
    updater._ckpt_done_path.unlink(missing_ok=True)

    launches = {"n": 0}

    def fake_safe():
        launches["n"] += 1
        # 第一次立即退出（模拟线程死），第二次也快速退出以便测试结束
        return {"new_items": 0, "provinces": {}, "canceled": False}

    monkeypatch.setattr(updater, "run_2026_national_supplement_safe", fake_safe)
    updater._watchdog_poll_sec = 1

    updater._watchdog_running = True
    t = threading.Thread(target=updater._watchdog_loop, daemon=True)
    t.start()
    time.sleep(3.2)  # 至少经历 2 次轮询（首次拉起，死亡后重拉）
    updater._watchdog_running = False
    t.join(timeout=3)

    # 至少拉起 2 次（首次 + 重拉）
    assert launches["n"] >= 2


def test_watchdog_exits_on_done(updater, monkeypatch):
    """检测到 done 标记，看门狗循环退出且不拉起补全。"""
    updater._ckpt_done_path.write_text("done", encoding="utf-8")
    launches = {"n": 0}
    monkeypatch.setattr(updater, "run_2026_national_supplement_safe",
                        lambda: launches.__setitem__("n", launches["n"] + 1))
    updater._watchdog_poll_sec = 1
    updater._watchdog_running = True
    t = threading.Thread(target=updater._watchdog_loop, daemon=True)
    t.start()
    t.join(timeout=4)
    assert not updater._watchdog_running
    assert launches["n"] == 0  # 不拉起


def test_watchdog_start_stop_flags(updater):
    """start/stop 切换 watchdog_running 标志。"""
    assert updater.watchdog_running is False
    updater.start_watchdog(poll_sec=1)
    assert updater.watchdog_running is True
    updater.stop_watchdog()
    assert updater.watchdog_running is False
