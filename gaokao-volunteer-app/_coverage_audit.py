# -*- coding: utf-8 -*-
"""跨省份/年份的录取数据覆盖缺口分析：找出 toudang_groups / major_toudang 薄弱项。"""
import io, sys, orjson
from collections import defaultdict
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

d = orjson.loads(open('builtin_data.json', 'rb').read())
provinces = d.get('provinces', {})
print("省份总数:", len(provinces))

tg = d.get('toudang_groups', {})
mt = d.get('major_toudang', {})

# 各省各年 toudang 投档条目数 + 院校数
print("\n=== toudang_groups 覆盖（投档组，每省每年份条目数 / 院校数）===")
rows = []
for prov, years in tg.items():
    if not isinstance(years, dict): continue
    for yr, cats in years.items():
        if not isinstance(cats, dict): continue
        ent = 0; sch = set()
        for c, lst in cats.items():
            if isinstance(lst, list):
                ent += len(lst)
                for e in lst:
                    if isinstance(e, dict) and e.get('name'): sch.add(e['name'])
        rows.append((prov, yr, ent, len(sch)))
rows.sort()
# 只打印每省最新两年 + 汇总
from collections import defaultdict
by_prov = defaultdict(list)
for prov, yr, ent, sch in rows:
    by_prov[prov].append((yr, ent, sch))

# 输出每省最大年份（最新）的覆盖
print(f"{'省份':<8}{'最新年':<8}{'投档条目':<12}{'院校数':<10}")
for prov in sorted(by_prov):
    latest = sorted(by_prov[prov])[-1]
    print(f"{prov:<8}{latest[0]:<8}{latest[1]:<12}{latest[2]:<10}")

# 找薄弱省份（最新年投档院校 < 500）
print("\n=== 薄弱省份（最新年份投档院校数 < 500）===")
weak = []
for prov in sorted(by_prov):
    latest = sorted(by_prov[prov])[-1]
    if latest[2] < 500:
        weak.append((prov, latest[0], latest[2]))
for w in weak:
    print(f"  {w[0]} {w[1]}: {w[2]} 院校")

# major_toudang 覆盖
print("\n=== major_toudang（专业级）覆盖省份/年份 ===")
mcount = defaultdict(int)
for prov, years in mt.items():
    if not isinstance(years, dict): continue
    for yr, cats in years.items():
        if not isinstance(cats, dict): continue
        n = sum(len(v) for v in cats.values() if isinstance(v, list))
        mcount[(prov, yr)] += n
print(f"专业级数据省份数: {len(mt)}")
for k in sorted(mcount):
    print(f"  {k[0]} {k[1]}: {mcount[k]} 条")
