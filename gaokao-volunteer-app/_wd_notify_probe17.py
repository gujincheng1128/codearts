# -*- coding: utf-8 -*-
"""只读探针 v17 — 定位 python 抓取进程（WS 内存 + 双采样 IO）"""
import os, io, ctypes, time
from ctypes import wintypes

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_VM_READ = 0x0010

class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [('cb', ctypes.c_ulong),
                ('PageFaultCount', ctypes.c_ulong),
                ('PeakWorkingSetSize', ctypes.c_size_t),
                ('WorkingSetSize', ctypes.c_size_t),
                ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPagedPoolUsage', ctypes.c_size_t),
                ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                ('PagefileUsage', ctypes.c_size_t),
                ('PeakPagefileUsage', ctypes.c_size_t)]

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

def name_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        sz = wintypes.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
            return buf.value
        return None
    finally:
        k32.CloseHandle(h)

def ws_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return -1
    try:
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), ctypes.sizeof(pmc)):
            return pmc.WorkingSetSize
        return -1
    finally:
        k32.CloseHandle(h)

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

out = []
def p(s=''):
    out.append(str(s))
    print(s)

cands = []
for pid in enum_pids():
    nm = name_of(pid)
    if not nm:
        continue
    low = nm.lower()
    if low.endswith('python.exe') or low.endswith('pythonw.exe'):
        cands.append((pid, nm, ws_of(pid)))

p('=== python 进程（按内存降序）===')
cands.sort(key=lambda x: -x[2])
for pid, nm, ws in cands:
    p('   PID %-8d %-12.1f MB  %s' % (pid, ws / 1048576.0, nm))

p()
p('=== 双采样（25s）===')
snap = {}
for pid, nm, ws in cands:
    v = io_of(pid)
    if v:
        snap[pid] = v
time.sleep(25)
for pid, v1 in sorted(snap.items(), key=lambda x: -sum(x[1])):
    v2 = io_of(pid)
    if v2 is None:
        p('   PID %-8d 已退出' % pid)
        continue
    d = tuple(b - a for a, b in zip(v1, v2))
    p('   PID %-8d dOtherOps=%-10d dWriteTx=%-12d dReadTx=%-12d ws=%.1f MB' % (
        pid, d[0], d[1], d[2], ws_of(pid) / 1048576.0))

with io.open(r'D:\CodeArts\gz\gaokao-volunteer-app\_wd_probe17.out', 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
