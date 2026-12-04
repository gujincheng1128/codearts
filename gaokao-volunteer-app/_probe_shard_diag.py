# -*- coding: utf-8 -*-
"""诊断：school_id 分片请求返回了非预期结构（'str' object has no attribute 'get'）。

背景：_shard_fill.py 全量运行时，约 15:00–15:16 期间对多个院校连续 6 次重试
全部抛 AttributeError，日志只留异常字符串，未留原始响应体。

本脚本对**当时失败过的**院校（福建 pid=35 物理类 + 北京大学 school_id=31 等）
重放 3 次，打印 HTTP 状态与原始响应前 400 字符，判定是否风控/限速。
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

# (省pid, 省名, 科类, school_id, 校名)
CASES = [
    ('35', '福建', '物理类', '31', '北京大学'),
    ('35', '福建', '物理类', '140', '清华大学'),
    ('35', '福建', '物理类', '104', '华南理工大学'),
    ('52', '贵州', '物理类', '31', '北京大学'),
]


def probe(pid, cat, sid, name):
    url = (BASE + f'&local_province_id={pid}'
           f'&uri=apidata/api/gk/score/special'
           f'&year=2026&page=1&size=20'
           f'&local_type_name={urllib.parse.quote(cat)}'
           f'&school_id={urllib.parse.quote(sid)}')
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
            status = r.status
            raw = r.read().decode('utf-8', 'replace')
        print(f'  {name}(sid={sid}) HTTP={status} 长度={len(raw)}')
        print(f'    原始前400: {raw[:400]!r}')
        try:
            res = json.loads(raw)
            print(f'    json类型={type(res).__name__} '
                  f'code={res.get("code") if isinstance(res, dict) else "-"}')
            if isinstance(res, dict):
                d = res.get('data')
                print(f'    data类型={type(d).__name__} '
                      f'{"numFound=" + str(d.get("numFound")) if isinstance(d, dict) else repr(d)[:120]}')
        except Exception as e:
            print(f'    json解析失败: {type(e).__name__}: {e}')
    except Exception as e:
        print(f'  {name}(sid={sid}) 请求异常 {type(e).__name__}: {str(e)[:120]}')


def main():
    print(f'诊断重放：{len(CASES)} 个案例，间隔 8s')
    for pid, prov, cat, sid, name in CASES:
        probe(pid, cat, sid, name)
        time.sleep(8)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
