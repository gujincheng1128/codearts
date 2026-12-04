# -*- coding: utf-8 -*-
"""2026 黑龙江 专业级录取分/位次 抓取器（eol score/special，带 signsafe 签名）。

特性：
  - 断点续跑：状态存 crawl/scorespecial2026_state.json，原始数据追加写 jsonl
  - 限速退避：code=1069 按 180/300/480/780/1260s 退避
  - size 只能用 5/10/20（25+ 归零），固定 20
  - 每页 1.2s，每 100 页长休 30s
  - 总量 2319 条（物理 1677 + 历史 642），<4000 无需批次切分
用法: python crawl/crawl_scorespecial_2026.py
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
STATE_F = os.path.join(BASE, "crawl", "scorespecial2026_state.json")
RAW_F = os.path.join(BASE, "crawl", "scorespecial2026_raw.jsonl")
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


def call_page(cat, page):
    host = "api.eol.cn/gkcx/api/"
    params = {"access_token": "", "local_province_id": 23,
              "local_type_name": cat, "page": page, "platform": 2,
              "size": SIZE, "uri": "apidata/api/gk/score/special",
              "year": 2026}
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    sign = signsafe(f"{host}?{qs}")
    url = f"https://{host}?{qs}&signsafe={sign}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
        return json.loads(r.read().decode("utf-8"))


def load_state():
    if os.path.exists(STATE_F):
        with open(STATE_F, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(st):
    with open(STATE_F, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def crawl_cat(cat, st):
    key = cat
    done_pages = st.get(key, {}).get("done_pages", [])
    done_set = set(done_pages)
    numfound = st.get(key, {}).get("numfound")
    total_saved = st.get(key, {}).get("saved", 0)
    backoff_idx = st.get(key, {}).get("backoff_idx", 0)
    page = 1
    pages_ok = 0
    log(f"[{cat}] 断点: 已完成页 {len(done_set)} 已存 {total_saved} 条")
    while True:
        if page in done_set:
            page += 1
            if page > 400:
                break
            continue
        try:
            r = call_page(cat, page)
        except Exception as e:
            log(f"[{cat}] p{page} 网络异常 {e}，60s 重试")
            time.sleep(60)
            continue
        code = r.get("code")
        if code == "0000":
            d = r.get("data") or {}
            items = d.get("item") or []
            nf = d.get("numFound")
            if nf is not None:
                numfound = nf
            if not items:
                log(f"[{cat}] p{page} 空页，视为抓完 (numFound={numfound})")
                st[key] = {"done_pages": sorted(done_set), "numfound": numfound,
                           "saved": total_saved, "finished": True}
                save_state(st)
                return
            with open(RAW_F, "a", encoding="utf-8") as f:
                for it in items:
                    it.setdefault("local_type_name", cat)
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
            total_saved += len(items)
            done_set.add(page)
            st[key] = {"done_pages": sorted(done_set), "numfound": numfound,
                       "saved": total_saved, "backoff_idx": backoff_idx}
            save_state(st)
            pages_ok += 1
            expect = None
            if numfound:
                expect = (int(numfound) + SIZE - 1) // SIZE
            log(f"[{cat}] p{page} OK +{len(items)} 累计{total_saved}"
                f"{f'/{numfound}' if numfound else ''}")
            if expect and len(done_set) >= expect:
                log(f"[{cat}] 已达期望页数 {expect}，抓取完成")
                st[key] = {"done_pages": sorted(done_set), "numfound": numfound,
                           "saved": total_saved, "finished": True}
                save_state(st)
                return
            page += 1
            if pages_ok % LONG_SLEEP_EVERY == 0:
                log(f"[{cat}] 长休 30s ...")
                time.sleep(30)
            else:
                time.sleep(PAGE_SLEEP)
        elif code == "1069":
            waits = [180, 300, 480, 780, 1260]
            w = waits[min(backoff_idx, len(waits) - 1)]
            backoff_idx += 1
            log(f"[{cat}] p{page} 限流 1069，退避 {w}s")
            st[key] = {"done_pages": sorted(done_set), "numfound": numfound,
                       "saved": total_saved, "backoff_idx": backoff_idx}
            save_state(st)
            time.sleep(w)
        else:
            log(f"[{cat}] p{page} 异常 code={code} msg={r.get('message')}，90s 重试")
            time.sleep(90)


def main():
    log("== score/special 2026 黑龙江 专业级抓取 开始 ==")
    st = load_state()
    for cat in ("物理类", "历史类"):
        if st.get(cat, {}).get("finished"):
            log(f"[{cat}] 已完成，跳过")
            continue
        crawl_cat(cat, st)
    # 汇总
    st = load_state()
    from collections import Counter
    cnt = Counter()
    if os.path.exists(RAW_F):
        with open(RAW_F, encoding="utf-8") as f:
            for line in f:
                try:
                    cnt[json.loads(line).get("local_type_name")] += 1
                except Exception:
                    pass
    log(f"== 完成 == jsonl 条数: {dict(cnt)}")
    for cat in ("物理类", "历史类"):
        log(f"  {cat}: state={st.get(cat)}")


if __name__ == "__main__":
    main()
