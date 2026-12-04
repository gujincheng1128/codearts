# -*- coding: utf-8 -*-
"""P2-A2: 迁年归位剩余 10 条（分校区，源表用半角括号导致未匹配）"""
import os, re, json, shutil, datetime
import openpyxl

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
SRC_XLSX = r"D:\opencode\gz\高考\sj\黑龙江2026招生计划_完整数据.xlsx"
DATA = os.path.join(APP, "builtin_data.json")
stamp = datetime.datetime.now().strftime("%Y%m%d")

def canon(s):
    return re.sub(r'\s+', '', str(s or '')).replace('（', '(').replace('）', ')')

def nnum(v):
    try:
        f = float(v); return int(f) if f == int(f) else f
    except (TypeError, ValueError): return None

wb = openpyxl.load_workbook(SRC_XLSX, read_only=True, data_only=True)
rows = [r for r in wb["专业组投档线详情"].iter_rows(values_only=True) if r and r[2]]
idx = {}
for r in rows:
    cat = str(r[0]).strip()
    gc = r[3]
    gcn = str(int(gc)).zfill(3) if isinstance(gc, (int, float)) else str(gc).strip()
    idx.setdefault((cat, canon(r[2]), gcn, nnum(r[5])), []).append(
        {"year": r[12], "rank": r[13], "gname": r[4], "code": r[1]})

d = json.load(open(DATA, encoding="utf-8-sig"))
root = d["toudang_groups"]["黑龙江"]
bak = os.path.join(APP, f"builtin_data_before_yearfix2_{stamp}.json")
if not os.path.exists(bak):
    shutil.copy2(DATA, bak); print("已备份 ->", os.path.basename(bak))

# 待归位的 10 条（上一步被剔除的）
PENDING = [
    ("物理类", "北京邮电大学（宏福校区）", "001", 626),
    ("物理类", "北京邮电大学（宏福校区）", "002", 606),
    ("物理类", "西南大学（荣昌校区）", "001", 553),
    ("物理类", "西南大学（荣昌校区）", "001", 538),
    ("物理类", "电子科技大学（沙河校区）", "001", 659),
    ("物理类", "电子科技大学（沙河校区）", "001", 640),
    ("历史类", "哈尔滨工业大学（威海）", "001", 613),
    ("历史类", "合肥工业大学（宣城校区）", "001", 583),
    ("历史类", "合肥工业大学（宣城校区）", "002", 569),
    ("历史类", "合肥工业大学（宣城校区）", "001", 560),
]

moved, miss = [], []
for cat, nm, gc, sc in PENDING:
    hits = idx.get((cat, canon(nm), gc, nnum(sc)))
    if not hits:
        miss.append((cat, nm, gc, sc)); continue
    for h in hits:
        y = str(h["year"])
        if y not in ("2024", "2025"):
            continue
        yd = root.setdefault(y, {}).setdefault(cat, [])
        exist = {(x.get("name"), str(x.get("group_code") or ""), nnum(x.get("min")))
                 for x in yd if isinstance(x, dict)}
        if (nm, gc, nnum(sc)) in exist:
            continue
        yd.append({"name": nm, "code": str(h.get("code") or "").strip(),
                   "group_code": gc, "group_name": str(h.get("gname") or "").strip(),
                   "min": sc, "min_section": h.get("rank") if h.get("rank") else "",
                   "province": "黑龙江", "category": cat, "year": y,
                   "source": "hljea_zyztdx_2024_2025"})
        moved.append((y, cat, nm, gc, sc))

print("迁入:", len(moved))
for m in moved: print("   ", m)
print("未匹配:", miss)

# 确认 2026 桶已无 zyztdx
tg26 = root["2026"]
left = [r for cat in tg26 for r in tg26[cat] if isinstance(r, dict) and r.get("source") == "hljea_2026_zyztdx"]
print("\n2026 桶残留 zyztdx:", len(left))

for y in ("2024", "2025", "2026"):
    yd = root.get(y, {})
    print(f"  {y}: {sum(len(v) for v in yd.values() if isinstance(v, list))} 条")

d["version"] = "3.13.45"
tmp = DATA + ".tmp"
try:
    import orjson; open(tmp, "wb").write(orjson.dumps(d))
except ImportError:
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, DATA)
print("已写回, MB:", round(os.path.getsize(DATA) / 1048576, 1))
