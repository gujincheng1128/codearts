# -*- coding: utf-8 -*-
"""探针：score/school 能否作为 2026 全量招生院校名单来源（只读，4 次请求）。

动机：分片补抓的候选池若只用「历史年份院校 ∪ 2026头部院校」，会漏掉
「2026 首次在该省招生、历史库中不存在」的院校。若 score/school（院校级）
可用且返回该省 2026 全部招生院校，则候选池可升级为权威全集。

判据：
  - code == '0000' 且 item 非空
  - numFound 远小于 4000（院校级不会撞分页上限）
  - item 含 school_id / name

用法：python _probe_school_list.py <pid> <year> <luqu_type>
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
LUQU = sys.argv[3] if len(sys.argv) > 3 else '2'


def call(uri, page=1, size=20, extra=''):
    url = (BASE + f'&local_province_id={PID}'
           f'&uri={uri}'
           f'&year={YEAR}&page={page}&size={size}{extra}')
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def show(tag, res):
    code = res.get('code')
    d = res.get('data') or {}
    items = d.get('item') or []
    nf = d.get('numFound')
    print(f'  {tag}: code={code} numFound={nf} item={len(items)}')
    if items:
        print(f'    字段: {sorted(items[0].keys())}')
        for it in items[:3]:
            print(f'    name={it.get("name")!r} school_id={it.get("school_id")!r} '
                  f'min={it.get("min")!r}')
    return items


def main():
    print(f'探针 score/school: pid={PID} year={YEAR} luqu_type={LUQU}')
    variants = [
        ('A province_id+luqu_type', 'apidata/api/gk/score/school',
         f'&province_id={PID}&luqu_type={LUQU}'),
        ('B local_province_id+luqu_type', 'apidata/api/gk/score/school',
         f'&luqu_type={LUQU}'),
        ('C 无 luqu_type', 'apidata/api/gk/score/school', ''),
    ]
    for tag, uri, extra in variants:
        try:
            show(tag, call(uri, 1, 20, extra))
        except Exception as e:
            print(f'  {tag}: 失败 {str(e)[:70]}')
        time.sleep(6)
    # size 上限测试
    try:
        show('D size=100', call('apidata/api/gk/score/school', 1, 100,
                                f'&province_id={PID}&luqu_type={LUQU}'))
    except Exception as e:
        print(f'  D: 失败 {str(e)[:70]}')


if __name__ == '__main__':
    main()
