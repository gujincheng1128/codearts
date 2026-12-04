# -*- coding: utf-8 -*-
"""把解析出的 2026 招生计划（物理/历史）与 builtin_data 的院校注册表按名称匹配 official_code，
生成 plan2026_matched.json（含 matched_official_code）与覆盖报告。
"""
import json, os, re

CRAWL = r"D:\CodeArts\gz\gaokao-volunteer-app\crawl"
BD = r"D:\CodeArts\gz\gaokao-volunteer-app\builtin_data.json"

def norm(s):
    return re.sub(r"\s+", "", s or "").replace("（", "(").replace("）", ")").strip()

# 加载注册表 official_code -> name 映射
bd = json.load(open(BD, encoding="utf-8"))
reg = bd["school_database"]["all"]
code_by_name = {}
name_by_code = {}
for s in reg:
    nm = norm(s.get("name"))
    code_by_name[nm] = s.get("code")
    name_by_code[s.get("code")] = s.get("name")

cats = {}
for cat in ["物理类", "历史类"]:
    f = os.path.join(CRAWL, "plan_%s_parsed.json" % cat)
    cats[cat] = json.load(open(f, encoding="utf-8"))

matched = 0
unmatched = []
total_entries = 0
for cat, lst in cats.items():
    for sch in lst:
        total_entries += 1
        nm = norm(sch["name"])
        code = code_by_name.get(nm)
        if code is None:
            # 尝试去掉括号内容再匹配（如 合肥工业大学(宣城校区) -> 合肥工业大学）
            base = re.sub(r"\([^)]*\)", "", nm)
            code = code_by_name.get(base)
        sch["official_code"] = code
        if code:
            matched += 1
        else:
            unmatched.append(sch["name"])

out = {
    "source": "黑龙江省招生考试院《2026年黑龙江省全国普通高等学校招生计划》（物理类/历史类 PDF）",
    "matched_to_registry": matched,
    "total_entries": total_entries,
    "unmatched_count": len(unmatched),
    "categories": cats,
}
with open(os.path.join(CRAWL, "plan2026_matched.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)

print("总条目(院校批次):", total_entries)
print("匹配到 official_code:", matched, "  未匹配:", len(unmatched))
print("匹配率: %.1f%%" % (matched / total_entries * 100))
print("--- 未匹配样例(前30) ---")
for u in unmatched[:30]:
    print("  ", u)
