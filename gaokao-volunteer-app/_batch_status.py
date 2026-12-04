# -*- coding: utf-8 -*-
"""分区补抓进度快照（只读）。"""
import json
import os
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(ROOT, "_school_fill.log")
STATE = os.path.join(ROOT, "_school_state.json")
LAND = os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json")


def tail(path, n=30):
    if not os.path.exists(path):
        return ["<无文件> %s" % path]
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        block = min(size, 200000)
        f.seek(size - block)
        raw = f.read()
    return raw.decode("utf-8", "replace").splitlines()[-n:]


print("=" * 70)
print("分区补抓进度快照  %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
print("=" * 70)

# 日志尾部
for ln in tail(LOG, 22):
    print(ln)

print("-" * 70)
if os.path.exists(STATE):
    st = json.load(open(STATE, "r", encoding="utf-8"))
    print("state keys: %s" % list(st.keys()))
    for k, v in st.items():
        if k == "fill" and isinstance(v, dict):
            tot_done = 0
            for kk, vv in v.items():
                d = vv.get("schools_done") or []
                tot_done += len(d)
                print("  %-14s 校 %-5d 新增 %-5d req %d"
                      % (kk, len(d), vv.get("added", 0), vv.get("req", 0)))
            print("  已完成院校合计 %d" % tot_done)
        elif isinstance(v, list):
            print("  %s: list(%d)  tail=%s" % (k, len(v), v[-3:]))
        elif isinstance(v, dict):
            print("  %s: dict(%d)" % (k, len(v)))
        else:
            print("  %s: %r" % (k, v))
else:
    print("<无 state 文件> %s" % STATE)

print("-" * 70)
if os.path.exists(LAND):
    print("落点: %s" % LAND)
    print("体积 %.1f MB  最后写入 %.1f 分钟前" % (
        os.path.getsize(LAND) / 1048576.0, (time.time() - os.path.getmtime(LAND)) / 60.0))
    try:
        d = json.load(open(LAND, "r", encoding="utf-8"))
        mt = d.get("major_toudang", {})
        tot = 0
        rows = []
        for prov, yrs in mt.items():
            y = yrs.get("2026") or {}
            c = sum(len(a) for a in y.values() if isinstance(a, list))
            if c:
                rows.append((prov, c))
                tot += c
        rows.sort(key=lambda x: -x[1])
        print("落点 2026 合计: %d 条（version=%s）" % (tot, d.get("version")))
        for p, c in rows:
            print("   %-6s %6d" % (p, c))
    except Exception as e:
        print("落点解析失败: %r" % (e,))
else:
    print("<无落点文件> %s" % LAND)
