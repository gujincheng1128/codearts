# -*- coding: utf-8 -*-
"""4000 截断绕行路线 B：按院校分片探针（只读）。

已知（路线 A 已否）：
  - size 白名单 {5,10,20}，50/100 返回空 ⇒ 无法靠放大 size 突破。
  - page 上限 200 ⇒ 单 (省,年,科类) 硬顶 4000 条；浙江综合 numFound=10000 ⇒ 缺 6000。
  - local_batch_name 过滤不被支持（numFound=0）。

路线 B：请求是否支持 `school_id` 分片？若支持，则可对 numFound>4000 的组合
按院校逐校抓取，绕开 4000 上限。
判据：① page=1 条目里能否取到院校 id 字段；② 带 school_id 后 numFound 是否
显著变小（≤ 该校在全国该省的招生专业数）；③ 换另一个 school_id 结果是否不同。

用法：python _probe_shard.py <pid> <year> <cat>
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
PID = sys.argv[1] if len(sys.argv) > 1 else '33'
YEAR = sys.argv[2] if len(sys.argv) > 2 else '2026'
CAT = sys.argv[3] if len(sys.argv) > 3 else '综合'


def call(page=1, size=20, extra=''):
    url = (BASE + f'&local_province_id={PID}'
           f'&uri=apidata/api/gk/score/special'
           f'&year={YEAR}&page={page}&size={size}'
           f'&local_type_name={urllib.parse.quote(CAT)}{extra}')
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def main():
    print(f'路线B探针: pid={PID} {YEAR} {CAT}')
    res = call(1, 20)
    d = res.get('data') or {}
    items = d.get('item') or []
    if not items:
        print('  page=1 无数据，中止'); return
    print('  条目字段:', sorted(items[0].keys()))
    ids = []
    for it in items[:3]:
        sid = None
        for k in ('school_id', 'schoolId', 'sid', 'id', 'school_code'):
            if it.get(k):
                sid = (k, it[k]); break
        ids.append(sid)
        print('   %s 候选ID=%s' % (it.get('name'), sid))
    time.sleep(6)

    for k, v in [x for x in ids if x][:2]:
        try:
            r2 = call(1, 20, f'&school_id={urllib.parse.quote(str(v))}')
            d2 = r2.get('data') or {}
            i2 = d2.get('item') or []
            names = sorted({x.get('name') for x in i2})
            print(f'  school_id={v}({k}) -> numFound={d2.get("numFound")} 条数={len(i2)} '
                  f'院校={names[:5]}')
        except Exception as e:
            print(f'  school_id={v} 失败: {str(e)[:60]}')
        time.sleep(6)


if __name__ == '__main__':
    main()
