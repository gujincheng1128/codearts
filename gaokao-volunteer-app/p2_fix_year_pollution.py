# -*- coding: utf-8 -*-
"""P2-A: 修复年份污染 —— hljea_2026_zyztdx 的 202 条实为 2024/2025 数据

第一轮 round3 合并脚本忽略了源表的「年份」列，把《黑龙江2026招生计划_完整数据.xlsx》
「专业组投档线详情」（实为 2024/2025 两年数据，无 2026）当成 2026 录入了。

处理：
1. 逐条按 (科类, 院校名, 组号, 投档分) 反查源表真实年份
2. 从 2026 桶移除全部 202 条
3. 按真实年份迁入 2024 / 2025 桶（同 name+group_code+min 判重，不覆盖）
4. 无法匹配的 10 条直接剔除（来源不可信）
"""
import os, re, json, shutil, datetime, collections
import openpyxl

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
SRC_XLSX = r"D:\opencode\gz\高考\sj\黑龙江2026招生计划_完整数据.xlsx"
DATA = os.path.join(APP, "builtin_data.json")
stamp = datetime.datetime.now().strftime("%Y%m%d")

def norm_num(v):
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return None

# ── 源表索引 ──
wb = openpyxl.load_workbook(SRC_XLSX, read_only=True, data_only=True)
rows = [r for r in wb["专业组投档线详情"].iter_rows(values_only=True) if r and r[2]]
idx = {}
for r in rows:
    cat = str(r[0]).strip()
    nm = str(r[2]).strip()
    gc = r[3]
    gcn = str(int(gc)).zfill(3) if isinstance(gc, (int, float)) else str(gc).strip()
    key = (cat, nm, gcn, norm_num(r[5]))
    idx.setdefault(key, []).append({"year": r[12], "rank": r[13], "gname": r[4], "code": r[1]})
print("源表索引键:", len(idx), " 行:", len(rows))

d = json.load(open(DATA, encoding="utf-8-sig"))
root = d["toudang_groups"]["黑龙江"]
tg26 = root["2026"]

bak = os.path.join(APP, f"builtin_data_before_yearfix_{stamp}.json")
if not os.path.exists(bak):
    shutil.copy2(DATA, bak); print("已备份 ->", os.path.basename(bak))

stat = collections.Counter()
moved = {"2024": 0, "2025": 0}
removed = []
for cat in ("物理类", "历史类"):
    arr = tg26.get(cat, [])
    keep, todo = [], []
    for r in arr:
        if isinstance(r, dict) and r.get("source") == "hljea_2026_zyztdx":
            todo.append(r)
        else:
            keep.append(r)
    tg26[cat] = keep
    stat["removed_from_2026"] += len(todo)
    for r in todo:
        gc = str(r.get("group_code") or "").zfill(3)
        key = (cat, r.get("name", ""), gc, norm_num(r.get("min")))
        hits = idx.get(key)
        if not hits:
            stat["unmatched_dropped"] += 1
            removed.append({"cat": cat, "name": r.get("name"), "gc": gc, "min": r.get("min"), "why": "源表未匹配"})
            continue
        for h in hits:
            y = str(h["year"])
            if y not in ("2024", "2025"):
                stat["odd_year"] += 1
                continue
            yd = root.setdefault(y, {}).setdefault(cat, [])
            exist = {(x.get("name"), str(x.get("group_code") or ""), norm_num(x.get("min")))
                     for x in yd if isinstance(x, dict)}
            if (r["name"], gc, norm_num(r.get("min"))) in exist:
                stat["already_exists"] += 1
                continue
            new = {
                "name": r["name"], "code": str(h.get("code") or "").strip(),
                "group_code": gc, "group_name": str(h.get("gname") or "").strip(),
                "min": r.get("min"), "min_section": h.get("rank") if h.get("rank") else "",
                "province": "黑龙江", "category": cat, "year": y,
                "source": "hljea_zyztdx_2024_2025",
            }
            yd.append(new)
            moved[y] += 1
            stat["moved_" + y] += 1

print("\n=== 年份污染修复 ===")
for k, v in stat.most_common():
    print(f"   {k}: {v}")
print("迁入:", moved)
print("被剔除记录:")
for x in removed: print("   ", x)

for y in ("2024", "2025", "2026"):
    yd = root.get(y, {})
    tot = sum(len(v) for v in yd.values() if isinstance(v, list))
    print(f"  {y} 桶: {tot} 条")

d["version"] = "3.13.45"
tmp = DATA + ".tmp"
try:
    import orjson; open(tmp, "wb").write(orjson.dumps(d))
except ImportError:
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, DATA)
print("已写回, MB:", round(os.path.getsize(DATA) / 1048576, 1))
