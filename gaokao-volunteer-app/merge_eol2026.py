# -*- coding: utf-8 -*-
"""合并 eol 2026 院校级录取分/位次 到 builtin_data.json。

合并策略（保守，只补缺不覆盖）：
  A) score/province（院校级）→ toudang_groups.黑龙江.2026.{科类}
     - 院校在现有 toudang_groups/major_toudang 中均未覆盖 → 新增记录
     - 院校已覆盖但现有记录 min 与 eol 相等且缺 min_section → 补位次
     - 分数不一致仅统计通报，不改动现有数据
  B) score/special（专业级，eol 仅 9 条）→ major_toudang.黑龙江.2026.{科类}
     - (院校,专业) 不存在才新增
合并前自动备份 builtin_data.json。
"""
import hashlib
import hmac
import base64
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
RAW_F = os.path.join(BASE, "crawl", "scoreprovince2026_raw.jsonl")
SIGN_KEY = "D23ABC@#56"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call_eol(uri, extra=None, page=1, size=20):
    host = "api.eol.cn/gkcx/api/"
    params = {"access_token": "", "local_province_id": 23, "page": page,
              "platform": 2, "size": size, "uri": uri, "year": 2026}
    if extra:
        params.update(extra)
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    sign = signsafe(f"{host}?{qs}")
    url = f"https://{host}?{qs}&signsafe={sign}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def to_int(v):
    if v in (None, "", "-", "null"):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def main():
    import orjson
    log("加载 builtin_data.json …")
    with open(BUILTIN, "rb") as f:
        raw = f.read()
    builtin = orjson.loads(raw)

    # 备份
    stamp = time.strftime("%Y%m%d")
    bak = os.path.join(BASE, f"builtin_data.json.bak_before_eol2026_{stamp}")
    if not os.path.exists(bak):
        shutil.copy(BUILTIN, bak)
        log(f"已备份 → {bak}")

    # ── 读取原始抓取数据并去重 ──
    prov_raw, seen = [], set()
    with open(RAW_F, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            it = json.loads(line)
            name = (it.get("name") or "").strip()
            cat = (it.get("local_type_name") or "").strip()
            batch = (it.get("local_batch_name") or "").strip()
            mn = to_int(it.get("min"))
            sec = to_int(it.get("min_section"))
            if not name or not cat or mn is None:
                continue
            key = (name, cat, batch, mn, sec)
            if key in seen:
                continue
            seen.add(key)
            prov_raw.append({"name": name, "cat": cat, "batch": batch,
                             "min": mn, "sec": sec})
    log(f"院校级原始去重后: {len(prov_raw)} 条")

    # ── 现有覆盖索引 ──
    tg_root = builtin.setdefault("toudang_groups", {}).setdefault("黑龙江", {})
    tg26 = tg_root.setdefault("2026", {})
    mt_root = builtin.setdefault("major_toudang", {}).setdefault("黑龙江", {})
    mt26 = mt_root.setdefault("2026", {})

    mt_names = {}
    for cat, recs in mt26.items():
        names = set()
        for r in recs:
            if isinstance(r, dict) and r.get("name"):
                names.add(r["name"])
        mt_names[cat] = names

    stats = {"added_tg": 0, "rank_filled": 0, "dup_kept": 0,
             "conflict": 0, "conflict_cases": [], "added_mt": 0,
             "per_cat": {}}

    for cat in ("物理类", "历史类"):
        recs = tg26.setdefault(cat, [])
        tg_by_name = {}
        for r in recs:
            if isinstance(r, dict) and r.get("name"):
                tg_by_name.setdefault(r["name"], []).append(r)
        before = len(recs)
        a = f = c = d = 0
        for it in prov_raw:
            if it["cat"] != cat:
                continue
            name, mn, sec, batch = it["name"], it["min"], it["sec"], it["batch"]
            exist = tg_by_name.get(name)
            if not exist:
                # 院校在 toudang_groups 未覆盖 → 新增
                if name in mt_names.get(cat, set()):
                    # 专业级已覆盖该院校（引擎优先专业级），仍入组级备查
                    pass
                rec = {
                    "name": name, "code": "", "group_code": "", "group_name": "",
                    "batch": batch, "min": str(mn),
                    "min_section": sec if sec is not None else "",
                    "ranks": str(sec) if sec is not None else "",
                    "province": "黑龙江", "category": cat, "year": "2026",
                    "source": "eol_gkcx_2026", "subject": cat,
                }
                recs.append(rec)
                tg_by_name.setdefault(name, []).append(rec)
                a += 1
            else:
                # 已覆盖：补缺失位次（仅在 min 相等时，保守）
                matched = False
                for r in exist:
                    r_min = to_int(r.get("min"))
                    r_sec = to_int(r.get("min_section"))
                    if r_min == mn and sec is not None:
                        matched = True
                        if r_sec is None:
                            r["min_section"] = sec
                            if not r.get("ranks"):
                                r["ranks"] = str(sec)
                            if r.get("source") == "lzk_hl_cn" and not r.get("source_2026_rank"):
                                r["source_2026_rank"] = "eol_gkcx_2026"
                            f += 1
                        else:
                            d += 1
                        break
                if not matched:
                    c += 1
                    if len(stats["conflict_cases"]) < 12:
                        r0 = exist[0]
                        stats["conflict_cases"].append(
                            f"{name}: 现有min={r0.get('min')} vs eol={mn} (sec={sec})")
        stats["per_cat"][cat] = {"tg_before": before, "tg_after": len(recs),
                                 "added": a, "rank_filled": f, "dup": d,
                                 "conflict": c}
        stats["added_tg"] += a
        stats["rank_filled"] += f
        stats["dup_kept"] += d
        stats["conflict"] += c
        log(f"  {cat}: 组级 {before} → {len(recs)}（新增{a} 补位次{f} 重复{d} 分数不一致{c}）")

    # ── 专业级：score/special 2026（eol 仅少量）──
    log("抓取 score/special 2026 全量（物理类/历史类）…")
    for cat in ("物理类", "历史类"):
        try:
            r = call_eol("apidata/api/gk/score/special",
                         extra={"local_type_name": cat}, page=1, size=20)
            items = ((r.get("data") or {}).get("item")) or []
        except Exception as e:
            log(f"  special {cat} 抓取失败: {type(e).__name__}: {str(e)[:70]}")
            items = []
        recs = mt26.setdefault(cat, [])
        exist_keys = {(x.get("name", ""), x.get("major_name", ""))
                      for x in recs if isinstance(x, dict)}
        added = 0
        for it in items:
            name = (it.get("name") or "").strip()
            spname = (it.get("spname") or "").strip()
            mn = to_int(it.get("min"))
            if not name or not spname or mn is None:
                continue
            if (name, spname) in exist_keys:
                continue
            recs.append({
                "name": name, "major_name": spname,
                "min": mn, "min_section": to_int(it.get("min_section")) or "",
                "batch": (it.get("local_batch_name") or "").strip(),
                "province": "黑龙江", "category": cat, "year": 2026,
                "source": "eol_gkcx_2026",
            })
            exist_keys.add((name, spname))
            added += 1
        stats["added_mt"] += added
        log(f"  special {cat}: eol {len(items)} 条 → 新增 {added}")

    # ── 覆盖率普查 ──
    sdb = builtin.get("school_database", {}).get("all", []) or []
    sdb_names = {s.get("name", "") for s in sdb if isinstance(s, dict) and s.get("name")}

    def coverage():
        cov = set()
        for cat, recs in tg26.items():
            for r in recs:
                if isinstance(r, dict) and r.get("name"):
                    cov.add(r["name"])
        return cov

    cov_after = coverage()
    covered_final = cov_after | mt_names.get("物理类", set()) | mt_names.get("历史类", set())
    log("\n======= 合并后普查 =======")
    log(f"  院校库总数: {len(sdb_names)}")
    log(f"  mt2026 覆盖: 物理 {len(mt_names.get('物理类', set()))} / 历史 {len(mt_names.get('历史类', set()))}")
    log(f"  tg2026 覆盖(合并后): {len(cov_after)} 所")
    log(f"  2026 综合覆盖 (mt∪tg): {len(covered_final)} 所")
    log(f"  新增组级记录: {stats['added_tg']}  补位次: {stats['rank_filled']}  "
        f"分数不一致(未改): {stats['conflict']}  专业级新增: {stats['added_mt']}")

    # ── 原子写回（compact，orjson） ──
    tmp = BUILTIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(builtin))
    os.replace(tmp, BUILTIN)
    log(f"\n✅ 已写回 {BUILTIN} ({os.path.getsize(BUILTIN)/1024/1024:.1f} MB)")
    with open(os.path.join(BASE, "crawl", "eol2026_merge_stats.json"), "w",
              encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
