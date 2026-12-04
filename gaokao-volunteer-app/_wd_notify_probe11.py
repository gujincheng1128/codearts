# -*- coding: utf-8 -*-
"""只读结构探针 —— 确认 major_toudang 层级。零写。"""
import io, json, os
import orjson

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
paths = {"land": os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json"),
         "root": os.path.join(ROOT, "builtin_data.json")}

def peek(p):
    d = orjson.loads(open(p, "rb").read())
    mt = d.get("major_toudang") or {}
    k0 = sorted(mt.keys())[:3]
    info = {"version": d.get("version"), "top_keys": sorted(d.keys())[:20], "mt_prov_n": len(mt), "sample_prov": k0}
    if k0:
        v = mt[k0[0]]
        info["prov_type"] = type(v).__name__
        if isinstance(v, dict):
            info["prov_subkeys"] = sorted(v.keys())[:10]
            sk = sorted(v.keys())[0]
            vv = v[sk]
            info["sub_type"] = type(vv).__name__
            if isinstance(vv, dict):
                info["sub_subkeys"] = sorted(vv.keys())[:10]
                ss = sorted(vv.keys())[0]
                info["sub_sub_type"] = type(vv[ss]).__name__
                info["sub_sub_len"] = len(vv[ss]) if hasattr(vv[ss], "__len__") else None
            elif isinstance(vv, list):
                info["sub_len"] = len(vv)
                if vv:
                    info["sub_item_keys"] = sorted(vv[0].keys())[:25] if isinstance(vv[0], dict) else None
    return info, d

def count(d):
    """统计 2026 条数：兼容多种层级。"""
    mt = d.get("major_toudang") or {}
    per = {}
    for prov, v in mt.items():
        if not isinstance(v, dict):
            continue
        n = 0
        # 形态 A: v["2026"] 是 list
        a = v.get("2026")
        if isinstance(a, list):
            n = len(a)
        else:
            # 形态 B: v[cat]["2026"] 是 list
            for cat, cv in v.items():
                if isinstance(cv, dict) and isinstance(cv.get("2026"), list):
                    n += len(cv["2026"])
        per[prov] = n
    tot = sum(per.values())
    return tot, {k: v for k, v in sorted(per.items(), key=lambda x: -x[1]) if v}

res = {}
for tag, p in paths.items():
    info, d = peek(p)
    tot, per = count(d)
    res[tag] = {"info": info, "total_2026": tot, "per_prov": per, "n_prov": len(per)}

# fill 明细
st = orjson.loads(open(os.path.join(ROOT, "_batch_state.json"), "rb").read())
fill = st.get("fill") or {}
res["fill"] = {k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if kk in
    ("added", "accrued", "done", "total", "req", "status", "round", "ts")}) for k, v in fill.items()}
res["audit_raw_keys"] = {k: sorted(vv.keys()) if isinstance(vv, dict) else type(vv).__name__ for k, vv in (st.get("audit") or {}).items()}
print(json.dumps(res, ensure_ascii=False, indent=1)[:6000])
