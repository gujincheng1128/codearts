# -*- coding: utf-8 -*-
"""只读探针 v5：第二轮/第三轮补全进度通报数据采集。严禁任何写操作（时间戳除外）。"""
import os, re, json, datetime, io, sys

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer')

def mt(p):
    try:
        return datetime.datetime.fromtimestamp(os.path.getmtime(p))
    except OSError:
        return None

def sz(p):
    try:
        return os.path.getsize(p)
    except OSError:
        try:
            with open(p, 'rb') as f:
                return len(f.read())
        except Exception:
            return -1

out = io.StringIO()
P = lambda *a: print(*a, file=out)

now = datetime.datetime.now()
P('NOW', now.isoformat(timespec='seconds'))
P()
P('=== 文件时间戳 / 体积 ===')
for name, p in [
    ('batch_crawl.log', os.path.join(ROOT, '_batch_crawl.log')),
    ('batch_state.json', os.path.join(ROOT, '_batch_state.json')),
    ('wd_run_2026.log', os.path.join(ROOT, '_wd_run_2026.log')),
    ('落点 builtin_data.json', os.path.join(LAND, 'builtin_data.json')),
    ('根 builtin_data.json', os.path.join(ROOT, 'builtin_data.json')),
    ('ckpt', os.path.join(LAND, '.crawl_2026_ckpt.txt')),
    ('done', os.path.join(LAND, '.crawl_2026_done')),
    ('heartbeat(落点)', os.path.join(LAND, '.crawl_2026_heartbeat')),
    ('pid(落点)', os.path.join(LAND, '.crawl_2026_pid')),
    ('heartbeat(根)', os.path.join(ROOT, '.crawl_2026_heartbeat')),
    ('pid(根)', os.path.join(ROOT, '.crawl_2026.pid')),
    ('heartbeat_batch', os.path.join(ROOT, '.batch_heartbeat')),
    ('shard_state', os.path.join(ROOT, '_shard_state.json')),
]:
    t = mt(p)
    ago = '' if t is None else ' (%.1f min ago)' % ((now - t).total_seconds() / 60.0)
    P('  %-24s %-30s size=%-12s%s' % (name, t.strftime('%Y-%m-%d %H:%M:%S') if t else 'MISSING', sz(p), ago))

P()
P('=== _batch_state.json 概要 ===')
try:
    st = json.load(open(os.path.join(ROOT, '_batch_state.json'), encoding='utf-8'))
    P('  top keys:', list(st.keys()))
    for k, v in st.items():
        if isinstance(v, dict):
            P('   %s: dict(%d) keys=%s' % (k, len(v), list(v.keys())[:12]))
        elif isinstance(v, list):
            P('   %s: list(%d) %s' % (k, len(v), v[:6]))
        else:
            P('   %s = %r' % (k, v))
except Exception as e:
    P('  ERR', e)

P()
P('=== 检查点 ===')
try:
    txt = open(os.path.join(LAND, '.crawl_2026_ckpt.txt'), encoding='utf-8').read()
    provs = [x.strip() for x in re.split(r'[\s,;]+', txt) if x.strip()]
    P('  条目数=%d' % len(provs))
    P('  ', txt.replace('\n', ' | ')[:600])
except Exception as e:
    P('  ERR', e)

P()
P('=== _batch_crawl.log 头部 60 行 ===')
try:
    raw = open(os.path.join(ROOT, '_batch_crawl.log'), 'rb').read()
    try:
        txt = raw.decode('utf-8')
    except UnicodeDecodeError:
        txt = raw.decode('gbk', errors='replace')
    lines = txt.splitlines()
    P('  总行数=%d' % len(lines))
    for ln in lines[:60]:
        P('  H|', ln)
except Exception as e:
    P('  ERR', e)

P()
P('=== _batch_crawl.log 尾部 30 行 ===')
for ln in lines[-30:]:
    P('  T|', ln)

P()
P('=== 「★ XX 2026 科类自动纠正」扫描（全部日志）===')
pat = re.compile(r'科类自动纠正')
hits = []
for fn in ['_batch_crawl.log', '_wd_run_2026.log', '_wd_run_2026_r1.log', '_allprov_2026.log',
           '_allprov_safe.log', '_batch_main.out', '_shard_fill.log', '_school_fill.log',
           '_wd_notify_probe5.out']:
    p = os.path.join(ROOT, fn)
    if not os.path.exists(p):
        continue
    try:
        raw = open(p, 'rb').read()
        try:
            t = raw.decode('utf-8')
        except UnicodeDecodeError:
            t = raw.decode('gbk', errors='replace')
        for i, ln in enumerate(t.splitlines(), 1):
            if pat.search(ln):
                hits.append((fn, i, ln.strip()[:200]))
    except Exception as e:
        hits.append((fn, -1, 'READ ERR %s' % e))
if hits:
    for h in hits[:60]:
        P('  ', h)
else:
    P('   0 行')

P()
P('=== 异常扫描（第三轮日志 _batch_crawl.log）===')
if 'lines' in dir():
    for kw in ['请求失败', '连续失败 3 次', '连续失败3次', '!!', '限速', '1069', 'Traceback',
               'PermissionError', 'WinError', '502', 'Error', 'Exception']:
        c = sum(1 for ln in lines if kw in ln)
        if c:
            P('  %-16s x%d' % (kw, c))

P()
P('=== 第三轮 completed 行（本轮新增省份）===')
comp = [ln for ln in lines if '全部完成' in ln]
for ln in comp:
    P('  ', ln)
P('  合计 %d 行' % len(comp))

P()
P('=== 数据文件版本/条数 ===')
def peek(path, label):
    try:
        raw = open(path, 'rb').read()
    except Exception as e:
        P('  %s ERR %s' % (label, e)); return
    P('  %s size=%d' % (label, len(raw)))
    try:
        d = json.loads(raw)
    except Exception as e:
        P('    json ERR', e); return
    P('    version=%r' % d.get('version'))
    mt26 = (d.get('major_toudang') or {}).get('2026')
    if isinstance(mt26, dict):
        tot = 0
        for prov, v in mt26.items():
            if isinstance(v, list):
                tot += len(v)
        P('    省份数=%d  2026条数=%d' % (len(mt26), tot))
        keys = ['北京', '天津', '山西', '内蒙古', '上海', '浙江', '山东', '河南', '海南',
                '四川', '贵州', '云南', '陕西', '甘肃', '青海', '宁夏', '吉林', '河北',
                '重庆', '福建', '黑龙江', '辽宁']
        P('    抽样:', {k: len(mt26[k]) if isinstance(mt26.get(k), list) else None for k in keys if k in mt26})
    else:
        P('    major_toudang.2026 缺失/非 dict')
peek(os.path.join(LAND, 'builtin_data.json'), '落点')
peek(os.path.join(ROOT, 'builtin_data.json'), '根')

sys.stdout.buffer.write(out.getvalue().encode('utf-8'))
