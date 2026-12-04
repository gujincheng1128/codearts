# -*- coding: utf-8 -*-
"""P0: 将 2026 黑龙江艺体类投档线合并进 builtin_data.json

规则：
- 新增科类键 '艺术类' / '体育类'（引擎 fuzzy_match_key 精确命中，不污染物理/历史）
- min = 投档综合分；min_section 为空（艺体按综合分投档，官方不公布位次）
- subject 存类别标签（美术与设计类/音乐类/... 或 物理类/历史类）
- 同 (name, group_code, batch) 判重，已存在则跳过（保守不覆盖）
"""
import os, re, json, shutil, datetime

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
SRC = r"D:\AiSof\WorkBuddy\gz\art_sport_2026\parsed_records.json"
DATA = os.path.join(APP, "builtin_data.json")
stamp = datetime.datetime.now().strftime("%Y%m%d")

recs = json.load(open(SRC, encoding="utf-8"))
print("待入库艺体记录:", len(recs))

# 备份
bak = os.path.join(APP, f"builtin_data_before_artsport_{stamp}.json")
if not os.path.exists(bak):
    shutil.copy2(DATA, bak)
    print("已备份 ->", os.path.basename(bak))

d = json.load(open(DATA, encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]

# 预建判重索引: (name, group_code, batch, subject) —— subject 区分艺术类别
idx = {}
for cat in ("艺术类", "体育类"):
    for x in tg.get(cat, []):
        if isinstance(x, dict):
            idx[(x.get("name"), x.get("group_code"), x.get("batch"), x.get("subject"))] = x

stats = {"new": 0, "dup": 0}
by_cat = {}
new_by_school = set()
for r in recs:
    cat = r["category"]                 # 艺术类 / 体育类
    arr = tg.setdefault(cat, [])
    key = (r["name"], r["group_code"], r["batch"], r["dept_tag"])
    if key in idx:
        stats["dup"] += 1
        continue
    item = {
        "name": r["name"],
        "code": r["code"],
        "group_code": r["group_code"],
        "group_name": r["group_name"],
        "batch": r["batch"],
        "min": r["min"],
        "min_section": "",                  # 艺体无位次
        "ranks": "",
        "province": "黑龙江",
        "category": cat,
        "year": "2026",
        "source": "lzk2026_artsport",
        "subject": r["dept_tag"],           # 艺术类别 / 体育科类
        "score_type": "综合分",              # 艺体投档分=综合分
    }
    if r.get("culture"):
        item["culture"] = r["culture"]
    arr.append(item)
    idx[key] = item
    stats["new"] += 1
    by_cat[cat] = by_cat.get(cat, 0) + 1
    new_by_school.add(r["name"])

print("新增:", stats["new"], " 跳过重复:", stats["dup"])
print("分科类:", by_cat)
print("涉及院校:", len(new_by_school))

# 数据内版本同步
old_ver = d.get("version")
d["version"] = "3.13.45"
print("version:", old_ver, "->", d["version"])

# 原子写回（orjson 紧凑）
tmp = DATA + ".tmp"
try:
    import orjson
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(d))
except ImportError:
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, DATA)
print("已写回, 体积 MB:", round(os.path.getsize(DATA) / 1048576, 1))

# 汇总
print("\n=== 合并后黑龙江 2026 ===")
for k in ("物理类", "历史类", "艺术类", "体育类"):
    arr = tg.get(k, [])
    print(f"  {k}: {len(arr)}")
