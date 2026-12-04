# -*- coding: utf-8 -*-
"""诊断：未定位轮次的原因 + 6 条歧义记录是否为纯重复。"""
import io
import json
import os
import re
from collections import Counter, defaultdict

import openpyxl

SRC = r"D:/opencode/gz/高考/sj/lzk2026"
os.chdir(r"D:/CodeArts/gz/gaokao-volunteer-app")

def canon(s):
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"（": "(", "）": ")"})))

FILEMETA = {"bk": ("本科批", None), "tq": ("提前批", None),
            "zc1": ("本科批征集", "第一次"), "zc2": ("本科批征集", "第二次"),
            "zc3": ("本科批征集", "第三次"), "zcZ": ("高职（专科）批征集", "最后一次"),
            "zkA": ("专科提前批A段", None), "zk": ("专科批", None)}
recs = []
for fn in sorted(os.listdir(SRC)):
    if not fn.endswith(".xlsx"):
        continue
    key = fn.split("_")[0]
    batch, rnd = FILEMETA.get(key, (key, None))
    wb = openpyxl.load_workbook(os.path.join(SRC, fn), read_only=True, data_only=True)
    for r in list(wb.active.iter_rows(values_only=True))[2:]:
        if not r or not r[0]:
            continue
        try:
            sc = float(r[5]) if r[5] is not None else None
        except (TypeError, ValueError):
            sc = None
        recs.append({"code": str(r[1]).strip(), "name": str(r[2]).strip(),
                     "gc": str(r[3]).strip().zfill(3), "score": sc,
                     "batch": batch, "round": rnd, "file": fn})
    wb.close()

off_nc = defaultdict(set)
for x in recs:
    off_nc[(canon(x["name"]), x["gc"])].add((x["batch"], x["round"], x["score"]))

data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))
y26 = data["toudang_groups"]["黑龙江"]["2026"]
allrows = [r for cat, rows in y26.items() for r in rows]

zj = [r for r in allrows if "征集" in (str(r.get("local_batch_name")) + str(r.get("batch")))]
print("[未定位轮次诊断] 征集记录 =", len(zj))
c = Counter()
samples = []
for r in zj:
    nm = canon(r.get("name"))
    gc = str(r.get("group_code", "")).strip()
    gc3 = gc[-3:].zfill(3) if gc else ""
    if not gc3:
        c["无组号"] += 1
        continue
    k = (nm, gc3)
    if k not in off_nc:
        c["官方无此(校,组)"] += 1
        if len(samples) < 6:
            samples.append((r.get("name"), gc3, r.get("min"), "official-missing"))
        continue
    try:
        sc = float(r.get("min"))
    except (TypeError, ValueError):
        c["无分数"] += 1
        continue
    e = off_nc[k]
    scores = {x[2] for x in e}
    if sc in scores:
        rounds = {x[1] for x in e if x[2] == sc and x[1]}
        if len(rounds) == 1:
            c["可唯一"] += 1
        elif not rounds:
            c["分值在官方表但无轮次标记"] += 1
        else:
            c["多轮同分"] += 1
    else:
        c["分数不符"] += 1
        if len(samples) < 12:
            samples.append((r.get("name"), gc3, r.get("min"), sorted(scores)[:6]))
print("  分布 =", dict(c))
print("  样本:")
for s in samples:
    print("    ", s)

# 交叉：用分钟区分——官方同(校,组)只有一条且分数不等
print()
print("[6 条歧义记录明细]")
targets = {"宁夏大学": "567", "南京师范大学": "566", "南京农业大学": "562",
           "山西大同大学": "485", "昆山杜克大学": "69", "山东第一医科大学": "474",
           "哈尔滨商业大学": "521"}
for nm, sc in targets.items():
    print("  --- %s 分=%s ---" % (nm, sc))
    for r in allrows:
        if canon(r.get("name")) == canon(nm) and str(r.get("min")) == sc:
            print("     gc=%-6s code=%-6s batch=%-14s 位次=%-7s src=%s"
                  % (r.get("group_code") or "-", r.get("code") or "-",
                     r.get("batch") or "-", r.get("min_section") or "-", r.get("source")))
