# -*- coding: utf-8 -*-
"""P3-c: 修复 37 条 eol 残缺记录（缺 source/category，group_name 退化为「（NNN）」）。

dry-run: P3_DRY=1 python p3_fix_orphans.py
"""
import io
import json
import os
import re
import shutil
from collections import Counter

os.chdir(r"D:/CodeArts/gz/gaokao-volunteer-app")
DRY = os.environ.get("P3_DRY") == "1"

data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))
y26 = data["toudang_groups"]["黑龙江"]["2026"]

OUT = []
def p(s=""): OUT.append(str(s))

st = Counter()
examples = []
for cat, rows in y26.items():
    for r in rows:
        if r.get("category"):
            continue
        ltn = str(r.get("local_type_name", "")).strip()
        if ltn:
            if not DRY:
                r["category"] = ltn
            st["补category"] += 1
        # eol 特征字段判定来源
        if not r.get("source"):
            if r.get("school_id") is not None or r.get("sg_info") or r.get("special_group"):
                if not DRY:
                    r["source"] = "eol_gkcx_2026"
                st["补source=eol"] += 1
            else:
                st["来源仍未知"] += 1
        # group_name 退化为「（NNN）」
        gn = str(r.get("group_name", "")).strip()
        gc = str(r.get("group_code", "")).strip()
        if gc and re.fullmatch(r"[（(]\s*\d{1,3}\s*[)）]", gn):
            new = "%s%s第%s组" % (r.get("name", ""), ltn or cat, gc)
            if not DRY:
                r["group_name"] = new
            st["修复group_name"] += 1
            if len(examples) < 5:
                examples.append((r.get("name"), gn, new))
        if not str(r.get("batch", "")).strip() and str(r.get("local_batch_name", "")).strip():
            if not DRY:
                r["batch"] = r["local_batch_name"]
            st["补batch"] += 1

p("修复统计 = %s" % dict(st))
for e in examples:
    p("   group_name: %s  「%s」 -> 「%s」" % e)

if DRY:
    p("[DRY-RUN] 未写盘")
else:
    bak = "builtin_data_before_p3orphan_20260913.json"
    if not os.path.exists(bak):
        shutil.copy("builtin_data.json", bak)
    tmp = "builtin_data.json.tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, "builtin_data.json")
    p("[写盘完成] 备份 = %s" % bak)

io.open("_p3_orphan_report.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("\n".join(OUT))
