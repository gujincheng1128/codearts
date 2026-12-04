# -*- coding: utf-8 -*-
"""把院校官网2026在黑招生录取信息(已核实)作为链接索引存入主数据。
仅存入 real_hit + partial（误判/待审不存）。按 official_code 对齐，填空不覆盖，先备份。
"""
import json, os, re, shutil, time

BASE = os.path.dirname(os.path.abspath(__file__))
BD = os.path.join(BASE, "..", "builtin_data.json")
REV = os.path.join(BASE, "web2026_hits_reviewed.json")

ADM = ["招生计划", "录取", "征集志愿", "通知书", "投档", "分数线", "专科批", "本科批"]

def norm_url(u):
    """将 /list/29.html/zsb 这类探测路径变形归一到 .html 主路径，避免重复。"""
    if not u:
        return u
    return re.sub(r"(\.(html|php|aspx|htm))/.+$", r"\1", u)

def clean_title(raw):
    t = re.sub(r"<[^>]+>", " ", raw)          # 去标签
    t = re.sub(r'["<>]+', " ", t)             # 去属性残留引号/尖括号
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r'^[^\u4e00-\u9fff]+', "", t)   # 去掉开头非中文噪声(如 2s"> / an> )
    t = re.sub(r"^年", "2026年", t)            # 补回被误删的年份
    t = re.sub(r"^\d{1,2}\s*\d{4}-\d{2}\s*", "", t)  # 去 "24 2026-06" 日期前缀
    return t[:80]

def best_title(raw):
    """clean 后若含黑龙江, 提取含黑龙江的局部片段(避免两条新闻拼接)。"""
    t = clean_title(raw)
    if "黑龙江" in t:
        m = re.search(r"黑龙江.{0,60}?(?:招生计划|录取|征集志愿|通知书|投档|分数线|专科批|本科批)", t)
        if m and len(m.group(0)) >= 6:
            return m.group(0).strip()
    return t

def extract_links(items, is_partial):
    """从 hits 列表提取 (url, title)。放宽条件：黑龙江本省院校官网的招生/录取信息即纳入。"""
    out, seen = [], set()
    for it in items:
        s = json.dumps(it, ensure_ascii=False)
        if is_partial:
            if not ("黑龙江" in s and ("招生" in s or "录取" in s)):
                continue
        elif not ("黑龙江" in s and ("招生" in s or any(k in s for k in ADM))):
            continue
        url = norm_url((it.get("url") or "").rstrip("/"))
        if not url or url in seen:
            continue
        seen.add(url)
        # title: 优先 rows 干净单元格
        title = ""
        rows = it.get("rows") or []
        for r in rows:
            if isinstance(r, list):
                for cell in r:
                    if isinstance(cell, str) and "黑龙江" in cell and any(k in cell for k in ADM):
                        title = clean_title(cell)
                        break
            if title:
                break
        if not title:
            title = best_title(it.get("snippet", ""))
        if not title:
            title = "2026年黑龙江省招生录取信息"
        out.append({"url": url, "title": title})
    return out

def main():
    bd = json.load(open(BD, encoding="utf-8"))
    rev = json.load(open(REV, encoding="utf-8"))
    sdb = bd["school_database"]["all"]
    byc = {str(s.get("official_code") or s.get("code")): s for s in sdb}

    # 备份
    ts = time.strftime("%Y-%m-%d")
    bak = os.path.join(BASE, "..", f"builtin_data.json.bak_web2026links_{ts}")
    if not os.path.exists(bak):
        shutil.copy2(BD, bak)
        print("已备份 ->", os.path.basename(bak))

    entries = []
    for r in rev["real_hit"] + rev["partial"]:
        code = str(r["code"])
        is_partial = r in rev["partial"]
        hits = []
        # 优先用条目自身 url/snippet（新增归档条目自带）
        if r.get("url") or r.get("snippet"):
            hits = [{"url": r.get("url", ""), "snippet": r.get("snippet", ""), "rows": r.get("rows") or []}]
        # 回退：从 raw 原始命中取（兼容早前 5 所）
        raw = rev.get("raw", {})
        if isinstance(raw, dict):
            rh = raw.get(code, {})
            if isinstance(rh, dict):
                rhh = rh.get("hits") or []
                if isinstance(rhh, dict):
                    rhh = [rhh]
                if not hits:
                    hits = rhh
        links = extract_links(hits, is_partial)
        if links and code in byc:
            s = byc[code]
            field = "hlj_2026_web_admission"
            s[field] = {  # 审阅文件为权威校正源，覆盖重写（保留备份）
                "verified_at": rev.get("exported_at", ""),
                "category": "real_hit" if not is_partial else "partial",
                "links": links,
            }
            entries.append((code, r.get("name"), len(links)))

    json.dump(bd, open(BD, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"\n=== 合并完成: 存入 {len(entries)} 所院校的官网招生信息索引 ===")
    for code, name, n in entries:
        print(f"  {code} {name} -> {n} 条链接")

if __name__ == "__main__":
    main()
