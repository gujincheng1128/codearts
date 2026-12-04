# -*- coding: utf-8 -*-
"""勘察：hljea_zj 记录字段 / 无code 真实原因 / 521 来源 / 无category 的科类推断。"""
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

data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))
y26 = data["toudang_groups"]["黑龙江"]["2026"]
allrows = [r for cat, rows in y26.items() for r in rows]

# --- A. hljea_zj 记录字段全貌 ---
zj = [r for r in allrows if r.get("source") == "hljea_zj"]
print("[A] hljea_zj 记录数 =", len(zj))
keys = Counter()
for r in zj:
    for k in r.keys():
        keys[k] += 1
print("    字段出现次数:", dict(keys))
for r in zj[:3]:
    print("    " + json.dumps(r, ensure_ascii=False)[:330])
print("    category 取值:", Counter(repr(r.get("category")) for r in zj).most_common())

# --- B. 缺 code 记录的字段分布（判断缺失原因） ---
nocode = [r for r in allrows if not str(r.get("code", "")).strip()]
print("\n[B] 无code=%d" % len(nocode))
print("    有category的:", sum(1 for r in nocode if r.get("category")))
print("    有subject的:", sum(1 for r in nocode if r.get("subject")))
print("    样本字段:", list(nocode[0].keys()))

# --- C. 官方全量索引（忽略科类） ---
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
    cat = "历史类" if "hist" in fn else ("物理类" if "phys" in fn else "?")
    wb = openpyxl.load_workbook(os.path.join(SRC, fn), read_only=True, data_only=True)
    for r in list(wb.active.iter_rows(values_only=True))[2:]:
        if not r or not r[0]:
            continue
        try:
            score = float(r[5]) if r[5] is not None else None
        except (TypeError, ValueError):
            score = None
        recs.append({"cat": cat, "code": str(r[1]).strip(), "name": str(r[2]).strip(),
                     "gc": str(r[3]).strip().zfill(3), "score": score,
                     "batch": batch, "round": rnd})
    wb.close()

idx_nc = defaultdict(set)
idx_n = defaultdict(set)
for x in recs:
    nm = canon(x["name"])
    idx_nc[(nm, x["gc"])].add(x["code"])
    idx_n[nm].add(x["code"])

hit_nc = hit_n = 0
miss = []
for r in nocode:
    nm = canon(r.get("name"))
    gc = str(r.get("group_code", "")).strip()
    gc3 = gc[-3:].zfill(3) if gc else ""
    if gc3 and (nm, gc3) in idx_nc:
        hit_nc += 1
    elif nm in idx_n:
        hit_n += 1
    else:
        miss.append(r)
print("\n[C] 忽略科类后: (名,组号)命中=%d  (名)命中=%d  仍未命中=%d"
      % (hit_nc, hit_n, len(miss)))
print("    未命中样本:", [(r.get("name"), r.get("group_code"), r.get("batch")) for r in miss[:10]])

# --- D. 哈尔滨商业大学 521 分来源 ---
print("\n[D] 哈尔滨商业大学 官方各行:")
for x in recs:
    if canon(x["name"]) == canon("哈尔滨商业大学"):
        print("    [%s] %s code=%s gc=%s 分=%s" % (x["batch"], x["round"], x["code"], x["gc"], x["score"]))
print("    builtin 中该校区记录:")
for r in allrows:
    if canon(r.get("name")) == canon("哈尔滨商业大学"):
        print("      gc=%-6s 分=%-5s 位次=%-7s batch=%-14s src=%s" % (
            r.get("group_code") or "-", r.get("min"), r.get("min_section") or "-",
            r.get("batch") or "-", r.get("source")))

# --- E. 无category记录的科类推断（用 batch/group_name 前缀） ---
print("\n[E] 无category 记录推断科类（解析 group_name 前缀）")
def guess_cat(r):
    gn = r.get("group_name") or ""
    if "物理类" in gn:
        return "物理类"
    if "历史类" in gn:
        return "历史类"
    if "体育(物理" in gn or "体育（物理" in gn:
        return "体育类"
    if "体育(历史" in gn or "体育（历史" in gn:
        return "体育类"
    return ""
print("    可推断:", sum(1 for r in nocode if guess_cat(r)))
print("    不可推断:", sum(1 for r in nocode if not guess_cat(r)))
