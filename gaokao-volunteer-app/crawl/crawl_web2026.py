# -*- coding: utf-8 -*-
"""逐校深度爬取院校官网的『2026 在黑招生录取数据』。
多路径探测 + 检测2026黑龙江 + 抽取表格/片段，存证据。断点续跑。
用法: python crawl_web2026.py [--limit N] [--offset N]
"""
import requests, re, json, os, time, random, sys, atexit, ctypes

BASE = r"G:\CodeArts\gz\gaokao-volunteer-app"
BUILTIN = os.path.join(BASE, "builtin_data.json")
STATE = os.path.join(BASE, "crawl", "crawl_state_web2026.json")
HEARTBEAT = os.path.join(BASE, "crawl", "heartbeat.txt")  # 高频心跳：每处理一所写入，供监控判断进程是否真在干活
RAW = os.path.join(BASE, "crawl", "web2026_raw.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
KEY_RE = re.compile(r"2026[^\n]{0,150}?(黑龙江|我省|本省)", re.S)
ADM_RE = re.compile(r"(录取|分数|计划|招生|投档|最低分|省控线|批次|专业)")
PATHS = ["", "zsb", "zhaosheng", "admission", "zs", "zsxx", "recruit", "zsjy",
         "zhaoshengban", "zsb2026", "news", "xw", "html", "info", "zsxx2026"]

def fetch(url, timeout=8):
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"},
                         timeout=timeout, allow_redirects=True)
        if r.status_code == 200 and r.text and len(r.text) > 200:
            return r.text
    except Exception:
        pass
    return None

def tables_of(html):
    out = []
    for mt in re.finditer(r"<table\b[^>]*>(.*?)</table>", html, re.S | re.I):
        body = mt.group(1)
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S | re.I)
        trows = []
        for row in rows:
            cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S | re.I)
            cells = [re.sub(r"<[^>]+>", " ", c) for c in cells]
            cells = [re.sub(r"\s+", " ", c).strip() for c in cells]
            if cells:
                trows.append(cells)
        if trows:
            out.append(trows)
    return out

def snippet_around(html, pat, k=200):
    m = pat.search(html)
    if not m:
        return ""
    s = html[max(0, m.start() - k): m.end() + k]
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()[:400]

def process(s):
    name = s.get("name")
    code = str(s.get("official_code") or s.get("code"))
    base = (s.get("website") or "").rstrip("/")
    res = {"official_code": code, "name": name, "website": s.get("website"),
           "hits": [], "checked": [], "note": ""}
    if not base:
        res["note"] = "no_website"
        return res
    seen = set()
    for p in PATHS:
        url = base + ("/" + p if p else "")
        if url in seen:
            continue
        seen.add(url)
        t = fetch(url)
        if not t:
            continue
        res["checked"].append(p or "home")
        if KEY_RE.search(t) and ADM_RE.search(t):
            tabs = tables_of(t)
            hit_rows = []
            for tb in tabs:
                for r in tb:
                    if any("黑龙江" in c or "2026" in c for c in r):
                        hit_rows.append(r)
            res["hits"].append({"url": url,
                                 "snippet": snippet_around(t, KEY_RE),
                                 "rows": hit_rows[:8]})
        time.sleep(0.3 + random.random() * 0.5)
    if not res["hits"]:
        res["note"] = "no_2026hlj"
    return res

def main():
    # ---- PID 单实例锁：避免监控误判导致多 worker 同时写同一快照文件 ----
    PID_FILE = os.path.join(BASE, "crawl", "crawl_web2026.pid")
    def _pid_alive(pid):
        # Windows 原生进程存活检测：os.kill(pid,0) 在本环境抛 WinError 87 不可用，
        # 改用 kernel32.OpenProcess（PROCESS_QUERY_INFORMATION=0x0400）。
        try:
            h = ctypes.windll.kernel32.OpenProcess(0x0400, False, pid)
            if h:
                ctypes.windll.kernel32.CloseHandle(h)
                return True
        except Exception:
            pass
        return False
    if os.path.exists(PID_FILE):
        try:
            _old = int(open(PID_FILE).read().strip())
        except Exception:
            _old = None
        if _old and _pid_alive(_old):
            print(f"[单实例] 已有实例 PID={_old} 运行中，本进程退出")
            sys.exit(0)
        try:
            os.remove(PID_FILE)
        except Exception:
            pass
    with open(PID_FILE, "w") as _f:
        _f.write(str(os.getpid()))
    atexit.register(lambda: os.path.exists(PID_FILE) and os.remove(PID_FILE))
    # ---------------------------------------------------------------------
    limit = None
    offset = 0
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--limit" and i + 1 < len(args):
            try:
                limit = int(args[i + 1])
            except Exception:
                pass
        if a == "--offset" and i + 1 < len(args):
            try:
                offset = int(args[i + 1])
            except Exception:
                pass
    bd = json.load(open(BUILTIN, encoding="utf-8"))
    sdb = list(bd["school_database"]["all"])  # 不过滤官网：无官网学校在 process 中标记 no_website，确保 2952 全部计入
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    todo = [s for s in sdb if str(s.get("official_code") or s.get("code")) not in state]
    todo = todo[offset:]
    if limit:
        todo = todo[:limit]
    # 初始心跳：进入主循环前写一次，避免启动空窗被监控误判为卡死
    try:
        open(HEARTBEAT, "w").write(str(time.time()))
    except Exception:
        pass
    print("todo this run:", len(todo), " already done:", len(state))
    done = 0
    for s in todo:
        code = str(s.get("official_code") or s.get("code"))
        try:
            r = process(s)
        except Exception as e:
            r = {"official_code": code, "name": s.get("name"), "hits": [],
                 "note": "ERR:" + str(e)[:80]}
        state[code] = r
        done += 1
        # 心跳：每处理一所写入当前时间戳，供监控 staleness 判断（高频、真实反映进程在干活）
        try:
            open(HEARTBEAT, "w").write(str(time.time()))
        except Exception:
            pass
        if r["hits"]:
            print(f"[{done}/{len(todo)}] 命中 {s.get('name')} -> {len(r['hits'])} 处")
        else:
            print(f"[{done}/{len(todo)}] 无 {s.get('name')} ({r.get('note','')})")
        if done % 5 == 0:
            json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False)
    raw = list(state.values())
    json.dump(raw, open(RAW, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    nh = sum(1 for r in raw if r.get("hits"))
    print(f"=== DONE processed={len(raw)} 命中={nh} ===")

if __name__ == "__main__":
    main()
