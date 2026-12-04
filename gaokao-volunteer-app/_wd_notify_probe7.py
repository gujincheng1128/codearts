# -*- coding: utf-8 -*-
"""只读探针 v7：2026 条数统计 + 进程 I/O 存活采样（纯 ctypes，无外部命令）。"""
import json, os, io, sys, time, ctypes
from ctypes import wintypes

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer')
o = io.StringIO()


def counts(path, label):
    d = json.load(open(path, 'rb'))
    mt = d.get('major_toudang') or {}
    det = {}
    tot = 0
    for p, v in mt.items():
        n = 0
        if isinstance(v, dict):
            y = v.get('2026')
            if isinstance(y, list):
                n = len(y)
            else:
                for kk, vv in v.items():
                    if isinstance(vv, list) and '2026' in str(kk):
                        n = len(vv)
        det[p] = n
        tot += n
    print('%s version=%s 省份=%d 2026合计=%d' % (label, d.get('version'), len(mt), tot), file=o)
    return det


dl = counts(os.path.join(LAND, 'builtin_data.json'), '落点')
dr = counts(os.path.join(ROOT, 'builtin_data.json'), '根  ')
R2_16 = ['北京', '天津', '山西', '内蒙古', '上海', '浙江', '山东', '河南', '海南',
         '四川', '贵州', '云南', '陕西', '甘肃', '青海', '宁夏']
print('R2-16 落点明细:', {k: dl.get(k) for k in R2_16}, file=o)
print('R2-16 合计:', sum(dl.get(k, 0) for k in R2_16), file=o)
diff = {k: (dl.get(k, 0) - dr.get(k, 0)) for k in dl if dl.get(k, 0) != dr.get(k, 0)}
print('分叉(落点-根) 逐省:', diff, file=o)
print('分叉合计:', sum(dl.get(k, 0) - dr.get(k, 0) for k in dl), file=o)

# --- 存活采样：GetProcessIoCounters ---
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [('ReadOperationCount', ctypes.c_ulonglong),
                ('WriteOperationCount', ctypes.c_ulonglong),
                ('OtherOperationCount', ctypes.c_ulonglong),
                ('ReadTransferCount', ctypes.c_ulonglong),
                ('WriteTransferCount', ctypes.c_ulonglong),
                ('OtherTransferCount', ctypes.c_ulonglong)]


k32 = ctypes.WinDLL('kernel32', use_last_error=True)


def io_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        c = IO_COUNTERS()
        if not k32.GetProcessIoCounters(wintypes.HANDLE(h), ctypes.byref(c)):
            return None
        return (c.OtherOperationCount, c.ReadTransferCount, c.WriteTransferCount)
    finally:
        k32.CloseHandle(wintypes.HANDLE(h))


for pid in (15400, 24840, 20492):
    a = io_of(pid)
    print('PID %d io t0=%s' % (pid, a), file=o)
time.sleep(25)
for pid in (15400, 24840, 20492):
    b = io_of(pid)
    print('PID %d io t1=%s (25s后)' % (pid, b), file=o)
print('NOW', time.strftime('%Y-%m-%d %H:%M:%S'), file=o)
sys.stdout.buffer.write(o.getvalue().encode('utf-8'))
