# -*- coding: utf-8 -*-
"""P3-b: 遗留 4 项统一修复
  ① hljea_zj 批次/科类/代号 校正（批量缺陷）
  ② 缺批次补齐
  ③ 无院校代号回填（招生计划 + 官方投档线索引 + 别名）
  ④ 征集志愿轮次细分（batch / local_batch_name / round / alt_scores）
  ⑤ 7 条歧义组号 —— 官方组集合差集法

dry-run: P3_DRY=1 python p3_fix_leftover.py
"""
import io
import json
import os
import re
import shutil
from collections import Counter, defaultdict

import openpyxl

SRC = r"D:/opencode/gz/高考/sj/lzk2026"
BASE = r"D:/CodeArts/gz/gaokao-volunteer-app"
os.chdir(BASE)
DRY = os.environ.get("P3_DRY") == "1"

OUT = []
def p(s=""): OUT.append(str(s))


def canon(s):
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"（": "(", "）": ")"})))


def gc_norm(gc):
    """组号归一化：'第2组' / '2' / '002' -> '002'（仅用于匹配，不改存储）"""
    gc = str(gc or "").strip()
    if not gc:
        return ""
    m = re.search(r"(\d{1,3})", gc)
    return m.group(1).zfill(3) if m else gc


ALIAS = {
    "复旦大学上海医学院": "复旦大学医学院",
    "华北电力大学": "华北电力大学(北京)",
    "山东大学（威海）": "山东大学威海分校",
    "山东大学(威海)": "山东大学威海分校",
}
# 军校在招生计划中通常省去「中国人民解放军」前缀
JUN_PREFIX = "中国人民解放军"

# ============ 官方投档线索引 ============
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
            sc = float(r[5]) if r[5] is not None else None
        except (TypeError, ValueError):
            sc = None
        recs.append({"cat": cat, "code": str(r[1]).strip(), "name": str(r[2]).strip(),
                     "gc": str(r[3]).strip().zfill(3), "score": sc,
                     "batch": batch, "round": rnd})
    wb.close()

off_nc = defaultdict(set)        # (canon(name), gc3) -> {code}
off_n = defaultdict(set)         # canon(name) -> {code}
off_score = defaultdict(set)     # (canon(name), gc3, score) -> {(batch, round)}
off_rows = defaultdict(list)     # (canon(name), cat) -> [row]
for x in recs:
    nm = canon(x["name"])
    off_nc[(nm, x["gc"])].add(x["code"])
    off_n[x["name"]] = off_n.get(nm, set())
    off_n[nm].add(x["code"])
    off_rows[(nm, x["cat"])].append(x)
    if x["score"] is not None:
        off_score[(nm, x["gc"], x["score"])].add((x["batch"], x["round"]))

# ============ 招生计划索引 ============
data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))
ap26 = data["admission_plans"]["黑龙江"]["2026"]
plan_nc = defaultdict(set)
plan_n = defaultdict(set)
plan_any = defaultdict(set)
for cat in ("物理类", "历史类"):
    for sch in ap26.get(cat, []):
        nm = canon(sch.get("name"))
        code = str(sch.get("hlj_code", "")).strip()
        if not nm or not code:
            continue
        plan_n[(nm, cat)].add(code)
        plan_any[nm].add(code)
        for g in sch.get("groups", []) or []:
            gc = str(g.get("group_code") or g.get("group_no") or "").strip()
            if gc:
                plan_nc[(nm, cat, gc.zfill(3))].add(code)

y26 = data["toudang_groups"]["黑龙江"]["2026"]
allrows = [r for cat, rows in y26.items() for r in rows]
st = Counter()

# ---------- ① hljea_zj 校正 ----------
p("=" * 72)
p("① hljea_zj 批量校正")
p("=" * 72)
zj = [r for r in allrows if r.get("source") == "hljea_zj"]
for r in zj:
    if not r.get("category") and r.get("local_type_name"):
        if not DRY:
            r["category"] = r["local_type_name"]
        st["补category"] += 1
    if not str(r.get("code", "")).strip() and r.get("school_code"):
        if not DRY:
            r["code"] = str(r["school_code"]).strip()
        st["补code(school_code)"] += 1
    lbs = str(r.get("local_batch_name", "")).strip()
    if lbs and str(r.get("batch", "")).strip() != lbs:
        if not DRY:
            r["batch"] = lbs
        st["纠正batch"] += 1
p("  category 补齐=%d  code 补齐=%d  batch 纠正=%d"
  % (st["补category"], st["补code(school_code)"], st["纠正batch"]))

# ---------- ② 缺批次补齐 ----------
p()
p("② 缺批次补齐")
n2 = 0
for r in allrows:
    if not str(r.get("batch", "")).strip() and str(r.get("local_batch_name", "")).strip():
        if not DRY:
            r["batch"] = r["local_batch_name"]
        n2 += 1
p("  补齐 = %d" % n2)

# ---------- ③ 无院校代号回填 ----------
p()
p("③ 无院校代号回填")


def fill_code(r):
    nm = canon(r.get("name"))
    raw = r.get("name") or ""
    alt = ALIAS.get(r.get("name"), ALIAS.get(canon(raw), raw))
    nm2 = canon(alt)
    nm3 = canon(raw.replace(JUN_PREFIX, ""))
    names = []
    for n in (nm, nm2, nm3):
        if n and n not in names:
            names.append(n)
    cat = r.get("category") or r.get("local_type_name") or ""
    gc3 = gc_norm(r.get("group_code"))
    cands = []
    for n in names:
        if gc3 and (n, cat, gc3) in plan_nc:
            cands.append(("plan_nc", plan_nc[(n, cat, gc3)]))
        if (n, cat) in plan_n:
            cands.append(("plan_n", plan_n[(n, cat)]))
        if gc3 and (n, gc3) in off_nc:
            cands.append(("off_nc", off_nc[(n, gc3)]))
        if n in off_n:
            cands.append(("off_n", off_n[n]))
    for tag, s in cands:
        if len(s) == 1:
            return next(iter(s)), tag
    # 兜底：院校代号与科类无关，跨科类唯一即可安全回填
    for n in names:
        if n in plan_any and len(plan_any[n]) == 1:
            return next(iter(plan_any[n])), "plan_any"
        if n in off_n and len(off_n[n]) == 1:
            return next(iter(off_n[n])), "off_any"
    return None, "miss"


c3 = Counter()
miss3 = []
for r in allrows:
    if str(r.get("code", "")).strip():
        continue
    code, tag = fill_code(r)
    if code:
        if not DRY:
            r["code"] = code
        c3[tag] += 1
    else:
        c3["未命中"] += 1
        miss3.append(r)
p("  回填统计 = %s" % dict(c3))
p("  真未命中 %d 条，样本:" % len(miss3))
for r in miss3[:14]:
    p("     %s | cat=%s | gc=%s | %s" % (r.get("name"), r.get("category"),
                                         r.get("group_code"), r.get("batch")))

# ---------- ④ 征集轮次 ----------
p()
p("④ 征集志愿轮次细分")
c4 = Counter()


def refine_round(r):
    nm = canon(r.get("name"))
    gc3 = gc_norm(r.get("group_code"))
    try:
        sc = float(r.get("min"))
    except (TypeError, ValueError):
        return None
    if not gc3:
        return None
    got = off_score.get((nm, gc3, sc))
    if not got:
        return None
    rounds = {g[1] for g in got if g[1]}
    if len(rounds) == 1:
        return next(iter(rounds))
    return None


for r in allrows:
    lbs = str(r.get("local_batch_name", "")).strip()
    bt = str(r.get("batch", "")).strip()
    if "征集" not in (lbs + bt):
        continue
    if r.get("round"):
        c4["已有round"] += 1
        continue
    rnd = refine_round(r)
    if not rnd:
        c4["未定位轮次"] += 1
        continue
    if rnd in (lbs + bt):          # 已带轮次标签，仅补 round 字段
        if not DRY:
            r["round"] = rnd
        c4["已带轮次标签"] += 1
        continue
    label = (lbs or bt) + "（%s）" % rnd
    if not DRY:
        r["round"] = rnd
        r["batch"] = label
        r["local_batch_name"] = label
    c4["定位:" + rnd] += 1
p("  统计 = %s" % dict(c4))

# alt_scores 轮次
c4b = Counter()
for r in allrows:
    alts = r.get("alt_scores")
    if not alts:
        continue
    nm = canon(r.get("name"))
    gc3 = gc_norm(r.get("group_code"))
    if not gc3:
        continue
    for a in alts:
        try:
            sc = float(a.get("score"))
        except (TypeError, ValueError):
            continue
        got = off_score.get((nm, gc3, sc))
        if not got:
            c4b["alt未匹配"] += 1
            continue
        rounds = {g[1] for g in got if g[1]}
        if len(rounds) == 1:
            if not DRY:
                a["round"] = next(iter(rounds))
            c4b["alt定位"] += 1
        else:
            c4b["alt多轮"] += 1
p("  alt_scores 轮次标注 = %s" % dict(c4b))

# ---------- ⑤ 7 条歧义组号 ----------
p()
p("⑤ 歧义组号处置（官方组集合差集法）")
targets = ["宁夏大学", "南京师范大学", "南京农业大学", "山西大同大学",
           "昆山杜克大学", "哈尔滨商业大学", "山东第一医科大学"]
remove_set = set()
c5 = Counter()
for r in allrows:
    if str(r.get("group_code", "")).strip():
        continue
    if r.get("name") not in targets:
        continue
    nm = canon(r.get("name"))
    cat = r.get("category", "")
    try:
        sc = float(r.get("min"))
    except (TypeError, ValueError):
        continue
    off_gcs = {x["gc"] for x in off_rows.get((nm, cat), []) if x["score"] == sc}
    used = {gc_norm(o.get("group_code"))
            for o in allrows
            if canon(o.get("name")) == nm and o.get("category") == cat
            and str(o.get("group_code", "")).strip()
            and str(o.get("min", "")).strip() and float(str(o["min"])) == sc}
    cand = off_gcs - used
    if len(cand) == 1:
        gc = next(iter(cand))
        if not DRY:
            r["group_code"] = gc
        p("   ✔ %s 分=%s -> 组%s（官方候选%s，已用%s）"
          % (r["name"], r.get("min"), gc, sorted(off_gcs), sorted(used)))
        c5["差集唯一"] += 1
    elif not off_gcs:
        # 官方投档线表无此校（如综合评价）→ 用招生计划唯一组
        pg = set()
        for n in (nm, canon(ALIAS.get(r.get("name"), r.get("name")))):
            for g in (ap26.get(cat) or []):
                if canon(g.get("name")) == n:
                    for gg in g.get("groups", []) or []:
                        pg.add(gc_norm(gg.get("group_code") or gg.get("group_no")))
        pg.discard("")
        if len(pg) == 1:
            gc = next(iter(pg))
            if not DRY:
                r["group_code"] = gc
                r["data_note"] = "官方未公布组线（综合评价类），组号取自招生计划唯一专业组"
            p("   ✔ %s 分=%s -> 组%s（招生计划唯一组）" % (r["name"], r.get("min"), gc))
            c5["计划唯一组"] += 1
        else:
            p("   ? %s 分=%s 计划组=%s 仍无法确定" % (r["name"], r.get("min"), sorted(pg)))
            c5["仍不确定"] += 1
    else:
        # 官方该分数的全部组都已有对应记录 → 本记录为纯重复
        same = [o for o in allrows
                if canon(o.get("name")) == nm and o.get("category") == cat
                and str(o.get("min", "")).strip() == str(r.get("min"))
                and str(o.get("group_code", "")).strip()]
        if same and all(str(o.get("min_section", "")) == str(r.get("min_section", ""))
                        for o in same):
            remove_set.add(id(r))
            p("   ✂ %s 分=%s 位次=%s 与已有带组号记录完全重复（官方候选%s 全覆盖）→ 剔除"
              % (r["name"], r.get("min"), r.get("min_section"), sorted(off_gcs)))
            c5["纯重复剔除"] += 1
        else:
            p("   ? %s 分=%s 官方候选%s 全被占用但位次不同，保守保留" % (r["name"], r.get("min"), sorted(off_gcs)))
            c5["保守保留"] += 1
p("  处置 = %s" % dict(c5))

if remove_set and not DRY:
    for cat in list(y26.keys()):
        y26[cat] = [r for r in y26[cat] if id(r) not in remove_set]
    p("  已从各科类桶剔除 %d 条纯重复" % len(remove_set))

# ---------- 落盘 ----------
if DRY:
    p()
    p("[DRY-RUN] 未写盘")
else:
    bak = "builtin_data_before_p3leftover_20260913.json"
    if not os.path.exists(bak):
        shutil.copy("builtin_data.json", bak)
    tmp = "builtin_data.json.tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, "builtin_data.json")
    p()
    p("[写盘完成] 备份 = %s" % bak)

io.open("_p3_leftover_report.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("\n".join(OUT))
