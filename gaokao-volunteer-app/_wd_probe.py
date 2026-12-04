# -*- coding: utf-8 -*-
"""看门狗真实行为探针（离线，不触网、不读 173MB 主数据）。
验证：① 启动/状态 ② 完成后写 done 并退出 ③ cancel 后是否僵尸
      ④ 线程秒退时是否无脑重拉（资源风险）⑤ 日志缓冲是否无上限
"""
import sys, os, time, threading, tempfile

sys.path.insert(0, r'D:\CodeArts\gz\gaokao-volunteer-app')
from gaokao_app.data_updater import DataUpdater
from gaokao_app.data_loader import USER_DATA_DIR

TMP = tempfile.mkdtemp(prefix='wd_probe_')
print('临时目录:', TMP)


def mk():
    u = DataUpdater()
    u._ckpt_path = __import__('pathlib').Path(TMP) / 'ckpt.txt'
    u._ckpt_done_path = __import__('pathlib').Path(TMP) / 'done'
    if u._ckpt_done_path.exists():
        u._ckpt_done_path.unlink()
    return u


def fake_builtin():
    return {'major_toudang': {'黑龙江': {'2026': {'物理类': [{'name': 'x'}]}}}}


# ---------- 场景 A：正常跑完 → 写 done → 看门狗自动退出 ----------
print('\n=== A 正常完成路径 ===')
a = mk()
a._load_builtin_dict = fake_builtin
a._safe_save_builtin = lambda b: None
calls = {'n': 0}


def crawl_a(builtin, years, pinfo, pid, idx, total):
    calls['n'] += 1
    return idx + 1, 0, 0


a._fetch_all_provinces_crawl = crawl_a
print('start_watchdog 返回:', a.start_watchdog(poll_sec=60))
a._watchdog_poll_sec = 1
print('watchdog_running:', a.watchdog_running)
t0 = time.time()
while time.time() - t0 < 20:
    if not a.watchdog_running:
        break
    time.sleep(0.3)
print('耗时 %.1fs' % (time.time() - t0))
print('watchdog_running:', a.watchdog_running, '| done 标记存在:', a._ckpt_done_path.exists())
print('crawl 调用次数(=未预跳省数):', calls['n'])
print('ckpt 行数:', len(a._read_ckpt()))
print('日志尾 6 行:')
for ln in a._watchdog_log_lines[-6:]:
    print('   ', ln)

# ---------- 场景 B：cancel → 是否僵尸 ----------
print('\n=== B 运行中 cancel ===')
b = mk()
b._load_builtin_dict = fake_builtin
b._safe_save_builtin = lambda x: None
slow = {'stop': False}


def crawl_slow(builtin, years, pinfo, pid, idx, total):
    while not slow['stop'] and not b._canceled:
        time.sleep(0.2)
    return idx + 1, 0, 0


b._fetch_all_provinces_crawl = crawl_slow
b.start_watchdog(poll_sec=60)
b._watchdog_poll_sec = 1
time.sleep(1.0)
b.cancel()                       # 模拟 GUI「清除检查点」或用户取消
slow['stop'] = True
t0 = time.time()
while time.time() - t0 < 8:
    time.sleep(0.5)
print('8s 后 watchdog_running:', b.watchdog_running, '(True = 看门狗未随取消退出)')
print('done 标记存在:', b._ckpt_done_path.exists())
print('日志中出现「暂停拉起」次数:',
      sum(1 for l in b._watchdog_log_lines if '暂停拉起' in l))
b.stop_watchdog()
print('stop_watchdog 后 watchdog_running:', b.watchdog_running)

# ---------- 场景 C：补全线程秒退（无 done）→ 重拉次数 ----------
print('\n=== C 线程反复秒退（重拉风暴）===')
c = mk()
c._load_builtin_dict = fake_builtin
c._safe_save_builtin = lambda x: None
c._canceled = True               # 让 safe 立即 break，但 done 也不会写
launch = {'n': 0}


def crawl_c(builtin, years, pinfo, pid, idx, total):
    launch['n'] += 1
    return idx + 1, 0, 0


c._fetch_all_provinces_crawl = crawl_c
orig_safe = c.run_2026_national_supplement_safe


def counting_safe():
    c._launch_count = getattr(c, '_launch_count', 0) + 1
    return orig_safe()


c.run_2026_national_supplement_safe = counting_safe
c.start_watchdog(poll_sec=60)
c._watchdog_poll_sec = 1
time.sleep(8)
print('8s 内 safe 线程被拉起次数:', getattr(c, '_launch_count', 0))
print('8s 内 crawl 调用次数:', launch['n'])
print('done 标记存在:', c._ckpt_done_path.exists())
print('取消标记 _canceled:', c._canceled)
print('日志尾 5 行:')
for ln in c._watchdog_log_lines[-5:]:
    print('   ', ln)
c._watchdog_running = False
time.sleep(1.2)

# ---------- 场景 D：日志缓冲无限增长 ----------
print('\n=== D 日志缓冲 ===')
d = mk()
for i in range(5000):
    d._wlog('x' * 30)
print('5000 条后 _watchdog_log_lines 长度:', len(d._watchdog_log_lines), '(无上限)')

print('\nUSER_DATA_DIR 实际检查点:', os.path.exists(USER_DATA_DIR / '.crawl_2026_ckpt.txt'))
