# -*- coding: utf-8 -*-
"""2026 黑龙江 招生录取分数/位次 补全器（eol 公开后端，gaokao.cn 数据源）。

说明:
  - gaokao.cn 前端后端即 api.eol.cn/gkcx/api/，2026-09 中旬已放出黑龙江 2026 数据。
  - score/province -> toudang_groups.黑龙江.2026.{cat}  (院校投档线: 分数+位次)
  - score/special  -> major_toudang.黑龙江.2026.{cat}   (专业录取分, join school_database 补元数据)
  - 复用 signsafe 签名 + 限速退避(1069) + 断点续跑 + 去重防重复。
  - 落盘用 orjson 紧凑格式，与现有 builtin_data.json(148MB) 一致。
  - 结束输出 补全前/后普查 + 2026 覆盖率缺口通报。
"""
import os
import re
import sys
import time
import json
import ssl
import zlib
import hashlib
import hmac
import base64
import urllib.parse
import urllib.request

try:
    import orjson
    def dump_json(obj):
        return orjson.dumps(obj, option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SERIALIZE_NUMPY)
    COMPACT = True
except Exception:
    COMPACT = False
    def dump_json(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(ROOT, "builtin_data.json")
STATE_F = os.path.join(ROOT, "crawl", "backfill2026_state.json")

SIGN_KEY = "D23ABC@#56"
HOST = "api.eol.cn/gkcx/api/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
REF = "https://www.gaokao.cn/"
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

PROV_ID = 23
YEAR = 2026
CATS = ("物理类", "历史类")
SIZE = 20
PAGE_SLEEP = 1.0
LONG_SLEEP_EVERY = 100
LONG_SLEEP = 30
RATE_BACKOFF = [180, 300, 480, 780, 1260]

# ---------------------------------------------------------------------------
def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call(uri, cat, page):
    params = {
        "access_token": "", "local_province_id": PROV_ID, "local_type_name": cat,
        "page": page, "platform": 2, "size": SIZE, "uri": uri, "year": YEAR,
    }
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in sorted(params.items()))
    url = f"https://{HOST}?{qs}&signsafe={signsafe(f'{HOST}?{qs}')}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": REF, "Origin": "https://www.gaokao.cn"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def to_int(v):
    if v in (None, "", "-", "None", "null"):
        return None
    try:
        return int(str(v).replace(",", "").replace(" ", ""))
    except (ValueError, TypeError):
        return None


def digits(s):
    s = s or ""
    d = re.sub(r"\D", "", s)
    return d


# ---------------------------------------------------------------------------
def load_state():
    if os.path.exists(STATE_F):
        try:
            return json.load(open(STATE_F, "r", encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(st):
    tmp = STATE_F + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATE_F)


def load_db():
    t0 = time.time()
    if COMPACT:
        db = orjson.loads(open(DATA_FILE, "rb").read())
    else:
        db = json.load(open(DATA_FILE, "r", encoding="utf-8"))
    log(f"加载 builtin_data.json ({time.time()-t0:.1f}s)")
    return db


def save_db(db):
    t0 = time.time()
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dump_json(db))
    os.replace(tmp, DATA_FILE)
    log(f"保存 builtin_data.json ({time.time()-t0:.1f}s)")


def build_sdb_lookup(db):
    out = {}
    for s in (db.get("school_database", {}).get("all", []) or []):
        if isinstance(s, dict) and s.get("name"):
            out[s["name"]] = s
    return out


def build_dedup(db):
    """从现有 2026 记录构建去重集合，避免重复追加。"""
    tg_dk = set()
    mt_dk = set()
    tg = db.get("toudang_groups", {}).get("黑龙江", {}).get(str(YEAR), {}) or {}
    for cat, recs in tg.items():
        for r in (recs or []):
            if not isinstance(r, dict):
                continue
            tg_dk.add((r.get("name", ""), r.get("group_code", ""), r.get("batch", "")))
            tg_dk.add((r.get("name", ""), r.get("min"), r.get("min_section"), r.get("batch", "")))
    mt = db.get("major_toudang", {}).get("黑龙江", {}).get(str(YEAR), {}) or {}
    for cat, recs in mt.items():
        for r in (recs or []):
            if not isinstance(r, dict):
                continue
            mt_dk.add((r.get("name", ""), r.get("group_code", ""), r.get("major_name", ""), r.get("min"), r.get("batch", "")))
            mt_dk.add((r.get("name", ""), r.get("major_name", ""), r.get("min"), r.get("batch", "")))
    return tg_dk, mt_dk


def crawl_cat(uri, cat, state_key, state, tg_dk, mt_dk, db, sdb):
    st = state.setdefault(state_key, {"done": []})
    done = set(st["done"])
    page = 1
    rate = 0
    total_pages = None
    added_tg = 0
    added_mt = 0
    tg_prov = db.setdefault("toudang_groups", {}).setdefault("黑龙江", {}).setdefault(str(YEAR), {}).setdefault(cat, [])
    mt_prov = db.setdefault("major_toudang", {}).setdefault("黑龙江", {}).setdefault(str(YEAR), {}).setdefault(cat, [])
    pages_done = 0

    while True:
        if page in done:
            page += 1
            continue
        if total_pages and page > total_pages:
            break
        try:
            r = call(uri, cat, page)
        except Exception as e:
            log(f"  {cat} 页{page} 请求异常 {type(e).__name__}: {str(e)[:60]} 等15s")
            time.sleep(15)
            continue
        code = str(r.get("code", ""))
        if code == "1069":
            rate += 1
            wait = RATE_BACKOFF[min(rate - 1, len(RATE_BACKOFF) - 1)]
            log(f"  限速(1069) 第{rate}次 退避{wait}s")
            time.sleep(wait)
            continue
        rate = 0
        if code not in ("0000", "0"):
            log(f"  {cat} 页{page} code={code} msg={str(r.get('message',''))[:40]} 等20s")
            time.sleep(20)
            continue
        d = r.get("data") or {}
        items = d.get("item") or []
        num = d.get("numFound")
        if total_pages is None and isinstance(num, int):
            total_pages = max(1, (num + SIZE - 1) // SIZE)
            log(f"  {cat} {uri.split('/')[-1]}: numFound={num} 总页≈{total_pages}")
        if not items:
            done.add(page)
            st["done"] = sorted(done)
            break
        for it in items:
            if not isinstance(it, dict):
                continue
            name = (it.get("name") or "").strip()
            if not name:
                continue
            sid = str(it.get("school_id") or "")
            gcode = digits(it.get("sg_name"))
            gname = (it.get("sg_name") or "").strip()
            batch = (it.get("local_batch_name") or "").strip()
            min_v = to_int(it.get("min"))
            sec = to_int(it.get("min_section"))
            subj = (it.get("sg_info") or "").strip()
            is_special = (uri.endswith("score/special"))

            if is_special:
                spname = (it.get("spname") or it.get("sp_name") or "").strip()
                if not spname:
                    continue
                k1 = (name, gcode, spname, min_v, batch)
                k2 = (name, spname, min_v, batch)
                if k1 in mt_dk or k2 in mt_dk:
                    continue
                meta = sdb.get(name, {}) or {}
                rec = {
                    "name": name, "code": sid or str(meta.get("code", "")),
                    "group_code": gcode, "group_name": gname,
                    "major_name": spname, "major_code": str(it.get("sp_scode") or ""),
                    "min": min_v, "min_section": sec,
                    "batch": batch, "category": cat, "province": "黑龙江",
                    "ranks": str(sec) if sec is not None else "",
                    "source": "gaokao.cn", "subject_req": subj, "year": str(YEAR),
                }
                if min_v is not None:
                    rec["scores"] = {str(YEAR): min_v}
                for fld, key in (("f985", "f985"), ("f211", "f211"), ("dual_class", "dual_class"),
                                ("nature_name", "nature"), ("city", "city"), ("city_name", "city_name"),
                                ("level", "level")):
                    if key in meta and meta[key] not in (None, ""):
                        rec[fld] = meta[key]
                mt_prov.append(rec)
                mt_dk.add(k1); mt_dk.add(k2)
                added_mt += 1
            else:
                k1 = (name, gcode, batch)
                k2 = (name, min_v, sec, batch)
                if k1 in tg_dk or k2 in tg_dk:
                    continue
                rec = {
                    "name": name, "code": sid,
                    "group_code": gcode, "group_name": gname,
                    "min": min_v, "min_section": sec,
                    "batch": batch, "category": cat, "province": "黑龙江",
                    "ranks": str(sec) if sec is not None else "",
                    "source": "gaokao.cn", "subject": subj, "year": str(YEAR),
                }
                tg_prov.append(rec)
                tg_dk.add(k1); tg_dk.add(k2)
                added_tg += 1

        done.add(page)
        st["done"] = sorted(done)
        pages_done += 1
        if page == 1 or page % 25 == 0:
            log(f"  {cat} {uri.split('/')[-1]} 页{page}/{total_pages or '?'} +tg{added_tg}/+mt{added_mt}")
        if pages_done % 10 == 0:
            save_state(state)
        if not items or (total_pages and page >= total_pages):
            log(f"  {cat} {uri.split('/')[-1]} ✅ 完成 +tg{added_tg}/+mt{added_mt}")
            break
        page += 1
        if page % LONG_SLEEP_EVERY == 0:
            log(f"  长休 {LONG_SLEEP}s (已{page}页)")
            save_db(db)
            save_state(state)
            time.sleep(LONG_SLEEP)
        else:
            time.sleep(PAGE_SLEEP)
    return added_tg, added_mt


# ---------------------------------------------------------------------------
def census(db):
    mt = db.get("major_toudang", {}).get("黑龙江", {}).get(str(YEAR), {}) or {}
    tg = db.get("toudang_groups", {}).get("黑龙江", {}).get(str(YEAR), {}) or {}
    sdb = set(s.get("name", "") for s in (db.get("school_database", {}).get("all", []) or [])
              if isinstance(s, dict) and s.get("name"))
    def cov(node):
        s = set()
        for cat, recs in node.items():
            for r in (recs or []):
                if isinstance(r, dict) and r.get("name"):
                    s.add(r["name"])
        return s
    mt_s = cov(mt); tg_s = cov(tg)
    res = {"sdb": len(sdb), "mt_total": sum(len(v or []) for v in mt.values()),
           "mt_schools": len(mt_s), "tg_total": sum(len(v or []) for v in tg.values()),
           "tg_schools": len(tg_s),
           "mt_gap": len(sdb - mt_s), "tg_gap": len(sdb - tg_s)}
    return res


def main():
    log("== 2026 黑龙江 录取分数/位次 补全启动 (gaokao.cn eol 后端) ==")
    db = load_db()
    sdb = build_sdb_lookup(db)
    tg_dk, mt_dk = build_dedup(db)

    pre = census(db)
    log(f"[基线] 院校库 {pre['sdb']} | 专业录取分 覆盖 {pre['mt_schools']} 缺口 {pre['mt_gap']} | "
        f"院校投档线 覆盖 {pre['tg_schools']} 缺口 {pre['tg_gap']}")

    state = load_state()
    tot_tg = tot_mt = 0
    for cat in CATS:
        for uri in ("apidata/api/gk/score/province", "apidata/api/gk/score/special"):
            key = f"{cat}|{uri.split('/')[-1]}"
            a, b = crawl_cat(uri, cat, key, state, tg_dk, mt_dk, db, sdb)
            tot_tg += a; tot_mt += b
            save_state(state)

    log(f"[汇总] 新增 院校投档线 {tot_tg} 条 / 专业录取分 {tot_mt} 条")
    save_db(db)
    save_state(state)

    post = census(db)
    log(f"[补全后] 专业录取分 覆盖 {post['mt_schools']} 缺口 {post['mt_gap']} | "
        f"院校投档线 覆盖 {post['tg_schools']} 缺口 {post['tg_gap']}")
    log(f"[净增] 专业录取分 +{post['mt_schools']-pre['mt_schools']} 校 / +{post['mt_total']-pre['mt_total']} 条 | "
        f"院校投档线 +{post['tg_schools']-pre['tg_schools']} 校 / +{post['tg_total']-pre['tg_total']} 条")
    log("== 补全完成 ==")


if __name__ == "__main__":
    main()
