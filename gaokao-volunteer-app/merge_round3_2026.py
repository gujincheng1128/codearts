# -*- coding: utf-8 -*-
"""第三轮数据补全合并（保守：只补缺、不覆盖）。

补齐内容：
  A) 官方 2026 专业组投档线（龙招港《黑龙江2026招生计划_完整数据.xlsx》
     「专业组投档线详情」）中，builtin 组级**完全未覆盖**的院校+科类 → 新增
     位次由《黑龙江省2026年普通高考X类文化课一分段统计表》换算（分数→累计人数）
  B) eol 复核命中（1423 所无数据院校的 keyword 复核结果）→ 新增组级记录
  C) 字段级补全：组级记录缺失的 batch（从 eol 院校级补）；缺失的 min/min_section
     （从 eol 院校级补，并标记 is_estimated=True）
合并前自动备份 builtin_data.json。
"""
import json
import os
import re
import shutil
import sys
import time

import openpyxl
import xlrd

BASE = os.path.dirname(os.path.abspath(__file__))
BUILTIN = os.path.join(BASE, "builtin_data.json")
SJ = r"D:\opencode\gz\高考\sj"
OFFICIAL_XLSX = os.path.join(SJ, "黑龙江2026招生计划_完整数据.xlsx")
RANK_FILES = {
    "物理类": os.path.join(SJ, "黑龙江省2026年普通高考物理类文化课一分段统计表.xls"),
    "历史类": os.path.join(SJ, "黑龙江省2026年普通高考历史类文化课一分段统计表.xls"),
}
HITS_F = os.path.join(BASE, "crawl", "missing_hits_2026.jsonl")
PROV_RAW = os.path.join(BASE, "crawl", "scoreprovince2026_raw.jsonl")
STATS_F = os.path.join(BASE, "crawl", "round3_merge_stats.json")


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def norm(s):
    return re.sub(r"\s+", "", str(s or "")).replace("（", "(").replace("）", ")")


def to_int(v):
    if v in (None, "", "-", "null"):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def load_rank_tables():
    """返回 {科类: (sorted_segs_asc, {seg: cum})}"""
    out = {}
    for cat, fp in RANK_FILES.items():
        if not os.path.exists(fp):
            log(f"  ⚠ 缺一分段表 {fp}")
            continue
        sh = xlrd.open_workbook(fp).sheet_by_index(0)
        segs = {}
        for i in range(sh.nrows):
            row = [c.value for c in sh.row(i)]
            if len(row) < 3:
                continue
            seg = str(row[0]).strip()
            m = re.match(r"^(\d+)", seg)
            if not m:
                continue
            cum = to_int(row[2])
            if cum:
                segs[int(m.group(1))] = cum
        out[cat] = (sorted(segs), segs)
        log(f"  一分段表 {cat}: {len(segs)} 个分段")
    return out


def score_to_rank(tabs, cat, score):
    if cat not in tabs or score is None:
        return None
    segs, mapping = tabs[cat]
    if not segs:
        return None
    best = None
    for s in segs:  # 升序，取 ≤score 的最大分段
        if s <= score:
            best = s
        else:
            break
    if best is None:
        return mapping[segs[-1]]  # 低于最低分段 → 总人数
    return mapping[best]


def main():
    import orjson
    log("加载 builtin_data.json …")
    with open(BUILTIN, "rb") as f:
        builtin = orjson.loads(f.read())
    tg_root = builtin.setdefault("toudang_groups", {}).setdefault("黑龙江", {})
    tg26 = tg_root.setdefault("2026", {})

    stamp = time.strftime("%Y%m%d")
    bak = os.path.join(BASE, f"builtin_data.json.bak_before_round3_{stamp}")
    if not os.path.exists(bak):
        shutil.copy(BUILTIN, bak)
        log(f"已备份 → {bak}")

    tabs = load_rank_tables()
    stats = {"official_added": 0, "hits_added": 0, "batch_filled": 0,
             "score_filled": 0, "per_cat": {}}

    # ── 现有覆盖索引 ──
    covered = set()
    for cat, recs in tg26.items():
        for r in recs:
            if isinstance(r, dict) and r.get("name"):
                covered.add((cat, norm(r["name"])))

    # ── A) 官方 2026 专业组投档线 ──
    log("读取官方专业组投档线 …")
    wb = openpyxl.load_workbook(OFFICIAL_XLSX, read_only=True)
    ws = wb["专业组投档线详情"]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    wb.close()
    log(f"  官方表 {len(rows)} 行")
    for cat in ("物理类", "历史类"):
        recs = tg26.setdefault(cat, [])
        before = len(recs)
        added = 0
        for r in rows:
            rcat, code, name, gcode, gname, score = r[0], r[1], r[2], r[3], r[4], r[5]
            if rcat != cat or not name:
                continue
            nm = str(name).strip()
            s = to_int(score)
            if s is None:
                continue
            if (cat, norm(nm)) in covered:
                continue  # 该校该科类已有记录 → 保守跳过（避免口径冲突）
            rank = score_to_rank(tabs, cat, s)
            recs.append({
                "name": nm, "code": str(code or "").strip(),
                "group_code": str(gcode or "").strip(),
                "group_name": str(gname or "").strip(),
                "min": s, "min_section": rank if rank else "",
                "ranks": str(rank) if rank else "",
                "province": "黑龙江", "category": cat, "year": 2026,
                "source": "hljea_2026_zyztdx",
            })
            added += 1
        covered |= {(cat, norm(r.get("name"))) for r in recs if isinstance(r, dict) and r.get("name")}
        stats["per_cat"].setdefault(cat, {})["official_before"] = before
        stats["per_cat"][cat]["official_after"] = len(recs)
        stats["official_added"] += added
        log(f"  {cat}: 组级 {before} → {len(recs)}（官方专业组投档线新增 {added}）")

    # ── B) eol 复核命中 ──
    if os.path.exists(HITS_F):
        n = 0
        for line in open(HITS_F, encoding="utf-8"):
            try:
                it = json.loads(line)
            except Exception:
                continue
            name = (it.get("name") or "").strip()
            cat = (it.get("local_type_name") or "").strip()
            s = to_int(it.get("min"))
            if not name or not cat or s is None:
                continue
            if (cat, norm(name)) in covered:
                continue
            recs = tg26.setdefault(cat, [])
            recs.append({
                "name": name, "code": "",
                "group_code": "", "group_name": "",
                "min": s, "min_section": to_int(it.get("min_section")) or "",
                "batch": (it.get("local_batch_name") or "").strip(),
                "province": "黑龙江", "category": cat, "year": 2026,
                "source": "eol_gkcx_2026_verify",
            })
            covered.add((cat, norm(name)))
            n += 1
        stats["hits_added"] = n
        log(f"  eol 复核命中新增: {n} 条")
    else:
        log("  ⚠ 无复核命中文件（复核未完成）")

    # ── C) 字段级补全（eol 院校级）──
    eol = {}
    for line in open(PROV_RAW, encoding="utf-8"):
        try:
            it = json.loads(line)
        except Exception:
            continue
        nm = (it.get("name") or "").strip()
        if nm:
            eol.setdefault((norm(nm), it.get("local_type_name")), []).append(it)
    for cat, recs in tg26.items():
        for r in recs:
            if not isinstance(r, dict):
                continue
            lst = eol.get((norm(r.get("name")), cat))
            if not lst:
                continue
            if not r.get("batch"):
                batches = [x.get("local_batch_name") for x in lst if x.get("local_batch_name")]
                if batches:
                    r["batch"] = max(set(batches), key=batches.count)
                    stats["batch_filled"] += 1
            if not to_int(r.get("min")):
                vals = [to_int(x.get("min")) for x in lst]
                vals = [v for v in vals if v]
                if vals:
                    r["min"] = min(vals)
                    secs = [to_int(x.get("min_section")) for x in lst]
                    secs = [v for v in secs if v]
                    if secs:
                        r["min_section"] = max(secs)
                    r["is_estimated"] = True
                    stats["score_filled"] += 1
    log(f"  字段补全: 批次 {stats['batch_filled']} 条 / 分数位次 {stats['score_filled']} 条")

    tmp = BUILTIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(builtin))
    os.replace(tmp, BUILTIN)
    log(f"\n✅ 已写回 {BUILTIN} ({os.path.getsize(BUILTIN)/1024/1024:.1f} MB)")
    json.dump(stats, open(STATS_F, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log(f"统计: {stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
