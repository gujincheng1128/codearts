# -*- coding: utf-8 -*-
"""2026 黑龙江 投档线 —— eol 按 school_id 精准补齐 zjzw 10 条截断缺口。

为什么不用「按省全量分页」（v3.13.54 实测证伪）
--------------------------------------------
eol `apidata/api/gk/score/province` 按省全量分页（local_province_id + local_type_name）
**只返回本科批**：实测物理类 221 页 / 4416 条，批次 100% 是「本科批」，零专科；
黑龙江职业学院/佳木斯职业学院命中 0 条。而库里本科批早已齐全 → 新增 0 条，白跑 6 分钟。
=> 按省全量**拿不到专科院校**，而 zjzw 被截断的恰恰多是职业/专科院校。

正解：按 school_id 精准查
------------------------
eol 带 `school_id` 过滤时**不受批次限制**，且 numFound 与 zjzw 声明完全一致：
  黑龙江职业学院(421) 物理 88 / 历史 33；佳木斯职业学院(422) 29 / 16；
  吉林职业技术学院(122) 25 / 7；延边职业技术学院(129) 13 / 6 —— 均可分页取满。

输入
----
`crawl/zjzw_numfound_2026.json`（由 `_locate_trunc_zjzw.py` 产出）的 `truncated` 数组，
即 zjzw 侧 `numFound>10` 的 (校, 科类) 组合 —— 这些就是被 10 条硬顶截断的靶心。
脚本会再与库里条数比对，**只补真有缺口的**。

特性
----
- 逐校落盘 `crawl/eolschool_{cat}.jsonl` + state 断点续跑
- eol 限流码 1069 → 长退避（60/120/240/360/600s）自动等窗口恢复
- 入库 `source='eol_gkcx_2026'`，双键去重（group_code 键 + min/section 键）

用法: python crawl_2026_hlj_eol_schoolfill.py [--limit N]
"""
import hashlib, hmac, base64, json, os, re, ssl, sys, time, urllib.parse, urllib.request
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
NF_F = os.path.join(CRAWL_D, "zjzw_numfound_2026.json")
NF_STATE = os.path.join(CRAWL_D, "zjzw_numfound_state.json")
STATE_F = os.path.join(CRAWL_D, "eolschool_state.json")
REPORT_F = os.path.join(CRAWL_D, "eolschool_report.json")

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
SLEEP = 0.5
RATE_BACKOFF = [60, 120, 240, 360, 600, 900]
RATE_CODES = ("1069", "1064", "429", "1057")

STAT = {"queries": 0, "fetched": 0, "rate": 0, "err": 0, "schools": 0}


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(qs: str) -> str:
    msg = re.sub(r'^/|https?:///?', '', f"{HOST}?{qs}")
    o = hmac.new(SIGN_KEY.encode(), msg.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


class RateLimit(Exception):
    pass


def call(params):
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in sorted(params.items()))
    url = f"https://{HOST}?{qs}&signsafe={signsafe(qs)}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": REF,
        "Accept": "application/json, text/plain, */*"})
    try:
        with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if e.code in (429, 503, 502):
            raise RateLimit(f"HTTP_{e.code}")
        raise


def probe():
    """探测 eol 当前是否可用（返回 True/False）。"""
    p = {"access_token": "", "local_province_id": PROV_ID, "local_type_name": "物理类",
         "page": 1, "platform": 2, "size": 5, "uri": URI, "year": YEAR, "school_id": 421}
    try:
        r = call(p)
        return str(r.get("code")) not in RATE_CODES
    except RateLimit:
        return False
    except Exception:
        return False


def query_school(sid, cat, page):
    p = {"access_token": "", "local_province_id": PROV_ID, "local_type_name": cat,
         "page": page, "platform": 2, "size": SIZE, "uri": URI,
         "year": YEAR, "school_id": int(sid)}
    r = call(p)
    code = str(r.get("code"))
    if code in RATE_CODES:
        raise RateLimit(f"CODE_{code}")
    d = r.get("data")
    if not isinstance(d, dict):
        return 0, []
    return int(d.get("numFound") or 0), (d.get("item") or [])


def query_school_retry(sid, cat, page):
    for _ in range(8):
        try:
            return query_school(sid, cat, page)
        except RateLimit as e:
            d = RATE_BACKOFF[min(STAT["rate"], len(RATE_BACKOFF) - 1)]
            STAT["rate"] += 1
            log(f"    eol 限流退避 {d}s（第{STAT['rate']}次）{cat} sid={sid} p={page} {e}")
            time.sleep(d)
        except Exception as e:
            STAT["err"] += 1
            time.sleep(3)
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


def items_file(cat):
    return os.path.join(CRAWL_D, f"eolschool_{cat}.jsonl")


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


def load_state():
    for f in (STATE_F,):
        if os.path.exists(f):
            try:
                return json.load(open(f, "r", encoding="utf-8"))
            except Exception:
                pass
    return {"done": []}


def save_state(st):
    tmp = STATE_F + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATE_F)


def save_db(db):
    t = time.time()
    tmp = DATA_F + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dumps(db))
    os.replace(tmp, DATA_F)
    log(f"  保存 builtin_data.json ({time.time()-t:.1f}s, {os.path.getsize(DATA_F)/1024/1024:.1f}MB)")


RG_F = os.path.join(CRAWL_D, "real_gap_report.json")


def load_trunc_targets():
    """取「有真实缺口」的 (校, 科类) 组合。

    **优先读 `real_gap_report.json`（`_verify_gap_zjzw.py` 校正产出）** —— 它用 zjzw
    返回的**真实校名**对照库里条数，已排除 `gaokao_school_id` 一ID多校冲突导致的
    假缺口（59 个 ID 受影响；曾据此虚报 168 条缺口，实际仅 1 条）。
    仅当该校正报告缺失时才回退到 locate 原始产出。
    """
    if os.path.exists(RG_F):
        try:
            d = json.load(open(RG_F, "r", encoding="utf-8"))
            out = [{"school_id": x["school_id"], "name": x["real_name"],
                    "category": x["category"], "numFound": x["src_numFound"]}
                   for x in d if int(x.get("gap") or 0) > 0]
            if out:
                log(f"[靶心来源] real_gap_report.json（校正后）-> {len(out)} 个真缺口组合")
                return out
        except Exception as e:
            log(f"[警告] 读 real_gap_report.json 失败: {e}")

    src = None
    if os.path.exists(NF_F):
        d = json.load(open(NF_F, "r", encoding="utf-8"))
        src = d.get("truncated") or []
    if not src and os.path.exists(NF_STATE):
        d = json.load(open(NF_STATE, "r", encoding="utf-8"))
        src = [x for x in (d.get("recs") or []) if x.get("numFound", 0) > 10]
    log(f"[靶心来源] locate 原始产出（未校正，可能有 ID 冲突假缺口）-> {len(src or [])} 个")
    return src or []


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    t0 = time.time()
    log("== 2026 黑龙江 投档线 eol 按 school_id 精准补齐 启动 ==")
    with open(DATA_F, "rb") as f:
        raw = f.read()
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    db = loads(raw)

    # school_id -> name / name -> school_id
    id2name, name2id = {}, {}
    for v in db.get("school_database", {}).get("all", []) or []:
        if not isinstance(v, dict):
            continue
        sid = v.get("gaokao_school_id")
        nm = str(v.get("name") or "").strip()
        if sid and nm:
            id2name[str(sid)] = nm
            name2id.setdefault(nm, str(sid))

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
            # 严格去重键：精确到「组 + 批次 + 分数 + 位次」。
            # 【坑】曾用双键 (name,gcode,batch) + (name,min,sec,batch)：
            #   前者无法区分**同组的多条记录**（一个专业组可有多条不同选科要求的投档线）；
            #   后者不含组号，会把「组005 的 426/53560」与「组006 的 426/53560」误判为重复。
            #   实测哈医大物理类因此漏补 1 条（eol 15 条 vs 库 14 条，去重后误报 0 新增）。
            db_keys.add((nm, str(r.get("group_code", "")), str(r.get("batch", "")),
                         str(r.get("min")), str(r.get("min_section"))))
    pre_total = sum(len(tg_root.get(c, []) or []) for c in tg_root.keys())
    log(f"[基线] 投档线 {pre_total} 条 | 物理 {len(tg_root.get('物理类', []) or [])} / "
        f"历史 {len(tg_root.get('历史类', []) or [])}")

    targets = load_trunc_targets()
    log(f"[靶心] locate 标记 numFound>10 的组合 {len(targets)} 个")

    # 只保留真有缺口的
    work = []
    for t in targets:
        nm, cat = str(t["name"]).strip(), t["category"]
        sid = name2id.get(nm) or (str(t["school_id"]) if t.get("school_id") else None)
        if not sid:
            continue
        have = db_cnt.get((nm, cat), 0)
        if int(t.get("numFound") or 0) <= have:
            continue
        work.append({"sid": str(sid), "name": nm, "cat": cat,
                     "src": int(t["numFound"]), "have": have, "gap": int(t["numFound"]) - have})
    work.sort(key=lambda x: -x["gap"])
    log(f"[待补] 真有缺口组合 {len(work)} 个，合计缺 {sum(w['gap'] for w in work)} 条")
    for w in work[:15]:
        log(f"    {w['name'][:24]:<26} [{w['cat']}] 源={w['src']:3d} 库={w['have']:3d} 缺={w['gap']:3d}")
    if limit:
        work = work[:limit]
        log(f"[限制] 本轮只处理前 {len(work)} 个")

    if not work:
        log("无需补全，退出")
        return 0

    # eol 可用性探测
    while not probe():
        d = RATE_BACKOFF[min(STAT["rate"], len(RATE_BACKOFF) - 1)]
        STAT["rate"] += 1
        log(f"  eol 当前限流中，等待 {d}s 后重试（第{STAT['rate']}次）")
        time.sleep(d)

    st = load_state()
    done = set(st.get("done", []))

    for w in work:
        key = f"{w['sid']}|{w['cat']}"
        if key in done:
            continue
        sid, nm, cat = w["sid"], w["name"], w["cat"]
        page, n_pages, got = 1, 1, 0
        while page <= n_pages and page <= 30:
            nf, items = query_school_retry(sid, cat, page)
            STAT["queries"] += 1
            if page == 1:
                n_pages = (nf + SIZE - 1) // SIZE if nf else 0
                if not n_pages:
                    break
            if not items:
                break
            append_items(cat, items)
            got += len(items)
            STAT["fetched"] += len(items)
            if page >= n_pages:
                break
            page += 1
            time.sleep(SLEEP)
        done.add(key)
        STAT["schools"] += 1
        st["done"] = sorted(done)
        save_state(st)
        log(f"  {nm[:24]:<26} [{cat}] 源={w['src']:3d} 取回={got:3d}")

    # ---- 合并入库 ----
    log("--- 与库去重合并 ---")
    added = 0
    for cat in CATS:
        bucket = tg_root.setdefault(cat, [])
        for it in read_all_items(cat):
            nm = (it.get("name") or "").strip()
            if not nm:
                continue
            gcode = digits(it.get("sg_name"))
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

    post_total = sum(len(tg_root.get(c, []) or []) for c in tg_root.keys())
    post_schools = len({str(r.get("name")) for c in tg_root.keys()
                        for r in (tg_root.get(c, []) or []) if isinstance(r, dict) and r.get("name")})
    os.makedirs(CRAWL_D, exist_ok=True)
    json.dump({"added": added, "queries": STAT["queries"], "fetched": STAT["fetched"],
               "work": work, "pre_total": pre_total, "post_total": post_total},
              open(REPORT_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    log(f"[汇总] 新增 {added} 条")
    log(f"[补全后] {post_total} 条 / {post_schools} 所（+{post_total-pre_total} 条）")
    log(f"[体检] 学校 {STAT['schools']} 个 | 查询 {STAT['queries']} 次 | 取回 {STAT['fetched']} 条 | "
        f"限流 {STAT['rate']} 次 | 网络错 {STAT['err']} 次")
    log("== 完成 ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
