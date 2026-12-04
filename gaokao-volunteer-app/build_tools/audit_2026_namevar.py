# -*- coding: utf-8 -*-
"""校名异形统计 + hlj2026_jihua 错配明细。只读。"""
import collections
import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
d = json.load(open("builtin_data.json", encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]
mt = d["major_toudang"]["黑龙江"]["2026"]


def canon(s):
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"（": "(", "）": ")"})))


cnt = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in tg.get(cat, []):
        if r.get("name"):
            cnt[r["name"]] += 1
    for r in mt.get(cat, []):
        if isinstance(r, dict) and r.get("name"):
            cnt[r["name"]] += 1

groups = collections.defaultdict(list)
for n, c in cnt.items():
    groups[canon(n)].append((n, c))
print("括号异形对（含各写法记录数）：")
for k, v in groups.items():
    if len(v) > 1:
        print("  ", sorted(v, key=lambda x: -x[1]))

print()
print("hlj2026_jihua 全部 143 条按校名分布：")
c2 = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in mt.get(cat, []):
        if r.get("source") == "hlj2026_jihua":
            c2[r["name"]] += 1
for k, v in c2.most_common():
    print(f"  {k!r}: {v}")

print()
print("含数字串的异常校名：")
bad = [n for n in cnt if re.search(r"\d{3,}", n)]
for n in bad:
    print("  ", repr(n), cnt[n])
