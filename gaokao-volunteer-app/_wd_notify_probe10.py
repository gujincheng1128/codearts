# -*- coding: utf-8 -*-
"""只读进度探针 v10 —— 第二轮/第三轮补全通报用。零写数据。"""
import io, json, os, sys, time, datetime

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
LAND = os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json")
ROOTF = os.path.join(ROOT, "builtin_data.json")
STATE = os.path.join(ROOT, "_batch_state.json")

def load(p):
    try:
        import orjson
        with open(p, "rb") as f:
            return orjson.loads(f.read())
    except Exception:
        with io.open(p, "r", encoding="utf-8") as f:
            return json.load(f)

def stats(p):
    d = load(p)
    v = d.get("version")
    mt = d.get("major_toudang") or {}
    tot = 0
    provs = []
    y2026 = {}
    for prov, cats in mt.items():
        s = 0
        for cat, yrs in (cats or {}).items():
            if isinstance(yrs, dict):
                n = len(yrs.get("2026") or [])
            else:
                n = 0
            s += n
        if s:
            provs.append((prov, s))
        tot += s
        # 2026 per province
        y2026[prov] = s
    return dict(version=v, total=tot, provs=sorted(provs, key=lambda x: -x[1]),
                n_prov=len(provs), size=os.path.getsize(p), y2026=y2026)

out = {}
out["land"] = stats(LAND)
out["root"] = stats(ROOTF)
out["mtime_land"] = datetime.datetime.fromtimestamp(os.path.getmtime(LAND)).strftime("%Y-%m-%d %H:%M:%S")
out["mtime_root"] = datetime.datetime.fromtimestamp(os.path.getmtime(ROOTF)).strftime("%Y-%m-%d %H:%M:%S")

# 状态文件
try:
    st = load(STATE)
    out["state_keys"] = list(st.keys())
    fl = st.get("fill") or {}
    out["fill_keys"] = sorted(fl.keys())
    audit = st.get("audit") or {}
    if isinstance(audit, dict):
        out["audit_keys"] = list(audit.keys())[:10]
except Exception as e:
    out["state_err"] = repr(e)

print(json.dumps(out, ensure_ascii=False, indent=1))
