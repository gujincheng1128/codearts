# -*- coding: utf-8 -*-
"""2026 黑龙江 院校投档线 —— 定向补齐 zjzw「每校每科类 10 条上限」截断的部分。

背景与根因（2026-09-16 实测）
------------------------------
zjzw 私有源 `api-gaokao.zjzw.cn/.../v1/school/province_score` 服务端硬限制：
  - size 白名单仅 5/10（15/20/30/50/100 一律 code=0 + numFound=0 静默返空）
  - page 仅 1 有效（page>=2 返回 1010800）
  => 每校每科类最多取 10 条。v3.13.53 那轮 48 次查询被截断、漏 552 条。
  - 绕法全灭（实测）：sort/order/offset/start/local_batch_name 全被服务端忽略
    （numFound 与 mins 完全一致）；uri 变体 v2/province/score/... 全部 1010007。

本轮解法
--------
改用 eol 公开源 `api.eol.cn/gkcx/api/` + `apidata/api/gk/score/province`：
  - 支持 school_id 过滤（哈师大 numFound=93，与 zjzw 声明一致）
  - 支持正常分页（size=20，page 1/2/3 各 20 条无重复）
  => 可完整取回被 zjzw 截断的第 11~N 条。

请求数优化（关键）
------------------
按校查 1426 所 = 2852 次请求 → 实测 67 秒即触发限速退避，不可行。
改按省全量分页：4416(物理)+2167(历史) = 6583 条 ≈ 330 页，请求数降 88%，
且按省拉全后按校分组计数 == 每校 numFound，定位与补全一次完成。

流程
----
1. 按省分页拉全 eol 2026 黑龙江投档线（物理类/历史类）
2. 按 (院校, 科类) 分组计数 = 该组合源侧条数；>10 者即 zjzw 截断组合
3. 与库里 toudang_groups.黑龙江.2026 去重后并入
4. 输出「截断院校清单」+「源侧 vs 库里」对比 + 量化通报

用法: python crawl_2026_hlj_trunc_fix.py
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
STATE_F = os.path.join(ROOT, "crawl", "truncfix2026_prov_state.json")
TRUNC_F = os.path.join(ROOT, "crawl", "truncfix2026_list.json")

SIGN_KEY = "D23ABC@#56"
HOST = "api.eol.cn/gkcx/api/"
URI = "apidata/api/gk/score/province"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
REF = "https://www.gaokao.cn/"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

PROV_ID = 23          # 黑龙江
YEAR = 2026
CATS = ("物理类", "历史类")
SIZE = 20
MAX_PAGE = 400        # 安全上限（实际 221 页）
SLEEP = 1.0
SAVE_EVERY = 60
RATE_BACKOFF = [60, 120, 240, 420]

STAT = {"queries": 0, "fetched": 0, "added": 0, "rate": 0}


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


def query_page(cat, page):
    """返回 (numFound, items)。限速抛 RuntimeError。"""
    p = {
        "access_token": "", "local_province_id": PROV_ID, "local_type_name": cat,
        "page": page, "platform": 2, "size": SIZE, "uri": URI, "year": YEAR,
    }
    r = call(p)
    code = str(r.get("code"))
    if code in ("1069", "1064", "429"):
        raise RuntimeError(f"RATE_LIMIT_{code}")
    d = r.get("data") or {}
    if not isinstance(d, dict):
        return 0, []
    return int(d.get("numFound") or 0), (d.get("item") or [])


def query_page_retry(cat, page):
    for attempt in range(4):
        try:
            return query_page(cat, page)
        except RuntimeError as e:
            if "RATE_LIMIT" in str(e):
                d = RATE_BACKOFF[min(STAT["rate"], len(RATE_BACKOFF) - 1)]
                STAT["rate"] += 1
                log(f"    限速退避 {d}s（第{STAT['rate']}次）page={page}")
                time.sleep(d)
                continue
            raise
        except Exception as e:
            if attempt >= 3:
                return 0, []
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


def load_state():
    if os.path.exists(STATE_F):
        try:
            return json.load(open(STATE_F, "r", encoding="utf-8"))
        except Exception:
            pass
    return {"done": {}}


def save_state(st):
    os.makedirs(os.path.dirname(STATE_F), exist_ok=True)
    tmp = STATE_F + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, STATE_F)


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
    log("== 2026 黑龙江 投档线定向补全启动（eol 按省全量分页）==")
    with open(DATA_F, "rb") as f:
        raw = f.read()
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    db = loads(raw)
    log(f"加载 builtin_data.json ({time.time()-t0:.1f}s)")

    tg_root = (db.setdefault("toudang_groups", {})
                 .setdefault("黑龙江", {})
                 .setdefault(str(YEAR), {}))

    def dedup_keys(node):
        dk = set()
        for cat, recs in node.items():
            for r in (recs or []):
                if not isinstance(r, dict):
                    continue
                dk.add((str(r.get("name", "")), str(r.get("group_code", "")), str(r.get("batch", ""))))
                dk.add((str(r.get("name", "")), str(r.get("min")), str(r.get("min_section")), str(r.get("batch", ""))))
        return dk

    tg_dk = dedup_keys(tg_root)
    pre_total = sum(len(tg_root.get(c, []) or []) for c in tg_root.keys())
    pre_schools = len({str(r.get("name")) for c in tg_root.keys()
                       for r in (tg_root.get(c, []) or []) if isinstance(r, dict) and r.get("name")})
    # 库里按 (校,科类) 计数
    db_cnt = collections.Counter()
    for cat, recs in tg_root.items():
        for r in (recs or []):
            if isinstance(r, dict) and r.get("name"):
                db_cnt[(str(r["name"]).strip(), cat)] += 1
    log(f"[基线] 院校投档线 {pre_total} 条 / 覆盖 {pre_schools} 所")

    st = load_state()
    done_pages = st.get("done", {})      # {cat: [pages...]}
    added = 0
    eol_cnt = collections.Counter()      # 源侧按 (校,科类) 计数
    eol_items_by_key = collections.defaultdict(list)

    for cat in CATS:
        done = set(done_pages.get(cat, []))
        log(f"--- {cat} 开始分页拉取 ---")
        page = 1
        nf_total = 0
        while page <= MAX_PAGE:
            if page in done:
                page += 1
                continue
            nf, items = query_page_retry(cat, page)
            STAT["queries"] += 1
            if page == 1:
                nf_total = nf
                pages = min((nf + SIZE - 1) // SIZE, MAX_PAGE)
                log(f"  {cat}: numFound={nf} 总页≈{pages}")
            if not items:
                break
            for it in items:
                name = (it.get("name") or "").strip()
                if not name:
                    continue
                eol_cnt[(name, cat)] += 1
                eol_items_by_key[(name, cat)].append(it)
            STAT["fetched"] += len(items)
            done.add(page)
            if page % SAVE_EVERY == 0:
                st["done"] = {k: sorted(v) for k, v in done_pages.items()}
                done_pages[cat] = done
                st["done"] = {k: sorted(v) for k, v in done_pages.items()}
                save_state(st)
                log(f"  {cat}: 已拉 {page}/{pages} 页 | 累计取回 {STAT['fetched']} 条")
            if page >= pages:
                break
            page += 1
            time.sleep(SLEEP)
        done_pages[cat] = done
        st["done"] = {k: sorted(v) for k, v in done_pages.items()}
        save_state(st)
        log(f"  {cat}: 完成，累计取回 {STAT['fetched']} 条")

    # 合并入库
    log("--- 与库里去重合并 ---")
    for (name, cat), items in eol_items_by_key.items():
        bucket = tg_root.setdefault(cat, [])
        for it in items:
            gcode = digits(it.get("sg_name"))
            gname = (it.get("sg_name") or "").strip()
            batch = (it.get("local_batch_name") or "").strip()
            min_v = to_int(it.get("min"))
            sec = to_int(it.get("min_section"))
            subj = (it.get("sg_info") or "").strip()
            k1 = (name, gcode, batch)
            k2 = (name, str(min_v), str(sec), batch)
            if k1 in tg_dk or k2 in tg_dk:
                continue
            rec = {
                "name": name, "code": str(it.get("school_id") or ""),
                "group_code": gcode, "group_name": gname,
                "min": min_v, "min_section": sec,
                "batch": batch, "category": cat, "province": "黑龙江",
                "ranks": str(sec) if sec is not None else "",
                "source": "gaokao.cn", "subject": subj, "year": str(YEAR),
            }
            bucket.append(rec)
            tg_dk.add(k1); tg_dk.add(k2)
            added += 1
    save_db(db)

    # 截断清单：源侧条数 > 10（zjzw 上限）的组合
    trunc = []
    for (name, cat), n in eol_cnt.items():
        if n > 10:
            trunc.append({
                "name": name, "category": cat,
                "source_numFound": n,
                "zjzw_got": 10,
                "missing_by_zjzw": n - 10,
                "in_db_now": db_cnt.get((name, cat), 0),
            })
    trunc.sort(key=lambda x: -x["source_numFound"])
    os.makedirs(os.path.dirname(TRUNC_F), exist_ok=True)
    json.dump(trunc, open(TRUNC_F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    post_total = sum(len(tg_root.get(c, []) or []) for c in tg_root.keys())
    post_schools = len({str(r.get("name")) for c in tg_root.keys()
                        for r in (tg_root.get(c, []) or []) if isinstance(r, dict) and r.get("name")})

    log(f"[汇总] 新增院校投档线 {added} 条")
    log(f"[补全后] 院校投档线 {post_total} 条 / 覆盖 {post_schools} 所 "
        f"（+{post_total-pre_total} 条 / +{post_schools-pre_schools} 所）")
    log(f"[源侧体检] 查询 {STAT['queries']} 次 | 取回 {STAT['fetched']} 条 | "
        f"源侧覆盖 (校,科类) 组合 {len(eol_cnt)} 个")
    log(f"[截断组合] 源侧条数>10 的 (校,科类) 组合 {len(trunc)} 个，"
        f"zjzw 理论遗漏 {sum(t['missing_by_zjzw'] for t in trunc)} 条")
    log("== 截断最严重 TOP20（本轮已用 eol 全量取回）==")
    for t in trunc[:20]:
        log(f"  {t['name']} [{t['category']}] 源侧={t['source_numFound']:3d} "
            f"zjzw仅得10 漏{t['missing_by_zjzw']:3d} | 库里现有={t['in_db_now']:3d}")
    log(f"  完整清单: {TRUNC_F}")
    log("== 补全完成 ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
