# -*- coding: utf-8 -*-
"""2026 上海 院校专业组投档线补全器 · eol 网关版（api.eol.cn/gkcx/api，免登录）。

与吉林版同源不同省：
  上海 = local_province_id "31"，科类 local_type_name "综合"（上海 3+3 不分文理），
  2026 numFound=1933（本科批），2025 为 1698。

上海特有约束（实测）：
  1. 上海本科投档线 **580 分及以上不公布具体分数** -> eol 一律回 min=580 且
     min_section=2980（固定占位，非真实位次）-> 必须识别并置空，绝不入库假值。
  2. size 白名单仅 5/10/20 -> 固定 20。
  3. 专科批次总分 450（语数外），与本科 660 量纲不同 -> 本脚本只收本科批类。

产出：toudang_groups.上海.2026.综合类（source=gaokao.cn）
用法: python crawl_2026_sh_eol.py [--dry]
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
STATE_F = os.path.join(ROOT, "crawl", "eol2026_sh_state.json")
RAW_F = os.path.join(ROOT, "crawl", "eol2026_sh_raw.jsonl")

SIGN_KEY = "D23ABC@#56"
HOST = "api.eol.cn/gkcx/api/"
URI = "apidata/api/gk/score/province"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

PROV_ID = 31                 # 上海
YEAR = 2026
PROVINCE = "上海"
LOCAL_CAT = "综合"            # eol 的科类参数
CAT_KEY = "综合类"            # 入库 category（沿用库内既有口径）
SIZE = 20
PAGE_SLEEP = 1.2
LONG_SLEEP_EVERY = 60
LONG_SLEEP = 25
MAX_PAGE = 200
RATE_BACKOFF = [60, 180, 300, 480]

GE580_MIN = 580              # 580 分及以上阈值
GE580_SEC = 2980             # 源侧占位位次（非真实值）

DRY = "--dry" in sys.argv


def log(m):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), m), flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call_page(page):
    params = {"access_token": "", "local_province_id": PROV_ID, "local_type_name": LOCAL_CAT,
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
    dk = set()
    for r in arr:
        if not isinstance(r, dict):
            continue
        nm = (r.get("name") or "").strip()
        gc = (r.get("group_code") or "").strip()
        bt = (r.get("batch") or "").strip()
        dk.add((nm, gc, bt))
    return dk


def is_ge580(min_v, sec):
    """580 分及以上：源用 min=580 + min_section=2980 作占位。"""
    return min_v is not None and min_v >= GE580_MIN


def main():
    state = load_state()
    rawf = open(RAW_F, "a", encoding="utf-8")

    log("== 2026 上海 院校专业组投档线补全（eol 网关）%s ==" % ("[DRY]" if DRY else ""))
    db = load_json(DATA_FILE)
    sh = db.setdefault("toudang_groups", {}).setdefault(PROVINCE, {}).setdefault(str(YEAR), {})
    bucket = sh.setdefault(CAT_KEY, [])
    dk = build_index(bucket)
    log("起点 %d 条 | 已建索引 %d 键" % (len(bucket), len(dk)))

    cst = state.setdefault("pages", {"done": []})
    done = set(cst["done"])

    added = 0
    ge580_skipped = 0
    conflicts = []
    hit = set()
    npages = 0

    page = 1
    while page <= MAX_PAGE:
        if page in done:
            page += 1
            continue
        r, rate = None, 0
        for attempt in range(3):
            try:
                r = call_page(page)
                break
            except Exception as e:
                if attempt == 2:
                    log("  p%d 请求失败 %s" % (page, type(e).__name__))
                time.sleep(5)
        if not r:
            log("p%d 连续失败，停止" % page)
            break
        code = str(r.get("code", ""))
        if code in ("1069", "1010006"):
            rate += 1
            wait = RATE_BACKOFF[min(rate - 1, len(RATE_BACKOFF) - 1)]
            log("  p%d 限速(%s) 退避 %ds" % (page, code, wait))
            time.sleep(wait)
            continue
        if code not in ("0", "0000"):
            log("  p%d code=%s %s — 停止" % (page, code, r.get("message")))
            break
        d = r.get("data") or {}
        items = d.get("item") or []
        num_found = to_int(d.get("numFound", 0)) or 0
        npages += 1
        if not items:
            log("第 %d 页空，完成（numFound=%d）" % (page, num_found))
            break

        for it in items:
            if not isinstance(it, dict):
                continue
            name = (it.get("name") or "").strip()
            if not name:
                continue
            gname = (it.get("sg_name") or "").strip()
            gcode = digits(gname)
            batch = (it.get("local_batch_name") or "").strip() or "本科批"
            min_v = to_int(it.get("min"))
            sec = to_int(it.get("min_section"))
            rawf.write(json.dumps(it, ensure_ascii=False) + "\n")
            k1 = (name, gcode, batch)
            if k1 in dk:
                continue
            if is_ge580(min_v, sec):
                ge580_skipped += 1
                rec = {
                    "name": name, "code": str(it.get("school_id") or ""),
                    "group_code": gcode, "group_name": gname,
                    "min": None, "min_section": None,
                    "batch": batch, "category": CAT_KEY, "province": PROVINCE,
                    "ranks": "", "source": "gaokao.cn",
                    "subject": (it.get("sg_info") or "").strip(),
                    "sg_info": (it.get("sg_info") or "").strip(),
                    "sg_note": "投档线≥580（源未公布具体分）", "year": str(YEAR),
                }
            else:
                rec = {
                    "name": name, "code": str(it.get("school_id") or ""),
                    "group_code": gcode, "group_name": gname,
                    "min": min_v, "min_section": sec,
                    "batch": batch, "category": CAT_KEY, "province": PROVINCE,
                    "ranks": str(sec) if sec is not None else "",
                    "source": "gaokao.cn", "subject": (it.get("sg_info") or "").strip(),
                    "sg_info": (it.get("sg_info") or "").strip(),
                    "year": str(YEAR),
                }
            bucket.append(rec)
            dk.add(k1)
            added += 1
            hit.add(name)

        done.add(page)
        if page % 10 == 0:
            cst["done"] = sorted(done)
            save_state(state)
            rawf.flush()
            log("  p%d | 累计新增 %d 条 | 该类共 %d 条 (numFound=%d, ≥580 跳过 %d)"
                % (page, added, len(bucket), num_found, ge580_skipped))
        if page % LONG_SLEEP_EVERY == 0:
            log("  长休 %ds ..." % LONG_SLEEP)
            if not DRY:
                save_db(db)
            time.sleep(LONG_SLEEP)
        else:
            time.sleep(PAGE_SLEEP)
        page += 1

    cst["done"] = sorted(done)
    save_state(state)
    rawf.close()

    if not DRY:
        save_db(db)

    log("[汇总] 查询 %d 页 | 新增 %d 条 | 涉及院校 %d 所 | ≥580 组 %d" %
        (npages, added, len(hit), ge580_skipped))
    arr = bucket
    sc = sum(1 for r in arr if isinstance(r.get("min"), int) and r["min"] > 0)
    rk = sum(1 for r in arr if isinstance(r.get("min_section"), int) and r["min_section"] > 0)
    log("  综合类: %d 条 | 有效分数 %d | 有效位次 %d" % (len(arr), sc, rk))
    log("== 补全完成 ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
