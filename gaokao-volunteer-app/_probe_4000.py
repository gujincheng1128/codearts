# -*- coding: utf-8 -*-
"""4000 截断判据探针（只读，3 次请求）。

背景：本次补全中 10 个 (省,科类) 组合恰好停在 4000 条整：
河北物理/历史、吉林物理/历史、重庆物理/历史、内蒙古物理/历史、
福建物理、浙江综合。4000 = 200 页 × 20 条，高度疑似分页上限。

判据设计：
  - 若 numFound > 4000 但 page=201 起返回空 → 服务端 page 上限（4000 硬截断）。
  - 若 numFound <= 4000 → 数据本身就这么点，非缺陷。
  - 若 page=201 仍有数据 → 是我们代码提前 break（须查 break 条件）。

用法：python _probe_4000.py <省pid> <年> <科类>   # 默认 33 2026 综合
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

PAGES = [1, 200, 201, 202, 250]


def fetch(page):
    url = (BASE + f'&local_province_id={PID}'
           f'&uri=apidata/api/gk/score/special'
           f'&year={YEAR}&page={page}&size=20'
           f'&local_type_name={urllib.parse.quote(CAT)}')
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def main():
    print(f'探针: pid={PID} year={YEAR} cat={CAT}')
    for pg in PAGES:
        try:
            res = fetch(pg)
        except Exception as e:
            print(f'  page={pg:<4} 请求失败: {str(e)[:70]}')
            time.sleep(6)
            continue
        code = res.get('code')
        if code != '0000':
            print(f'  page={pg:<4} code={code} (限速/拒绝)')
            time.sleep(6)
            continue
        d = res.get('data') or {}
        items = d.get('item') or []
        nf = d.get('numFound')
        first = items[0].get('name') if items else None
        print(f'  page={pg:<4} numFound={nf} item数={len(items)} 首条={first}')
        # page>200 是否返回与 page=200 相同（服务端"末页复用"伪数据）
        time.sleep(6)


if __name__ == '__main__':
    main()
