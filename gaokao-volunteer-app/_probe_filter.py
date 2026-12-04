# -*- coding: utf-8 -*-
"""探针：score/special 是否支持「分数过滤 / 排序」参数（只读，逐参数 1 次请求）。

动机：单 (省,年,科类) 被服务端 page>=201 截断在 4000 条。已证实 `school_id`
分片可用（路线 B），但需 ~2255 次请求。若接口还支持**分数区间过滤**或**排序方向**，
则可用「分段抓取」把 10000 条按 ≤4000 一段切开，请求数降一个数量级。

判据：带上某参数后 `numFound` 与基线（无参数）不同 ⇒ 该参数被服务端认可；
      numFound 相同 ⇒ 参数被忽略（或过滤无效）。

用法：python _probe_filter.py <pid> <year> <cat>
"""
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request

BASE = 'https://api.eol.cn/gkcx/api/?access_token=&signsafe='
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Referer': 'https://www.gaokao.cn/',
}
CTX = ssl.create_default_context()
PID = sys.argv[1] if len(sys.argv) > 1 else '52'
YEAR = sys.argv[2] if len(sys.argv) > 2 else '2026'
CAT = sys.argv[3] if len(sys.argv) > 3 else '物理类'

CANDIDATES = [
    ('基线', ''),
    ('min_score=650', '&min_score=650'),
    ('max_score=610', '&max_score=610'),
    ('score_start=600&score_end=700', '&score_start=600&score_end=700'),
    ('fs_min=600&fs_max=700', '&fs_min=600&fs_max=700'),
    ('start_score=600', '&start_score=600'),
    ('order=asc', '&order=asc&order_by=min_score'),
    ('sort=min_score&sort_type=asc', '&sort=min_score&sort_type=asc'),
]


def call(extra):
    url = (BASE + f'&local_province_id={PID}'
           f'&uri=apidata/api/gk/score/special'
           f'&year={YEAR}&page=1&size=20'
           f'&local_type_name={urllib.parse.quote(CAT)}{extra}')
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def main():
    print(f'参数探针: pid={PID} {YEAR} {CAT}')
    base_nf = None
    for tag, extra in CANDIDATES:
        try:
            res = call(extra)
        except Exception as e:
            print(f'  {tag:<32} 请求失败 {str(e)[:60]}')
            time.sleep(6)
            continue
        d = res.get('data') or {}
        items = d.get('item') or []
        nf = d.get('numFound')
        first_min = items[0].get('min') if items else None
        last_min = items[-1].get('min') if items else None
        if base_nf is None:
            base_nf = nf
        flag = ''
        if nf != base_nf:
            flag = '  ★ 生效（numFound 变化）'
        print(f'  {tag:<32} code={res.get("code")} numFound={nf} 条数={len(items)} '
              f'首条min={first_min} 末条min={last_min}{flag}')
        time.sleep(6)


if __name__ == '__main__':
    main()
