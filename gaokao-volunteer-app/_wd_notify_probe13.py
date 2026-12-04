# -*- coding: utf-8 -*-
"""只读进程活性探针 v2：EnumProcesses + GetProcessIoCounters 双采样。零写。"""
import ctypes, ctypes.wintypes as w, time, json, os

psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

class IO_COUNTERS(ctypes.Structure):
    _fields_ = [("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong)]

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

def enum_pids():
    arr = (w.DWORD * 4096)()
    needed = w.DWORD()
    if not psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(needed)):
        return []
    n = needed.value // ctypes.sizeof(w.DWORD)
    return [arr[i] for i in range(n) if arr[i]]

def name_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None, None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        sz = w.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
            return os.path.basename(buf.value), buf.value
        return None, None
    finally:
        k32.CloseHandle(h)

def io_of(pid):
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        c = IO_COUNTERS()
        if k32.GetProcessIoCounters(h, ctypes.byref(c)):
            return dict(other=c.OtherOperationCount, read=c.ReadOperationCount,
                        write=c.WriteOperationCount, wt=c.WriteTransferCount)
    finally:
        k32.CloseHandle(h)
    return None

# 1) 找 python 进程
targets = []
for pid in enum_pids():
    nm, full = name_of(pid)
    if nm and nm.lower() in ("python.exe", "pythonw.exe"):
        targets.append((pid, nm, full))
print("PY_PROCS", len(targets))
for pid, nm, full in targets:
    print("  PID=%d %s" % (pid, full))

if not targets:
    print("RESULT: NO_PYTHON")
    raise SystemExit

sel = [t[0] for t in targets]
s1 = {p: io_of(p) for p in sel}
time.sleep(20)
s2 = {p: io_of(p) for p in sel}
print("=== 20s IO DELTA ===")
for p in sel:
    a, b = s1.get(p), s2.get(p)
    if not a or not b:
        print("  PID=%d GONE/NOACCESS" % p)
        continue
    print("  PID=%d dOther=%d dRead=%d dWrite=%d dWriteTransfer=%d" %
          (p, b["other"] - a["other"], b["read"] - a["read"],
           b["write"] - a["write"], b["wt"] - a["wt"]))
