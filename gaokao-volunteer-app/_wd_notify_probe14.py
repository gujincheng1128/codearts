# -*- coding: utf-8 -*-
"""只读探针 v14 — 第二轮/第三轮补全进度快照（不写任何数据文件）"""
import os, re, json, io, sys, time

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer', 'builtin_data.json')
ROOTD = os.path.join(ROOT, 'builtin_data.json')
CKPT = os.path.join(ROOT, '.gaokao-volunteer', '.crawl_2026_ckpt.txt')
DONE = os.path.join(ROOT, '.gaokao-volunteer', '.crawl_2026_done')
LOG = os.path.join(ROOT, '_wd_run_2026.log')
BLOG = os.path.join(ROOT, '_batch_crawl.log')
BSTATE = os.path.join(ROOT, '_batch_state.json')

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

p('=== FILES ===')
for n, pth in [('land', LAND), ('root', ROOTD), ('ckpt', CKPT), ('done', DONE),
               ('wd_log', LOG), ('batch_log', BLOG), ('batch_state', BSTATE)]:
    p('%-12s %14d B  mtime=%s  exists=%s' % (n, sz(pth), mt(pth), os.path.exists(pth)))

p()
p('=== CKPT ===')
p(repr(rd(CKPT)))
p('done content: %r' % rd(DONE))

# ---- 2026 counts ----
def load_counts(pth, label):
    try:
        with io.open(pth, 'r', encoding='utf-8') as f:
            d = json.load(f)
    except Exception as e:
        p('%s LOAD ERR: %s' % (label, e))
        return None
    mt_ = d.get('major_toudang') or {}
    total = 0
    provs = []
    per = {}
    for prov, years in mt_.items():
        if not isinstance(years, dict):
            continue
        yr = years.get('2026')
        if not isinstance(yr, dict):
            continue
        c = 0
        cats = {}
        for cat, lst in yr.items():
            n = len(lst) if isinstance(lst, list) else 0
            c += n
            cats[cat] = n
        if c > 0:
            provs.append(prov)
            per[prov] = (c, cats)
        total += c
    ver = d.get('version')
    p('--- %s ---' % label)
    p('version=%s  provinces_with_2026=%d  total_2026=%d' % (ver, len(provs), total))
    p('per_prov: %s' % json.dumps({k: per[k][0] for k in sorted(per)}, ensure_ascii=False))
    return {'total': total, 'provs': per, 'version': ver, 'nprov': len(provs)}

L = load_counts(LAND, 'LANDING .gaokao-volunteer/builtin_data.json')
R = load_counts(ROOTD, 'ROOT builtin_data.json')

if L and R:
    p()
    p('=== FORK (land - root) ===')
    allp = sorted(set(list(L['provs'].keys()) + list(R['provs'].keys())))
    diff = {}
    for pv in allp:
        a = L['provs'].get(pv, (0, {}))[0]
        b = R['provs'].get(pv, (0, {}))[0]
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
    p('top keys: %s' % list(bs.keys()))
    aud = bs.get('audit') or {}
    p('audit keys: %s' % list(aud.keys()))
    gap = aud.get('gap')
    comp = aud.get('complete')
    p('gap count=%s complete count=%s' % (len(gap) if isinstance(gap, list) else gap,
                                          len(comp) if isinstance(comp, list) else comp))
    if isinstance(gap, list):
        p('GAP LIST:')
        for g in gap:
            p('   %s' % json.dumps(g, ensure_ascii=False))
    for k in ('fill', 'added', 'done', 'results', 'combos'):
        if k in bs:
            v = bs[k]
            s = json.dumps(v, ensure_ascii=False)
            p('%s: %s' % (k, s[:2000]))
except Exception as e:
    p('BS ERR %s' % e)

# ---- logs ----
p()
p('=== _batch_crawl.log TAIL (60 lines) ===')
bl = rd(BLOG).splitlines()
p('\n'.join(bl[-60:]))
p('batch_log total lines=%d' % len(bl))

p()
p('=== _batch_crawl.log 关键行统计 ===')
pats = {
    'start_banner': r'启动|START|BEGIN',
    'finished_combo': r'完成|✓|已补|added',
    'auto_correct': r'★.*科类自动纠正',
    'fail3': r'连续失败\s*3\s*次',
    'bang': r'!!',
    'rate1069': r'1069',
    'reqfail': r'请求失败',
    'traceback': r'Traceback',
    'prov_line': r'\|\s*(物理类|历史类|综合)\s*\|',
}
for k, pat in pats.items():
    ms = [l for l in bl if re.search(pat, l)]
    p('%-14s %d' % (k, len(ms)))
    if k in ('auto_correct', 'fail3', 'bang', 'rate1069', 'reqfail', 'traceback') and ms:
        for l in ms[-12:]:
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
    for l in ms[-8:]:
        p('     | %s' % l[:220])

with io.open(os.path.join(ROOT, '_wd_probe14.out'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(out))
print('\n'.join(out))
