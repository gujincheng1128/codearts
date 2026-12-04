# -*- coding: utf-8 -*-
"""遗留项深度勘察 v2：一分一段结构 / 招生计划 / 批次口径 / 轮次线索。"""
import io
import json
import os
from collections import Counter

os.chdir(r"D:/CodeArts/gz/gaokao-volunteer-app")
OUT = []
def p(s=""): OUT.append(str(s))

data = json.load(io.open("builtin_data.json", encoding="utf-8"))

# ---------- A. score_tables 结构 ----------
st = data.get("score_tables", {})
p("[score_tables] provinces = %s" % list(st.keys()))
hl = st.get("黑龙江", {})
p("  黑龙江 years = %s" % (list(hl.keys()) if isinstance(hl, dict) else type(hl)))
if isinstance(hl, dict):
    for y in sorted(hl.keys()):
        v = hl[y]
        if isinstance(v, dict):
            p("    %s: cats=%s" % (y, list(v.keys())))
            for c, rows in list(v.items())[:8]:
                if isinstance(rows, list) and rows:
                    p("        %s len=%d sample=%s" % (c, len(rows),
                      json.dumps(rows[0], ensure_ascii=False)[:200]))
        else:
            p("    %s: %s" % (y, type(v).__name__))

# ---------- B. admission_plans 结构 ----------
ap = data.get("admission_plans", {}).get("黑龙江", {})
p()
p("[admission_plans/Hlj] years = %s" % (list(ap.keys()) if isinstance(ap, dict) else type(ap)))
if isinstance(ap, dict):
    for y in sorted(ap.keys()):
        v = ap[y]
        if isinstance(v, dict):
            p("    %s cats=%s" % (y, {k: (len(x) if isinstance(x, list) else type(x).__name__)
                                     for k, x in list(v.items())[:8]}))
            for c, rows in list(v.items())[:3]:
                if isinstance(rows, list) and rows:
                    p("        [%s] len=%d sample=%s" % (c, len(rows),
                      json.dumps(rows[0], ensure_ascii=False)[:300]))
        elif isinstance(v, list):
            p("    %s list len=%d sample=%s" % (y, len(v),
              json.dumps(v[0], ensure_ascii=False)[:300] if v else ""))

# ---------- C. 缺批次口径重算 ----------
y26 = data["toudang_groups"]["黑龙江"]["2026"]
p()
p("[批次口径]")
for cat, rows in y26.items():
    b0 = [r for r in rows if not str(r.get("batch", "")).strip()]
    lb0 = [r for r in rows if not str(r.get("local_batch_name", "")).strip()]
    p("  %s: batch空=%d  local_batch_name空=%d  total=%d" % (cat, len(b0), len(lb0), len(rows)))
allrows = [r for cat, rows in y26.items() for r in rows]
b0 = [r for r in allrows if not str(r.get("batch", "")).strip()]
p("  合计 batch空=%d" % len(b0))
p("  batch空 src分布=%s" % Counter(r.get("source", "?") for r in b0).most_common())
p("  batch空 cat分布=%s" % Counter(
    cat for cat, rows in y26.items() for r in rows
    if not str(r.get("batch", "")).strip()).most_common())
for r in b0[:12]:
    p("    %s | gc=%s | 分=%s | lbn=%s | src=%s" % (
        r.get("name"), r.get("group_code"), r.get("min"),
        r.get("local_batch_name", ""), r.get("source", "")))

# ---------- D. batch 全量取值分布（看有无轮次线索） ----------
p()
p("[batch 取值分布 2026]")
p("  %s" % Counter(r.get("batch", "(空)") for r in allrows).most_common(30))

# ---------- E. 无 code 的 hljea_zj 画像 ----------
p()
nocode = [r for r in allrows if not str(r.get("code", "")).strip()]
p("[无code] total=%d" % len(nocode))
p("  hljea_zj 样本:")
for r in [x for x in nocode if x.get("source") == "hljea_zj"][:8]:
    p("    %s | gc=%s | 分=%s | 批次=%s" % (r.get("name"), r.get("group_code"),
                                           r.get("min"), r.get("batch")))
p("  gk100 样本:")
for r in [x for x in nocode if x.get("source") == "gk100_2026"][:6]:
    p("    %s | gc=%s | 分=%s | 批次=%s" % (r.get("name"), r.get("group_code"),
                                           r.get("min"), r.get("batch")))

# ---------- F. school_database 是否带 code ----------
sd = data.get("school_database", {}).get("all", [])
p()
p("[school_database] len=%d" % len(sd))
if sd:
    p("  sample=%s" % json.dumps(sd[0], ensure_ascii=False)[:400])
    coded = [s for s in sd if s.get("code") or s.get("official_code")]
    p("  带code的=%d" % len(coded))

io.open("_leftover_audit2.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("OK")
