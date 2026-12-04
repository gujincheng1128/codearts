# -*- coding: utf-8 -*-
"""2026 黑龙江 投档线 —— eol 按省全量分页补全（修复 zjzw 每校 10 条截断缺口）。

根因回顾（2026-09-16 实测）
--------------------------
zjzw 源 `v1/school/province_score`：size 白名单仅 5/10，page 仅 1 有效
=> 每校每科类最多 10 条。凡源侧条数 > 10 的 (校,科类) 组合即被截断。

eol 源 `apidata/api/gk/score/province`（实测可用）
  - 支持 school_id 过滤：numFound 与 zjzw 声明一致（黑职院 88/33、佳职院 29/16…）
  - 支持正常分页：size=20，逐页无重复
  => 按省全量分页 4416(物理) + 2167(历史) ≈ 330 页即可拿全，请求数远少于按校查。

本脚本特性（相比 v1）
--------------------
1. 逐页持久化 crawl/eol2026_{cat}.jsonl —— 任何中断都不丢已抓数据
2. state 记录已完成页码 —— 断点续跑
3. 温和限流退避 [5,10,20,40,60,90]s，避免 v1 一次退避 60s 起的雪崩
4. 修 v1 中 `pages` 在 page=1 被 done 跳过后未定义的 NameError
5. 输出「源侧 vs 库里」逐 (校,科类) 缺口表

用法: python crawl_2026_hlj_eol_pagefill.py
"""
import hashlib, hmac, base64, json, os, re, ssl, time, urllib.parse, urllib.request
import collections

try:
    import orjson
    def dumps(d): return orjson.dumps(d, option=orjson.OPT_NON_STR_KEYS)
    def loads(b): return orjson.loads(b)
except ImportError:
    def dumps(d): return json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    def loads(b): return json.loads(b.decode("utf-8"))

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
DATA_F = os.path.join(ROOT, "builtin_data.json")
CRAWL_D = os.path.join(ROOT, "crawl")
STATE_F = os.path.join(CRAWL_D, "eol2026_pagefill_state.json")
REPORT_F = os.path.join(CRAWL_D, "eol2026_gap_report.json")

SIGN_KEY = "D23ABC@#56"
HOST = "api.eol.cn/gkcx/api/"
URI = "apidata/api/gk/score/province"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
REF = "https://www.gaokao.cn/"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

PROV_ID = 23
YEAR = 2026
CATS = ("物理类", "历史类")
SIZE = 20
MAX_PAGE = 400
SLEEP = 0.6
SAVE_EVERY = 20
RATE_BACKOFF = [5, 10, 20, 40, 60, 90, 120]
RATE_CODES = ("1069", "1064", "429", "1057")

STAT = {"queries": 0, "fetched": 0, "pages_done": 0, "rate": 0, "http_err": 0}


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(qs: str) -> str:
    msg = re.sub(r'^/|https?:///?', '', f"{HOST}?{qs}")
    o = hmac.new(SIGN_KEY.encode(), msg.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call(params):
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in sorted(params.items()))
    url = f"https://{HOST}?{qs}&signsafe={signsafe(qs)}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": REF,
        "Accept": "application/json, text/plain, */*"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


class RateLimit(Exception):
    pass


def query_page(cat, page):
    p = {
        "access_token": "", "local_province_id": PROV_ID, "local_type_name": cat,
        "page": page, "platform": 2, "size": SIZE, "uri": URI, "year": YEAR,
    }
    try:
        r = call(p)
    except urllib.error.HTTPError as e:
        if e.code in (429, 503, 502):
            raise RateLimit(f"HTTP_{e.code}")
        raise
    code = str(r.get("code"))
    if code in RATE_CODES:
        raise RateLimit(f"CODE_{code}")
    d = r.get("data")
    if not isinstance(d, dict):
        return 0, []
    return int(d.get("numFound") or 0), (d.get("item") or [])


def query_page_retry(cat, page):
    # eol 限流是**窗口式**（实测约 127 页/窗口，窗口约 25 分钟自恢复），所以这里
    # 不能"退避几次就放弃"（会截断抓取）——必须耐心等到窗口恢复。
    # 退避链尾部固定在 120s，既降低刺激频率又能在恢复后 2 分钟内接上。
    for attempt in range(60):
        try:
            return query_page(cat, page)
        except RateLimit as e:
            d = RATE_BACKOFF[min(STAT["rate"], len(RATE_BACKOFF) - 1)]
            STAT["rate"] += 1
            log(f"    限速退避 {d}s（第{STAT['rate']}次）{cat} page={page} {e}")
            time.sleep(d)
        except Exception as e:
            STAT["http_err"] += 1
            if attempt >= 4:
                log(f"    {cat} page={page} 放弃: {type(e).__name__}: {e}")
                return 0, []
            time.sleep(2 + attempt)
    return 0, []


def to_int(v):
    if v in (None, "", "-", "None", "null"):
        return None
    try:
        return int(str(v).replace(",", "").replace(" ", ""))
    except (ValueError, TypeError):
        return None


def digits(s):
    return re.sub(r"\D", "", s or "")


def gc_norm(v):
    """专业组号归一：'第51组' / '51' / '051' -> '051'（对齐库内双格式并存现状）。

    库内 `group_code` 存在两种写法（约 2000 条「第N组」+ 其余纯数字）；比对前不归一会
    把同一组当成两条，从而**重复入库**。
    """
    m = re.search(r"(\d{1,3})", str(v or ""))
    return m.group(1).zfill(3) if m else ""


def items_file(cat):
    return os.path.join(CRAWL_D, f"eol2026_{cat}.jsonl")


def load_state():
    if os.path.exists(STATE_F):
        try:
            return json.load(open(STATE_F, "r", encoding="utf-8"))
        except Exception:
            pass
    return {"done": {}}


def save_state(st):
    os.makedirs(CRAWL_D, exist_ok=True)
    tmp = STATE_F + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATE_F)


def append_items(cat, items):
    with open(items_file(cat), "a", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")


def read_all_items(cat):
    out = []
    fp = items_file(cat)
    if not os.path.exists(fp):
        return out
    with open(fp, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def save_db(db):
    t = time.time()
    tmp = DATA_F + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dumps(db))
    os.replace(tmp, DATA_F)
    log(f"  保存 builtin_data.json ({time.time()-t:.1f}s, "
        f"{os.path.getsize(DATA_F)/1024/1024:.1f}MB)")


def main():
    t0 = time.time()
    log("== 2026 黑龙江 投档线 eol 按省全量分页补全 启动 ==")
    with open(DATA_F, "rb") as f:
        raw = f.read()
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    db = loads(raw)
    log(f"加载 builtin_data.json ({time.time()-t0:.1f}s)")

    tg_root = (db.setdefault("toudang_groups", {})
                 .setdefault("黑龙江", {})
                 .setdefault(str(YEAR), {}))

    db_cnt = collections.Counter()
    db_keys = set()
    for cat, recs in tg_root.items():
        for r in (recs or []):
            if not isinstance(r, dict) or not r.get("name"):
                continue
            nm = str(r["name"]).strip()
            db_cnt[(nm, cat)] += 1
            # 严格去重键（含组号 + 分数 + 位次）。**不要退回双键**：
            # (name,gcode,batch) 无法区分同组多条记录；
            # (name,min,sec,batch) 不含组号，会把不同组的相同分数误判为重复。
            db_keys.add((nm, gc_norm(r.get("group_code", "")), str(r.get("batch", "")),
                         str(r.get("min")), str(r.get("min_section"))))
    pre_total = sum(len(tg_root.get(c, []) or []) for c in tg_root.keys())
    pre_schools = len({str(r.get("name")) for c in tg_root.keys()
                       for r in (tg_root.get(c, []) or []) if isinstance(r, dict) and r.get("name")})
    log(f"[基线] 院校投档线 {pre_total} 条 / 覆盖 {pre_schools} 所")
    for c in CATS:
        log(f"    {c}: {len(tg_root.get(c, []) or [])} 条")

    st = load_state()
    done_pages = st.get("done", {})

    # ---- 阶段1：分页抓全 ----
    for cat in CATS:
        done = set(done_pages.get(cat, []))
        cached = read_all_items(cat)
        log(f"--- {cat}: 已抓 {len(done)} 页 / 缓存 {len(cached)} 条，开始续抓 ---")
        n_pages = MAX_PAGE
        page = 1
        while page <= n_pages:
            if page in done:
                page += 1
                continue
            nf, items = query_page_retry(cat, page)
            STAT["queries"] += 1
            if page == 1:
                n_pages = min((nf + SIZE - 1) // SIZE, MAX_PAGE) if nf else MAX_PAGE
                log(f"  {cat}: numFound={nf} 总页≈{n_pages}")
            if not items:
                log(f"  {cat}: page={page} 空，收尾")
                break
            append_items(cat, items)
            STAT["fetched"] += len(items)
            STAT["pages_done"] += 1
            done.add(page)
            if STAT["pages_done"] % SAVE_EVERY == 0:
                done_pages[cat] = sorted(done)
                st["done"] = {k: sorted(v) for k, v in done_pages.items()}
                save_state(st)
                log(f"  {cat}: {page}/{n_pages} 页 | 累计 {STAT['fetched']} 条")
            if page >= n_pages:
                break
            page += 1
            time.sleep(SLEEP)
        done_pages[cat] = sorted(done)
        st["done"] = {k: sorted(v) for k, v in done_pages.items()}
        save_state(st)
        log(f"  {cat}: 抓取结束，缓存 {len(read_all_items(cat))} 条")

    # ---- 阶段2：合并入库 ----
    log("--- 与库去重合并 ---")
    added = 0
    eol_cnt = collections.Counter()
    for cat in CATS:
        bucket = tg_root.setdefault(cat, [])
        for it in read_all_items(cat):
            nm = (it.get("name") or "").strip()
            if not nm:
                continue
            eol_cnt[(nm, cat)] += 1
            gcode = gc_norm(it.get("sg_name"))
            batch = (it.get("local_batch_name") or "").strip()
            min_v = to_int(it.get("min"))
            sec = to_int(it.get("min_section"))
            k = (nm, gcode, batch, str(min_v), str(sec))
            if k in db_keys:
                continue
            bucket.append({
                "name": nm, "code": str(it.get("school_id") or ""),
                "group_code": gcode, "group_name": (it.get("sg_name") or "").strip(),
                "min": min_v, "min_section": sec,
                "batch": batch, "category": cat, "province": "黑龙江",
                "ranks": str(sec) if sec is not None else "",
                "source": "eol_gkcx_2026", "subject": (it.get("sg_info") or "").strip(),
                "year": str(YEAR),
            })
            db_keys.add(k)
            added += 1
    if added:
        save_db(db)
    else:
        log("  无新增，跳过写盘")

    # ---- 阶段3：缺口报告 ----
    gap = []
    for (nm, cat), n in eol_cnt.items():
        dbn = db_cnt.get((nm, cat), 0)
        if n > dbn:
            gap.append({"name": nm, "category": cat, "source": n,
                        "in_db_before": dbn, "missing": n - dbn})
    gap.sort(key=lambda x: -x["missing"])
    os.makedirs(CRAWL_D, exist_ok=True)
    json.dump(gap, open(REPORT_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    post_total = sum(len(tg_root.get(c, []) or []) for c in tg_root.keys())
    post_schools = len({str(r.get("name")) for c in tg_root.keys()
                        for r in (tg_root.get(c, []) or []) if isinstance(r, dict) and r.get("name")})

    log(f"[汇总] 本轮新增 {added} 条")
    log(f"[补全后] {post_total} 条 / {post_schools} 所（+{post_total-pre_total} 条 / +{post_schools-pre_schools} 所）")
    log(f"[源侧体检] 查询 {STAT['queries']} 次 | 取回 {STAT['fetched']} 条 | "
        f"限速 {STAT['rate']} 次 | 网络错 {STAT['http_err']} 次")
    log(f"[源侧覆盖] (校,科类) 组合 {len(eol_cnt)} 个")
    for c in CATS:
        log(f"    eol {c}: {sum(v for (n, cc), v in eol_cnt.items() if cc == c)} 条")
    log(f"[补前缺口] 源侧多于库里的组合 {len(gap)} 个，合计缺 {sum(g['missing'] for g in gap)} 条")
    log("== 缺口 TOP25 ==")
    for g in gap[:25]:
        log(f"  {g['name'][:26]:<28} [{g['category']}] 源={g['source']:3d} 库={g['in_db_before']:3d} 缺={g['missing']:3d}")
    log(f"  完整: {REPORT_F}")
    log("== 完成 ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
