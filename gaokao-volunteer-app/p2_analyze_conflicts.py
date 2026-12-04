# -*- coding: utf-8 -*-
"""P2 分析: 定位同组不同分的口径冲突

口径：同一 (category, name, group_code, batch) 出现多条记录且 min 不同 → 冲突
（必须计入 batch：不同批次的组号可重号，属合法并存）
"""
import json, collections, os

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
d = json.load(open(os.path.join(APP, "builtin_data.json"), encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]

def num(v):
    try: return int(float(v))
    except (TypeError, ValueError): return None

conflicts = []
by_cat = collections.Counter()
src_pairs = collections.Counter()
diff_dist = collections.Counter()

for cat in ("物理类", "历史类"):
    idx = collections.defaultdict(list)
    for r in tg.get(cat, []):
        if not isinstance(r, dict): continue
        gc = str(r.get("group_code") or "").strip()
        if not gc: continue
        idx[(r.get("name", ""), gc, str(r.get("batch") or ""))].append(r)
    for (nm, gc, bt), recs in idx.items():
        scores = {}
        for r in recs:
            s = num(r.get("min"))
            if s is None: continue
            scores.setdefault(s, []).append(r)
        if len(scores) > 1:
            by_cat[cat] += 1
            ssorted = sorted(scores)
            diff = ssorted[-1] - ssorted[0]
            diff_dist[diff] += 1
            pairs = collections.Counter()
            for s, rs in scores.items():
                for r in rs:
                    pairs[(str(r.get("source") or "(空)"), s)] += 1
            key = " vs ".join(sorted({p[0] for p in pairs}))
            src_pairs[key] += 1
            conflicts.append({
                "cat": cat, "name": nm, "group_code": gc, "batch": bt,
                "scores": {s: [{"source": str(r.get("source") or "(空)"), "batch": r.get("batch"),
                                "min_section": r.get("min_section")} for r in rs] for s, rs in scores.items()},
            })

print("=== P2 同组不同分冲突统计 ===")
print("总计:", len(conflicts), "  分科类:", dict(by_cat))
print("\n来源组合 top10:")
for k, v in src_pairs.most_common(10): print(f"   {v:>4}  {k}")
print("\n分差分布 (最高-最低):")
for k, v in sorted(diff_dist.items())[:15]: print(f"   差{k:>3}分: {v} 处")
print("\n样本 8 条:")
for c in conflicts[:8]:
    print(f"  [{c['cat']}] {c['name']} 第{c['group_code']}组 | 批次 {c['batch']}")
    for s, rs in sorted(c["scores"].items()):
        print(f"      {s}分 <- " + "; ".join(f"{x['source']}|{x['batch']}|位次{x['min_section']}" for x in rs))

json.dump(conflicts, open(os.path.join(APP, "p2_conflicts_report.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n明细已存 p2_conflicts_report.json")
