# -*- coding: utf-8 -*-
"""P2-B: 用官方投档线表为记录补齐「院校代号」(code)

背景：同一校名下存在多个招生代号（如 1409 本部 / 1410 / 6002 少数民族预科班），
      组号在各自代号内独立编号。缺 code 会导致同校同组号被误判为冲突。
步骤：官方表建立 (科类, 校名归一, 组号, 投档分) → {code} 映射，回填 code 为空的记录。
"""
import os, re, json, glob, shutil, datetime, collections
import openpyxl

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
LZK = r"D:\opencode\gz\高考\sj\lzk2026"
DATA = os.path.join(APP, "builtin_data.json")
stamp = datetime.datetime.now().strftime("%Y%m%d")

def canon(s):
    return re.sub(r'\s+', '', str(s or '')).replace('（', '(').replace('）', ')')

def nnum(v):
    try:
        f = float(v); return int(f) if f == int(f) else f
    except (TypeError, ValueError): return None

# ── 官方映射 ──
omap = collections.defaultdict(set)   # (cat, name, gc, min) -> {code}
n_rows = 0
for path in glob.glob(os.path.join(LZK, "*.xlsx")):
    fn = os.path.basename(path)
    cat = "物理类" if "phys" in fn else ("历史类" if "hist" in fn else None)
    if not cat: continue
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception: continue
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    hi = None
    for i, row in enumerate(rows[:8]):
        joined = "".join(str(c or "") for c in row)
        if "院校名称" in joined and "专业组代号" in joined:
            hi = i; hdr = [re.sub(r'\s+', '', str(c or "")) for c in row]; break
    if hi is None: continue
    try:
        i_code = hdr.index("院校代号"); i_name = hdr.index("院校名称")
        i_gc = hdr.index("专业组代号")
        i_score = next(j for j, h in enumerate(hdr) if "投档分数" in h)
    except (ValueError, StopIteration): continue
    for row in rows[hi + 1:]:
        if not row or len(row) <= max(i_code, i_name, i_gc, i_score): continue
        nm = str(row[i_name] or "").strip()
        if not nm or nm == "院校名称": continue
        gc = str(row[i_gc] or "").strip()
        if not re.fullmatch(r'\d{1,3}', gc): continue
        code = str(row[i_code] or "").strip()
        sc = nnum(row[i_score])
        if sc is None: continue
        omap[(cat, canon(nm), gc.zfill(3), sc)].add(code)
        n_rows += 1
print("官方映射键:", len(omap), " 行:", n_rows)

d = json.load(open(DATA, encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]
bak = os.path.join(APP, f"builtin_data_before_codefill_{stamp}.json")
if not os.path.exists(bak):
    shutil.copy2(DATA, bak); print("已备份 ->", os.path.basename(bak))

stat = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in tg.get(cat, []):
        if not isinstance(r, dict): continue
        if str(r.get("code") or "").strip(): continue
        gc = str(r.get("group_code") or "").zfill(3)
        if not gc.strip("0"): continue
        hk = (cat, canon(r.get("name")), gc, nnum(r.get("min")))
        codes = omap.get(hk)
        if not codes:
            stat["no_match"] += 1; continue
        codes = {c for c in codes if c}
        if len(codes) == 1:
            r["code"] = next(iter(codes))
            stat["filled"] += 1
        elif len(codes) > 1:
            r["code"] = sorted(codes)[0]
            stat["filled_ambig"] += 1
        else:
            stat["no_match"] += 1

print("\n=== code 补齐 ===")
for k, v in stat.most_common(): print(f"   {k}: {v}")
tot = sum(1 for cat in ("物理类", "历史类") for r in tg[cat] if isinstance(r, dict))
has = sum(1 for cat in ("物理类", "历史类") for r in tg[cat] if isinstance(r, dict) and str(r.get("code") or "").strip())
print(f"code 覆盖: {has}/{tot} = {has/tot*100:.1f}%")

tmp = DATA + ".tmp"
try:
    import orjson; open(tmp, "wb").write(orjson.dumps(d))
except ImportError:
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, DATA)
print("已写回, MB:", round(os.path.getsize(DATA) / 1048576, 1))
