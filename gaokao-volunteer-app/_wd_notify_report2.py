# -*- coding: utf-8 -*-
"""只读：修正 major_toudang 结构解析 + 读取 _batch_state 缺口。"""
import json, os
from datetime import datetime

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
UA = os.path.join(ROOT, ".gaokao-volunteer")
R2_16 = ["北京","天津","山西","内蒙古","上海","浙江","山东","河南","海南","四川","贵州","云南","陕西","甘肃","青海","宁夏"]
BASE15 = ["吉林","江苏","河北","辽宁","黑龙江","安徽","福建","江西","湖北","湖南","广东","广西","重庆","西藏","新疆"]

def counts(p):
    with open(p, "r", encoding="utf-8") as f:
        d = json.load(f)
    md = d.get("major_toudang") or {}
    per = {}
    for prov, years in md.items():
        if isinstance(years, dict):
            v = years.get("2026")
            if isinstance(v, list):
                per[prov] = len(v)
        elif isinstance(years, list):
            per[prov] = len(years)
    return d.get("version"), os.path.getsize(p), os.path.getmtime(p), per, md

for label, p in [("落点", os.path.join(UA, "builtin_data.json")), ("根", os.path.join(ROOT, "builtin_data.json"))]:
    ver, b, mt, per, md = counts(p)
    print("=" * 60)
    print(f"[{label}] v{ver} | {b/1048576:.1f}MB | {datetime.fromtimestamp(mt)}")
    print(f"  2026: {len(per)} 省 / {sum(per.values())} 条")
    print(f"  本轮16省合计: {sum(per.get(k,0) for k in R2_16)}")
    print(f"  基线15省合计: {sum(per.get(k,0) for k in BASE15)}")
    for k in R2_16:
        print(f"    {k}: {per.get(k, '—')}")
    print(f"  major_toudang 顶层样例键: {list(md.keys())[:3]}")
    s = md.get("黑龙江") or {}
    print(f"  黑龙江 年份键: {list(s.keys()) if isinstance(s, dict) else type(s)}")

print("=" * 60)
bs = json.load(open(os.path.join(ROOT, "_batch_state.json"), "r", encoding="utf-8"))
print("delay:", bs.get("delay"), "| size:", bs.get("size"), "| audit 组合数:", len(bs.get("audit") or {}))
k0 = list((bs.get("audit") or {}).keys())[0]
print("audit 样例:", k0, "->", json.dumps(bs["audit"][k0], ensure_ascii=False)[:300])
print("fill:", json.dumps(bs.get("fill"), ensure_ascii=False)[:600])
