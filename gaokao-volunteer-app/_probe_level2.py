# -*- coding: utf-8 -*-
"""验证「学科门类(level2_name)」分区是否完备且不相交（只读，~16 次请求）。

判据：若 Σ numFound(各门类) 明显 > 全局 numFound（10000 封顶），
则全局值是上限伪值，且门类分区可用于「分而取全」。
"""
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request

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

MENLEI = ['哲学', '经济学', '法学', '教育学', '文学', '历史学', '理学',
          '工学', '农学', '医学', '管理学', '艺术学', '军事学']
ZHUANKE = ['农林牧渔大类', '资源环境与安全大类', '能源动力与材料大类',
           '土木建筑大类', '水利大类', '装备制造大类', '生物与化工大类',
           '轻工纺织大类', '食品药品与粮食大类', '交通运输大类',
           '电子与信息大类', '医药卫生大类', '财经商贸大类', '旅游大类',
           '文化艺术大类', '新闻传播大类', '教育与体育大类',
           '公安与司法大类', '公共管理与服务大类']


def q(pid, cat, extra='', page=1, size=20):
    u = (BASE + f'&local_province_id={pid}&uri=apidata/api/gk/score/special'
         f'&year=2026&page={page}&size={size}'
         f'&local_type_name={urllib.parse.quote(cat)}{extra}')
    try:
        raw = urllib.request.urlopen(
            urllib.request.Request(u, headers=H), timeout=30, context=CTX
        ).read().decode('utf-8', 'replace')
    except Exception as e:
        return 'EXC', None, None
    r = json.loads(raw)
    d = r.get('data')
    if not isinstance(d, dict):
        return r.get('code'), None, None
    it = d.get('item') or []
    return r.get('code'), d.get('numFound'), (it[0].get('name') if it else None)


def main():
    prov, pid, cat = '浙江', '33', '综合'
    data = orjson.loads(open(os.path.join(ROOT, 'builtin_data.json'), 'rb').read())
    have = len(data['major_toudang'][prov]['2026'][cat])

    c, nf, f = q(pid, cat)
    print('基线（无过滤）: code=%s numFound=%s first=%s' % (c, nf, f))
    print('库内现有: %d 条' % have)
    print()
    time.sleep(5)

    print('== 本科 12 门类 ==')
    tot = 0
    for m in MENLEI:
        c, nf, f = q(pid, cat, '&level2_name=' + urllib.parse.quote(m))
        tot += (nf or 0)
        print('   %-6s numFound=%-8s first=%s' % (m, nf, f))
        time.sleep(5)
    print('   Σ 12 门类 = %d' % tot)

    print()
    print('== 专科 19 大类（抽样 6 个，看是否有数据）==')
    Z2 = 0
    for m in ZHUANKE[:6]:
        c, nf, f = q(pid, cat, '&level2_name=' + urllib.parse.quote(m))
        Z2 += (nf or 0)
        print('   %-16s numFound=%-8s first=%s' % (m, nf, f))
        time.sleep(5)
    print('   Σ 抽样 6 大类 = %d' % Z2)

    print()
    print('== 批次对照 ==')
    for b in ('普通类一段', '普通类二段', '普通类提前批'):
        c, nf, f = q(pid, cat, '&local_batch_name=' + urllib.parse.quote(b))
        print('   %-12s numFound=%-8s first=%s' % (b, nf, f))
        time.sleep(5)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
