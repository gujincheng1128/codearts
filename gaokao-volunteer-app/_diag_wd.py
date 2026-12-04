# -*- coding: utf-8 -*-
import sys, time, threading
sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from gaokao_app.data_updater import DataUpdater

u = DataUpdater(builtin_file=r"D:\CodeArts\gz\gaokao-volunteer-app\builtin_data.json")

# 记录 run 是否被调用
calls = {"n": 0}
def fake_run():
    calls["n"] += 1
    u._wlog("fake_run 执行")
    return {"new_items": 0, "provinces": {}, "canceled": False}

u.run_2026_national_supplement_safe = fake_run

print("start 前 watchdog_running =", u.watchdog_running)
ok = u.start_watchdog(poll_sec=1)
print("start_watchdog 返回 =", ok)
print("start 后 watchdog_running =", u.watchdog_running)
print("watchdog 线程 alive =", u._watchdog_thread.is_alive() if u._watchdog_thread else None)

time.sleep(4)
print("4s 后 _watchdog_log_lines =")
for ln in u._watchdog_log_lines:
    print("   ", ln)
print("fake_run 调用次数 =", calls["n"])
print("watchdog 线程仍 alive =", u._watchdog_thread.is_alive() if u._watchdog_thread else None)

u.stop_watchdog()
print("stop 后 watchdog_running =", u.watchdog_running)
