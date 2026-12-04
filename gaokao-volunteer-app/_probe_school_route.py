# -*- coding: utf-8 -*-
"""验证 school_id 分片路线：每校 numFound 是否 > 库内记录数（即仍有可取的漏抓行）。"""
import json
import sys
import time

sys.path.insert(0, r'D:\CodeArts\gz\gaokao-volunteer-app')
from _batch_crawl import BASE, HEADERS, CTX, PAGE_SIZE, YEAR  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

D = 5.0


def fetch_school(pid, cat, sid, page=1, level2=None):
    url = (BASE + '&local_province_id=%s' % pid +
           '&uri=apidata/api/gk/score/special'
           '&year=%s&page=%d&size=%d' % (YEAR, page, PAGE_SIZE) +
           '&local_type_name=%s' % urllib.parse.quote(cat) +
           '&school_id=%s' % sid)
    if level2:
        url += '&level2_name=%s' % urllib.parse.quote(level2)
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS),
                                timeout=30, context=CTX) as r:
        res = json.loads(r.read().decode('utf-8', 'replace'))
    d = res.get('data')
    if not isinstance(d, dict):
        return res.get('code'), [], None
    return res.get('code'), (d.get('item') or []), d.get('numFound')


d = json.load(open(r'D:\CodeArts\gz\gaokao-volunteer-app\.gaokao-volunteer\builtin_data.json',
                   'r', encoding='utf-8'))
import collections  # noqa: E402
arr = d['major_toudang']['内蒙古']['2026']['物理类']
cnt = collections.Counter(e.get('name') for e in arr)
sd = d['school_database']['all']
ids = {s.get('name'): s.get('gaokao_school_id') for s in sd}

TARGETS = ['内蒙古大学', '内蒙古工业大学', '内蒙古农业大学', '内蒙古师范大学',
           '内蒙古民族大学', '北京大学', '鄂尔多斯应用技术学院', '内蒙古财经大学']

print('=' * 78)
print('内蒙古·物理类 —— school_id 分片可行性（每校 numFound vs 库内）')
print('=' * 78)
tot_nf = 0
tot_lib = 0
for n in TARGETS:
    sid = ids.get(n)
    if sid is None:
        print('  %-16s 无 school_id，跳过' % n)
        continue
    code, items, nf = fetch_school('15', '物理类', sid)
    time.sleep(D)
    lib = cnt.get(n, 0)
    tot_nf += (nf or 0)
    tot_lib += lib
    print('  %-16s id=%-5s code=%s numFound=%-5s 库内=%-4d %s'
          % (n, sid, code, nf, lib, '★ 有漏抓' if (nf or 0) > lib else '已完整'))
print('  ---- 合计 numFound=%d / 库内=%d' % (tot_nf, tot_lib))

print()
print('=' * 78)
print('附加：school_id + level2_name 是否可靠（内蒙古大学 分门类）')
print('=' * 78)
sid = ids['内蒙古大学']
for l2 in ('理学', '工学', '医学', '管理学'):
    code, items, nf = fetch_school('15', '物理类', sid, level2=l2)
    time.sleep(D)
    print('  l2=%-6s numFound=%-5s 返回=%-3d 首行专业=%s'
          % (l2, nf, len(items), items[0].get('spname') if items else '<空>'))

print()
print('=' * 78)
print('对照：不加 school_id 的同门类 numFound（内蒙古物理）')
print('=' * 78)
for l2 in ('理学', '医学'):
    url = (BASE + '&local_province_id=15&uri=apidata/api/gk/score/special'
           '&year=2026&page=1&size=20&local_type_name=%s&level2_name=%s'
           % (urllib.parse.quote('物理类'), urllib.parse.quote(l2)))
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS),
                               timeout=30, context=CTX) as r:
        res = json.loads(r.read().decode('utf-8', 'replace'))
    dd = res.get('data')
    nf = dd.get('numFound') if isinstance(dd, dict) else None
    print('  l2=%-6s 全组合 numFound=%s' % (l2, nf))
    time.sleep(D)
print('DONE')
