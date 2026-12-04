# -*- coding: utf-8 -*-
"""P2 分析 v2: 用「批次细标签」判定真冲突

批次的细标签优先取 local_batch_name（保留征集次数），缺失时回退 batch。
"""
import json, collections, os

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
d = json.load(open(os.path.join(APP, "builtin_data.json"), encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]

def num(v):
    try: return int(float(v))
    except (TypeError, ValueError): return None

def fine_batch(r):
    lb = str(r.get("local_batch_name") or "").strip()
    if lb:
        return lb
    return str(r.get("batch") or "").strip()

# 1) 各来源是否有 local_batch_name
print("=== 各来源 batch 线索覆盖 ===")
src_stat = collections.defaultdict(lambda: [0, 0])
for cat in ("物理类", "历史类"):
    for r in tg.get(cat, []):
        if not isinstance(r, dict): continue
        s = str(r.get("source") or "(空)")
        src_stat[s][0] += 1
        if str(r.get("local_batch_name") or "").strip():
            src_stat[s][1] += 1
for s, (tot, has) in sorted(src_stat.items(), key=lambda x: -x[1][0]):
    print(f"   {s:<34} {tot:>5} 条, 有 local_batch_name {has:>5}")

# 2) 细标签下的冲突
conflicts = []
by_cat = collections.Counter()
src_pairs = collections.Counter()
for cat in ("物理类", "历史类"):
    idx = collections.defaultdict(list)
    for r in tg.get(cat, []):
        if not isinstance(r, dict): continue
        gc = str(r.get("group_code") or "").strip()
        if not gc: continue
        idx[(r.get("name", ""), gc, fine_batch(r))].append(r)
    for (nm, gc, bt), recs in idx.items():
        scores = collections.defaultdict(list)
        for r in recs:
            s = num(r.get("min"))
            if s is None: continue
            scores[s].append(r)
        if len(scores) > 1:
            by_cat[cat] += 1
            for s, rs in scores.items():
                for r in rs:
                    src_pairs[str(r.get("source") or "(空)")] += 1
            conflicts.append({"cat": cat, "name": nm, "group_code": gc, "batch": bt,
                              "scores": {s: [{"src": str(x.get("source")), "batch": x.get("batch"),
                                              "lbs": x.get("local_batch_name"), "sec": x.get("min_section")}
                                             for x in rs] for s, rs in scores.items()}})

print(f"\n=== 细标签下真冲突: {len(conflicts)}  分科类: {dict(by_cat)}")
print("涉及来源:", src_pairs.most_common())
print("\n样本 10 条:")
for c in conflicts[:10]:
    print(f"  [{c['cat']}] {c['name']} 第{c['group_code']}组 | 细批次 {c['batch']}")
    for s, rs in sorted(c["scores"].items()):
        print(f"      {s}分 <- " + "; ".join(f"{x['src']}|batch={x['batch']}|lbs={x['lbs']}" for x in rs))

json.dump(conflicts, open(os.path.join(APP, "p2_conflicts_fine.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("\n已存 p2_conflicts_fine.json")
