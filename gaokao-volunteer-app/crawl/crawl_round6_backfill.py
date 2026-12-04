# -*- coding: utf-8 -*-
"""第六轮补抓：按 local_batch_name 批次切分绕过 200 页/4000 条深分页上限。

对 物理类 + 历史类 各自按批次独立分页，去重后追加进 crawl/round6_province.jsonl。
用法: python crawl/crawl_round6_backfill.py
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
RAW_F = os.path.join(BASE, "crawl", "round6_province.jsonl")
SIGN_KEY = "D23ABC@#56"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

BATCHES = ["本科批", "本科提前批", "专科批", "专科提前批A段", "专科提前批B段",
           "艺术类本科批", "艺术类高职（专科）批", "体育类本科批", "体育类高职（专科）批",
           "本科批（艺术类）", "高职（专科）批", "普通类本科批A段", "特殊类型批",
           "国家专项计划批", "地方专项计划批", "本科一批", "本科二批"]


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call_batch(cat, batch, page):
    host = "api.eol.cn/gkcx/api/"
    params = {"access_token": "", "local_batch_name": batch,
              "local_province_id": 23, "local_type_name": cat,
              "page": page, "platform": 2, "size": 20,
              "uri": "apidata/api/gk/score/province", "year": 2026}
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    sign = signsafe(f"{host}?{qs}")
    url = f"https://{host}?{qs}&signsafe={sign}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def existing_keys():
    keys = set()
    if os.path.exists(RAW_F):
        with open(RAW_F, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                it = json.loads(line)
                keys.add((it.get("name"), it.get("local_type_name"),
                          it.get("local_batch_name"),
                          str(it.get("min")), str(it.get("min_section"))))
    return keys


def main():
    log("== 第六轮批次切分补抓 ==")
    have = existing_keys()
    log(f"现有唯一键: {len(have)}")
    total_new = 0
    for cat in ("物理类", "历史类"):
        cat_new = 0
        for batch in BATCHES:
            page, batch_new, fails = 1, 0, 0
            while page <= 200:
                try:
                    r = call_batch(cat, batch, page)
                except Exception as e:
                    fails += 1
                    if fails > 3:
                        log(f"  [{cat}/{batch}] 连续异常 {fails} 次，放弃该批次")
                        break
                    log(f"  [{cat}/{batch}] 页{page} 异常 {type(e).__name__} 等10s")
                    time.sleep(10)
                    continue
                code = r.get("code")
                if code == "1069":
                    log(f"  [{cat}/{batch}] 限速，退避 180s")
                    time.sleep(180)
                    continue
                if code != "0000":
                    # 该批次名可能不被支持(如 1064) → 计数后放弃，避免死循环
                    fails += 1
                    if fails > 3:
                        log(f"  [{cat}/{batch}] code={code!r} 连续 {fails} 次，放弃该批次")
                        break
                    log(f"  [{cat}/{batch}] 页{page} code={code!r} 等15s")
                    time.sleep(15)
                    continue
                fails = 0
                d = r.get("data") or {}
                items = d.get("item") or []
                if not items:
                    break
                fresh = []
                with open(RAW_F, "a", encoding="utf-8") as f:
                    for it in items:
                        k = (it.get("name"), it.get("local_type_name"),
                             it.get("local_batch_name"),
                             str(it.get("min")), str(it.get("min_section")))
                        if k not in have:
                            have.add(k)
                            it["_crawled_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                            f.write(json.dumps(it, ensure_ascii=False) + "\n")
                            fresh.append(it)
                batch_new += len(fresh)
                if page == 1:
                    log(f"  [{cat}/{batch}] numFound={d.get('numFound')}")
                page += 1
                time.sleep(1.0)
                if page > 60:
                    break
            if batch_new:
                log(f"  [{cat}/{batch}] 补充 {batch_new} 条")
            cat_new += batch_new
        log(f"  {cat} 合计补充 {cat_new} 条")
        total_new += cat_new
    log(f"== 补抓完成，新增 {total_new} 条 ==")
    return 0


if __name__ == "__main__":
    sys.exit(main())
