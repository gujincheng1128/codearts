# -*- coding: utf-8 -*-
"""只读：探测数据结构 + 正确统计 + batch_state 结构"""
import os, json, re

R = r'D:\CodeArts\gz\gaokao-volunteer-app'
GAO = os.path.join(R, '.gaokao-volunteer')

def probe(path, label):
    with open(path, 'r', encoding='utf-8') as f:
        d = json.load(f)
    mt = d.get('major_toudang', {})
    print('[%s] version=%s provinces=%d' % (label, d.get('version'), len(mt)))
    p0 = '黑龙江'
    node = mt[p0]
    print('  mt[黑龙江] keys:', list(node.keys())[:10])
    y = node.get('2026') or node.get(2026)
    print('  mt[黑龙江][2026] type=%s' % type(y).__name__)
    if isinstance(y, dict):
        print('  sub keys:', list(y.keys())[:20])
        for k, v in list(y.items())[:3]:
            print('    %s -> %s len=%s' % (k, type(v).__name__, len(v) if hasattr(v, '__len__') else '?'))
            if isinstance(v, list) and v:
                print('      sample:', json.dumps(v[0], ensure_ascii=False)[:300])
    # total
    total = 0
    det = {}
    for p, node in mt.items():
        y = node.get('2026') or node.get(2026)
        c = 0
        if isinstance(y, dict):
            for k, v in y.items():
                if isinstance(v, list):
                    c += len(v)
        elif isinstance(y, list):
            c = len(y)
        det[p] = c
        total += c
    print('  TOTAL=%d' % total)
    print('  ' + ' '.join('%s:%d' % (k, det[k]) for k in sorted(det)))
    return det, total, d.get('version')

land = probe(os.path.join(GAO, 'builtin_data.json'), '落点')
root = probe(os.path.join(R, 'builtin_data.json'), '根')
dl, dr = land[0], root[0]
diff = {k: dl.get(k, 0) - dr.get(k, 0) for k in set(dl) | set(dr)}
nz = {k: v for k, v in diff.items() if v}
print('分叉合计 = %d ; 分省 = %s' % (land[1] - root[1], nz))

print()
b = json.load(open(os.path.join(R, '_batch_state.json'), 'r', encoding='utf-8'))
print('[batch_state] top keys:', list(b.keys()))
for k, v in b.items():
    if isinstance(v, dict):
        print('  %s (dict %d): %s' % (k, len(v), str(list(v.keys()))[:200]))
    elif isinstance(v, list):
        print('  %s (list %d)' % (k, len(v)))
    else:
        print('  %s = %s' % (k, str(v)[:120]))
au = b.get('audit')
if isinstance(au, dict):
    for k, v in au.items():
        print('  audit.%s -> %s len=%s' % (k, type(v).__name__, len(v) if hasattr(v, '__len__') else '?'))
        if isinstance(v, dict):
            for kk, vv in list(v.items())[:60]:
                print('     %s = %s' % (kk, json.dumps(vv, ensure_ascii=False)[:150] if not isinstance(vv, (int, float, str)) else vv))
        elif isinstance(v, list):
            for vv in v[:60]:
                print('     ' + (json.dumps(vv, ensure_ascii=False)[:170] if not isinstance(vv, str) else vv))
elif isinstance(au, list):
    print('  audit list %d' % len(au))
    for vv in au[:60]:
        print('     ' + json.dumps(vv, ensure_ascii=False)[:170])
