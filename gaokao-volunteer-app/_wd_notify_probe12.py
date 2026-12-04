# -*- coding: utf-8 -*-
"""只读统计 v12：major_toudang[prov][year][cat] = list。零写。"""
import json, os, datetime
import orjson

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
P = {"land": os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json"),
     "root": os.path.join(ROOT, "builtin_data.json")}

def stats(p):
    d = orjson.loads(open(p, "rb").read())
    mt = d.get("major_toudang") or {}
    per = {}
    for prov, v in mt.items():
        y = v.get("2026") if isinstance(v, dict) else None
        if isinstance(y, dict):
            per[prov] = sum(len(l) for l in y.values() if isinstance(l, list))
        elif isinstance(y, list):
            per[prov] = len(y)
        else:
            per[prov] = 0
    tot = sum(per.values())
    nz = {k: v for k, v in sorted(per.items(), key=lambda x: -x[1]) if v}
    return dict(ver=d.get("version"), total=tot, n_prov=len(nz), per=nz,
                size=os.path.getsize(p),
                mtime=datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M:%S"))

r = {k: stats(v) for k, v in P.items()}
L, R = r["land"], r["root"]
r["diff_total"] = L["total"] - R["total"]
r["diff_per_prov"] = {k: (L["per"].get(k, 0) - R["per"].get(k, 0))
                      for k in sorted(set(L["per"]) | set(R["per"]))
                      if (L["per"].get(k, 0) - R["per"].get(k, 0)) != 0}
print(json.dumps(r, ensure_ascii=False, indent=1))
