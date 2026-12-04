# -*- coding: utf-8 -*-
"""2026 吉林 院校投档线补全器（zjzw 私有后端 api-gaokao.zjzw.cn，免登录）。

改编自 crawl_2026_hlj_zjzw.py（黑龙江 2026 同源流水线，规则硬约束见其头部注释）：
  1. 免登录匿名直连；1010006=临时额度封禁（约半天自动恢复）。
  2. size 白名单仅 5/10；page 仅 1 有效 → 每校每科类最多取 10 条（服务端硬限制）。
  3. 吉林实测（2026-09-17）：local_province_id=22，2073=物理类，2074=历史类。
     吉林大学 030 组 653/1169 与官方口径一致。
产出：toudang_groups.吉林.2026.{物理类,历史类}（source=gaokao.cn）
用法: python crawl_2026_jl_zjzw.py
"""
import os
import re
import sys
import time
import json
import ssl
import hashlib
import hmac
import base64
import urllib.parse
import urllib.request

try:
    import orjson

    def dump_json(obj):
        return orjson.dumps(obj, option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SERIALIZE_NUMPY)
except Exception:
    def dump_json(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(ROOT, "builtin_data.json")
STATE_F = os.path.join(ROOT, "crawl", "zjzw2026_jl_state.json")

SIGN_KEY = "D23ABC@#56"
HOST = "api-gaokao.zjzw.cn/apidata/web"
URI = "v1/school/province_score"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

PROV_ID = "22"          # 吉林
YEAR = "2026"
PROVINCE = "吉林"
TYPE_MAP = {"2073": "物理类", "2074": "历史类"}
SIZE = 10
SLEEP = 0.4
RATE_BACKOFF = [180, 300, 480, 780, 1260]
SAVE_EVERY = 100
BATCH_LIMIT = int(os.environ.get("JL_MAX_SCHOOLS", "0") or 0)  # 每次运行最多处理的学校数；0=不限


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(params: dict) -> str:
    s = "&".join(f"{k}={params[k]}" for k in sorted(params.keys()))
    msg = re.sub(r'^/|https?:///?', '', f"{HOST}?{s}")
    o = hmac.new(SIGN_KEY.encode(), msg.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def query_school(school_id, type_id, page=1):
    params = {
        "autosign": "", "local_province_id": PROV_ID, "local_type_id": str(type_id),
        "page": page, "platform": "2", "school_id": str(school_id), "size": SIZE,
        "uri": URI, "year": YEAR, "access_token": "",
    }
    params["signsafe"] = signsafe(params)
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in sorted(params.items()))
    url = f"https://{HOST}?{qs}"
    body = json.dumps(params, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={
        "User-Agent": UA, "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/", "Origin": "https://www.gaokao.cn"}, method="POST")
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
    return re.sub(r"\D", "", s or "")


def load_state():
    if os.path.exists(STATE_F):
        try:
            return json.load(open(STATE_F, "r", encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_state(st):
    os.makedirs(os.path.dirname(STATE_F), exist_ok=True)
    tmp = STATE_F + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATE_F)


def load_db():
    t0 = time.time()
    db = orjson.loads(open(DATA_FILE, "rb").read())
    log(f"加载 builtin_data.json ({time.time()-t0:.1f}s)")
    return db


def save_db(db):
    t0 = time.time()
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dump_json(db))
    os.replace(tmp, DATA_FILE)
    log(f"保存 builtin_data.json ({time.time()-t0:.1f}s, {os.path.getsize(DATA_FILE)/1024/1024:.1f}MB)")


def build_dedup(db):
    dk = set()
    tg = db.get("toudang_groups", {}).get(PROVINCE, {}).get(YEAR, {}) or {}
    for cat, recs in tg.items():
        for r in (recs or []):
            if not isinstance(r, dict):
                continue
            dk.add((r.get("name", ""), r.get("group_code", ""), r.get("batch", "")))
            dk.add((r.get("name", ""), r.get("min"), r.get("min_section"), r.get("batch", "")))
    return dk


def get_schools(db):
    out = []
    seen_ids = set()
    for s in (db.get("school_database", {}).get("all", []) or []):
        if not isinstance(s, dict):
            continue
        sid = s.get("gaokao_school_id")
        nm = s.get("name")
        if not sid or not nm:
            continue
        sid = str(sid)
        if sid in seen_ids:
            continue
        seen_ids.add(sid)
        out.append((sid, str(nm).strip()))
    return out


def census(db):
    tg = db.get("toudang_groups", {}).get(PROVINCE, {}).get(YEAR, {}) or {}
    sdb_rows = [s for s in (db.get("school_database", {}).get("all", []) or [])
                if isinstance(s, dict) and s.get("name")]
    sdb_all = set(s.get("name", "") for s in sdb_rows)
    cov = set()
    total = 0
    for cat, recs in tg.items():
        for r in (recs or []):
            if isinstance(r, dict) and r.get("name"):
                cov.add(r["name"])
        total += len(recs or [])
    return {"tg_total": total, "tg_schools": len(cov), "sdb": len(sdb_all),
            "tg_gap": len(sdb_all - cov)}


def main():
    log("== 2026 吉林 院校投档线补全启动（zjzw 私有源，免登录）==")
    db = load_db()
    dk = build_dedup(db)
    schools = get_schools(db)
    pre = census(db)
    log(f"[基线] 院校库 {pre['sdb']} | 2026 投档线 覆盖 {pre['tg_schools']} 所 缺口 {pre['tg_gap']} | 记录 {pre['tg_total']} 条")

    state = load_state()
    done = set(state.get("done_schools", []))
    if done:
        log(f"发现断点：已完成 {len(done)} 所，续跑")
    added_total = 0
    hit_schools = set()
    rate = 0
    stat = {"queries": 0, "numfound": 0, "got": 0, "truncated": 0, "empty": 0}
    tg_root = (db.setdefault("toudang_groups", {})
                 .setdefault(PROVINCE, {})
                 .setdefault(YEAR, {}))

    processed = 0
    for i, (sid, sname) in enumerate(schools, 1):
        if sid in done:
            continue
        if BATCH_LIMIT and processed >= BATCH_LIMIT:
            log(f"[BATCH] 达到本次批量上限 {BATCH_LIMIT} 所，退出（exit 3，余量下次续跑）")
            state["done_schools"] = sorted(done)
            save_state(state)
            save_db(db)
            return 3
        processed += 1
        for tid, default_cat in TYPE_MAP.items():
            r = None
            for attempt in range(3):
                try:
                    r = query_school(sid, tid)
                    break
                except Exception as e:
                    if attempt == 2:
                        log(f"  [{sname}] {default_cat} 请求失败 {type(e).__name__}: {str(e)[:50]}")
                        break
                    time.sleep(8)
            if not r:
                continue
            code = str(r.get("code", ""))
            if code == "1069":
                rate += 1
                wait = RATE_BACKOFF[min(rate - 1, len(RATE_BACKOFF) - 1)]
                log(f"  限速(1069) 第{rate}次 退避{wait}s")
                time.sleep(wait)
                continue
            if code == "1010006":
                # 临时额度封禁：立即熔断退出（不等全校循环烧配额），断点保留待续跑
                log(f"  [BAN] 1010006 额度封禁 @ {sname} — 熔断退出，断点已保留（state {len(done)} 所），稍后续跑")
                state["done_schools"] = sorted(done)
                save_state(state)
                save_db(db)
                return 2
            if code not in ("0", "0000"):
                log(f"  [{sname}] {default_cat} code={code} 跳过")
                break
            rate = 0
            d = r.get("data") or {}
            items = d.get("item") or [] if isinstance(d, dict) else []
            nf = to_int(d.get("numFound", 0) if isinstance(d, dict) else 0) or 0
            stat["queries"] += 1
            stat["numfound"] += nf
            stat["got"] += len(items)
            if nf == 0:
                stat["empty"] += 1
            elif nf > len(items):
                stat["truncated"] += 1
            for it in items:
                if not isinstance(it, dict):
                    continue
                name = (it.get("name") or sname or "").strip()
                if not name:
                    continue
                cat = (it.get("local_type_name") or default_cat or "").strip()
                if cat not in ("物理类", "历史类"):
                    cat = "物理类" if "物理" in cat else ("历史类" if "历史" in cat else default_cat)
                gcode = digits(it.get("sg_name"))
                gname = (it.get("sg_name") or "").strip()
                batch = (it.get("local_batch_name") or "").strip()
                min_v = to_int(it.get("min"))
                sec = to_int(it.get("min_section"))
                subj = (it.get("sg_info") or "").strip()
                k1 = (name, gcode, batch)
                k2 = (name, min_v, sec, batch)
                if k1 in dk or k2 in dk:
                    continue
                rec = {
                    "name": name, "code": str(it.get("school_id") or sid),
                    "group_code": gcode, "group_name": gname,
                    "min": min_v, "min_section": sec,
                    "batch": batch, "category": cat, "province": PROVINCE,
                    "ranks": str(sec) if sec is not None else "",
                    "source": "gaokao.cn", "subject": subj, "year": YEAR,
                }
                tg_root.setdefault(cat, []).append(rec)
                dk.add(k1)
                dk.add(k2)
                added_total += 1
                hit_schools.add(name)
            time.sleep(SLEEP)

        done.add(sid)
        if i % 20 == 0:
            log(f"  进度 {i}/{len(schools)} 所 | 累计新增 {added_total} 条（命中 {len(hit_schools)} 校）")
        if i % SAVE_EVERY == 0:
            state["done_schools"] = sorted(done)
            save_state(state)
            save_db(db)

    state["done_schools"] = sorted(done)
    save_state(state)
    save_db(db)

    post = census(db)
    log(f"[汇总] 新增院校投档线 {added_total} 条，涉及院校 {len(hit_schools)} 所")
    log(f"[补全后] 覆盖 {post['tg_schools']} 所 缺口 {post['tg_gap']} | 记录 {post['tg_total']} 条")
    log(f"[净增] +{post['tg_schools']-pre['tg_schools']} 校 / +{post['tg_total']-pre['tg_total']} 条")
    log(f"[源侧体检] 查询 {stat['queries']} | numFound {stat['numfound']} | 取回 {stat['got']} | 空 {stat['empty']}")
    log(f"[截断统计] {stat['truncated']} 次查询只取到前 10 条（服务端 page>=2 返空硬限制），源侧遗漏 {max(stat['numfound']-stat['got'],0)} 条")
    log("== 补全完成 ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
