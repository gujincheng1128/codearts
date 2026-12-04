# -*- coding: utf-8 -*-
"""遗留 5 项可行性勘察（只读）。

产出 _leftover_audit.txt，报告：
  1. 顶层数据结构 / 是否有艺体一分一段
  2. 艺体记录缺位次情况
  3. 7 条歧义组号定位
  4. alt_scores 分布（征集轮次线索）
  5. 348 条无 code 记录画像
  6. 222 条缺批次记录画像 + 可交叉来源
"""
import io
import json
import os
import sys

PROJ = r"D:/CodeArts/gz/gaokao-volunteer-app"
os.chdir(PROJ)

OUT = []


def p(s=""):
    OUT.append(str(s))


data = json.load(io.open("builtin_data.json", encoding="utf-8"))
p("[TOP] keys = %s" % list(data.keys()))

# ---- 1. 找一分一段 / 计划类结构 ----
for k in data.keys():
    v = data[k]
    if isinstance(v, dict):
        p("  %s : dict, subkeys(<=12) = %s" % (k, list(v.keys())[:12]))
    elif isinstance(v, list):
        p("  %s : list len=%d" % (k, len(v)))
        if v and isinstance(v[0], dict):
            p("      sample keys = %s" % list(v[0].keys())[:20])
    else:
        p("  %s : %s" % (k, type(v).__name__))

hl = data.get("toudang_groups", {}).get("黑龙江", {})
y26 = hl.get("2026", {})
p()
p("[2026 cats] %s" % {k: len(v) for k, v in y26.items()})

# ---- 2. 艺体缺位次 ----
for cat in ("艺术类", "体育类"):
    rows = y26.get(cat, [])
    no_sec = [r for r in rows if not str(r.get("min_section", "")).strip()]
    p("[%s] total=%d 缺位次=%d" % (cat, len(rows), len(no_sec)))
    if rows:
        p("     sample = %s" % json.dumps(rows[0], ensure_ascii=False)[:400])

# ---- 3. 7 条歧义组号 ----
no_gc = [r for r in y26.get("物理类", []) + y26.get("历史类", [])
         for r in [r] if not str(r.get("group_code", "")).strip()]
p()
p("[缺组号] 物理+历史 = %d" % len(no_gc))
for r in no_gc[:20]:
    p("     %s %s %s 分=%s 批次=%s src=%s" % (
        r.get("name"), r.get("code", ""), r.get("group_name", ""),
        r.get("min"), r.get("batch", ""), r.get("source", "")))

# ---- 4. alt_scores ----
alt_total = 0
alt_rows = []
for cat, rows in y26.items():
    for r in rows:
        a = r.get("alt_scores")
        if a:
            alt_total += len(a)
            alt_rows.append(r)
p()
p("[alt_scores] 记录数=%d  alt条数=%d" % (len(alt_rows), alt_total))
for r in alt_rows[:8]:
    p("     %s gc=%s batch=%s main=%s" % (r.get("name"), r.get("group_code"),
                                          r.get("batch", ""), r.get("min")))
    p("        alt=%s" % json.dumps(r["alt_scores"], ensure_ascii=False)[:300])

# ---- 5. 348 无 code ----
no_code = [r for cat, rows in y26.items() for r in rows
           if not str(r.get("code", "")).strip()]
p()
p("[无code] %d 条" % len(no_code))
from collections import Counter
p("     src分布 = %s" % Counter(r.get("source", "?") for r in no_code).most_common())
p("     cat分布 = %s" % Counter(
    cat for cat, rows in y26.items() for r in rows
    if not str(r.get("code", "")).strip()).most_common())
for r in no_code[:10]:
    p("     %s | 分=%s | 批次=%s | src=%s" % (
        r.get("name"), r.get("min"), r.get("batch", ""), r.get("source", "")))

# ---- 6. 222 缺批次 ----
no_batch = [r for cat, rows in y26.items() for r in rows
            if not str(r.get("batch", "")).strip()
            and not str(r.get("local_batch_name", "")).strip()]
p()
p("[缺批次] %d 条" % len(no_batch))
p("     src分布 = %s" % Counter(r.get("source", "?") for r in no_batch).most_common())
p("     cat分布 = %s" % Counter(
    cat for cat, rows in y26.items() for r in rows
    if not str(r.get("batch", "")).strip()
    and not str(r.get("local_batch_name", "")).strip()).most_common())
for r in no_batch[:10]:
    p("     %s | 分=%s | 位次=%s | src=%s" % (
        r.get("name"), r.get("min"), r.get("min_section"), r.get("source", "")))

io.open("_leftover_audit.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("OK ->", os.path.abspath("_leftover_audit.txt"))
