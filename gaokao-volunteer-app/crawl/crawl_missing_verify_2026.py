# -*- coding: utf-8 -*-
"""按全国名单，对"当前无 2026 黑龙江数据"的院校做全量复核补抓。

原理：eol score/province 支持 keyword 参数（不分科类），逐校查询 2026 黑龙江
是否有录取记录；命中且校名一致（括号归一后）的记录落盘，供后续合并入库。

特性：
  - 断点续跑：状态 crawl/missingverify2026_state.json，命中数据 crawl/missing_hits_2026.jsonl
  - 限速：每请求 0.9s；1069 退避 180/300/480/780s
用法: python crawl/crawl_missing_verify_2026.py
"""
import base64
import hashlib
import hmac
import json
import os
import re
import ssl
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MISSING_F = os.path.join(BASE, "crawl", "missing_verified_2026.json")
STATE_F = os.path.join(BASE, "crawl", "missingverify2026_state.json")
HITS_F = os.path.join(BASE, "crawl", "missing_hits_2026.jsonl")
SIGN_KEY = "D23ABC@#56"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
SLEEP = 0.9

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(hpq):
    s = re.sub(r'^/|https?:///?', '', hpq)
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def norm(s):
    return re.sub(r"\s+", "", str(s or "")).replace("（", "(").replace("）", ")")


def query(kw):
    host = "api.eol.cn/gkcx/api/"
    params = {"access_token": "", "keyword": kw, "local_province_id": 23,
              "page": 1, "platform": 2, "size": 20,
              "uri": "apidata/api/gk/score/province", "year": 2026}
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    url = f"https://{host}?{qs}&signsafe={signsafe(f'{host}?{qs}')}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/"})
    with urllib.request.urlopen(req, timeout=40, context=CTX) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    missing = json.load(open(MISSING_F, encoding="utf-8"))["no_eol"]
    st = json.load(open(STATE_F, encoding="utf-8")) if os.path.exists(STATE_F) else {}
    done = set(st.get("done", []))
    hits_schools = st.get("hits", [])
    log(f"待复核院校 {len(missing)} 所，已完成 {len(done)} 所")

    backoff = [180, 300, 480, 780]
    bi = st.get("bi", 0)
    new_hits = 0
    for i, m in enumerate(missing, 1):
        name = m["name"]
        if name in done:
            continue
        try:
            r = query(name)
        except Exception as e:
            log(f"  [{i}] {name} 网络异常 {type(e).__name__}，60s 重试")
            time.sleep(60)
            continue
        code = r.get("code")
        if code == "1069":
            w = backoff[min(bi, len(backoff) - 1)]
            bi += 1
            log(f"  [{i}] 限流，退避 {w}s")
            time.sleep(w)
            continue
        bi = 0
        d = r.get("data") or {}
        items = d.get("item") or []
        exact = [x for x in items if norm(x.get("name")) == norm(name)]
        if exact:
            with open(HITS_F, "a", encoding="utf-8") as f:
                for x in exact:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
            hits_schools.append({"name": name, "n": len(exact),
                                 "code": m.get("code"), "loc": m.get("loc"),
                                 "level": m.get("level")})
            new_hits += len(exact)
            log(f"  [{i}] ✅ 命中 {name} ({len(exact)} 条) → 已落盘")
        done.add(name)
        if i % 50 == 0:
            st = {"done": sorted(done), "hits": hits_schools, "bi": bi}
            json.dump(st, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False)
            log(f"  进度 {i}/{len(missing)}，累计命中院校 {len(hits_schools)} 所 / {new_hits} 条")
        time.sleep(SLEEP)

    st = {"done": sorted(done), "hits": hits_schools, "bi": bi, "finished": True}
    json.dump(st, open(STATE_F, "w", encoding="utf-8"), ensure_ascii=False)
    log(f"== 复核完成 == 命中院校 {len(hits_schools)} 所，记录 {new_hits} 条")
    for h in hits_schools[:30]:
        log(f"   {h['name']} ({h['n']} 条)")


if __name__ == "__main__":
    main()
