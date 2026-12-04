# -*- coding: utf-8 -*-
"""试点：抽样访问院校官网，检测是否含「2026 在黑招生录取数据」。
只读爬取，不写主数据。目的：评估逐校官网爬取的可行性/价值。
用法: python pilot_web2026.py [N]
"""
import requests, re, json, os, time, random, sys
from urllib.parse import urlparse

BASE = r"D:\CodeArts\gz\gaokao-volunteer-app"
BUILTIN = os.path.join(BASE, "builtin_data.json")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
KEY_RE = re.compile(r"2026[^\n]{0,80}?(黑龙江|我省)|黑龙江[^\n]{0,80}?2026", re.S)
ADM_RE = re.compile(r"(录取|分数|计划|招生|投档|最低分|省控线)")
PATHS = ["", "zsb", "zhaosheng", "admission", "zs", "recruit", "zsxx"]

def fetch(url, timeout=8):
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"},
                         timeout=timeout, allow_redirects=True)
        if r.status_code == 200 and r.text:
            return r.text
    except Exception:
        pass
    return None

def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 25
    bd = json.load(open(BUILTIN, encoding="utf-8"))
    sdb = [s for s in bd["school_database"]["all"] if s.get("website")]
    sdb.sort(key=lambda s: str(s.get("official_code") or ""))
    sample = sdb[:n]
    print(f"试点样本: {len(sample)} 所（有官网、按 official_code 排序前 {n}）")
    hit = 0
    for s in sample:
        try:
            name = s.get("name")
            base = s["website"].rstrip("/")
            found = False
            for p in PATHS:
                url = base + ("/" + p if p else "")
                t = fetch(url)
                if t and KEY_RE.search(t) and ADM_RE.search(t):
                    found = True
                    break
                time.sleep(0.3 + random.random()*0.5)
            if found:
                hit += 1
                print(f"  [命中] {name}")
            else:
                print(f"  [无]   {name}")
        except Exception as e:
            print(f"  [ERR] {s.get('name')}: {e}")
    print(f"\n=== 试点结论: {hit}/{len(sample)} 所官网含「2026 在黑招生录取」相关信息 ({hit/len(sample)*100:.0f}%) ===")

if __name__ == "__main__":
    main()
