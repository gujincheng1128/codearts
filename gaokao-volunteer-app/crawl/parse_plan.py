# -*- coding: utf-8 -*-
"""解析黑龙江省招生考试院 2026 招生计划 PDF -> 结构化 JSON。
输出：plan_wuli_parsed.json / plan_lishi_parsed.json / plan2026_parsed.json
字段：每个院校的 2026 在黑招生（分专业）招生计划。
"""
import pypdf, re, json, os, sys

WATERMARK = "黑龙江省招生考试院"
BASE = r"D:\CodeArts\gz\gaokao-volunteer-app\crawl\plan2026"
OUT = r"D:\CodeArts\gz\gaokao-volunteer-app\crawl"

SCHOOL_RE = re.compile(r"^(\d{4})\s+(.*?)(?:\s*\(([^)]*)\))?\s+(\d+)$")
TOC_RE = re.compile(r"^(\d{4})\s+(.+?)\s*\((\d+)\)$")
GROUP_RE = re.compile(r"^(\d{2,3})\s+第\s*(\d+)\s*组\s+(\d+)\s+(\S+)$")
GROUP_RE2 = re.compile(r"^(\d{2,3})\s+第\s*(\d+)\s*组\s+(\S+?)\s+(\d+)$")
MAJOR_RE = re.compile(r"^(\d{2,3})\s+(.+)$")
PLAN_RE = re.compile(r"^(.*?)\s+(\d)\s+(\d{1,5})\s+(\d{1,6})(.*)$")

def clean(text):
    lines = []
    for ln in text.split("\n"):
        if WATERMARK in ln:
            ln = ln.replace(WATERMARK, "")
        if ln.strip() == "":
            continue
        lines.append(ln.strip())
    return lines

def parse_pdf(path, category):
    reader = pypdf.PdfReader(path)
    schools = []
    cur = None
    cur_group = None
    npages = len(reader.pages)
    for pno in range(npages):
        if pno % 40 == 0:
            sys.stderr.write("  [%s] page %d/%d, schools=%d\n" % (category, pno, npages, len(schools)))
            sys.stderr.flush()
        try:
            txt = reader.pages[pno].extract_text() or ""
        except Exception as e:
            sys.stderr.write("  PAGE %d extract ERR: %s\n" % (pno, e)); sys.stderr.flush()
            continue
        for ln in clean(txt):
            try:
                # 目录行（code name (page)）
                if TOC_RE.match(ln):
                    continue
                m = SCHOOL_RE.match(ln)
                if m and len(m.group(1)) == 4:
                    name = m.group(2).strip()
                    if "目录" in name or "招生计划" in name or "普通类" in name:
                        continue
                    cur = {"hlj_code": m.group(1), "name": name, "city": m.group(3),
                           "total_plan": int(m.group(4)), "groups": [], "majors": []}
                    cur_group = None
                    schools.append(cur)
                    continue
                m = GROUP_RE.match(ln)
                if m:
                    cur_group = {"group_code": m.group(1), "group_no": m.group(2),
                                 "total": int(m.group(3)), "subject": m.group(4)}
                    if cur is not None:
                        cur["groups"].append(cur_group)
                    continue
                m = GROUP_RE2.match(ln)
                if m:
                    cur_group = {"group_code": m.group(1), "group_no": m.group(2),
                                 "total": int(m.group(4)), "subject": m.group(3)}
                    if cur is not None:
                        cur["groups"].append(cur_group)
                    continue
                m = MAJOR_RE.match(ln)
                if m and cur is not None:
                    mcode = m.group(1)
                    rest = m.group(2).strip()
                    mm = PLAN_RE.match(rest)
                    if mm:
                        major = {"major_code": mcode, "name": mm.group(1).strip(),
                                 "duration": int(mm.group(2)), "plan": int(mm.group(3)),
                                 "tuition": int(mm.group(4)), "remark": mm.group(5).strip(),
                                 "group_code": (cur_group or {}).get("group_code"),
                                 "subject": (cur_group or {}).get("subject")}
                    else:
                        major = {"major_code": mcode, "name": rest, "duration": None,
                                 "plan": None, "tuition":  None, "remark": "",
                                 "group_code": (cur_group or {}).get("group_code"),
                                 "subject": (cur_group or {}).get("subject")}
                    cur["majors"].append(major)
                    continue
            except Exception as e:
                sys.stderr.write("  LINE ERR page %d: %s | %s\n" % (pno, e, ln[:60])); sys.stderr.flush()
                continue
    return schools

def main():
    print("main start", file=sys.stderr)
    results = {}
    for cat, fn in [("物理类", "plan_wuli.pdf"), ("历史类", "plan_lishi.pdf")]:
        path = os.path.join(BASE, fn)
        outp = os.path.join(OUT, "plan_%s_parsed.json" % cat)
        try:
            schools = parse_pdf(path, cat)
        except Exception as e:
            print("PARSE ERR %s: %s" % (cat, e), file=sys.stderr)
            import traceback; traceback.print_exc()
            schools = []
        results[cat] = schools
        with open(outp, "w", encoding="utf-8") as f:
            json.dump(schools, f, ensure_ascii=False, indent=2)
        tot = sum(len(s['majors']) for s in schools)
        ok = sum(1 for s in schools for m in s['majors'] if m['plan'] is not None)
        print("[%s] 解析院校数=%d, 专业记录=%d, 含计划数=%d -> %s" % (cat, len(schools), tot, ok, outp), file=sys.stderr)
    with open(os.path.join(OUT, "plan2026_parsed.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("written plan2026_parsed.json", file=sys.stderr)
    if results.get("物理类"):
        print("样例:", json.dumps(results["物理类"][0], ensure_ascii=False)[:400], file=sys.stderr)

if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback; traceback.print_exc()
