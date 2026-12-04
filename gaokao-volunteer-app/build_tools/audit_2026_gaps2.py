# -*- coding: utf-8 -*-
"""追加检查：admission_plans / 历史年份体量 / 疑点院校。只读。"""
import collections
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
d = json.load(open("builtin_data.json", encoding="utf-8-sig"))

print("A. admission_plans 细节")
ap = d["admission_plans"]["黑龙江"]["2026"]
print("  类型:", type(ap).__name__, "键:", list(ap.keys()))
for k, v in ap.items():
    print(f"  {k}: {type(v).__name__} n={len(v) if hasattr(v,'__len__') else '?'}")
    if isinstance(v, list) and v:
        print("    sample:", json.dumps(v[0], ensure_ascii=False)[:300])
    if isinstance(v, dict):
        print("    子键:", list(v.keys())[:6])

print()
print("B. 黑龙江 各年份 组级/专业级 体量")
tg = d["toudang_groups"]["黑龙江"]
mt = d["major_toudang"]["黑龙江"]
for y in sorted(tg.keys()):
    a = sum(len(v) for v in tg[y].values() if isinstance(v, list))
    b = sum(len(v) for v in mt.get(y, {}).values() if isinstance(v, list))
    print(f"  {y}: 组级 {a:<7} 专业级 {b}")

print()
print("C. 疑点：昆山杜克大学 在专业级中的专业")
for cat in ("物理类", "历史类"):
    for r in mt["2026"].get(cat, []):
        if r.get("name") == "昆山杜克大学":
            print(f"  [{cat}] src={r.get('source')} 专业={r.get('major_name')}")
            break
c = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in mt["2026"].get(cat, []):
        if r.get("name") == "昆山杜克大学":
            c[str(r.get("source"))] += 1
print("  昆山杜克 记录数:", dict(c))

print()
print("D. score_tables 黑龙江 2026 是否有一分一段")
st = d.get("score_tables", {}).get("黑龙江", {})
y26 = st.get("2026")
if y26:
    print("  类型:", type(y26).__name__)
    if isinstance(y26, dict):
        for k, v in list(y26.items())[:6]:
            print(f"   {k}: {type(v).__name__} n={len(v) if hasattr(v,'__len__') else v}")
        if isinstance(y26, list) and y26:
            print("   sample:", json.dumps(y26[0], ensure_ascii=False)[:200])
else:
    print("  2026 无一分一段数据")

print()
print("E. control_scores 2026 已入库确认")
print(" ", json.dumps(d["control_scores"]["黑龙江"]["2026"], ensure_ascii=False))
