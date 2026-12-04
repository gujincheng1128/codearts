# -*- coding: utf-8 -*-
"""4000 截断的绕行可行性探针（只读）。

目的：确认 `score/special` 的 (page, size) 边界，判断能否靠放大 size 突破 4000。
已知：size=20 时 page=200 有数据、page=201 空 ⇒ 上限 4000 条。

判据：
  - 若 size=50/100 在 page 较大处仍返回满页 ⇒ 可用大 size 直接突破 4000。
  - 若 size 被服务端强制回落到 20 ⇒ 只能走「按院校分片」路线。

用法：python _probe_size.py <pid> <year> <cat>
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


def fetch(page, size, extra=''):
    url = (BASE + f'&local_province_id={PID}'
           f'&uri=apidata/api/gk/score/special'
           f'&year={YEAR}&page={page}&size={size}'
           f'&local_type_name={urllib.parse.quote(CAT)}{extra}')
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def show(tag, page, size, extra=''):
    try:
        res = fetch(page, size, extra)
    except Exception as e:
        print(f'  {tag:<28} 失败: {str(e)[:60]}')
        return
    code = res.get('code')
    if code != '0000':
        print(f'  {tag:<28} code={code}')
        return
    d = res.get('data') or {}
    items = d.get('item') or []
    print(f'  {tag:<28} code=0000 numFound={d.get("numFound")} '
          f'实际条数={len(items)} 首条={(items[0].get("name") if items else None)}')


def main():
    print(f'探针(边界): pid={PID} {YEAR} {CAT}')
    for size in (20, 50, 100):
        show(f'size={size} page=1', 1, size)
        time.sleep(6)
    # 若 size 被接受，验证大页是否仍可翻（突破 4000）
    show('size=100 page=40 (t=4000)', 40, 100)
    time.sleep(6)
    show('size=100 page=41 (t=4100)', 41, 100)
    time.sleep(6)
    # 备选分片维度：按批次过滤（若接口支持）
    show('size=20 page=1 +batch本科批', 1, 20, '&local_batch_name=' + urllib.parse.quote('本科批'))


if __name__ == '__main__':
    main()
