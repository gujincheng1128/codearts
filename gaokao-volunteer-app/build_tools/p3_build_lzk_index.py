# -*- coding: utf-8 -*-
"""构建官方 lzk2026 投档线索引（含批次/轮次/院校代号），并勘察 4 项遗留的可解度。"""
import io
import json
import os
import re
from collections import Counter, defaultdict

import openpyxl

SRC = r"D:/opencode/gz/高考/sj/lzk2026"
BASE = r"D:/CodeArts/gz/gaokao-volunteer-app"
os.chdir(BASE)

# 文件名前缀 -> (批次, 轮次)
FILEMETA = {
    "bk": ("本科批", None),
    "tq": ("提前批", None),
    "zc1": ("本科批征集", "第一次"),
    "zc2": ("本科批征集", "第二次"),
    "zc3": ("本科批征集", "第三次"),
    "zcZ": ("高职（专科）批征集", "最后一次"),
    "zkA": ("专科提前批A段", None),
    "zk": ("专科批", None),
}

def canon(s):
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"（": "(", "）": ")"})))

recs = []          # 全部官方明细
title_seen = {}
for fn in sorted(os.listdir(SRC)):
    if not fn.endswith(".xlsx"):
        continue
    key = fn.split("_")[0]
    batch, rnd = FILEMETA.get(key, (key, None))
    wb = openpyxl.load_workbook(os.path.join(SRC, fn), read_only=True, data_only=True)
    ws = wb.active
    it = ws.iter_rows(values_only=True)
    rows = list(it)
    title_seen[fn] = rows[0][0] if rows else ""
    for r in rows[2:]:
        if not r or not r[0]:
            continue
        try:
            score = float(r[5]) if r[5] is not None else None
        except (TypeError, ValueError):
            score = None
        recs.append({
            "cat": str(r[0]).strip(),
            "code": str(r[1]).strip(),
            "name": str(r[2]).strip(),
            "gc": str(r[3]).strip().zfill(3),
            "gn": str(r[4] or "").strip(),
            "score": score,
            "batch": batch, "round": rnd, "file": fn,
        })
    wb.close()

print("官方明细行 = %d" % len(recs))
for fn, t in title_seen.items():
    print("  %-14s %s" % (fn, str(t)[:46]))

# 索引
idx_gc = defaultdict(set)      # (canon(name), cat, gc) -> {code}
idx_n = defaultdict(set)       # (canon(name), cat)     -> {code}
idx_score = defaultdict(set)   # (canon(name), cat, gc, score) -> {(batch, round)}
for x in recs:
    nm = canon(x["name"])
    idx_gc[(nm, x["cat"], x["gc"])].add(x["code"])
    idx_n[(nm, x["cat"])].add(x["code"])
    if x["score"] is not None:
        idx_score[(nm, x["cat"], x["gc"], x["score"])].add((x["batch"], x["round"]))

json.dump({"n": len(recs)}, io.open("_lzk_index_meta.json", "w", encoding="utf-8"))
print("索引: gc=%d  name=%d  score=%d" % (len(idx_gc), len(idx_n), len(idx_score)))

data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))
y26 = data["toudang_groups"]["黑龙江"]["2026"]
allrows = [r for cat, rows in y26.items() for r in rows]

# ---------- 勘察 1: 无 code ----------
nocode = [r for r in allrows if not str(r.get("code", "")).strip()]
hit = 0
miss = []
for r in nocode:
    nm, cat = canon(r.get("name")), r.get("category") or ""
    gc = str(r.get("group_code", "")).strip()
    gc3 = gc[-3:].zfill(3) if gc else ""
    if gc3 and (nm, cat, gc3) in idx_gc:
        hit += 1
    elif (nm, cat) in idx_n:
        hit += 1
    else:
        miss.append(r)
print("\n[无code %d] 官方可命中=%d  未命中=%d" % (len(nocode), hit, len(miss)))
print("  未命中样本:", [(r.get("name"), r.get("group_code"), r.get("batch")) for r in miss[:8]])

# ---------- 勘察 2: 缺批次 ----------
nob = [r for r in allrows if not str(r.get("batch", "")).strip()]
print("\n[缺批次 %d] 均可用 local_batch_name 补齐: %s"
      % (len(nob), Counter(r.get("local_batch_name") for r in nob).most_common()))

# ---------- 勘察 3: 征集轮次 ----------
zhengji = [r for r in allrows if "征集" in (r.get("batch") or "")]
resolved = Counter()
for r in zhengji:
    nm, cat = canon(r.get("name")), r.get("category") or ""
    gc = str(r.get("group_code", "")).strip()
    gc3 = gc[-3:].zfill(3) if gc else ""
    try:
        sc = float(r.get("min"))
    except (TypeError, ValueError):
        sc = None
    keys = [k for k in [(nm, cat, gc3, sc)] if k[2] and sc is not None]
    got = set()
    for k in keys:
        if k in idx_score:
            got |= idx_score[k]
    if not got:
        resolved["未匹配"] += 1
    elif len(got) == 1:
        resolved["唯一:%s" % ("/".join(str(x) for x in list(got)[0]))] += 1
    else:
        resolved["多轮:%d" % len(got)] += 1
print("\n[征集 %d] 轮次定位: %s" % (len(zhengji), dict(resolved.most_common(12))))

# ---------- 勘察 4: 7 条歧义 ----------
print("\n[7 条歧义组号] 官方明细:")
targets = ["宁夏大学", "南京师范大学", "南京农业大学", "山西大同大学",
           "昆山杜克大学", "哈尔滨商业大学", "山东第一医科大学"]
for nm in targets:
    rs = [x for x in recs if canon(x["name"]) == canon(nm) and x["cat"] == "物理类"]
    sc = [r.get("min") for r in allrows
          if canon(r.get("name")) == canon(nm) and r.get("category") == "物理类"]
    print("  %s | builtin分=%s" % (nm, sc))
    for x in rs[:26]:
        print("     code=%-5s gc=%s 分=%-7s %s" % (x["code"], x["gc"], x["score"], x["gn"][:34]))
