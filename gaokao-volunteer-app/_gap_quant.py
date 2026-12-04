# -*- coding: utf-8 -*-
"""量化「头部 4000 部分覆盖」造成的缺口规模（只读，本地）。"""
import os
from collections import Counter

import orjson

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'

# 14 个截断组合（prov, cat, 源侧 numFound 若已知）
TRUNC = [
    ('山东', '综合', 10000), ('河北', '物理类', None), ('河北', '历史类', None),
    ('贵州', '物理类', 10000), ('贵州', '历史类', 10000),
    ('重庆', '物理类', 10000), ('重庆', '历史类', 8116),
    ('浙江', '综合', 10000), ('河南', '物理类', 4308),
    ('内蒙古', '物理类', 10000), ('内蒙古', '历史类', 6630),
    ('福建', '物理类', 5196), ('吉林', '物理类', None), ('吉林', '历史类', None),
]


def main():
    data = orjson.loads(open(os.path.join(ROOT, 'builtin_data.json'), 'rb').read())
    mt = data['major_toudang']
    sd = {s.get('name') for s in data['school_database']['all']}

    tot_schools = 0
    tot_low5 = tot_low10 = tot_low20 = 0
    print('%-6s %-5s %7s %7s | %6s %6s %6s %6s' % (
        '省', '科类', '库内', '源侧', '院校', '≤5条', '≤10条', '≤20条'))
    for prov, cat, nf in TRUNC:
        arr = mt.get(prov, {}).get('2026', {}).get(cat, [])
        c = Counter(x.get('name') for x in arr)
        low5 = sum(1 for n, k in c.items() if k <= 5)
        low10 = sum(1 for n, k in c.items() if k <= 10)
        low20 = sum(1 for n, k in c.items() if k <= 20)
        tot_schools += len(c)
        tot_low5 += low5
        tot_low10 += low10
        tot_low20 += low20
        print('%-6s %-5s %7d %7s | %6d %6d %6d %6d' % (
            prov, cat, len(arr), nf if nf else '?', len(c), low5, low10, low20))
    print()
    print('合计: 院校 %d 所 | ≤5条 %d | ≤10条 %d | ≤20条 %d' % (
        tot_schools, tot_low5, tot_low10, tot_low20))
    print()
    print('=== 浙江·综合 低条数院校样例（≤5 条，最多列 30）===')
    arr = mt['浙江']['2026']['综合']
    c = Counter(x.get('name') for x in arr)
    low = sorted([(n, k) for n, k in c.items() if k <= 5], key=lambda x: x[1])
    print('  共 %d 所' % len(low))
    for n, k in low[:30]:
        gap = '' if n not in sd else '  有ID'
        print('    %-26s %d%s' % (n[:26], k, gap))


if __name__ == '__main__':
    main()
