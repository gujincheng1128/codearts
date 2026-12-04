# -*- coding: utf-8 -*-
"""4000 截断补抓 —— 计划测算（只读，不发请求）。

目的：在启动分片补抓前，算出「要抓哪些组合、每个组合要发多少次请求、总耗时多久」，
避免盲目开跑。核心思路：

  头部 4000（已抓） + school_id 分片补尾部 = 完整集合

候选院校池 = 「该省历史年份（2021–2025）出现过的院校」
             ∪ 「该省 2026 头部 4000 出现过的院校」
           减去「已在线上的院校」⇒ 只需对这些院校逐个 school_id 查询。

依据：
  - 单组合硬顶 4000 = 200 页 × size20（服务端 page 上限 200，已实证）。
  - `&school_id=X` 分片生效（已实证），且校库 `gaokao_school_id` == eol school_id 空间。

输出：目标组合清单 + 池大小 + 预计请求数 + 预计耗时（按 2s/请求）。
"""
import os
import re
import sys

import orjson

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
LAND = os.path.join(ROOT, '.gaokao-volunteer', 'builtin_data.json')
LOGS = ['_wd_run_2026.log', '_wd_run_2026_r1.log']
YEAR = '2026'


def parse_log_targets():
    """从两轮日志提取 (省, 年, 科类) -> 源侧 numFound（仅取被截断的）。"""
    found = {}
    pat = re.compile(r'(\S+?)\s+(\d{4})(\S+?):\s+\+(\d+)条 \(总(\d+)\)')
    for name in LOGS:
        p = os.path.join(ROOT, name)
        if not os.path.exists(p):
            continue
        txt = open(p, encoding='utf-8', errors='replace').read()
        for m in pat.finditer(txt):
            prov, yr, cat, added, total = m.groups()
            if yr != YEAR:
                continue
            added, total = int(added), int(total)
            key = (prov, cat)
            prev = found.get(key)
            if prev is None or total > prev:
                found[key] = total
    return found


def main():
    data = orjson.loads(open(LAND, 'rb').read())
    mt = data.get('major_toudang', {})
    lib = data.get('school_database', {}).get('all', [])
    # 校名 -> gaokao_school_id（eol id 空间）
    lib_id = {}
    for s in lib:
        if isinstance(s, dict):
            n, i = s.get('name'), s.get('gaokao_school_id')
            if n and i:
                lib_id[n] = str(i)

    log_targets = parse_log_targets()

    # ── 找出所有 2026 单科类恰好 4000 的组合（含日志缺失的河北/吉林）──
    print('=' * 78)
    print('目标组合（2026 单科类 == 4000，判定为服务端截断）')
    print('=' * 78)
    rows = []
    for prov, yd in mt.items():
        if not isinstance(yd, dict):
            continue
        y26 = yd.get(YEAR)
        if not isinstance(y26, dict):
            continue
        for cat, arr in y26.items():
            n = len(arr) if isinstance(arr, list) else 0
            if n != 4000:
                continue
            nf = log_targets.get((prov, cat))
            # 历史院校池（该省 2021-2025 全部年份记录里的院校名）
            hist = set()
            for y2, yd2 in yd.items():
                if y2 == YEAR or not isinstance(yd2, dict):
                    continue
                for arr2 in yd2.values():
                    if isinstance(arr2, list):
                        for e in arr2:
                            if isinstance(e, dict) and e.get('name'):
                                hist.add(e['name'])
            present = {e.get('name') for e in arr if isinstance(e, dict) and e.get('name')}
            pool = (hist | present) - present
            has_id = sum(1 for n2 in pool if n2 in lib_id)
            rows.append({
                'prov': prov, 'cat': cat, 'grabbed': n, 'numFound': nf,
                'hist': len(hist), 'present': len(present),
                'pool': len(pool), 'pool_with_id': has_id,
            })

    rows.sort(key=lambda r: -r['pool'])
    tot_req = 0
    print('%-8s %-6s %8s %10s %7s %8s %7s %8s' %
          ('省', '科类', '已抓', '源侧总数', '头部校', '历史校', '待查池', '池有ID'))
    for r in rows:
        nf = r['numFound'] if r['numFound'] is not None else -1
        print('%-8s %-6s %8d %10s %7d %8d %7d %8d' %
              (r['prov'], r['cat'], r['grabbed'],
               (str(nf) if nf > 0 else '待测'), r['present'], r['hist'],
               r['pool'], r['pool_with_id']))
        tot_req += r['pool_with_id'] if r['pool_with_id'] else r['pool']

    print('-' * 78)
    print('组合数: %d' % len(rows))
    print('预计请求数（上限，按待查池求和）: %d 次' % tot_req)
    print('预计耗时 @2s/请求: %.1f 小时' % (tot_req * 2 / 3600.0))
    print('预计耗时 @1.5s/请求: %.1f 小时' % (tot_req * 1.5 / 3600.0))
    print()
    print('说明: 待查池 = (该省历史年份院校 ∪ 2026头部院校) − 2026头部院校；')
    print('      池中不含 ID 的院校走校名兜底（跳过并记入报告），故用 pool_with_id 估算。')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
