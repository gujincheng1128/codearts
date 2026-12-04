# -*- coding: utf-8 -*-
"""只读通报采集：扫描补全日志/检查点/落点数据，输出结构化进度快照。严禁任何写操作。"""
import json
import os
import re
import time
from datetime import datetime

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
UA = os.path.join(ROOT, ".gaokao-volunteer")

LOGS = [
    ("R2主线", os.path.join(ROOT, "_wd_run_2026.log")),
    ("R1归档", os.path.join(ROOT, "_wd_run_2026_r1.log")),
    ("分区补抓v3", os.path.join(ROOT, "_batch_crawl.log")),
    ("逐校补抓v4", os.path.join(ROOT, "_school_fill.log")),
]

PATS = {
    "请求失败": re.compile(r"请求失败"),
    "连续失败3次": re.compile(r"连续失败\s*3\s*次"),
    "!!": re.compile(r"!!"),
    "限速1069": re.compile(r"1069"),
    "Traceback": re.compile(r"Traceback"),
    "★科类自动纠正": re.compile(r"★.*科类自动纠正"),
    "502": re.compile(r"\b502\b"),
    "PermissionError": re.compile(r"PermissionError"),
    "numFound=0": re.compile(r"numFound\s*[=:]\s*0\b"),
}


def rd(p):
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception as e:
        return ""

print("=" * 62)
print("时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
print("=" * 62)

# ---- 1. 日志扫描 ----
for name, p in LOGS:
    if not os.path.exists(p):
        print(f"\n[{name}] 不存在: {p}")
        continue
    txt = rd(p)
    lines = txt.splitlines()
    st = os.stat(p)
    mt = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    age = (time.time() - st.st_mtime) / 60.0
    print(f"\n[{name}] {p}")
    print(f"  行数 {len(lines)} | mtime {mt} | 距今 {age:.1f} min")
    for k, pa in PATS.items():
        hits = [ln.strip() for ln in lines if pa.search(ln)]
        if hits:
            print(f"  · {k}: {len(hits)} 行")
            for h in hits[:6]:
                print(f"      {h[:150]}")

# ---- 2. 检查点 / 完成标记 ----
print("\n" + "-" * 62)
ck = os.path.join(UA, ".crawl_2026_ckpt.txt")
provinces = []
if os.path.exists(ck):
    provinces = [l.strip() for l in rd(ck).splitlines() if l.strip()]
print(f"检查点省份数: {len(provinces)}")
print(f"检查点省份: {'/'.join(provinces)}")
done = os.path.join(UA, ".crawl_2026_done")
if os.path.exists(done):
    st = os.stat(done)
    print(f"★完成标记存在 | 内容={rd(done).strip()!r} | mtime {datetime.fromtimestamp(st.st_mtime)}")
else:
    print("完成标记: 不存在")

# ---- 3. 落点 vs 根 数据条数 ----
R2_16 = ["北京", "天津", "山西", "内蒙古", "上海", "浙江", "山东", "河南",
         "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "宁夏"]
BASE15 = ["吉林", "江苏", "河北", "辽宁", "黑龙江", "安徽", "福建", "江西",
          "湖北", "湖南", "广东", "广西", "重庆", "西藏", "新疆"]


def load_counts(p):
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
    except Exception as e:
        return {"error": str(e)}
    md = d.get("major_toudang") or {}
    y = md.get("2026") or {}
    per = {k: len(v) for k, v in y.items() if isinstance(v, list)}
    return {
        "bytes": os.path.getsize(p),
        "size_mb": round(os.path.getsize(p) / 1048576.0, 1),
        "version": d.get("version"),
        "mtime": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M:%S"),
        "provinces": len(per),
        "total": sum(per.values()),
        "per": per,
    }


for label, p in [("落点 .gaokao-volunteer/builtin_data.json", os.path.join(UA, "builtin_data.json")),
                 ("根 builtin_data.json", os.path.join(ROOT, "builtin_data.json"))]:
    r = load_counts(p)
    print("\n" + "-" * 62)
    print(f"[{label}]")
    if not r:
        print("  不存在")
        continue
    if "error" in r:
        print("  解析失败:", r["error"])
        continue
    print(f"  {r['size_mb']} MB ({r['bytes']} B) | v{r['version']} | mtime {r['mtime']}")
    print(f"  2026 覆盖: {r['provinces']} 省 / {r['total']} 条")
    per = r["per"]
    print(f"  本轮 16 省: {sum(per.get(k,0) for k in R2_16)} 条")
    print(f"  基线 15 省: {sum(per.get(k,0) for k in BASE15)} 条")
    for k in R2_16:
        if k in per:
            print(f"    {k}: {per[k]}")
    miss = [k for k in R2_16 if k not in per]
    if miss:
        print(f"  ⚠ 本轮省份缺失: {'/'.join(miss)}")

# ---- 4. batch_state / shard_state ----
for fn in ["_batch_state.json", "_shard_state.json"]:
    p = os.path.join(ROOT, fn)
    if not os.path.exists(p):
        continue
    print("\n" + "-" * 62)
    print(f"[{fn}] mtime {datetime.fromtimestamp(os.path.getmtime(p))}")
    try:
        d = json.load(open(p, "r", encoding="utf-8"))
        print("  顶层键:", list(d.keys()))
        for k in ("total_added", "added"):
            if k in d:
                print(f"  {k}: {d[k]}")
        au = d.get("audit") or {}
        if isinstance(au, dict):
            print("  audit 键:", list(au.keys()))
            gap = au.get("gap")
            if isinstance(gap, list):
                print(f"  audit.gap 组合数: {len(gap)}")
                for g in gap[:20]:
                    print("    ", json.dumps(g, ensure_ascii=False)[:160])
            elif gap:
                print("  audit.gap:", json.dumps(gap, ensure_ascii=False)[:300])
        cp = d.get("completed") or d.get("done") or d.get("finished")
        if cp:
            print(f"  已完成: {json.dumps(cp, ensure_ascii=False)[:400]}")
    except Exception as e:
        print("  解析失败:", e)

# ---- 5. 心跳 / PID ----
print("\n" + "-" * 62)
for fn in [".crawl_2026_heartbeat", ".crawl_2026.pid", ".crawl_2026_ckpt.txt"]:
    p = os.path.join(UA, fn)
    if os.path.exists(p):
        st = os.stat(p)
        print(f"  {fn}: mtime {datetime.fromtimestamp(st.st_mtime)} | 距今 {(time.time()-st.st_mtime)/60:.1f} min | 内容 {rd(p).strip()[:60]!r}")
    else:
        print(f"  {fn}: 不存在")
