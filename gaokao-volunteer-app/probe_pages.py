"""
定向探针: 测试指定页面在长冷却间隔下是否能返回数据。
用于判断 eol 限流是"瞬时"还是"对特定页持续封禁"。
"""
import json
import time
import random
import urllib.request
import urllib.parse
import ssl

EOL_API = 'https://api.eol.cn/gkcx/api/'
REFERER = 'https://gaokao.eol.cn/'
ORIGIN = 'https://gaokao.eol.cn'
PROVINCE_ID = 23
SIZE = 20
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def http_get(url):
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': UA, 'Accept': 'application/json, text/plain, */*',
            'Referer': REFERER, 'Origin': ORIGIN})
        with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except Exception as e:
        return {'__err__': str(e)[:60]}

def parse_items(d):
    if d is None:
        return None
    if '__err__' in d:
        return ('ERR', d['__err__'])
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        data = d.get('data')
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get('item', []) or []
        if isinstance(d.get('item'), list):
            return d['item']
    return []

def probe(year, page, cooldown=45, retries=3):
    url = (f'{EOL_API}?uri=apidata/api/gk/score/special&year={year}'
           f'&province_id={PROVINCE_ID}&luqu_type=2&page={page}&size={SIZE}')
    for i in range(retries):
        d = http_get(url)
        r = parse_items(d)
        if r is None:
            return ('HTTPERR',)
        if isinstance(r, tuple):
            return r
        if r:
            return ('OK', len(r))
        if i < retries - 1:
            time.sleep(cooldown + random.uniform(0, 10))
    return ('EMPTY',)

if __name__ == '__main__':
    year = 2025
    pages = [6, 7, 8, 10, 15, 20, 30, 50]
    print(f'探针: 年份={year} 冷却={45}s/次 重试=3')
    for p in pages:
        res = probe(year, p)
        print(f'  p{p}: {res}')
        time.sleep(5)
    print('探针结束')
