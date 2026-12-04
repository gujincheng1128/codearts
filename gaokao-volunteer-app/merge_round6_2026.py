# -*- coding: utf-8 -*-
"""第六轮数据补全: gaokao.cn(eol) 2026 黑龙江全量重抓 → builtin_data.json 保守合并。

数据源:
  crawl/round6_province.jsonl  院校级(score/province) —— 含 sg_name 专业组号
  crawl/round6_special.jsonl   专业级(score/special)

策略（保守，只补缺不覆盖）:
  组级 toudang_groups.黑龙江.2026.{科类}
    - 同校同科类已有 group_code==gc  → 只补 min / min_section 空缺
    - 否则若已有记录 min 相同        → 视为重复；若其 group_code 为空则回填 group_code(纯增益)
    - 否则                          → 新增记录(group_code=gc)
  专业级 major_toudang.黑龙江.2026.{科类}
    - (校名, 专业全名) 不存在才新增；存在则只补 min_section 空缺
  备份 + 原子写回(orjson)。
"""
import base64
import collections
import hashlib
import hmac
import json
import os
import re
import shutil
import ssl
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
BUILTIN = os.path.join(BASE, "builtin_data.json")
PROV_F = os.path.join(BASE, "crawl", "round6_province.jsonl")
SPEC_F = os.path.join(BASE, "crawl", "round6_special.jsonl")
BACKUP = os.path.join(BASE, "builtin_data_before_round6_20260913.json")
REPORT = os.path.join(BASE, "round6_2026_merge_report.json")


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def to_int(v):
    if v in (None, "", "-", "null", "—"):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def parse_gc(sg_name):
    """'（008）' → '008'; '(02)' → '02'; '' → None"""
    if not sg_name:
        return None
    m = re.search(r"[（(]\s*([0-9A-Za-z]{1,4})\s*[)）]", str(sg_name))
    if m:
        return m.group(1).zfill(3) if m.group(1).isdigit() else m.group(1)
    m = re.search(r"(\d{2,3})", str(sg_name))
    return m.group(1).zfill(3) if m else None


def norm_gc(g):
    """统一组号: '第002组'→'002'; '010'→'010'; 'A2'→'A2'; 空→None"""
    if not g:
        return None
    m = re.search(r"([0-9]{1,4})", str(g))
    if m:
        return m.group(1).zfill(3)
    m = re.search(r"([A-Za-z]{1,4})", str(g))
    return m.group(1) if m else None


def read_jsonl(path):
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def main():
    import orjson
    log("加载 builtin_data.json …")
    with open(BUILTIN, "rb") as f:
        builtin = orjson.loads(f.read())

    if not os.path.exists(BACKUP):
        shutil.copy2(BUILTIN, BACKUP)
        log(f"已备份 → {os.path.basename(BACKUP)}")

    tg26 = builtin.setdefault("toudang_groups", {}).setdefault("黑龙江", {}).setdefault("2026", {})
    mt26 = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {}).setdefault("2026", {})

    before = {
        "tg": {c: len(tg26.get(c, [])) for c in ("物理类", "历史类")},
        "mt": {c: len(mt26.get(c, [])) for c in ("物理类", "历史类")},
    }

    stats = collections.OrderedDict([
        ("prov_rows_raw", 0), ("prov_rows_valid", 0),
        ("tg_new", 0), ("tg_filled_min", 0), ("tg_filled_sec", 0),
        ("tg_gc_backfill", 0), ("tg_dup", 0),
        ("spec_rows_raw", 0), ("spec_rows_valid", 0),
        ("mt_new", 0), ("mt_filled_sec", 0), ("mt_dup", 0),
        ("per_cat", {}), ("new_samples", []),
    ])

    # ── A) 院校级 → 组级 ──
    prov = read_jsonl(PROV_F)
    stats["prov_rows_raw"] = len(prov)
    prov_rows = []
    seen = set()
    for it in prov:
        name = (it.get("name") or "").strip()
        cat = (it.get("local_type_name") or "").strip()
        mn = to_int(it.get("min"))
        if not name or cat not in ("物理类", "历史类") or mn is None:
            continue
        gc = parse_gc(it.get("sg_name"))
        sec = to_int(it.get("min_section"))
        batch = (it.get("local_batch_name") or "").strip() or "本科批"
        key = (name, cat, gc, mn, sec)
        if key in seen:
            continue
        seen.add(key)
        prov_rows.append({"name": name, "cat": cat, "gc": gc, "min": mn,
                          "sec": sec, "batch": batch})
    stats["prov_rows_valid"] = len(prov_rows)
    log(f"院校级去重后有效: {len(prov_rows)} 条（原始 {len(prov)}）")

    for cat in ("物理类", "历史类"):
        recs = tg26.setdefault(cat, [])
        idx_gc = {}      # name -> {group_code: rec}
        idx_min = {}     # name -> {min_int: rec}
        names = {}
        for r in recs:
            if not isinstance(r, dict):
                continue
            nm = r.get("name", "")
            names.setdefault(nm, True)
            g = norm_gc(r.get("group_code"))
            if g:
                idx_gc.setdefault(nm, {}).setdefault(g, r)
            m = to_int(r.get("min"))
            if m is not None:
                idx_min.setdefault(nm, {}).setdefault(m, r)

        a = fm = fs = gb = dup = 0
        for row in prov_rows:
            if row["cat"] != cat:
                continue
            nm, gc, mn, sec = row["name"], row["gc"], row["min"], row["sec"]
            rec_by_gc = idx_gc.get(nm, {})
            hit = rec_by_gc.get(gc) if gc else None
            if hit is not None:
                # 已有同组号：只补空缺
                if to_int(hit.get("min")) is None:
                    hit["min"] = str(mn)
                    hit["source"] = str(hit.get("source") or "") + "+eol_r6"
                    fm += 1
                if to_int(hit.get("min_section")) is None and sec is not None:
                    hit["min_section"] = sec
                    if not hit.get("ranks"):
                        hit["ranks"] = str(sec)
                    fs += 1
                else:
                    dup += 1
                continue
            # 同校同科类已存在相同投档分 → 视为重复
            same_min = idx_min.get(nm, {}).get(mn)
            if same_min is not None:
                if not str(same_min.get("group_code") or "").strip() and gc:
                    same_min["group_code"] = gc
                    if not str(same_min.get("group_name") or "").strip():
                        same_min["group_name"] = f"{nm}{cat}第{gc}组"
                    gb += 1
                else:
                    dup += 1
                continue
            # 新增
            rec = {
                "name": nm, "code": "", "group_code": gc or "",
                "group_name": f"{nm}{cat}第{gc}组" if gc else "",
                "batch": row["batch"], "min": str(mn),
                "min_section": sec if sec is not None else "",
                "ranks": str(sec) if sec is not None else "",
                "province": "黑龙江", "category": cat, "year": "2026",
                "source": "eol_gkcx_r6_2026", "subject": cat,
            }
            recs.append(rec)
            if gc:
                idx_gc.setdefault(nm, {})[gc] = rec
            idx_min.setdefault(nm, {}).setdefault(mn, rec)
            a += 1
            if len(stats["new_samples"]) < 12:
                stats["new_samples"].append(rec)
        stats["per_cat"][cat] = {"tg_before": before["tg"][cat], "tg_after": len(recs),
                                 "tg_new": a, "tg_filled_min": fm, "tg_filled_sec": fs,
                                 "tg_gc_backfill": gb, "tg_dup": dup}
        stats["tg_new"] += a
        stats["tg_filled_min"] += fm
        stats["tg_filled_sec"] += fs
        stats["tg_gc_backfill"] += gb
        stats["tg_dup"] += dup
        log(f"  组级 {cat}: {before['tg'][cat]} → {len(recs)} "
            f"(新增{a} 补分{fm} 补位次{fs} 回填组号{gb} 重复{dup})")

    # ── B) 专业级 → major_toudang ──
    spec = read_jsonl(SPEC_F)
    stats["spec_rows_raw"] = len(spec)
    spec_rows = []
    seen2 = set()
    for it in spec:
        name = (it.get("name") or "").strip()
        cat = (it.get("local_type_name") or "").strip()
        maj = (it.get("spname") or it.get("sp_name") or "").strip()
        mn = to_int(it.get("min"))
        if not name or cat not in ("物理类", "历史类") or not maj or mn is None:
            continue
        gc = parse_gc(it.get("sg_name"))
        sec = to_int(it.get("min_section"))
        batch = (it.get("local_batch_name") or "").strip() or "本科批"
        key = (name, cat, maj, mn, sec)
        if key in seen2:
            continue
        seen2.add(key)
        spec_rows.append({"name": name, "cat": cat, "maj": maj, "gc": gc,
                          "min": mn, "sec": sec, "batch": batch})
    stats["spec_rows_valid"] = len(spec_rows)
    log(f"专业级去重后有效: {len(spec_rows)} 条（原始 {len(spec)}）")

    for cat in ("物理类", "历史类"):
        recs = mt26.setdefault(cat, [])
        exist = {}
        for r in recs:
            if isinstance(r, dict):
                exist.setdefault((r.get("name", ""), r.get("major_name", "")), r)
        a2 = fs2 = d2 = 0
        for row in spec_rows:
            if row["cat"] != cat:
                continue
            k = (row["name"], row["maj"])
            cur = exist.get(k)
            if cur is not None:
                if to_int(cur.get("min_section")) is None and row["sec"] is not None:
                    cur["min_section"] = row["sec"]
                    fs2 += 1
                else:
                    d2 += 1
                continue
            gc = row["gc"]
            rec = {
                "name": row["name"], "code": "", "province": "黑龙江",
                "category": cat,
                "group_code": f"第{int(gc)}组" if gc and gc.isdigit() else (gc or ""),
                "group_name": f"第{int(gc)}组" if gc and gc.isdigit() else (gc or ""),
                "major_name": row["maj"], "major_code": "",
                "subject_req": "", "batch": row["batch"], "year": 2026,
                "is_estimated": False, "min": row["min"],
                "min_section": row["sec"] if row["sec"] is not None else "",
                "scores": {"2026": row["min"]},
                "ranks": {"2026": row["sec"]} if row["sec"] is not None else {},
                "source": "eol_gkcx_r6_2026",
            }
            recs.append(rec)
            exist[k] = rec
            a2 += 1
        stats["per_cat"][cat]["mt_before"] = before["mt"][cat]
        stats["per_cat"][cat]["mt_after"] = len(recs)
        stats["per_cat"][cat]["mt_new"] = a2
        stats["per_cat"][cat]["mt_filled_sec"] = fs2
        stats["per_cat"][cat]["mt_dup"] = d2
        stats["mt_new"] += a2
        stats["mt_filled_sec"] += fs2
        stats["mt_dup"] += d2
        log(f"  专业级 {cat}: {before['mt'][cat]} → {len(recs)} (新增{a2} 补位次{fs2} 重复{d2})")

    # ── 汇总 ──
    stats["after"] = {
        "tg": {c: len(tg26.get(c, [])) for c in ("物理类", "历史类")},
        "mt": {c: len(mt26.get(c, [])) for c in ("物理类", "历史类")},
    }
    stats["after"]["tg_total"] = sum(stats["after"]["tg"].values())
    stats["after"]["mt_total"] = sum(stats["after"]["mt"].values())

    # ── 原子写回 ──
    tmp = BUILTIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(builtin))
    os.replace(tmp, BUILTIN)
    size_mb = round(os.path.getsize(BUILTIN) / 1048576, 1)
    stats["file_mb"] = size_mb
    json.dump(stats, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"✅ 已写回 builtin_data.json ({size_mb} MB)")
    log(json.dumps({k: v for k, v in stats.items() if k != "new_samples"},
                   ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
