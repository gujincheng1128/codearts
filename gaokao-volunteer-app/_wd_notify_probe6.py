# -*- coding: utf-8 -*-
"""只读探针 v6：结构/进度明细。"""
import os, json, io, sys, time

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer')
out = io.StringIO(); P = lambda *a: print(*a, file=out)

# 1) state
st = json.load(open(os.path.join(ROOT, '_batch_state.json'), encoding='utf-8'))
P('=== _batch_state.json ===')
P(' audit keys(%d): %s' % (len(st.get('audit', {})), sorted(st.get('audit', {}).keys())))
P(' size keys(%d): %s' % (len(st.get('size', {})), sorted(st.get('size', {}).keys())))
P(' fill keys(%d): %s' % (len(st.get('fill', {})), sorted(st.get('fill', {}).keys())))
P(' fill 明细:')
for k, v in st.get('fill', {}).items():
    P('   %-16s %s' % (k, json.dumps(v, ensure_ascii=False)[:200]))
P(' 剩余缺口组合 = size - fill:')
rem = [k for k in st.get('size', {}) if k not in st.get('fill', {})]
for k in sorted(rem):
    P('   %-16s 缺口下界=%s' % (k, st['size'][k]))
P(' 合计剩余 %d 组合' % len(rem))
P(' audit 缺口组合:')
for k, v in sorted(st.get('audit', {}).items()):
    if isinstance(v, dict) and v.get('gap'):
        P('   %-16s %s' % (k, json.dumps(v, ensure_ascii=False)[:180]))

# 2) landing json structure
P()
P('=== 落点 builtin_data.json 结构 ===')
raw = open(os.path.join(LAND, 'builtin_data.json'), 'rb').read()
d = json.loads(raw)
P(' top keys: %s' % list(d.keys())[:40])
P(' version=%r' % d.get('version'))
for cand in ('major_toudang', 'major_toudang_2026', 'toudang'):
    if cand in d:
        node = d[cand]
        P(' %s type=%s' % (cand, type(node).__name__))
        if isinstance(node, dict):
            ks = list(node.keys())
            P('   sub keys(%d) 前20: %s' % (len(ks), ks[:20]))
            for yk in ('2026', 2026):
                if yk in node:
                    y = node[yk]
                    P('   [%s] type=%s' % (yk, type(y).__name__))
                    if isinstance(y, dict):
                        tot = 0
                        lines = []
                        for prov, arr in y.items():
                            n = len(arr) if isinstance(arr, list) else -1
                            tot += n if n > 0 else 0
                            lines.append('%s=%d' % (prov, n))
                        P('   省份数=%d 总条数=%d' % (len(y), tot))
                        P('   明细: %s' % ' '.join(sorted(lines)))
        break
sys.stdout.buffer.write(out.getvalue().encode('utf-8'))
