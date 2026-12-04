# -*- coding: utf-8 -*-
"""只读扫描：tests/ 中引用的文件路径存在性 + 陈旧信号。零写操作。"""
import re
import glob
import os

R = r'D:\CodeArts\gz\gaokao-volunteer-app'
PAT = re.compile(
    r'["\']([^"\']*(?:builtin_data[a-zA-Z_0-9]*\.json|_[a-z0-9_]+\.(?:log|py|json)'
    r'|\.crawl[^"\']*|\.trash[^"\']*|dist[^"\']*|\.gaokao[^"\']*))["\']', re.I)
# 排除明显的动态/非路径串
SKIP_SUB = ('*', '{', '%', '<', 'version', '3.13', 'import', 'def ', 'PASS', 'FAIL')

hits = {}
for f in glob.glob(os.path.join(R, 'tests', 'test_*.py')):
    src = open(f, encoding='utf-8', errors='replace').read()
    for m in PAT.finditer(src):
        p = m.group(1)
        if any(s in p for s in SKIP_SUB):
            continue
        hits.setdefault(p, set()).add(os.path.basename(f))

print('== 测试引用路径存在性（只列 MISSING）==')
n = 0
for p in sorted(hits):
    ap = p if os.path.isabs(p) else os.path.join(R, p)
    exists = os.path.exists(ap)
    if not exists:
        import glob as g
        cands = g.glob(ap.replace('\\', '/')) or g.glob(os.path.join(R, p).replace('\\', '/'))
        exists = bool(cands)
    if not exists:
        n += 1
        print('MISSING %-58s <- %s' % (p, ','.join(sorted(hits[p]))))
print('MISSING 合计 = %d / 引用路径 %d 个' % (n, len(hits)))

print()
print('== 版本钉死扫描（写死旧版本号的断言）==')
vp = re.compile(r'3\.12\.\d+|3\.13\.(?:[0-9]|[1-6][0-9]|7[0-8])\b')
for f in sorted(glob.glob(os.path.join(R, 'tests', 'test_*.py'))):
    src = open(f, encoding='utf-8', errors='replace').read()
    ms = set(vp.findall(src))
    if ms:
        print('%-42s %s' % (os.path.basename(f), sorted(ms)))
print('done')
