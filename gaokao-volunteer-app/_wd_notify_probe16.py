# -*- coding: utf-8 -*-
"""只读探针 v16 — 第二轮补全进度快照 + 进程 IO 双采样（不写任何数据文件）"""
import os, re, io, json, time, ctypes
from ctypes import wintypes

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer', 'builtin_data.json')
ROOTD = os.path.join(ROOT, 'builtin_data.json')
CKPT = os.path.join(ROOT, '.gaokao-volunteer', '.crawl_2026_ckpt.txt')
DONE = os.path.join(ROOT, '.gaokao-volunteer', '.crawl_2026_done')
LOG = os.path.join(ROOT, '_wd_run_2026.log')
BLOG = os.path.join(ROOT, '_batch_crawl.log')
BSTATE = os.path.join(ROOT, '_batch_state.json')
STAMP = os.path.join(ROOT, '_wd_notify_stamp.txt')

out = []
def p(s=''):
    out.append(str(s))

def rd(pth, enc='utf-8'):
    try:
        with io.open(pth, 'r', encoding=enc, errors='replace') as f:
            return f.read()
    except Exception as e:
        return '<<ERR %s>>' % e

def mt(pth):
    try:
        return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(pth)))
    except Exception:
        return 'N/A'

def sz(pth):
    try:
        return os.path.getsize(pth)
    except Exception:
        return -1

NOW = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
NOW_TS = time.time()
p('NOW=%s' % NOW)
p()
p('=== FILES ===')
for n, pth in [('land', LAND), ('root', ROOTD), ('ckpt', CKPT), ('done', DONE),
               ('wd_log', LOG), ('batch_log', BLOG), ('batch_state', BSTATE), ('stamp', STAMP)]:
    age = 'N/A'
    try:
        age = '%.1f min' % ((NOW_TS - os.path.getmtime(pth)) / 60.0)
    except Exception:
        pass
    p('%-12s %14d B  mtime=%s  age=%s  exists=%s' % (n, sz(pth), mt(pth), age, os.path.exists(pth)))

p()
p('=== CKPT ===')
p(repr(rd(CKPT)))
p('done content: %r  mtime=%s' % (rd(DONE), mt(DONE)))


def load_counts(pth, label):
    try:
        with io.open(pth, 'r', encoding='utf-8') as f:
            d = json.load(f)
    except Exception as e:
        p('%s LOAD ERR: %s' % (label, e))
        return None
    mt_ = d.get('major_toudang') or {}
    total = 0
    per = {}
    for prov, years in mt_.items():
        if not isinstance(years, dict):
            continue
        yr = years.get('2026')
        if not isinstance(yr, dict):
            continue
        c = 0
        for cat, lst in yr.items():
            if isinstance(lst, list):
                c += len(lst)
        if c > 0:
            per[prov] = c
        total += c
    ver = d.get('version')
    p('--- %s ---' % label)
    p('version=%s  provinces_with_2026=%d  total_2026=%d' % (ver, len(per), total))
    p('per_prov: %s' % json.dumps({k: per[k] for k in sorted(per)}, ensure_ascii=False))
    return {'total': total, 'provs': per, 'version': ver}

L = load_counts(LAND, 'LANDING .gaokao-volunteer/builtin_data.json')
R = load_counts(ROOTD, 'ROOT builtin_data.json')
if L and R:
    p()
    p('=== FORK ===')
    allp = sorted(set(list(L['provs'].keys()) + list(R['provs'].keys())))
    diff = {}
    for pv in allp:
        a = L['provs'].get(pv, 0)
        b = R['provs'].get(pv, 0)
        if a != b:
            diff[pv] = a - b
    p('fork_total=%d (land %d - root %d)' % (L['total'] - R['total'], L['total'], R['total']))
    p('fork_by_prov: %s' % json.dumps(diff, ensure_ascii=False))

# ---- batch state ----
p()
p('=== _batch_state.json ===')
try:
    with io.open(BSTATE, 'r', encoding='utf-8') as f:
        bs = json.load(f)
    aud = bs.get('audit') or {}
    done_combos = set((bs.get('fill') or {}).keys())
    p('fill combos (%d): %s' % (len(done_combos), json.dumps(sorted(done_combos), ensure_ascii=False)))
    for k in sorted(done_combos):
        p('   [DONE] %-14s added=%s' % (k, (bs['fill'][k] or {}).get('added')))
    gapt = 0
    gitems = []
    for k in aud:
        if k in done_combos:
            continue
        v = aud[k]
        g = None
        if isinstance(v, dict):
            g = v.get('gap')
            if not isinstance(g, (int, float)):
                g = 0
        elif isinstance(v, (int, float)):
            g = v
        if g and g > 0:
            gitems.append((k, g))
            gapt += g
    p('gap combos (%d): 缺口下界合计=%d' % (len(gitems), gapt))
    for k, g in sorted(gitems, key=lambda x: -x[1]):
        p('   %-14s gap=%s' % (k, g))
except Exception as e:
    p('BS ERR %s' % e)

# ---- logs ----
p()
p('=== _batch_crawl.log TAIL (45 lines) ===')
bl = rd(BLOG).splitlines()
p('total lines=%d  mtime=%s' % (len(bl), mt(BLOG)))
p('\n'.join(bl[-45:]))

p()
p('=== _batch_crawl.log 关键统计 ===')
pats = {
    'auto_correct': r'★.*科类自动纠正',
    'fail3': r'连续失败\s*3\s*次',
    'bang': r'!!',
    'rate1069': r'1069',
    'reqfail': r'请求失败',
    'traceback': r'Traceback',
}
for k, pat in pats.items():
    ms = [l for l in bl if re.search(pat, l)]
    p('%-14s %d' % (k, len(ms)))
    if ms:
        for l in ms[-10:]:
            p('     | %s' % l[:220])

p()
p('=== _wd_run_2026.log (R2 主线, 已归档) ===')
wl = rd(LOG).splitlines()
p('lines=%d  mtime=%s' % (len(wl), mt(LOG)))
for k, pat in [('auto_correct', r'★.*科类自动纠正'), ('fail3', r'连续失败\s*3\s*次'),
               ('bang', r'!!'), ('rate1069', r'1069'), ('reqfail', r'请求失败'),
               ('traceback', r'Traceback')]:
    ms = [l for l in wl if re.search(pat, l)]
    p('%-14s %d' % (k, len(ms)))

p()
p('=== _allprov_2026.log / _allprov_safe.log 关键 ===')
for nm in ('_allprov_2026.log', '_allprov_safe.log'):
    fp = os.path.join(ROOT, nm)
    if not os.path.exists(fp):
        p('%s 不存在' % nm)
        continue
    ll = rd(fp).splitlines()
    p('--- %s lines=%d mtime=%s' % (nm, len(ll), mt(fp)))
    for k, pat in [('auto_correct', r'★.*科类自动纠正'), ('fail3', r'连续失败\s*3\s*次'),
                   ('bang', r'!!'), ('rate1069', r'1069'), ('reqfail', r'请求失败'),
                   ('traceback', r'Traceback')]:
        ms = [l for l in ll if re.search(pat, l)]
        if ms:
            p('   %-14s %d' % (k, len(ms)))
            for l in ms[-5:]:
                p('     | %s' % l[:200])

# ---- 进程存活：EnumProcesses + GetProcessIoCounters 双采样 ----
p()
p('=== 进程存活双采样（IO 计数器）===')
k32 = ctypes.WinDLL('kernel32', use_last_error=True)
psapi = ctypes.WinDLL('psapi', use_last_error=True)
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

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
p('可查进程数=%d' % len(snap1))
time.sleep(25)
delta = []
for pid, v1 in snap1.items():
    v2 = io_of(pid)
    if v2 and v2 != v1:
        d = tuple(b - a for a, b in zip(v1, v2))
        delta.append((pid, d))
p('25s 内 IO 增长进程数=%d' % len(delta))
for pid, d in sorted(delta, key=lambda x: -sum(x[1]))[:8]:
    p('   PID %-8d dOtherOps=%-10d dWriteTx=%-12d dReadTx=%-12d' % (pid, d[0], d[1], d[2]))

with io.open(os.path.join(ROOT, '_wd_probe16.out'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
print('\n'.join(out))
