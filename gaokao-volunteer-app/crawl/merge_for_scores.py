# -*- coding: utf-8 -*-
"""把省考试院官方 xlsx 中【完全缺失】的 2026 本科批院校投档线(20所/75条)补录进 builtin_data.json。
- 先备份主数据
- 按校名从 school_database.all 反查 official_code
- 追加到 major_toudang['黑龙江']['2026'][category]
"""
import json, os, re, shutil, copy
from datetime import datetime

BASE = r"D:\CodeArts\gz\gaokao-volunteer-app"
BUILTIN = os.path.join(BASE, "builtin_data.json")
ADD = os.path.join(BASE, "crawl", "score2026_filled_additions.json")

def norm_name(n):
    n = str(n).replace("（", "(").replace("）", ")").replace(" ", "").replace("　", "")
    return n.strip()

def main():
    d = json.load(open(BUILTIN, encoding="utf-8"))
    # 反查 official_code
    sdb = d.get("school_database", {}).get("all", [])
    name2code = {}
    for s in sdb:
        nm = norm_name(s.get("name", ""))
        if nm:
            name2code.setdefault(nm, s.get("code"))
        # 也接受 code 字段（10位标识码）或 official_code
        oc = s.get("official_code") or s.get("code")
        if oc:
            name2code.setdefault(nm, oc)
    # 模糊：去掉括号后缀再匹配
    def lookup(name):
        nn = norm_name(name)
        if nn in name2code:
            return name2code[nn]
        # 去掉"校区/分校/医学部"等后缀尝试
        base = re.sub(r"[（(].*?[）)]", "", nn)
        for k, v in name2code.items():
            if norm_name(base) == norm_name(re.sub(r"[（(].*?[）)]", "", k)):
                return v
        return None

    adds = json.load(open(ADD, encoding="utf-8"))
    # 用 plan2026_matched.json 的 hlj_code -> official_code 映射回填
    hlj2oc = {}
    try:
        pm = json.load(open(os.path.join(BASE, "crawl", "plan2026_matched.json"), encoding="utf-8"))
        for ck in pm.get("categories", {}).values():
            if isinstance(ck, list):
                for s in ck:
                    hc = s.get("hlj_code")
                    oc = s.get("official_code")
                    if hc and oc:
                        hlj2oc[str(hc).strip()] = oc
    except Exception as e:
        print("plan2026 map load warn:", e)
    print("hlj2oc map size:", len(hlj2oc))

    mt = d["major_toudang"]["黑龙江"]["2026"]
    plan_codes = set()
    ap = d["admission_plans"]["黑龙江"]["2026"]
    for cat in ["物理类", "历史类"]:
        for rec in ap.get(cat, []):
            plan_codes.add(rec.get("official_code"))

    added = 0
    report = []
    for a in adds:
        oc = hlj2oc.get(str(a.get("code", "")).strip()) or lookup(a["name"])
        a["official_code"] = oc
        cat = a["category"]
        mt[cat].append(a)
        added += 1
        in_plan = oc in plan_codes
        report.append({"name": a["name"], "cat": cat, "group": a["group_code"],
                       "score": a["min"], "official_code": oc, "in_2026_plan": in_plan})

    # 备份
    ts = datetime.now().strftime("%Y-%m-%d")
    bak = BUILTIN + ".bak_score2026_%s" % ts
    if not os.path.exists(bak):
        shutil.copy2(BUILTIN, bak)
        print("backup ->", bak)
    json.dump(d, open(BUILTIN, "w", encoding="utf-8"), ensure_ascii=False)
    print("added %d records; builtin saved." % added)
    print("其中在2026招生计划中也有记录的:", sum(1 for r in report if r["in_2026_plan"]), "/", len(report))
    # 输出补录清单
    json.dump(report, open(os.path.join(BASE, "crawl", "score2026_added_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("sample added:", report[:3])

if __name__ == "__main__":
    main()
