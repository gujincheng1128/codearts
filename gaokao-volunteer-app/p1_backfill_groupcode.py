# -*- coding: utf-8 -*-
"""P1: 回填黑龙江 2026 组级缺失的 group_code

三类记录三种策略：
A. hljea_zj (535)      —— special_group 为 1-3 位纯数字，直接取
B. 无 source / eol 原始 (343) —— sg_name 形如「（001）」，正则提取
C. eol_gkcx_2026 (625) —— 组号全空，用官方 lzk2026 xlsx 的 (校名, 投档分) → 组号 映射回填
"""
import os, re, json, glob, shutil, datetime
import openpyxl

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
LZK = r"D:\opencode\gz\高考\sj\lzk2026"
DATA = os.path.join(APP, "builtin_data.json")
stamp = datetime.datetime.now().strftime("%Y%m%d")

GC_RE_LIST = [
    re.compile(r'第\s*(\d{1,3})\s*组'),
    re.compile(r'[（(]\s*(\d{1,3})\s*[）)]'),
]

def extract_gc(rec):
    """从 special_group / sg_name 提取 3 位组号"""
    sp = str(rec.get("special_group") or "").strip()
    if re.fullmatch(r'\d{1,3}', sp):
        return sp.zfill(3)
    sg = str(rec.get("sg_name") or "").strip()
    for rx in GC_RE_LIST:
        m = rx.search(sg)
        if m:
            return m.group(1).zfill(3)
    return ""

def build_official_map():
    """官方投档线 xlsx → {(校名, 分数, 科类): [组号,...]}"""
    mapping = {}
    files = glob.glob(os.path.join(LZK, "*.xlsx"))
    stat = []
    for path in files:
        fn = os.path.basename(path)
        cat = "物理类" if "phys" in fn else ("历史类" if "hist" in fn else None)
        if not cat:
            continue
        try:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        except Exception:
            continue
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        # 找表头
        hi = None
        for i, row in enumerate(rows[:8]):
            joined = "".join(str(c or "") for c in row)
            if "院校名称" in joined and "专业组代号" in joined:
                hi = i; hdr = [re.sub(r'\s+', '', str(c or "")) for c in row]; break
        if hi is None:
            continue
        try:
            i_name = hdr.index("院校名称")
            i_gc = hdr.index("专业组代号")
            i_score = next(j for j, h in enumerate(hdr) if "投档分数" in h)
        except (ValueError, StopIteration):
            continue
        n = 0
        for row in rows[hi + 1:]:
            if not row or len(row) <= max(i_name, i_gc, i_score):
                continue
            nm = str(row[i_name] or "").strip()
            if not nm or nm == "院校名称":
                continue
            gc = str(row[i_gc] or "").strip()
            if not re.fullmatch(r'\d{1,3}', gc):
                continue
            try:
                sc = int(float(row[i_score]))
            except (TypeError, ValueError):
                continue
            mapping.setdefault((nm, sc, cat), []).append(gc.zfill(3))
            n += 1
        stat.append((fn, cat, n))
    return mapping, stat

print("=== 加载数据 ===")
d = json.load(open(DATA, encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]

print("=== 构建官方映射 ===")
omap, ostat = build_official_map()
for fn, cat, n in ostat:
    print(f"   {fn:<22} {cat}  {n:>5} 行")
print("映射键数:", len(omap))

bak = os.path.join(APP, f"builtin_data_before_p1_{stamp}.json")
if not os.path.exists(bak):
    shutil.copy2(DATA, bak); print("已备份 ->", os.path.basename(bak))

stat = {"A_sg": 0, "B_sg": 0, "C_official": 0, "C_miss": 0, "C_ambig": 0, "fail": 0}
miss_samples = []

for cat in ("物理类", "历史类"):
    for rec in tg.get(cat, []):
        if not isinstance(rec, dict):
            continue
        if str(rec.get("group_code") or "").strip():
            continue
        src = str(rec.get("source") or "")
        gc = extract_gc(rec)
        if gc:
            rec["group_code"] = gc
            # 顺带补组名
            sg = str(rec.get("sg_name") or "").strip()
            if sg and not str(rec.get("group_name") or "").strip():
                rec["group_name"] = sg
            if src == "hljea_zj":
                stat["A_sg"] += 1
            else:
                stat["B_sg"] += 1
            continue
        # C: 官方映射
        if src == "eol_gkcx_2026":
            try:
                sc = int(float(rec.get("min")))
            except (TypeError, ValueError):
                stat["fail"] += 1; continue
            cand = omap.get((rec.get("name", ""), sc, cat))
            if not cand:
                stat["C_miss"] += 1
                if len(miss_samples) < 8:
                    miss_samples.append((cat, rec.get("name"), sc, rec.get("batch")))
                continue
            uniq = sorted(set(cand))
            if len(uniq) == 1:
                rec["group_code"] = uniq[0]
                stat["C_official"] += 1
            else:
                stat["C_ambig"] += 1
        else:
            stat["fail"] += 1

print("\n=== 回填结果 ===")
for k, v in stat.items():
    print(f"   {k}: {v}")

# 复查
rest = [r for cat in ("物理类", "历史类") for r in tg[cat]
        if isinstance(r, dict) and not str(r.get("group_code") or "").strip()]
print("\n剩余缺组号:", len(rest))
import collections
print("  来源:", collections.Counter(str(r.get('source')) for r in rest).most_common())
print("\n未命中样本 (C 类):")
for s in miss_samples:
    print("   ", s)

# 写回
tmp = DATA + ".tmp"
try:
    import orjson
    open(tmp, "wb").write(orjson.dumps(d))
except ImportError:
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, DATA)
print("\n已写回, MB:", round(os.path.getsize(DATA) / 1048576, 1))
