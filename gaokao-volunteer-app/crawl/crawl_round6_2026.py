# -*- coding: utf-8 -*-
"""第六轮 gaokao.cn(eol) 2026 黑龙江全量重抓（院校级 score/province + 专业级 score/special）。

目的：对账 gaokao.cn 是否新发布 2026 数据；产出全新快照供保守合并。
特性：断点续跑 / 限速退避 / size=20 / 每页 1.2s。
用法: python crawl/crawl_round6_2026.py
"""
import base64
import hashlib
import hmac
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_F = os.path.join(BASE, "crawl", "round6_2026_state.json")
OUT = {
    "province": os.path.join(BASE, "crawl", "round6_province.jsonl"),
    "special": os.path.join(BASE, "crawl", "round6_special.jsonl"),
}
SIGN_KEY = "D23ABC@#56"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
SIZE = 20
PAGE_SLEEP = 1.2
LONG_SLEEP_EVERY = 100

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call_page(uri, cat, page):
    host = "api.eol.cn/gkcx/api/"
    params = {"access_token": "", "local_province_id": 23,
              "local_type_name": cat, "page": page, "platform": 2,
              "size": SIZE, "uri": uri, "year": 2026}
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    sign = signsafe(f"{host}?{qs}")
    url = f"https://{host}?{qs}&signsafe={sign}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def load_state():
    if os.path.exists(STATE_F):
        with open(STATE_F, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(st):
    tmp = STATE_F + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE_F)


def crawl(key, uri, cat, state, out_f):
    st = state.setdefault(key, {}).setdefault(cat, {"done_pages": [], "items": 0})
    done = set(st["done_pages"])
    page, rate_limits, total_pages = 1, 0, None
    while True:
        if page in done:
            page += 1
            continue
        if total_pages and page > total_pages:
            break
        try:
            r = call_page(uri, cat, page)
        except Exception as e:
            log(f"  {key}/{cat} 页{page} 异常 {type(e).__name__}: {str(e)[:60]} 等15s")
            time.sleep(15)
            continue
        code = r.get("code")
        if code == "1069":
            rate_limits += 1
            wait = [180, 300, 480, 780, 1260][min(rate_limits - 1, 4)]
            log(f"  限速(1069) 第{rate_limits}次 退避 {wait}s")
            time.sleep(wait)
            continue
        if code != "0000":
            log(f"  {key}/{cat} 页{page} code={code!r} 等20s重试")
            time.sleep(20)
            continue
        rate_limits = 0
        d = r.get("data") or {}
        items = d.get("item") or []
        num = d.get("numFound")
        if total_pages is None and isinstance(num, int):
            total_pages = max(1, (num + SIZE - 1) // SIZE)
            log(f"  {key}/{cat}: numFound={num} 总页≈{total_pages}")
        if items:
            with open(out_f, "a", encoding="utf-8") as f:
                for it in items:
                    it["_crawled_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
            st["items"] += len(items)
        done.add(page)
        st["done_pages"] = sorted(done)
        if page == 1 or page % 25 == 0:
            log(f"  {key}/{cat} 页{page}/{total_pages or '?'} +{len(items)} 累计{st['items']}")
        save_state(state)
        if not items or (total_pages and page >= total_pages):
            log(f"  {key}/{cat} ✅ 完成 共 {st['items']} 条")
            return
        page += 1
        time.sleep(30 if page % LONG_SLEEP_EVERY == 0 else PAGE_SLEEP)


def main():
    log("== 第六轮 gaokao.cn 2026 黑龙江全量重抓启动 ==")
    state = load_state()
    jobs = [
        ("province", "apidata/api/gk/score/province"),
        ("special", "apidata/api/gk/score/special"),
    ]
    for key, uri in jobs:
        for cat in ("物理类", "历史类"):
            crawl(key, uri, cat, state, OUT[key])
    log("== 全部完成 ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
