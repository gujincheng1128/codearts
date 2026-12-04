# -*- coding: utf-8 -*-
"""合并 eol 2026 专业级录取分/位次（score/special）到 builtin_data.json。

本轮（2026-09-10）背景：gaokao.cn 专业级 2026 数据完成上架（2319 条），
上次抓取时仅 9 条。合并策略（保守，只补缺不覆盖）：
  - (院校, 专业名, 批次) 在 major_toudang.黑龙江.2026.{科类} 中不存在 → 新增
  - 已存在 → 跳过；min 不同仅统计通报，不改动现有数据
  - 专业名归一：全角/半角括号统一后再比对，避免变体漏配
合并前自动备份 builtin_data.json。
"""
import json
import os
import shutil
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
BUILTIN = os.path.join(BASE, "builtin_data.json")
RAW_F = os.path.join(BASE, "crawl", "scorespecial2026_raw.jsonl")
STATS_F = os.path.join(BASE, "crawl", "eolspecial2026_merge_stats.json")


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def to_int(v):
    if v in (None, "", "-", "null"):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def norm_major(s):
    """专业名归一：全角括号→半角、去空白，用于存在性比对。"""
    if not s:
        return ""
    return (str(s).replace("（", "(").replace("）", ")")
            .replace(" ", "").replace("\u3000", ""))


def main():
    import orjson
    log("加载 builtin_data.json …")
    with open(BUILTIN, "rb") as f:
        builtin = orjson.loads(f.read())

    stamp = time.strftime("%Y%m%d")
    bak = os.path.join(BASE, f"builtin_data.json.bak_before_eolspecial2026_{stamp}")
    if not os.path.exists(bak):
        shutil.copy(BUILTIN, bak)
        log(f"已备份 → {bak}")

    # ── 读取原始抓取数据并去重 ──
    spec_raw, seen = [], set()
    with open(RAW_F, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            it = json.loads(line)
            name = (it.get("name") or "").strip()
            spname = (it.get("spname") or "").strip()
            cat = (it.get("local_type_name") or "").strip()
            batch = (it.get("local_batch_name") or "").strip()
            mn = to_int(it.get("min"))
            sec = to_int(it.get("min_section"))
            if not name or not spname or not cat or mn is None:
                continue
            key = (name, norm_major(spname), cat, batch, mn)
            if key in seen:
                continue
            seen.add(key)
            spec_raw.append({"name": name, "spname": spname, "cat": cat,
                             "batch": batch, "min": mn, "sec": sec})
    log(f"专业级原始去重后: {len(spec_raw)} 条")

    mt_root = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {})
    mt26 = mt_root.setdefault("2026", {})

    stats = {"added": 0, "dup": 0, "conflict": 0, "conflict_cases": [],
             "per_cat": {}}
    from collections import Counter
    added_by_batch = Counter()

    for cat in ("物理类", "历史类"):
        recs = mt26.setdefault(cat, [])
        before = len(recs)
        # 现有 (院校, 归一专业名, 批次) 索引 + min 索引
        exist_map = {}
        for r in recs:
            if isinstance(r, dict) and r.get("name") and r.get("major_name"):
                k = (r["name"], norm_major(r["major_name"]),
                     (r.get("batch") or "").strip())
                exist_map.setdefault(k, []).append(r)
        a = d = c = 0
        for it in spec_raw:
            if it["cat"] != cat:
                continue
            k = (it["name"], norm_major(it["spname"]), it["batch"])
            hits = exist_map.get(k)
            if hits:
                d += 1
                if all(to_int(h.get("min")) != it["min"] for h in hits):
                    c += 1
                    if len(stats["conflict_cases"]) < 12:
                        stats["conflict_cases"].append(
                            f"{it['name']}/{it['spname']} {cat}: "
                            f"现有min={[h.get('min') for h in hits]} vs eol={it['min']}")
                continue
            rec = {
                "name": it["name"], "major_name": it["spname"],
                "min": it["min"],
                "min_section": it["sec"] if it["sec"] is not None else "",
                "batch": it["batch"],
                "province": "黑龙江", "category": cat, "year": 2026,
                "source": "eol_gkcx_2026",
            }
            recs.append(rec)
            exist_map.setdefault(k, []).append(rec)
            a += 1
            added_by_batch[f"{cat}|{it['batch'] or '未知名'}"] += 1
        stats["per_cat"][cat] = {"before": before, "after": len(recs),
                                 "added": a, "dup": d, "conflict": c}
        stats["added"] += a
        stats["dup"] += d
        stats["conflict"] += c
        log(f"  {cat}: 专业级 {before} → {len(recs)}（新增{a} 已存在{d} min不一致{c}）")

    # ── 覆盖普查 ──
    log("\n======= 合并后普查 =======")
    for cat in ("物理类", "历史类"):
        p = stats["per_cat"][cat]
        log(f"  {cat}: {p}")
    log(f"  新增专业级记录: {stats['added']}  已存在跳过: {stats['dup']}  "
        f"min不一致(未改): {stats['conflict']}")
    for k, v in sorted(added_by_batch.items()):
        log(f"    + {k}: {v}")
    if stats["conflict_cases"]:
        log("  min 不一致样例:")
        for s in stats["conflict_cases"][:8]:
            log(f"    - {s}")

    # ── 原子写回 ──
    tmp = BUILTIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(builtin))
    os.replace(tmp, BUILTIN)
    log(f"\n✅ 已写回 {BUILTIN} ({os.path.getsize(BUILTIN)/1024/1024:.1f} MB)")
    with open(STATS_F, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
