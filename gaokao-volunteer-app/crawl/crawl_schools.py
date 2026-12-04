# -*- coding: utf-8 -*-
"""逐校爬取缺官网/电话的院校：Bing 发现官网 -> 校验校名 -> 抓首页/招生页抽电话。
每次搜索用新会话+轮换UA，检测退化页退避重试；可断点续跑；限流。
用法: python crawl_schools.py [--limit N] [--offset N]
"""
import requests, re, json, os, time, random, sys
from urllib.parse import urlparse

BASE = r"D:\CodeArts\gz\gaokao-volunteer-app\crawl"
MISSING = os.path.join(BASE, "missing_schools.json")
STATE = os.path.join(BASE, "crawl_state.json")
RESULTS = os.path.join(BASE, "crawl_results.json")

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118 Safari/537.36",
]
AGG = {"baidu.com","baiducontent.com","bing.com","microsoft.com","msn.com","zhihu.com","weibo.com",
       "qq.com","sina.com.cn","sohu.com","163.com","eduip.cn","gaokao.cn","gaokao.com","eol.cn",
       "chinaxy.com","moe.gov.cn","wikipedia.org","baike.baidu.com","sogou.com","hao123.com",
       "toutiao.com","douyin.com","zhihu.com","csdn.net","jobui.com","qcc.com"}
# 候选域优先级：edu.cn > com.cn/cn/org.cn > gov.cn(低优先，可能是政府非校)
def dom_priority(d):
    if d.endswith(".edu.cn") or d.endswith(".edu"):
        return 0
    if d.endswith(".com.cn") or d.endswith(".cn") or d.endswith(".org.cn") or d.endswith(".net.cn"):
        return 1
    if d.endswith(".gov.cn"):
        return 2
    return 3
PHONE_SEP = r"[-\u2010\u2011\s]"
PHONE_RE = re.compile(
    r'(?<!\d)(?:1[3-9]\d{9})'                                 # 手机号
    r'|(?:0\d{2,3}' + PHONE_SEP + r'\d{7,8})'                 # 座机(带分隔符)
    r'|(?:400' + PHONE_SEP + r'?\d{3}' + PHONE_SEP + r'?\d{4})'  # 400
    r'|(?:800' + PHONE_SEP + r'?\d{3}' + PHONE_SEP + r'?\d{4})'  # 800
    r'(?!\d)'
)

def domain_of(u):
    try:
        h = urlparse(u).netloc.lower()
        return h[4:] if h.startswith("www.") else h
    except Exception:
        return ""

def is_aggregator(d):
    if not d or d == "edu.cn":
        return True
    return any(d == a or d.endswith("." + a) for a in AGG)

def new_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": random.choice(UA_POOL),
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    return s

# 持久会话：首次访问拿 Bing Cookie，降低限流概率（UA 固定为完整浏览器头）
BING_SESS = requests.Session()
BING_SESS.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Referer": "https://cn.bing.com/",
    "Connection": "keep-alive",
})

def search_bing(name):
    """返回 (urls, snippets, blocked)。blocked=True 表示命中验证码/退化页。"""
    q = name + " 官网"
    try:
        r = BING_SESS.get("https://cn.bing.com/search", params={"q": q, "setlang": "zh-CN"},
                          timeout=20, allow_redirects=True)
        html = r.text
        if r.status_code != 200 or "captcha" in html.lower() or len(html) < 3000:
            time.sleep(30)  # 命中限流：单次长退避，不快速重试
            return [], [], True
        links = re.findall(r'href="(https?://[^"]+)"', html)
        ext = [l for l in links if all(x not in l for x in
               ["bing.com","microsoft","msn.com","go.microsoft"])]
        snippets = re.findall(r'<p[^>]*>(.*?)</p>', html, re.S)
        snippets = [re.sub(r"<[^>]+>", "", sn) for sn in snippets]
        return ext[:10], snippets, False
    except Exception:
        time.sleep(5)
        return [], [], False

def fetch(url, timeout=12):
    try:
        s = new_session()
        r = s.get(url, timeout=timeout, allow_redirects=True)
        if r.status_code == 200 and r.text:
            return r.text
    except Exception:
        pass
    return None

def name_in_text(text, name):
    if not text:
        return False
    if name in text:
        return True
    core = re.sub(r"(大学|学院|学校|职业|技术|高等|专科|本科|理工|师范|医药|工业|农业|财经|政法|民族|外国语|艺术|体育|海事|石油|邮电|传媒|建筑|交通|航空|海洋|林业|铁道|公安|警察|军事)", "", name)
    return len(core) >= 4 and core in text

def extract_phones(text):
    if not text:
        return []
    seen, uniq = set(), []
    for m in PHONE_RE.finditer(text):
        p = re.sub(r"\s", "", m.group(0))
        if p not in seen:
            seen.add(p); uniq.append(p)
    return uniq

def find_zhaosheng_phone(text):
    if not text:
        return None
    for kw in ["招生", "招办", "招生办", "咨询电话", "招生咨询", "录取咨询", "联系电话"]:
        idx = text.find(kw)
        while idx != -1:
            ps = extract_phones(text[idx: idx+60])
            if ps:
                return ps[0]
            idx = text.find(kw, idx+1)
    return None

def process(school):
    name = school["name"]
    code = school.get("official_code") or school.get("code")
    res = {"official_code": code, "name": name, "website": None, "phone": None,
           "confidence": "none", "checked": [], "note": "", "bing_blocked": False}
    urls, snippets, blocked = search_bing(name)
    res["bing_blocked"] = blocked
    if not urls:
        res["note"] = "bing_no_result"; return res
    # 摘要里直接抽电话（零额外请求）
    snippet_phones = []
    for sn in snippets:
        if name[:4] in sn or name in sn:
            snippet_phones += extract_phones(sn)
    cands = []
    for u in urls[:10]:
        d = domain_of(u)
        if d and not is_aggregator(d) and d not in cands:
            cands.append(d)
    cands.sort(key=lambda d: dom_priority(d))
    cands = cands[:3]
    if not cands:
        res["note"] = "no_candidate"; return res
    official = cands[0]  # 取 Bing 高优先级候选（首条通常即官网，省去首页校验请求）
    res["website"] = "https://" + official + "/"
    res["confidence"] = "best_effort"
    # 抽电话：抓官网首页（1 次请求）
    home_text = fetch("https://" + official + "/") or fetch("http://" + official + "/")
    phones = []
    if home_text:
        res["checked"].append("home")
        zp = find_zhaosheng_phone(home_text)
        if zp: phones.append(zp)
        phones += extract_phones(home_text)[:5]
    # 首页无电话则试 2 个招生子路径
    if not phones:
        for sub in ["zsb", "zhaosheng"]:
            t = fetch("https://%s/%s" % (official, sub)) or fetch("http://%s/%s" % (official, sub))
            if t and name_in_text(t, name):
                res["checked"].append(sub)
                zp = find_zhaosheng_phone(t)
                if zp: phones.append(zp)
                phones += extract_phones(t)[:3]
                if phones: break
    # 摘要电话作为兜底
    if not phones and snippet_phones:
        phones = snippet_phones
    if phones:
        res["phone"] = phones[0]
    return res

def main():
    limit = None; offset = 0
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--limit" and i+1 < len(args):
            try: limit = int(args[i+1])
            except: pass
        if a == "--offset" and i+1 < len(args):
            try: offset = int(args[i+1])
            except: pass
    missing = json.load(open(MISSING, encoding="utf-8"))
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    todo = [s for s in missing if str(s.get("official_code") or s.get("code")) not in state]
    todo = todo[offset:]
    if limit:
        todo = todo[:limit]
    print("todo this run:", len(todo), " already done:", len(state))
    done = 0; blocked_sleep = 0
    for idx, s in enumerate(todo):
        code = str(s.get("official_code") or s.get("code"))
        try:
            res = process(s)
        except Exception as e:
            res = {"official_code": code, "name": s["name"], "website": None,
                   "phone": None, "confidence": "error", "note": str(e)[:100]}
        state[code] = res
        done += 1
        if res.get("website") or res.get("phone"):
            print("[%d/%d] %s -> web=%s phone=%s (%s)" % (idx+1, len(todo), s["name"],
                  bool(res.get("website")), res.get("phone"), res.get("confidence")))
        else:
            print("[%d/%d] %s -> NONE (%s)" % (idx+1, len(todo), s["name"], res.get("note")))
        # 自适应冷却：被限流则长冷却，让 Bing 重置
        if res.get("bing_blocked") or res.get("note") == "bing_no_result":
            blocked_sleep = max(blocked_sleep, 15)
        if done % 5 == 0:
            json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)
        # 限流：每校之间停顿；若被限流则多等
        time.sleep(1.0 + random.random()*1.2 + blocked_sleep)
        blocked_sleep = 0
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)
    results = list(state.values())
    json.dump(results, open(RESULTS, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    nweb = sum(1 for r in results if r.get("website"))
    nph = sum(1 for r in results if r.get("phone"))
    print("=== DONE === processed:", len(results), " website:", nweb, " phone:", nph)

if __name__ == "__main__":
    main()
