# -*- coding: utf-8 -*-
"""疑点深挖：hlj2026_jihua 来源校名-专业错配规模。只读。"""
import collections
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
d = json.load(open("builtin_data.json", encoding="utf-8-sig"))
mt = d["major_toudang"]["黑龙江"]["2026"]

# 1. 中央司法警官学院 是否存在
tgt = "中央司法警官学院"
found = []
for cat in ("物理类", "历史类"):
    for r in mt.get(cat, []):
        if r.get("name") == tgt:
            found.append((cat, r.get("source"), r.get("major_name")))
print(f"中央司法警官学院 专业级记录: {len(found)}")
for f in found[:6]:
    print("  ", f)

# 2. 监狱学 出现在哪些校名下
c = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in mt.get(cat, []):
        if "监狱学" in str(r.get("major_name") or ""):
            c[r.get("name")] += 1
print()
print("「监狱学」出现的校名分布:")
for k, v in c.most_common(10):
    print(f"  {k}: {v}")

# 3. hlj2026_jihua 来源记录规模
c2 = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in mt.get(cat, []):
        if r.get("source") == "hlj2026_jihua":
            c2[r.get("name")] += 1
print()
print(f"hlj2026_jihua 来源记录: {sum(c2.values())} 条 / {len(c2)} 所院校")
print("  记录数最多的 10 所:")
for k, v in c2.most_common(10):
    print(f"   {k}: {v}")

# 4. 检查一个可疑校名是否含空格（源数据串行错位特征）
weird = [n for n in c2 if " " in n and "(" in n]
print()
print(f"含空格+括号的可疑校名 {len(weird)} 个，样例:", weird[:8])
