# -*- coding: utf-8 -*-
"""只读探针 18：第二轮/第三轮补全进度快照（零写数据，不探测 eol 接口）"""
import os, sys, json, time, datetime, re, ctypes, ctypes.wintypes as wt

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
USER_DIR = os.path.join(ROOT, '.gaokao-volunteer')
NOW = time.time()

def ts(p):
    try:
        return datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime('%m-%d %H:%M:%S')
    except Exception as e:
        return 'NA(%s)' % e

def sz(p):
    try:
        return os.path.getsize(p)
    except Exception:
        return -1

def exists(p):
    return os.path.exists(p)

print('=== NOW ===')
print(datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

print('\n=== FILES ===')
for name, p in [
    ('_wd_run_2026.log', os.path.join(ROOT, '_wd_run_2026.log')),
    ('_wd_run_2026_r1.log', os.path.join(ROOT, '_wd_run_2026_r1.log')),
    ('_batch_crawl.log', os.path.join(ROOT, '_batch_crawl.log')),
    ('_batch_state.json', os.path.join(ROOT, '_batch_state.json')),
    ('ckpt', os.path.join(USER_DIR, '.crawl_2026_ckpt.txt')),
    ('done', os.path.join(USER_DIR, '.crawl_2026_done')),
    ('land(builtin)', os.path.join(USER_DIR, 'builtin_data.json')),
    ('root(builtin)', os.path.join(ROOT, 'builtin_data.json')),
    ('before_merge_20260923', os.path.join(ROOT, 'builtin_data_before_merge_20260923.json')),
    ('before_merge_20260925', os.path.join(ROOT, 'builtin_data_before_merge_20260925.json')),
    ('heartbeat', os.path.join(USER_DIR, '.crawl_2026_heartbeat')),
    ('pid', os.path.join(USER_DIR, '.crawl_2026.pid')),
]:
    print('%-26s exist=%s  size=%-12s mtime=%s' % (name, exists(p), sz(p), ts(p)))

print('\n=== CKPT ===')
try:
    with open(os.path.join(USER_DIR, '.crawl_2026_ckpt.txt'), 'r', encoding='utf-8') as f:
        provs = [l.strip() for l in f if l.strip()]
    print('count=%d' % len(provs))
    print(','.join(provs))
except Exception as e:
    print('ERR', e)

print('\n=== DONE CONTENT ===')
try:
    with open(os.path.join(USER_DIR, '.crawl_2026_done'), 'r', encoding='utf-8', errors='replace') as f:
        print(f.read()[:500])
except Exception as e:
    print('ERR', e)

print('\n=== LOG SCAN ===')
LOGS = ['_wd_run_2026.log', '_batch_crawl.log', '_allprov_2026.log', '_allprov_safe.log']
PAT = ['★', '请求失败', '连续失败', '!!', '1069', 'Traceback', 'PermissionError']
for lg in LOGS:
    p = os.path.join(ROOT, lg)
    if not exists(p):
        continue
    try:
        with open(p, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
    except Exception as e:
        print(lg, 'ERR', e); continue
    print('--- %s lines=%d mtime=%s' % (lg, len(lines), ts(p)))
    for pat in PAT:
        hits = [(i, l.rstrip()) for i, l in enumerate(lines) if pat in l]
        print('   [%s] %d' % (pat, len(hits)))
        if pat == '★':
            for i, l in hits[:30]:
                print('      L%d %s' % (i + 1, l[:200]))
        elif hits:
            for i, l in hits[-3:]:
                print('      L%d %s' % (i + 1, l[:200]))
    # tail
    print('   tail:')
    for l in lines[-8:]:
        print('      ' + l.rstrip()[:200])

print('\n=== DATA 2026 STATS ===')
def stat(path, label):
    if not exists(path):
        print(label, 'MISSING'); return None
    try:
        import orjson
        with open(path, 'rb') as f:
            d = orjson.loads(f.read())
    except Exception:
        with open(path, 'r', encoding='utf-8') as f:
            d = json.load(f)
    mt = d.get('major_toudang', {})
    ver = d.get('version')
    tot = 0; pcount = 0
    per = {}
    for prov, years in mt.items():
        y = years.get('2026') if isinstance(years, dict) else None
        if not y:
            continue
        pcount += 1
        n = 0
        if isinstance(y, dict):
            for cat, lst in y.items():
                if isinstance(lst, list):
                    n += len(lst)
        elif isinstance(y, list):
            n = len(y)
        per[prov] = n
        tot += n
    print('%s version=%s 2026_省=%d 总=%d' % (label, ver, pcount, tot))
    return {'ver': ver, 'pcount': pcount, 'tot': tot, 'per': per}

land = stat(os.path.join(USER_DIR, 'builtin_data.json'), 'LAND')
rootd = stat(os.path.join(ROOT, 'builtin_data.json'), 'ROOT ')
if land and rootd:
    print('分叉 = %+d' % (land['tot'] - rootd['tot']))
    keys = sorted(set(land['per']) | set(rootd['per']))
    diff = [(k, land['per'].get(k, 0), rootd['per'].get(k, 0), land['per'].get(k, 0) - rootd['per'].get(k, 0)) for k in keys]
    diff = [d for d in diff if d[3] != 0]
    print('分省分叉(省/land/root/Δ) %d 项:' % len(diff))
    for d in diff:
        print('   %-8s %7d %7d %+8d' % d)
    top = sorted(land['per'].items(), key=lambda x: -x[1])[:12]
    print('落点大省: ' + ' / '.join('%s %d' % (k, v) for k, v in top))

print('\n=== BATCH STATE ===')
try:
    with open(os.path.join(ROOT, '_batch_state.json'), 'r', encoding='utf-8') as f:
        st = json.load(f)
    print('keys=', list(st.keys())[:20])
    fill = st.get('fill', {})
    print('fill 组合数=%d' % len(fill))
    tot_added = 0
    for k in sorted(fill):
        v = fill[k]
        added = v.get('added') if isinstance(v, dict) else v
        tot_added += added if isinstance(added, int) else 0
        print('   %-30s %s' % (k, json.dumps(v, ensure_ascii=False)[:120]))
    print('fill 累计 added = %d' % tot_added)
    audit = st.get('audit', {})
    if isinstance(audit, dict):
        gap = audit.get('gap') or []
        done = audit.get('complete') or audit.get('ok') or []
        print('audit gap=%s complete=%s' % (len(gap), len(done)))
        for g in (gap if isinstance(gap, list) else [])[:20]:
            print('   gap:', json.dumps(g, ensure_ascii=False)[:160])
except Exception as e:
    print('ERR', repr(e))

print('\n=== PROCESSES (python) ===')
try:
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    EnumProcesses = psapi.EnumProcesses
    arr = (wt.DWORD * 4096)()
    need = wt.DWORD()
    if EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(need)):
        cnt = need.value // 4
        pids = list(arr[:cnt])
        out = []
        for pid in pids:
            if pid <= 4:
                continue
            h = k32.OpenProcess(0x1000 | 0x0400, False, pid)  # QUERY_LIMITED | QUERY_INFO
            if not h:
                continue
            buf = ctypes.create_unicode_buffer(1024)
            n = wt.DWORD(1024)
            try:
                if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
                    k32.CloseHandle(h); continue
            except Exception:
                k32.CloseHandle(h); continue
            name = buf.value
            low = name.lower()
            if low.endswith('python.exe') or low.endswith('pythonw.exe'):
                class IO_COUNTERS(ctypes.Structure):
                    _fields_ = [("ReadOperationCount", ctypes.c_ulonglong),
                                ("WriteOperationCount", ctypes.c_ulonglong),
                                ("OtherOperationCount", ctypes.c_ulonglong),
                                ("ReadTransferCount", ctypes.c_ulonglong),
                                ("WriteTransferCount", ctypes.c_ulonglong),
                                ("OtherTransferCount", ctypes.c_ulonglong)]
                io = IO_COUNTERS()
                got = k32.GetProcessIoCounters(h, ctypes.byref(io))
                out.append((pid, name, io.OtherOperationCount if got else -1,
                            io.WriteTransferCount if got else -1))
            k32.CloseHandle(h)
        print('python 进程: %d' % len(out))
        for o in out:
            print('   PID %-8d %s  otherops=%s wbytes=%s' % o)
        # 双采样
        if out:
            time.sleep(15)
            print('--- 15s 后双采样 ---')
            for (pid, name, o1, w1) in out:
                h = k32.OpenProcess(0x1000 | 0x0400, False, pid)
                if not h:
                    print('   PID %d 已退出' % pid); continue
                class IO_COUNTERS(ctypes.Structure):
                    _fields_ = [("ReadOperationCount", ctypes.c_ulonglong),
                                ("WriteOperationCount", ctypes.c_ulonglong),
                                ("OtherOperationCount", ctypes.c_ulonglong),
                                ("ReadTransferCount", ctypes.c_ulonglong),
                                ("WriteTransferCount", ctypes.c_ulonglong),
                                ("OtherTransferCount", ctypes.c_ulonglong)]
                io = IO_COUNTERS()
                if k32.GetProcessIoCounters(h, ctypes.byref(io)):
                    print('   PID %d Δotherops=%+d Δwbytes=%+d' % (pid, io.OtherOperationCount - o1, io.WriteTransferCount - w1))
                k32.CloseHandle(h)
        else:
            print('   ⇒ 无 python 进程存活')
except Exception as e:
    print('PROC ERR', repr(e))
