# -*- coding: utf-8 -*-
import os, io, sys, re, ctypes, datetime, json
from ctypes import wintypes
ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
o = io.StringIO()

# --- 进程启动时间 (GetProcessTimes) ---
k32 = ctypes.WinDLL('kernel32', use_last_error=True)


class FT(ctypes.Structure):
    _fields_ = [('dwLowDateTime', wintypes.DWORD), ('dwHighDateTime', wintypes.DWORD)]


def start_time(pid):
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    try:
        c, e, k, u = FT(), FT(), FT(), FT()
        if not k32.GetProcessTimes(wintypes.HANDLE(h), ctypes.byref(c), ctypes.byref(e),
                                   ctypes.byref(k), ctypes.byref(u)):
            return None
        v = (c.dwHighDateTime << 32) | c.dwLowDateTime
        if v == 0:
            return None
        return datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=v / 10)
    finally:
        k32.CloseHandle(wintypes.HANDLE(h))


now = datetime.datetime.now()
print('NOW', now.strftime('%Y-%m-%d %H:%M:%S'), file=o)
for pid in (15400, 20492, 24840):
    st = start_time(pid)
    print('PID %-6d start=%s  已运行=%s' % (pid, st, (now - st) if st else 'N/A'), file=o)

# --- 1069 行与异常行原文 ---
raw = open(os.path.join(ROOT, '_batch_crawl.log'), 'rb').read()
txt = raw.decode('utf-8', errors='replace')
lines = txt.splitlines()
print(file=o)
print('=== 含 1069 / 失败 / Error 的行 ===', file=o)
for i, ln in enumerate(lines, 1):
    if any(k in ln for k in ('1069', '失败', 'Error', 'Traceback', '!!', '限速')):
        print('  L%-4d %s' % (i, ln.strip()[:220]), file=o)

# --- 每个组合的 resp/delay 行 ---
print(file=o)
print('=== 各分区 req 计数行（最近）===', file=o)
for ln in lines[-8:]:
    print('  ', ln.strip()[:160], file=o)

# --- 落点/目录 mtime ---
LAND = os.path.join(ROOT, '.gaokao-volunteer')
for p in [os.path.join(LAND, 'builtin_data.json'), os.path.join(ROOT, '_batch_crawl.log'),
          os.path.join(ROOT, '_batch_state.json')]:
    t = datetime.datetime.fromtimestamp(os.path.getmtime(p))
    print('mtime %-30s %s (%.1f min ago) size=%d' % (os.path.basename(p), t, (now - t).total_seconds() / 60, os.path.getsize(p)), file=o)
sys.stdout.buffer.write(o.getvalue().encode('utf-8'))
