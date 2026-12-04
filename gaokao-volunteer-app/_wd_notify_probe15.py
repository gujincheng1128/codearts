# -*- coding: utf-8 -*-
"""只读探针 v15 — audit 缺口 + 进程存活双采样（IO 计数器）"""
import os, io, json, ctypes, time
from ctypes import wintypes

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
out = []
def p(s=''):
    out.append(str(s))

with io.open(os.path.join(ROOT, '_batch_state.json'), 'r', encoding='utf-8') as f:
    bs = json.load(f)

aud = bs.get('audit') or {}
fill = bs.get('fill') or {}
p('=== AUDIT 明细（非 complete 者优先）===')
done_combos = set(fill.keys())
p('fill/done combos (%d): %s' % (len(done_combos), sorted(done_combos)))
gap_list = []
full_list = []
for k, v in aud.items():
    s = json.dumps(v, ensure_ascii=False)
    if k in done_combos:
        p('[DONE] %-14s %s' % (k, s[:300]))
        continue
    if isinstance(v, dict):
        gap = v.get('gap')
        numf = v.get('numFound') or v.get('num') or v.get('total')
        if gap is None:
            g2 = None
            for kk in ('missing', 'diff', 'lack'):
                if kk in v:
                    g2 = v[kk]
            gap = g2
        full_list.append((k, s[:300]))
        if gap is not None and isinstance(gap, (int, float)) and gap > 0:
            gap_list.append((k, gap))
    else:
        p('[?] %-14s %s' % (k, s[:200]))

p()
p('=== 已补完组合 ===')
for k in sorted(done_combos):
    p('   %-14s added=%s' % (k, fill[k].get('added')))

p()
p('=== 仍有缺口的组合（gap>0）===')
tot = 0
for k, g in sorted(gap_list, key=lambda x: -x[1]):
    p('   %-14s gap=%s' % (k, g))
    tot += g
p('缺口下界合计 = %s' % tot)

p()
p('=== 未判定组合原始值 ===')
for k, s in full_list:
    p('   %-14s %s' % (k, s))

p()
p('=== 全部 audit 原始（截断 200）===')
for k in sorted(aud.keys()):
    p('   %-14s %s' % (k, json.dumps(aud[k], ensure_ascii=False)[:200]))

# ---- 进程存活：EnumProcesses + GetProcessIoCounters 双采样 ----
p()
p('=== 进程存活双采样 ===')
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
psapi = ctypes.WinDLL('psapi', use_last_error=True)

class IO_COUNTERS(ctypes.Structure):
    _fields_ = [('ReadOperationCount', ctypes.c_ulonglong),
                ('WriteOperationCount', ctypes.c_ulonglong),
                ('OtherOperationCount', ctypes.c_ulonglong),
                ('ReadTransferCount', ctypes.c_ulonglong),
                ('WriteTransferCount', ctypes.c_ulonglong),
                ('OtherTransferCount', ctypes.c_ulonglong)]

def enum_pids():
    arr = (wintypes.DWORD * 4096)()
    need = wintypes.DWORD()
    if not psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(need)):
        return []
    n = need.value // ctypes.sizeof(wintypes.DWORD)
    return [arr[i] for i in range(n) if arr[i] != 0]

def io_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        io = IO_COUNTERS()
        if k32.GetProcessIoCounters(h, ctypes.byref(io)):
            return (io.OtherOperationCount, io.WriteTransferCount, io.ReadTransferCount)
        return None
    finally:
        k32.CloseHandle(h)

pids = enum_pids()
snap1 = {}
for pid in pids:
    v = io_of(pid)
    if v:
        snap1[pid] = v
p('活跃可查进程数=%d' % len(snap1))
time.sleep(22)
delta = []
for pid, v1 in snap1.items():
    v2 = io_of(pid)
    if v2 and v2 != v1:
        d = tuple(b - a for a, b in zip(v1, v2))
        delta.append((pid, v1, v2, d))
p('22s 内 IO 计数增长进程数=%d' % len(delta))
for pid, v1, v2, d in sorted(delta, key=lambda x: -sum(x[3])):
    p('   PID %-8d dOtherOps=%-10d dWriteTx=%-12d dReadTx=%-12d' % (pid, d[0], d[1], d[2]))

with io.open(os.path.join(ROOT, '_wd_probe15.out'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
print('\n'.join(out))
