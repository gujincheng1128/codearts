# -*- coding: utf-8 -*-
"""B 场景精查：cancel 究竟是「看门狗退出」还是「暂停拉起」？done 何时出现？"""
import sys, os, time, tempfile, pathlib
sys.path.insert(0, r'D:\CodeArts\gz\gaokao-volunteer-app')
from gaokao_app.data_updater import DataUpdater

TMP = pathlib.Path(tempfile.mkdtemp(prefix='wd_b_'))
print('TMP', TMP)


def mk():
    u = DataUpdater()
    u._ckpt_path = TMP / 'ckpt.txt'
    u._ckpt_done_path = TMP / 'done'
    return u


b = mk()
b._load_builtin_dict = lambda: {'major_toudang': {'黑龙江': {'2026': {'物理类': [{'name': 'x'}]}}}}
b._safe_save_builtin = lambda x: None
slow = {'stop': False}


def crawl_slow(builtin, years, pinfo, pid, idx, total):
    name = pinfo['name']
    while not slow['stop'] and not b._canceled:
        time.sleep(0.2)
    return idx + 1, 0, 0


b._fetch_all_provinces_crawl = crawl_slow
b.start_watchdog(poll_sec=60)
b._watchdog_poll_sec = 1

for i in range(14):
    time.sleep(1.0)
    t = i + 1
    alive = b._safe_crawl_thread is not None and b._safe_crawl_thread.is_alive()
    if t == 2:
        b.cancel()
        slow['stop'] = True
        print(f'[t={t}s] >> 调用 cancel()，_canceled={b._canceled}')
    print(f'[t={t}s] running={b.watchdog_running} safe_alive={alive} '
          f'canceled={b._canceled} done={b._ckpt_done_path.exists()} '
          f'ckpt行={len(b._read_ckpt())} 日志={len(b._watchdog_log_lines)}')
    if not b.watchdog_running:
        break

print('\n--- 完整日志 ---')
for ln in b._watchdog_log_lines:
    print('  ', ln)
b._watchdog_running = False
