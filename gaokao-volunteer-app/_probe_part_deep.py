# -*- coding: utf-8 -*-
"""精确诊断：为何「大分区」声明完成但库内条数远低于 numFound。

假设待验：
 H1 深分页在过滤查询下不稳定/重复（page 越深返回同一批）
 H2 过滤查询的 numFound 被服务端封顶（如 1000/1260），实际可翻页数远小于 numFound
 H3 level3_name 细分后各子项 numFound 之和 << 父项 numFound（部分记录 l3 不在静态表内）
"""
import sys
import time

sys.path.insert(0, r'D:\CodeArts\gz\gaokao-volunteer-app')
from _batch_crawl import PIDS, fetch  # noqa: E402

D = 5.0


def q(pid, cat, **kw):
    code, items, nf = fetch(pid, cat, **kw)
    time.sleep(D)
    return code, items, nf


def sig(items):
    if not items:
        return '<空>'
    it = items[0]
    return '%s|%s|%s' % (it.get('name'), it.get('spname'), it.get('min'))


print('=' * 78)
print('A. 理学 （level2=理学, 声明 numFound=2320）深分页采样')
print('=' * 78)
for pg in (1, 20, 50, 100, 116, 117, 150):
    code, items, nf = q('15', '物理类', page=pg, level2='理学')
    print('  page=%-4d code=%s numFound=%-6s 返回=%-3d 首行=%s'
          % (pg, code, nf, len(items), sig(items)))

print()
print('=' * 78)
print('B. 工学 （level2=工学, 声明 numFound=5978）深分页采样')
print('=' * 78)
for pg in (1, 100, 200, 201):
    code, items, nf = q('15', '物理类', page=pg, level2='工学')
    print('  page=%-4d code=%s numFound=%-6s 返回=%-3d 首行=%s'
          % (pg, code, nf, len(items), sig(items)))

print()
print('=' * 78)
print('C. 工学 按 level3_name 细分：各子项 numFound 之和 vs 父项 5978')
print('=' * 78)
L3S = ['力学类', '机械类', '计算机类', '土木类', '电气类', '材料类', '交叉工程类',
       '公安技术类', '林业工程类', '兵器类']
tot = 0
for l3 in L3S:
    code, items, nf = q('15', '物理类', page=1, level2='工学', level3=l3)
    print('  %-10s code=%s numFound=%-6s 返回=%-3d 首行=%s'
          % (l3, code, nf, len(items), sig(items)))
    tot += (nf or 0)
print('  ---- 抽样 %d 个专业类 numFound 之和 = %d' % (len(L3S), tot))

print()
print('=' * 78)
print('D. 交叉验证：山东·综合 工学（声明 10000）')
print('=' * 78)
for pg in (1, 200):
    code, items, nf = q('37', '综合', page=pg, level2='工学')
    print('  page=%-4d code=%s numFound=%-6s 返回=%-3d 首行=%s'
          % (pg, code, nf, len(items), sig(items)))
for l3 in ('机械类', '计算机类'):
    code, items, nf = q('37', '综合', page=1, level2='工学', level3=l3)
    print('  l3=%-8s numFound=%-6s 返回=%-3d 首行=%s' % (l3, nf, len(items), sig(items)))

print()
print('=' * 78)
print('E. local_batch_name 能否再切一刀（内蒙古物理 理学 批次）')
print('=' * 78)
for b in ('本科批', '本科一批', '本科二批'):
    code, items, nf = q('15', '物理类', page=1, level2='理学', batch=b)
    print('  batch=%-8s code=%s numFound=%-6s 返回=%-3d' % (b, code, nf, len(items)))
print('DONE')
