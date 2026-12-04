# -*- coding: utf-8 -*-
"""微探针：能否放大单页容量（决定补抓总请求数），~8 次请求。"""
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request

BASE = 'https://api.eol.cn/gkcx/api/?access_token=&signsafe='
H = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': 'https://www.gaokao.cn/',
}
CTX = ssl.create_default_context()


def q(qs):
    u = (BASE + '&local_province_id=33&uri=apidata/api/gk/score/special'
         '&year=2026&local_type_name=' + urllib.parse.quote('综合') + '&' + qs)
    try:
        raw = urllib.request.urlopen(
            urllib.request.Request(u, headers=H), timeout=30, context=CTX
        ).read().decode('utf-8', 'replace')
    except Exception as e:
        return 'EXC', None, 0
    r = json.loads(raw)
    d = r.get('data')
    if not isinstance(d, dict):
        return r.get('code'), None, 0
    return r.get('code'), d.get('numFound'), len(d.get('item') or [])


CASES = [
    'page=1&size=20',
    'page=1&size=25',
    'page=1&size=30',
    'page=1&page_size=100',
    'page=1&size=20&limit=100',
    'page=1&size=20&page_size=200',
    'page=2&size=20&page_size=200',
]

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    for c in CASES:
        code, nf, n = q(c)
        print('%-34s code=%s numFound=%-8s 条数=%d' % (c, code, nf, n))
        time.sleep(5)
