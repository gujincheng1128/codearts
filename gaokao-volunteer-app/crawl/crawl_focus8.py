# -*- coding: utf-8 -*-
"""聚焦补爬 remaining_missing_web.json 中缺官网的院校（约8所）。
加强校验：Bing 候选按优先级取前5，逐条抓首页核对校名，首个命中即官网。
直接按 official_code 填空合并进 builtin_data.json（不覆盖已有），先备份。
"""
import requests, re, json, os, time, random, shutil
from urllib.parse import urlparse
from datetime import datetime

BASE = r"D:\CodeArts\gz\gaokao-volunteer-app"
BUILTIN = os.path.join(BASE, "builtin_data.json")
MISS = os.path.join(BASE, "crawl", "remaining_missing_web.json")

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119 Safari/537.36",
]
AGG = {"baidu.com","baiducontent.com","bing.com","microsoft.com","msn.com","zhihu.com","weibo.com",
       "qq.com","sina.com.cn","sohu.com","163.com","eduip.cn","gaokao.cn","gaokao.com","eol.cn",
       "chinaxy.com","moe.gov.cn","wikipedia.org","baike.baidu.com","sogou.com","hao123.com",
       "toutiao.com","douyin.com","zhihu.com","csdn.net","jobui.com","qcc.com"}
def dom_priority(d):
    if d.endswith(".edu.cn") or d.endswith(".edu"): return 0
    if d.endswith((".com.cn",".cn",".org.cn",".net.cn")): return 1
    if d.endswith(".gov.cn"): return 2
    return 3
def domain_of(u):
    try:
        h = urlparse(u).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception: return ""
def is_aggregator(d):
    if not d or d == "edu.cn": return True
    return any(d == a or d.endswith("." + a) for a in AGG)
BING_SESS = requests.Session()
BING_SESS.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Referer": "https://cn.bing.com/", "Connection": "keep-alive",
})
def search_bing(name):
    q = name + " 官网"
    try:
        r = BING_SESS.get("https://cn.bing.com/search", params={"q": q, "setlang": "zh-CN"},
                          timeout=20, allow_redirects=True)
        html = r.text
        if r.status_code != 200 or "captcha" in html.lower() or len(html) < 3000:
            time.sleep(20); return [], [], True
        links = re.findall(r'href="(https?://[^"]+)"', html)
        ext = [l for l in links if all(x not in l for x in ["bing.com","microsoft","msn.com","go.microsoft"])]
        return ext[:10], [], False
    except Exception:
        time.sleep(5); return [], [], False
def fetch(url, timeout=12):
    try:
        s = requests.Session()
        s.headers.update({"User-Agent": random.choice(UA_POOL)})
        r = s.get(url, timeout=timeout, allow_redirects=True)
        if r.status_code == 200 and r.text: return r.text
    except Exception: pass
    return None
def name_in_text(text, name):
    if not text: return False
    if name in text: return True
    core = re.sub(r"(大学|学院|学校|职业|技术|高等|专科|本科|理工|师范|医药|工业|农业|财经|政法|民族|外国语|艺术|体育|海事|石油|邮电|传媒|建筑|交通|航空|海洋|林业|铁道|公安|警察|军事)", "", name)
    return len(core) >= 4 and core in text

def main():
    miss = json.load(open(MISS, encoding="utf-8"))
    focus = {str(m["code"]): m["name"] for m in miss}
    print("聚焦补爬学校数:", len(focus))
    d = json.load(open(BUILTIN, encoding="utf-8"))
    sdb = d["school_database"]["all"]
    by_code = {str(s.get("official_code") or s.get("code")): s for s in sdb}
    applied = []
    for code, name in focus.items():
        urls, _, blocked = search_bing(name)
        if blocked:
            print("  [限流跳过]", name); continue
        cands = []
        for u in urls[:10]:
            dm = domain_of(u)
            if dm and not is_aggregator(dm) and dm not in cands:
                cands.append(dm)
        cands.sort(key=dom_priority)
        found = None
        for c in cands[:5]:
            t = fetch("https://" + c + "/") or fetch("http://" + c + "/")
            if t and name_in_text(t, name):
                found = c; break
        s = by_code.get(code)
        if found and s is not None and not s.get("website"):
            s["website"] = "https://" + found + "/"
            applied.append({"code": code, "name": name, "website": s["website"]})
            print("  [命中]", name, "->", s["website"])
        else:
            print("  [未命中]", name, "(候选:", cands[:3], ")")
        time.sleep(1.0 + random.random())
    if applied:
        ts = datetime.now().strftime("%Y-%m-%d")
        bak = BUILTIN + ".bak_focus8_%s" % ts
        if not os.path.exists(bak):
            shutil.copy2(BUILTIN, bak); print("backup ->", bak)
        json.dump(d, open(BUILTIN, "w", encoding="utf-8"), ensure_ascii=False)
        print("已写入官网数:", len(applied))
    else:
        print("无新增官网写入")
    json.dump(applied, open(os.path.join(BASE,"crawl","focus8_results.json"),"w",encoding="utf-8"),
              ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
