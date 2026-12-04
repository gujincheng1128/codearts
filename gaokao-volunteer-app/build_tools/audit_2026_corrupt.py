# -*- coding: utf-8 -*-
"""导出串行错名校名与错挂记录明细。只读。"""
import json
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
d = json.load(open("builtin_data.json", encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]
mt = d["major_toudang"]["黑龙江"]["2026"]

BAD = ["西师范大学科学技术学3715四川文化艺术学", "长春工业大学人文信息学3169吉林动画学"]

for where, store in (("组级", tg), ("专业级", mt)):
    for cat in ("物理类", "历史类", "综合类"):
        for r in store.get(cat, []):
            if isinstance(r, dict) and r.get("name") in BAD:
                print(f"[{where}/{cat}] {json.dumps(r, ensure_ascii=False)}")

print()
print("=== 昆山杜克大学 全部记录 ===")
for cat in ("物理类", "历史类"):
    for r in mt.get(cat, []):
        if isinstance(r, dict) and r.get("name") == "昆山杜克大学":
            print(f"[{cat}] {json.dumps(r, ensure_ascii=False)[:260]}")

print()
print("=== 中央司法警官学院 全部记录 ===")
for cat in ("物理类", "历史类"):
    for r in mt.get(cat, []):
        if isinstance(r, dict) and r.get("name") == "中央司法警官学院":
            print(f"[{cat}] {json.dumps(r, ensure_ascii=False)[:260]}")
