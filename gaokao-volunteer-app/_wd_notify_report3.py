# -*- coding: utf-8 -*-
"""只读采集：第二轮补全进度快照（严禁任何写操作 / 严禁网络探测）"""
import os, re, json, subprocess, sys, time

R = r'D:\CodeArts\gz\gaokao-volunteer-app'
GAO = os.path.join(R, '.gaokao-volunteer')

def sz(p):
    try:
        st = os.stat(p)
        return st.st_size, time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(st.st_mtime))
    except Exception as e:
        return None, 'MISSING'

out = []
def w(s=''):
    out.append(str(s))

# ---- 1. 进程 ----
try:
    cp = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'],
                        capture_output=True, shell=False)
    txt = cp.stdout.decode('gbk', errors='replace')
    py = []
    for line in txt.splitlines():
        parts = [x.strip('"') for x in line.split('","')]
        if not parts:
            continue
        nm = parts[0].strip('"')
        if nm.lower() in ('python.exe', 'pythonw.exe'):
            py.append(parts)
    w('[进程] python 系进程数 = %d' % len(py))
    for p in py:
        w('   %s PID=%s mem=%s' % (p[0], p[1], p[4] if len(p) > 4 else '?'))
except Exception as e:
    w('[进程] 采集失败: %r' % (e,))

# ---- 2. 关键文件状态 ----
w()
w('[文件 mtime/大小]')
for p in [os.path.join(R, '_wd_run_2026.log'),
          os.path.join(R, '_wd_run_2026_r1.log'),
          os.path.join(GAO, '.crawl_2026_ckpt.txt'),
          os.path.join(GAO, '.crawl_2026_done'),
          os.path.join(GAO, '.crawl_2026_heartbeat'),
          os.path.join(GAO, '.crawl_2026.pid'),
          os.path.join(GAO, 'builtin_data.json'),
          os.path.join(R, 'builtin_data.json'),
          os.path.join(R, '_batch_state.json'),
          os.path.join(R, '_batch_crawl.log'),
          os.path.join(R, '_shard_state.json')]:
    s, m = sz(p)
    w('   %-34s %s  %s' % (os.path.basename(p), ('%d B' % s) if s is not None else 'MISSING', m))

# ---- 3. 检查点 ----
w()
ck = os.path.join(GAO, '.crawl_2026_ckpt.txt')
try:
    with open(ck, 'r', encoding='utf-8') as f:
        raw = f.read()
    provs = [x.strip() for x in re.split(r'[,\s]+', raw) if x.strip()]
    w('[检查点] %d 项: %s' % (len(provs), ' '.join(provs)))
except Exception as e:
    w('[检查点] 读取失败 %r' % (e,))

# ---- 4. 补全日志扫描 ----
w()
log = os.path.join(R, '_wd_run_2026.log')
try:
    with open(log, 'r', encoding='utf-8', errors='replace') as f:
        lines = f.read().splitlines()
    w('[主线日志] %d 行' % len(lines))
    # 时间范围
    ts = [l[:19] for l in lines if re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', l)]
    if ts:
        w('   日志时间跨度: %s → %s' % (ts[0], ts[-1]))
    # 科类自动纠正
    fix = [l for l in lines if '★' in l and '自动纠正' in l]
    w('   ★科类自动纠正 行数 = %d' % len(fix))
    for l in fix:
        w('      ' + l.strip())
    # 异常
    for pat in ['请求失败', '连续失败', '!!', 'Traceback', '1069', '限速']:
        hit = [l for l in lines if pat in l]
        w('   [%s] %d 行' % (pat, len(hit)))
        for l in hit[:6]:
            w('      ' + l.strip()[:160])
    # 完成行
    comp = [l for l in lines if '完成' in l or '全部' in l]
    w('   含「完成/全部」行: %d，尾 12 行:' % len(comp))
    for l in lines[-12:]:
        w('      ' + l.strip()[:170])
except Exception as e:
    w('[主线日志] 读取失败 %r' % (e,))

# ---- 5. 数据条数 ----
w()
def count_prov(path, label):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            d = json.load(f)
        mt = d.get('major_toudang', {})
        provs = sorted(mt.keys())
        tot = 0
        det = {}
        for p in provs:
            v = mt[p].get('2026') or mt[p].get(2026) or []
            det[p] = len(v)
            tot += len(v)
        w('[%s] version=%s 省份=%d 总条数=%d' % (label, d.get('version'), len(provs), tot))
        w('   ' + ' '.join('%s%d' % (k, det[k]) for k in provs))
        return det, tot, d.get('version')
    except Exception as e:
        w('[%s] 读取失败 %r' % (label, e))
        return None, None, None

land, lt, lv = count_prov(os.path.join(GAO, 'builtin_data.json'), '落点')
root, rt, rv = count_prov(os.path.join(R, 'builtin_data.json'), '根')
if land and root:
    diff = {k: land.get(k, 0) - root.get(k, 0) for k in set(land) | set(root)}
    nz = {k: v for k, v in diff.items() if v}
    w('   分叉合计 = %s，分省: %s' % (lt - rt, nz))

# ---- 6. 第三轮缺口 ----
w()
bs = os.path.join(R, '_batch_state.json')
try:
    with open(bs, 'r', encoding='utf-8') as f:
        b = json.load(f)
    audit = b.get('audit') or {}
    gap = audit.get('gap') or []
    ok = audit.get('ok') or audit.get('complete') or []
    w('[第三轮 batch_state] gap=%d ok=%d' % (len(gap), len(ok)))
    tot_gap = 0
    for g in gap:
        if isinstance(g, dict):
            w('   GAP ' + json.dumps(g, ensure_ascii=False)[:200])
            for k in ('lower', 'gap', 'missing', 'delta', 'est'):
                if isinstance(g.get(k), int):
                    tot_gap += g[k]
                    break
        else:
            w('   GAP ' + str(g)[:200])
    w('   缺口下界合计(尽力估算) = %d' % tot_gap)
    filled = b.get('fill') or b.get('filled') or {}
    w('   fill 键: %s' % json.dumps(filled, ensure_ascii=False)[:600])
except Exception as e:
    w('[第三轮 batch_state] 读取失败 %r' % (e,))

print('\n'.join(out))
