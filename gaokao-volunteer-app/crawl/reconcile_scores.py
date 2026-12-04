# -*- coding: utf-8 -*-
"""真实对账：省考试院官方 2026 本科批投档线 xlsx vs builtin_data.json 2026 录取线。
匹配键改为 (规范化校名, 科类, 分数) —— 因为 builtin 的 code 是项目内部码，与省考试院院校代号不同。
只补【在 xlsx 中完全无对应】的院校，避免重复。"""
import openpyxl, json, os, re

BASE = r"D:\CodeArts\gz\gaokao-volunteer-app"
BUILTIN = os.path.join(BASE, "builtin_data.json")
XLSX = {
    "物理类": os.path.join(BASE, "crawl", "score2026", "toudang_2026_wuli.xlsx"),
    "历史类": os.path.join(BASE, "crawl", "score2026", "toudang_2026_lishi.xlsx"),
}
OUT_REPORT = os.path.join(BASE, "crawl", "score2026_reconcile_report.json")
OUT_FILLED = os.path.join(BASE, "crawl", "score2026_filled_additions.json")

def norm_name(n):
    n = str(n)
    n = n.replace("（", "(").replace("）", ")").replace(" ", "").replace("　", "")
    return n.strip()

def parse_xlsx(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    next(rows); next(rows)
    recs = []
    for row in rows:
        if not row or row[1] is None:
            continue
        cat = row[0]; code = str(row[1]).strip(); name = str(row[2]).strip()
        gcode = str(row[3]).strip(); gname = str(row[4]).strip(); score = row[5]
        if score is None:
            continue
        m = re.search(r"第(\d+)组", gname)
        grp_no = ("第%s组" % m.group(1)) if m else gcode
        recs.append({"category": cat, "code": code, "name": name,
                     "group_code": grp_no, "group_name": gname, "score": int(score)})
    return recs

def main():
    xlsx_recs = {k: parse_xlsx(p) for k, p in XLSX.items()}
    for k, v in xlsx_recs.items():
        print("[%s] xlsx 记录: %d" % (k, len(v)))

    d = json.load(open(BUILTIN, encoding="utf-8"))
    mt = d["major_toudang"]["黑龙江"]["2026"]

    # builtin 索引: (norm_name, category, min) -> True
    bset = set()
    bnames = {}  # norm_name -> set of categories present
    for cat in ["物理类", "历史类"]:
        for r in mt.get(cat, []):
            nm = norm_name(r.get("name", ""))
            mn = r.get("min")
            if mn in (None, ""):
                continue
            bset.add((nm, cat, int(mn)))
            bnames.setdefault(nm, set()).add(cat)
    print("builtin 2026 有效(校名,科类,分)键: %d" % len(bset))

    covered = 0
    missing_rows = []
    missing_schools = {}   # norm_name -> {cat: count_missing, present_cat: bool}
    for cat in ["物理类", "历史类"]:
        for xr in xlsx_recs[cat]:
            nm = norm_name(xr["name"])
            if (nm, cat, xr["score"]) in bset:
                covered += 1
            else:
                missing_rows.append(xr)
                ms = missing_schools.setdefault(nm, {"cats": set(), "present_in_builtin": nm in bnames})
                ms["cats"].add(cat)

    print("xlsx 行总数: %d" % (len(xlsx_recs["物理类"]) + len(xlsx_recs["历史类"])))
    print("按(校名,科类,分)匹配命中: %d" % covered)
    print("未命中行: %d, 涉及院校: %d" % (len(missing_rows), len(missing_schools)))

    # 仅当该院校在 builtin 2026 中【完全不存在同名记录】时才视为真缺失
    truly_missing = {nm: v for nm, v in missing_schools.items() if not v["present_in_builtin"]}
    print("完全缺失院校(校名在 builtin 2026 无任何记录): %d" % len(truly_missing))
    for nm, v in list(truly_missing.items())[:30]:
        print("   -", nm, v["cats"])

    # 构造补录（仅完全缺失院校的 xlsx 行）
    additions = []
    for xr in missing_rows:
        if norm_name(xr["name"]) in truly_missing:
            additions.append({
                "name": xr["name"], "code": xr["code"], "province": "黑龙江",
                "category": xr["category"], "group_code": xr["group_code"],
                "group_name": xr["group_name"], "major_name": xr["group_name"],
                "major_code": xr["group_code"], "plan": None, "subject_req": "",
                "batch": "本科批", "year": 2026, "is_estimated": False,
                "min": xr["score"], "min_section": None,
                "scores": {"2026": xr["score"]}, "ranks": {},
                "source": "lzk2026_bk_official_xlsx", "official_code": None,
            })
    print("将补录记录数(仅完全缺失院校): %d" % len(additions))

    report = {
        "xlsx_counts": {k: len(v) for k, v in xlsx_recs.items()},
        "xlsx_total": len(xlsx_recs["物理类"]) + len(xlsx_recs["历史类"]),
        "matched_by_name_score": covered,
        "unmatched_rows": len(missing_rows),
        "unmatched_schools": len(missing_schools),
        "truly_missing_schools": sorted(truly_missing.keys()),
        "additions_count": len(additions),
    }
    json.dump(report, open(OUT_REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(additions, open(OUT_FILLED, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("written:", OUT_REPORT, OUT_FILLED)

if __name__ == "__main__":
    main()
