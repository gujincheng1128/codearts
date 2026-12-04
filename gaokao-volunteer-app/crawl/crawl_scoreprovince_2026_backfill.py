# -*- coding: utf-8 -*-
"""补抓：按批次切分绕过 200 页深分页上限，补齐物理类缺口"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl_scoreprovince_2026 import call_page, log, STATE_F, RAW_F, load_state, save_state

BATCHES = ["本科批", "本科提前批", "专科批", "专科提前批A段", "专科提前批B段",
           "艺术类本科批", "艺术类高职（专科）批", "体育类本科批", "体育类高职（专科）批",
           "本科批（艺术类）", "高职（专科）批", "普通类本科批A段", "特殊类型批"]


def call_batch(cat, batch, page):
    import urllib.parse
    import hashlib, hmac, base64, re
    SIGN_KEY = "D23ABC@#56"
    host = "api.eol.cn/gkcx/api/"
    params = {"access_token": "", "local_batch_name": batch,
              "local_province_id": 23, "local_type_name": cat,
              "page": page, "platform": 2, "size": 20,
              "uri": "apidata/api/gk/score/province", "year": 2026}
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    s = re.sub(r'^/|https?:///?', '', f"{host}?{qs}")
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    sign = hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()
    import urllib.request, ssl
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    url = f"https://{host}?{qs}&signsafe={sign}"
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
    with urllib.request.urlopen(req, timeout=40, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def existing_keys():
    keys = set()
    for line in open(RAW_F, encoding="utf-8"):
        it = json.loads(line)
        keys.add((it.get("name"), it.get("local_batch_name"),
                  str(it.get("min")), str(it.get("min_section"))))
    return keys


def main():
    log("== 批次切分补抓（物理类） ==")
    have = existing_keys()
    log(f"现有唯一键: {len(have)}")
    new_items = 0
    state = load_state()
    for batch in BATCHES:
        page = 1
        batch_new = 0
        empty_streak = 0
        while page <= 200:
            try:
                r = call_batch("物理类", batch, page)
            except Exception as e:
                log(f"  [{batch}] 页{page} 异常 {type(e).__name__} 等10s重试")
                time.sleep(10)
                continue
            if r.get("code") == "1069":
                log(f"  [{batch}] 限速，退避180s")
                time.sleep(180)
                continue
            if r.get("code") != "0000":
                log(f"  [{batch}] 页{page} code={r.get('code')!r} 等15s重试")
                time.sleep(15)
                continue
            d = r.get("data") or {}
            items = d.get("item") or []
            if not items:
                break
            fresh = []
            with open(RAW_F, "a", encoding="utf-8") as f:
                for it in items:
                    k = (it.get("name"), it.get("local_batch_name"),
                         str(it.get("min")), str(it.get("min_section")))
                    if k not in have:
                        have.add(k)
                        it["_crawled_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                        f.write(json.dumps(it, ensure_ascii=False) + "\n")
                        fresh.append(it)
                batch_new += len(fresh)
            if page == 1:
                nf = d.get("numFound")
                log(f"  [{batch}] numFound={nf}")
            page += 1
            time.sleep(1.2)
            if page > 60:
                break
        new_items += batch_new
        if batch_new:
            log(f"  [{batch}] 补充 {batch_new} 条")
    log(f"== 补抓完成，新增 {new_items} 条 ==")


if __name__ == "__main__":
    main()
