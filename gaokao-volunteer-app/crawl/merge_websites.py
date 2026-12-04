# -*- coding: utf-8 -*-
"""把爬取得到的官网/电话合并进 builtin_data.json 的 school_database.all。
仅填空缺字段（不覆盖已有），按 official_code 对齐（回退校名）。先备份主数据。
用法: python merge_websites.py [crawl_results.json]
"""
import json, os, shutil
from datetime import datetime

BASE = r"D:\CodeArts\gz\gaokao-volunteer-app"
BUILTIN = os.path.join(BASE, "builtin_data.json")
RESULTS = os.path.join(BASE, "crawl", "crawl_results.json")
STATE = os.path.join(BASE, "crawl", "crawl_state.json")

def norm(n):
    return str(n).replace("（","(").replace("）",")").replace(" ","").replace("　","").strip()

def main(results_path=None):
    # 优先用实时落盘的 state；若显式指定则用指定文件
    rp = results_path or (STATE if os.path.exists(STATE) else RESULTS)
    if not os.path.exists(rp):
        print("结果文件不存在:", rp); return
    raw = json.load(open(rp, encoding="utf-8"))
    # state 是 {code: record}，results 是 [record]
    results = list(raw.values()) if isinstance(raw, dict) else raw
    print("载入爬取结果:", len(results))

    d = json.load(open(BUILTIN, encoding="utf-8"))
    sdb = d["school_database"]["all"]
    by_code = {}
    by_name = {}
    for s in sdb:
        c = s.get("official_code") or s.get("code")
        if c: by_code.setdefault(str(c).strip(), s)
        by_name.setdefault(norm(s.get("name","")), s)

    def nonempty(v):
        return bool(v and str(v).strip() not in ("","0","None","null"))

    up_web = up_ph = skip_web = skip_ph = notfound = 0
    log = []
    for r in results:
        oc = str(r.get("official_code") or "").strip()
        nm = norm(r.get("name",""))
        s = by_code.get(oc) or by_name.get(nm)
        if not s:
            notfound += 1
            continue
        if r.get("website") and not nonempty(s.get("website")):
            s["website"] = r["website"]; up_web += 1
        elif r.get("website") and nonempty(s.get("website")):
            skip_web += 1
        if r.get("phone") and not nonempty(s.get("phone")):
            s["phone"] = r["phone"]; up_ph += 1
        elif r.get("phone") and nonempty(s.get("phone")):
            skip_ph += 1
        if r.get("website") or r.get("phone"):
            log.append({"name": r.get("name"), "code": oc,
                        "website": r.get("website"), "phone": r.get("phone"),
                        "conf": r.get("confidence")})

    ts = datetime.now().strftime("%Y-%m-%d")
    bak = BUILTIN + ".bak_webmerge_%s" % ts
    if not os.path.exists(bak):
        shutil.copy2(BUILTIN, bak); print("backup ->", bak)
    json.dump(d, open(BUILTIN, "w", encoding="utf-8"), ensure_ascii=False)
    print("合并完成: 新增官网=%d 新增电话=%d | 已有跳过 官网=%d 电话=%d | 未匹配=%d"
          % (up_web, up_ph, skip_web, skip_ph, notfound))
    json.dump(log, open(os.path.join(BASE, "crawl", "webmerge_applied_log.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("样例应用:", log[:3])

if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
