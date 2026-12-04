# -*- coding: utf-8 -*-
"""把 plan2026_matched.json 合并进 builtin_data.json 的 admission_plans['黑龙江']['2026']
（按 official_code + 类别 合并同一院校的多批次，先备份主数据）。
"""
import json, os, re, shutil, datetime

CRAWL = r"D:\CodeArts\gz\gaokao-volunteer-app\crawl"
BD = r"D:\CodeArts\gz\gaokao-volunteer-app\builtin_data.json"

# 1) 备份
bak = BD + ".bak_merge2026_" + datetime.date.today().isoformat()
shutil.copy2(BD, bak)
print("备份 ->", bak)

data = json.load(open(BD, encoding="utf-8"))
matched = json.load(open(os.path.join(CRAWL, "plan2026_matched.json"), encoding="utf-8"))

def is_noise(name):
    return re.sub(r"\d", "", name or "").strip() == ""

# 合并：key = (official_code or name, category)
agg = {}  # (key) -> record
order = []
for cat in ["物理类", "历史类"]:
    for sch in matched["categories"][cat]:
        name = sch["name"].strip()
        if is_noise(name):
            continue
        oc = sch.get("official_code") or name
        key = (oc, cat)
        if key not in agg:
            rec = {
                "official_code": sch.get("official_code"),
                "name": name,
                "hlj_code": sch.get("hlj_code"),
                "category": cat,
                "total_plan": 0,
                "groups": [],
                "majors": [],
            }
            agg[key] = rec
            order.append(key)
        rec = agg[key]
        rec["total_plan"] += sch.get("total_plan") or 0
        for g in sch.get("groups", []):
            if g not in rec["groups"]:
                rec["groups"].append(g)
        for m in sch.get("majors", []):
            rec["majors"].append(m)

# 写回 admission_plans
ap = data.setdefault("admission_plans", {}).setdefault("黑龙江", {}).setdefault("2026", {})
counts = {}
for cat in ["物理类", "历史类"]:
    lst = [agg[k] for k in order if agg[k]["category"] == cat]
    # 去重（按 official_code/name）
    seen = set(); uniq = []
    for r in lst:
        kk = (r.get("official_code") or r["name"], cat)
        if kk in seen: continue
        seen.add(kk); uniq.append(r)
    ap[cat] = uniq
    counts[cat] = len(uniq)

with open(BD, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False)
print("合并完成。 admission_plans['黑龙江']['2026']:")
print("  物理类院校数:", counts["物理类"], " 历史类院校数:", counts["历史类"])
print("total_plan 合计(物理):", sum(r['total_plan'] for r in ap['物理类']))
