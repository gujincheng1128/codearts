# -*- coding: utf-8 -*-
"""探测能否用「批次 / 学科门类」分区绕过 4000 分页上限（只读，~10 次请求）。

若某个过滤参数被服务端真正采纳（numFound 变小、首条变化），则可用
「分区并行」以 O(分区数 × 200 页) 拿到全量，远优于逐校 8363 次请求。
"""
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

import orjson

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
BASE = 'https://api.eol.cn/gkcx/api/?access_token=&signsafe='
H = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': 'https://www.gaokao.cn/',
}
CTX = ssl.create_default_context()
SLEEP = 5


def q(pid, cat, extra='', page=1, size=20):
    u = (BASE + f'&local_province_id={pid}&uri=apidata/api/gk/score/special'
         f'&year=2026&page={page}&size={size}'
         f'&local_type_name={urllib.parse.quote(cat)}{extra}')
    try:
        raw = urllib.request.urlopen(
            urllib.request.Request(u, headers=H), timeout=30, context=CTX
        ).read().decode('utf-8', 'replace')
    except Exception as e:
        return None, None, None, 'EXC:%s' % str(e)[:50]
    r = json.loads(raw)
    d = r.get('data')
    if not isinstance(d, dict):
        return r.get('code'), None, None, str(d)[:60]
    it = d.get('item') or []
    first = (it[0].get('name') if it else None)
    return r.get('code'), d.get('numFound'), (first, len(it)), ''


def main():
    prov, pid, cat = '浙江', '33', '综合'
    data = orjson.loads(open(os.path.join(ROOT, 'builtin_data.json'), 'rb').read())
    arr = data['major_toudang'][prov]['2026'][cat]
    bc = Counter((e.get('batch') or '') for e in arr)
    print('库内 %s·%s 批次分布:' % (prov, cat))
    for k, v in bc.most_common(10):
        print('   %-24r %5d' % (k, v))
    batches = [k for k, _ in bc.most_common(6) if k]
    print()

    print('== 基线（无过滤）==')
    c, nf, info, msg = q(pid, cat)
    print('   code=%s numFound=%s first=%s' % (c, nf, info))
    time.sleep(SLEEP)

    print()
    print('== 试各过滤参数（逐批次值）==')
    for pname in ('local_batch_name', 'batch_name', 'local_batch_id'):
        for b in batches[:4]:
            extra = '&%s=%s' % (pname, urllib.parse.quote(b))
            c, nf, info, msg = q(pid, cat, extra)
            flag = ''
            if nf is not None and nf not in (0, 10000):
                flag = '  ★ 分区生效!'
            print('   %-18s %-22s code=%s numFound=%-8s first=%s%s'
                  % (pname, b[:22], c, nf, info, flag))
            time.sleep(SLEEP)

    print()
    print('== 试学科门类过滤 ==')
    for lv in ('level1_name', 'level2_name', 'level3_name'):
        for v in ('工学', '医学'):
            extra = '&%s=%s' % (lv, urllib.parse.quote(v))
            c, nf, info, msg = q(pid, cat, extra)
            flag = '  ★ 分区生效!' if (nf is not None and nf not in (0, 10000)) else ''
            print('   %-14s %-8s code=%s numFound=%-8s first=%s%s'
                  % (lv, v, c, nf, info, flag))
            time.sleep(SLEEP)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
