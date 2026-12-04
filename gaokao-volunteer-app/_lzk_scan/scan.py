import urllib.request, re, os, concurrent.futures as cf

UA={"User-Agent":"Mozilla/5.0"}
def get(u):
    try:
        req=urllib.request.Request(u,headers=UA)
        return urllib.request.urlopen(req,timeout=20).read().decode("utf-8","ignore")
    except Exception as e:
        return ""

# 1) collect all 2026 article URLs from gkxx (34 pages) + cjfb (16 pages)
arts=set()
for base,npages in [("https://www.lzk.hl.cn/gkpd/gkxx/index",34),("https://www.lzk.hl.cn/gkpd/cjfb/index",16)]:
    for p in range(1,npages+1):
        u = base+".htm" if p==1 else f"{base}_{p}.htm"
        html=get(u)
        for m in re.finditer(r'href="(\./20260[67]/t20260[67][0-9]+_[0-9]+\.htm)"[^>]*>([^<]*(?:本科|专科|高职|提前|投档|录取最低|一分一段|征集)[^<]*)</a>', html):
            href,title=m.group(1),m.group(2)
            full="https://www.lzk.hl.cn/gkpd/gkxx/"+href[2:] if "gkpd/gkxx" in u else "https://www.lzk.hl.cn/gkpd/cjfb/"+href[2:]
            arts.add((full,title.strip()))

print(f"候选文章(2026 含 本科/专科/高职/提前/投档/录取最低/一分一段/征集): {len(arts)}")

# 2) for each, fetch and extract xlsx links
results=[]
def probe(item):
    url,title=item
    html=get(url)
    xs=re.findall(r'href="(\./W0[0-9]+\.xlsx)"', html)
    if xs:
        # base dir of article
        base=url.rsplit("/",1)[0]
        files=[base+"/"+x[2:] for x in xs]
        return (title,url,files)
    return None

with cf.ThreadPoolExecutor(max_workers=8) as ex:
    for r in ex.map(probe, arts):
        if r: results.append(r)

print(f"\n含 xlsx 附件的文章: {len(results)}\n")
for title,url,files in sorted(results):
    print(f"[{title}]\n  {url}\n  xlsx: {files}")
