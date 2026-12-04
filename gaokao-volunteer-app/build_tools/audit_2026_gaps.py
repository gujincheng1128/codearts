# -*- coding: utf-8 -*-
"""2026 数据缺口深挖（只读）。"""
import collections
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

d = json.load(open("builtin_data.json", encoding="utf-8-sig"))
print("=" * 72)
print("A. admission_plans 内容检查")
print("=" * 72)
ap = d.get("admission_plans", {})
print("顶层:", list(ap.keys()))
for prov, obj in ap.items():
    if isinstance(obj, dict):
        for y, v in obj.items():
            n = len(v) if isinstance(v, list) else (len(v) if isinstance(v, dict) else 0)
            print(f"  {prov}/{y}: type={type(v).__name__} n={n}")
            if n and isinstance(v, list):
                print("    sample:", json.dumps(v[0], ensure_ascii=False)[:300])

print()
print("=" * 72)
print("B. 校名括号全角/半角重复检查")
print("=" * 72)
tg26 = d["toudang_groups"]["黑龙江"]["2026"]
mt26 = d["major_toudang"]["黑龙江"]["2026"]
names = set()
for cat in ("物理类", "历史类"):
    for r in tg26.get(cat, []):
        if r.get("name"):
            names.add(r["name"])
    for r in mt26.get(cat, []):
        if isinstance(r, dict) and r.get("name"):
            names.add(r["name"])

def canon(s):
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"（": "(", "）": ")"})))

groups = collections.defaultdict(set)
for n in names:
    groups[canon(n)].add(n)
dup = {k: v for k, v in groups.items() if len(v) > 1}
print(f"疑似同校异形（括号/空格）: {len(dup)} 组")
for k, v in list(dup.items())[:15]:
    print("  ", sorted(v))

print()
print("=" * 72)
print("C. 组级「缺分数」记录明细（黑龙江 2026）")
print("=" * 72)
cnt = 0
for cat in ("物理类", "历史类"):
    for r in tg26.get(cat, []):
        if not r.get("min"):
            cnt += 1
            if cnt <= 12:
                print(f"  [{cat}] {r.get('name')} 组{r.get('group_code') or '-'} "
                      f"batch={r.get('batch') or '-'} sec={r.get('min_section') or '-'} src={r.get('source')}")
print(f"  合计 {cnt} 条")

print()
print("=" * 72)
print("D. 专业级「缺分数」记录明细（黑龙江 2026）")
print("=" * 72)
cnt = 0
srcs = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in mt26.get(cat, []):
        if not r.get("min"):
            cnt += 1
            srcs[str(r.get("source"))] += 1
            if cnt <= 10:
                print(f"  [{cat}] {r.get('name')} / {r.get('major_name')} src={r.get('source')}")
print(f"  合计 {cnt} 条；来源分布: {dict(srcs)}")

print()
print("=" * 72)
print("E. 名单内无数据院校（本科）抽样 30 所")
print("=" * 72)
moe = json.load(open("schools_moe_2026.json", encoding="utf-8-sig"))["schools"]
cov = set()
for cat in ("物理类", "历史类"):
    for r in tg26.get(cat, []):
        if r.get("name"):
            cov.add(canon(r["name"]))
    for r in mt26.get(cat, []):
        if isinstance(r, dict) and r.get("name"):
            cov.add(canon(r["name"]))
miss = [s for s in moe if canon(s["name"]) not in cov]
miss_bk = [s for s in miss if (s.get("level") or "") == "本科"]
print("无数据本科院校数:", len(miss_bk))
print("抽样:", "、".join(s["name"] for s in miss_bk[:30]))
print()
miss_zk = [s for s in miss if (s.get("level") or "") == "专科"]
print("无数据专科院校数:", len(miss_zk))
print("抽样:", "、".join(s["name"] for s in miss_zk[:20]))
