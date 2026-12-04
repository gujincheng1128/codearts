# -*- coding: utf-8 -*-
"""2026 吉林 院校投档线补全器 · eol 网关版（api.eol.cn/gkcx/api，免登录）。

为什么换源：zjzw 网关（api-gaokao.zjzw.cn）在累计查询后进入长时段额度封禁
（code 1010006，实测 >2h 不恢复），而按校查询需 2990 校 x 2 科类 = 5980 次请求。
eol 网关为同一数据体系的**另一个入口**，未受限，且支持「省份 x 科类」全量分页：
  物理类 numFound=3538 / 历史类 numFound=1779，size=20 -> 约 266 页即可拉全。
字段模型与 zjzw 完全一致（name/min/min_section/sg_name/sg_info/local_batch_name），
故入库映射与去重键全部复用 crawl_2026_jl_zjzw.py 的规则。

硬约束（实测）：
  1. size 白名单仅 5 / 10 / 20（size=50 返回 0 条）-> 固定 20。
  2. page 从 1 起有效、单调可分页（page=2 起为后续院校）。
  3. 限速：每页 1.2s，每 100 页长休 30s；code 1069/1010006 按退避表休眠。
产出：toudang_groups.吉林.2026.{物理类,历史类}（source=gaokao.cn）
用法: python crawl_2026_jl_eol.py
"""
import os
import re
import sys
import ssl
import time
import json
import hmac
import base64
import hashlib
import urllib.parse
import urllib.request

try:
    import orjson

    def dump_json(obj):
        return orjson.dumps(obj, option=orjson.OPT_NON_STR_KEYS)

    def load_json(path):
        return orjson.loads(open(path, "rb").read())
except Exception:
    def dump_json(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def load_json(path):
        return json.load(open(path, "r", encoding="utf-8"))


ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(ROOT, "builtin_data.json")
STATE_F = os.path.join(ROOT, "crawl", "eol2026_jl_state.json")
RAW_F = os.path.join(ROOT, "crawl", "eol2026_jl_raw.jsonl")

SIGN_KEY = "D23ABC@#56"
HOST = "api.eol.cn/gkcx/api/"
URI = "apidata/api/gk/score/province"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

PROV_ID = 22            # 吉林
YEAR = 2026
PROVINCE = "吉林"
CATS = ["物理类", "历史类"]
SIZE = 20
PAGE_SLEEP = 1.2
LONG_SLEEP_EVERY = 100
LONG_SLEEP = 30
MAX_PAGE = 400
RATE_BACKOFF = [60, 180, 300, 480, 780]


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call_page(cat, page):
    params = {"access_token": "", "local_province_id": PROV_ID, "local_type_name": cat,
              "page": page, "platform": 2, "size": SIZE, "uri": URI, "year": YEAR}
    qs = "&".join("%s=%s" % (k, urllib.parse.quote(str(v), safe=''))
                  for k, v in sorted(params.items()))
    sign = signsafe("%s?%s" % (HOST, qs))
    url = "https://%s?%s&signsafe=%s" % (HOST, qs, sign)
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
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


def save_db(db):
    t0 = time.time()
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dump_json(db))
    os.replace(tmp, DATA_FILE)
    log("保存 builtin_data.json (%.1fs, %.1fMB)" % (time.time() - t0, os.path.getsize(DATA_FILE) / 1048576))


def build_index(arr):
    """返回已存在记录的去重键集合（与 zjzw 爬虫规则一致）。"""
    dk = set()
    for r in arr:
        if not isinstance(r, dict):
            continue
        nm = (r.get("name") or "").strip()
        gc = (r.get("group_code") or "").strip()
        bt = (r.get("batch") or "").strip()
        dk.add((nm, gc, bt))
        dk.add((nm, r.get("min"), r.get("min_section"), bt))
    return dk


def main():
    state = load_state()
    rawf = open(RAW_F, "a", encoding="utf-8")

    log("== 2026 吉林 院校投档线补全（eol 网关）==")
    db = load_json(DATA_FILE)
    log("加载 builtin_data.json")
    jl = db.setdefault("toudang_groups", {}).setdefault(PROVINCE, {}).setdefault(str(YEAR), {})

    added_total = 0
    hit_schools = set()
    queries = 0

    for cat in CATS:
        bucket = jl.setdefault(cat, [])
        dk = build_index(bucket)
        base_n = len(bucket)
        cst = state.setdefault(cat, {"done_pages": []})
        done_pages = set(cst["done_pages"])
        log("[%s] 起点 %d 条 | 已完成页 %d" % (cat, base_n, len(done_pages)))

        page = 1
        added_cat = 0
        while page <= MAX_PAGE:
            if page in done_pages:
                page += 1
                continue
            rate = 0
            r = None
            for attempt in range(3):
                try:
                    r = call_page(cat, page)
                    break
                except Exception as e:
                    if attempt == 2:
                        log("  [%s p%d] 请求失败 %s" % (cat, page, type(e).__name__))
                    time.sleep(6)
            if not r:
                break
            code = str(r.get("code", ""))
            if code in ("1069", "1010006"):
                rate += 1
                wait = RATE_BACKOFF[min(rate - 1, len(RATE_BACKOFF) - 1)]
                log("  [%s p%d] 限速(%s) 退避 %ds" % (cat, page, code, wait))
                time.sleep(wait)
                continue
            if code not in ("0", "0000"):
                log("  [%s p%d] code=%s %s — 停止该科类" % (cat, page, code, r.get("message")))
                break
            d = r.get("data") or {}
            items = d.get("item") or [] if isinstance(d, dict) else []
            num_found = to_int(d.get("numFound", 0)) or 0
            queries += 1
            if not items:
                log("[%s] 第 %d 页空，本类完成（numFound=%d）" % (cat, page, num_found))
                break

            for it in items:
                if not isinstance(it, dict):
                    continue
                name = (it.get("name") or "").strip()
                if not name:
                    continue
                c2 = (it.get("local_type_name") or cat).strip()
                if c2 not in ("物理类", "历史类"):
                    c2 = "物理类" if "物理" in c2 else ("历史类" if "历史" in c2 else cat)
                gname = (it.get("sg_name") or "").strip()
                gcode = digits(gname)
                batch = (it.get("local_batch_name") or "").strip()
                min_v = to_int(it.get("min"))
                sec = to_int(it.get("min_section"))
                k1 = (name, gcode, batch)
                k2 = (name, min_v, sec, batch)
                rawf.write(json.dumps(it, ensure_ascii=False) + "\n")
                if k1 in dk or k2 in dk:
                    continue
                rec = {
                    "name": name, "code": str(it.get("school_id") or ""),
                    "group_code": gcode, "group_name": gname,
                    "min": min_v, "min_section": sec,
                    "batch": batch, "category": c2, "province": PROVINCE,
                    "ranks": str(sec) if sec is not None else "",
                    "source": "gaokao.cn", "subject": (it.get("sg_info") or "").strip(),
                    "year": str(YEAR),
                }
                if c2 != cat:
                    jl.setdefault(c2, []).append(rec)
                else:
                    bucket.append(rec)
                dk.add(k1)
                dk.add(k2)
                added_cat += 1
                added_total += 1
                hit_schools.add(name)

            done_pages.add(page)
            if page % 10 == 0:
                cst["done_pages"] = sorted(done_pages)
                save_state(state)
                rawf.flush()
                log("  [%s] p%d | 本类新增 %d 条 | 该类共 %d 条 (numFound=%d)"
                    % (cat, page, added_cat, len(jl.get(cat, [])), num_found))
            if page % LONG_SLEEP_EVERY == 0:
                log("  长休 %ds ..." % LONG_SLEEP)
                save_db(db)
                time.sleep(LONG_SLEEP)
            else:
                time.sleep(PAGE_SLEEP)
            page += 1

        cst["done_pages"] = sorted(done_pages)
        save_state(state)
        save_db(db)
        log("[%s] 完成 | 本类新增 %d 条 | 该类累计 %d 条" % (cat, added_cat, len(jl.get(cat, []))))

    rawf.close()
    log("[汇总] 新增 %d 条，涉及院校 %d 所" % (added_total, len(hit_schools)))
    for cat in CATS:
        arr = jl.get(cat, [])
        sc = sum(1 for r in arr if isinstance(r.get("min"), int) and r["min"] > 0)
        rk = sum(1 for r in arr if isinstance(r.get("min_section"), int) and r["min_section"] > 0)
        log("  %s: %d 条 | 有效分数 %d | 有效位次 %d" % (cat, len(arr), sc, rk))
    log("== 补全完成 ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
