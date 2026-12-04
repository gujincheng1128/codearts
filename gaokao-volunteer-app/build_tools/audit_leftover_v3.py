# -*- coding: utf-8 -*-
"""验证 admission_plans 能否回填 code / batch（只读）。"""
import io
import json
import os
import re
from collections import Counter, defaultdict

os.chdir(r"D:/CodeArts/gz/gaokao-volunteer-app")
OUT = []
def p(s=""): OUT.append(str(s))

data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))

def canon(s):
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"（": "(", "）": ")"})))

ap26 = data["admission_plans"]["黑龙江"]["2026"]

# 索引1: (canon(name), cat, gc3) -> {hlj_code}
idx_nc = defaultdict(set)
# 索引2: canon(name), cat -> {hlj_code}
idx_n = defaultdict(set)
# 索引3: canon(name) -> {hlj_code} (跨科类)
idx_n_any = defaultdict(set)
for cat in ("物理类", "历史类"):
    for sch in ap26.get(cat, []):
        nm = canon(sch.get("name"))
        code = str(sch.get("hlj_code", "")).strip()
        if not nm or not code:
            continue
        idx_n[(nm, cat)].add(code)
        idx_n_any[nm].add(code)
        for g in sch.get("groups", []) or []:
            gc = str(g.get("group_code") or g.get("group_no") or "").strip()
            if gc:
                idx_nc[(nm, cat, gc.zfill(3))].add(code)

p("[索引规模] (name,cat,gc)=%d  (name,cat)=%d  name=%d"
  % (len(idx_nc), len(idx_n), len(idx_n_any)))

y26 = data["toudang_groups"]["黑龙江"]["2026"]
allrows = [r for cat, rows in y26.items() for r in rows]

# ---------- 无 code ----------
nocode = [r for r in allrows if not str(r.get("code", "")).strip()]
stat = Counter()
hits = []
for r in nocode:
    nm, cat = canon(r.get("name")), r.get("category") or ""
    gc = str(r.get("group_code", "")).strip()
    gc3 = gc[-3:].zfill(3) if gc else ""
    got = None
    if gc3 and (nm, cat, gc3) in idx_nc:
        s = idx_nc[(nm, cat, gc3)]
        if len(s) == 1:
            got = next(iter(s)); stat["nc_unique"] += 1
        else:
            stat["nc_multi"] += 1
    elif (nm, cat) in idx_n:
        s = idx_n[(nm, cat)]
        if len(s) == 1:
            got = next(iter(s)); stat["n_unique"] += 1
        else:
            stat["n_multi"] += 1
    elif nm in idx_n_any:
        s = idx_n_any[nm]
        if len(s) == 1:
            got = next(iter(s)); stat["name_any_unique"] += 1
        else:
            stat["name_any_multi"] += 1
    else:
        stat["no_plan"] += 1
    if got:
        hits.append((r, got))

p()
p("[无code %d] 命中统计 = %s" % (len(nocode), dict(stat)))
p("  可回填 = %d" % len(hits))
p("  src分布(可回填) = %s" % Counter(r.get("source", "?") for r, _ in hits).most_common())
p("  样本:")
for r, c in hits[:15]:
    p("    %s [%s] gc=%s 分=%s -> code=%s" % (
        r.get("name"), r.get("category"), r.get("group_code"),
        r.get("min"), c))

p()
p("  [未命中原因] 样本:")
bad = [r for r in nocode if r not in [h[0] for h in hits]]
for r in bad[:15]:
    p("    %s [%s] gc=%s 分=%s src=%s" % (
        r.get("name"), r.get("category"), r.get("group_code"),
        r.get("min"), r.get("source")))

# ---------- 缺批次 ----------
nob = [r for r in allrows if not str(r.get("batch", "")).strip()]
p()
p("[缺批次 %d]" % len(nob))
for r in nob:
    p("    %s gc=%s 分=%s lbn=%s -> 拟填 batch=%s" % (
        r.get("name"), r.get("group_code"), r.get("min"),
        r.get("local_batch_name"), r.get("local_batch_name")))

# ---------- 7 条歧义：用计划表看该校组集合 ----------
p()
p("[7 条歧义组号 · 计划表可提供的候选组]")
targets = [("宁夏大学", "567"), ("南京师范大学", "566"), ("南京农业大学", "562"),
           ("山西大同大学", "485"), ("昆山杜克大学", "69"),
           ("哈尔滨商业大学", "521"), ("山东第一医科大学", "474")]
for nm, sc in targets:
    for cat in ("物理类", "历史类"):
        sch = [s for s in ap26.get(cat, []) if canon(s.get("name")) == canon(nm)]
        if sch:
            gs = [g.get("group_code") for g in (sch[0].get("groups") or [])]
            p("    %s [%s] 计划组=%s codes=%s" % (
                nm, cat, gs, [s.get("hlj_code") for s in sch]))
            break

io.open("_leftover_audit3.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("OK")
