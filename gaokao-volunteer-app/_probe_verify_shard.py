# -*- coding: utf-8 -*-
"""判定 eol 全局 numFound 是否可信（只读探针）。

思路：全局查询报 numFound=10000（恰好整千，可疑）。改为**逐校**查询同一 (省,年,科类)，
把每校自己的 numFound 加起来，与库内实存条数比对：
  - 若 ΣnumFound ≈ 库内实存  ⇒ 全局 10000 是展示上限/伪值，数据其实已基本完整；
  - 若 ΣnumFound ≫ 库内实存  ⇒ 确有大量院校/记录未采集。

用法: python _probe_verify_shard.py <prov> <pid> <cat> [样本校数]
"""
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
BASE = 'https://api.eol.cn/gkcx/api/?access_token=&signsafe='
H = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Referer': 'https://www.gaokao.cn/',
}
CTX = ssl.create_default_context()

import orjson


def fetch(pid, cat, sid=None, page=1, size=20):
    u = (BASE + '&local_province_id=%s&uri=apidata/api/gk/score/special&year=2026'
         '&page=%d&size=%d&local_type_name=%s' % (pid, page, size, urllib.parse.quote(cat)))
    if sid:
        u += '&school_id=%s' % sid
    try:
        r = json.loads(urllib.request.urlopen(
            urllib.request.Request(u, headers=H), timeout=30, context=CTX
        ).read().decode('utf-8', 'replace'))
    except Exception as e:
        return None, [], 'EXC:%s' % str(e)[:60]
    code = str(r.get('code'))
    d = r.get('data')
    if not isinstance(d, dict):
        return code, [], ('RATE' if code == '1069' else str(d)[:60])
    return code, (d.get('item') or []), d.get('numFound')


def main():
    prov, pid, cat = sys.argv[1], sys.argv[2], sys.argv[3]
    n_sample = int(sys.argv[4]) if len(sys.argv) > 4 else 12

    data = orjson.loads(open(os.path.join(ROOT, 'builtin_data.json'), 'rb').read())
    det = data['major_toudang'][prov]['2026'][cat]
    print('%s %s 库内实存: %d 条' % (prov, cat, len(det)))

    names = []
    for it in det:
        n = it.get('name')
        if n and n not in names:
            names.append(n)
    print('库内涉及院校: %d 所' % len(names))

    sd = {s.get('name'): s.get('gaokao_school_id')
          for s in data['school_database']['all']}
    ids = [(n, sd.get(n)) for n in names]

    have_id = [(n, i) for n, i in ids if i]
    print('其中可查到 school_id: %d 所' % len(have_id))

    # 库内每校条数
    from collections import Counter
    per = Counter(it.get('name') for it in det)

    # 抽样：覆盖「条数最多」与「条数最少」两端
    have_id.sort(key=lambda x: -per.get(x[0], 0))
    sample = have_id[:n_sample // 2] + have_id[-(n_sample - n_sample // 2):]
    print()
    print('抽样 %d 校（两端各半）:' % len(sample))
    print('  %-24s %6s %8s %6s' % ('院校', '库内', '逐校num', '页数'))
    s_lib = s_nf = 0
    for n, sid in sample:
        code, items, nf = fetch(pid, cat, sid, 1)
        if code is None or code != '200':
            print('  %-24s %6d   [%s] %s' % (n[:24], per.get(n, 0), code, nf))
            time.sleep(5)
            continue
        # 翻页
        pages = 1
        got = len(items)
        while len(items) == 20 and pages < 200:
            time.sleep(5)
            c2, it2, _ = fetch(pid, cat, sid, pages + 1)
            if c2 != '200' or not it2:
                break
            got += len(it2)
            pages += 1
            items = it2
        lib = per.get(n, 0)
        s_lib += lib
        s_nf += (nf or 0)
        print('  %-24s %6d %8s %6d   %s' % (
            n[:24], lib, nf, pages, '✗ 缺' if (nf or 0) > lib else '✓'))
        time.sleep(5)

    print()
    print('抽样 Σ库内=%d  Σ逐校numFound=%d' % (s_lib, s_nf))
    if s_lib and s_nf:
        print('比值 ΣnumFound / Σ库内 = %.2f' % (s_nf / s_lib))


if __name__ == '__main__':
    main()
