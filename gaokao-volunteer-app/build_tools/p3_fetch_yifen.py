# -*- coding: utf-8 -*-
"""P3: 抓取 hljea 公告 13550 的 16 个一分段统计表附件。"""
import io
import json
import os
import re
import ssl
import time
import urllib.request

BASE = r"D:/CodeArts/gz/gaokao-volunteer-app"
YF = os.path.join(BASE, "_yifen")
os.makedirs(YF, exist_ok=True)

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Referer": "https://www.hljea.org.cn/"}

PAGE = "https://www.hljea.org.cn/info/1018/13550.htm"


def get(url, binary=False, timeout=90):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        d = r.read()
    return d if binary else d.decode("utf-8", "ignore")


print("抓取公告页 ...", flush=True)
html = get(PAGE)
io.open(os.path.join(YF, "_page.html"), "w", encoding="utf-8").write(html)
print("  页面 %d 字节" % len(html))

# 附件链接（download.jsp）
pat = re.compile(r'<a\s[^>]*href="(/system/_content/download\.jsp\?[^"]+)"[^>]*>(.*?)</a>',
                 re.S | re.I)
atts = []
seen = set()
for m in pat.finditer(html):
    href = m.group(1)
    label = re.sub(r"<[^>]+>", "", m.group(2)).strip()
    if href in seen:
        continue
    seen.add(href)
    atts.append((label, "https://www.hljea.org.cn" + href.replace("&amp;", "&")))

print("发现附件 %d 个:" % len(atts))
for i, (lb, u) in enumerate(atts, 1):
    print("  %2d. %s" % (i, lb[:70]))

manifest = []
for i, (lb, u) in enumerate(atts, 1):
    fn = "%02d__%s" % (i, re.sub(r'[\\/:*?"<>|]', "_", lb)[:80])
    ext = ".xls" if "xls" in lb.lower() else (".xlsx" if "xlsx" in lb.lower() else ".bin")
    path = os.path.join(YF, fn + ext)
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        print("  [skip] %s" % fn)
        manifest.append({"idx": i, "label": lb, "url": u, "file": os.path.basename(path)})
        continue
    try:
        data = get(u, binary=True)
        io.open(path, "wb").write(data)
        print("  [ok] %-58s %d B" % (fn[:58], len(data)))
        manifest.append({"idx": i, "label": lb, "url": u, "file": os.path.basename(path)})
    except Exception as e:
        print("  [ERR] %s -> %s" % (fn[:50], e))
    time.sleep(0.5)

json.dump(manifest, io.open(os.path.join(YF, "manifest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("DONE %d/%d" % (len(manifest), len(atts)))
