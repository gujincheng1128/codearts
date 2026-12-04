# -*- coding: utf-8 -*-
"""P3-a: 用官方一分段表回填位次（艺体综合分 + 普通类补漏）。

dry-run:  P3_DRY=1 python p3_fill_rank_artsport.py
"""
import bisect
import io
import json
import math
import os
import re
import shutil
import sys
from collections import Counter

BASE = r"D:/CodeArts/gz/gaokao-volunteer-app"
os.chdir(BASE)
DRY = os.environ.get("P3_DRY") == "1"

maps = json.load(io.open("_yifen_maps.json", encoding="utf-8"))
# 预编译升序表
TBL = {}
for k, pairs in maps.items():
    asc = sorted(pairs, key=lambda x: x[0])
    TBL[k] = ([s for s, _ in asc], [c for _, c in asc])


def rank_of(score, key):
    """返回 (位次, 命中说明)。rule: 最小「大于等于 ceil(S)」的已列分段之累计人数。"""
    if key not in TBL:
        return None, "no_table"
    scores, cums = TBL[key]
    try:
        s = float(score)
    except (TypeError, ValueError):
        return None, "bad_score"
    tgt = int(math.ceil(s - 1e-9))
    idx = bisect.bisect_left(scores, tgt)
    if idx >= len(scores):
        return 1, "above_top"
    return cums[idx], "hit" if scores[idx] == tgt else "gap(%d)" % scores[idx]


def pick_table(cat, subject, group_name):
    """返回 (table_key, note)"""
    gn = group_name or ""
    if cat == "体育类":
        if subject == "历史类":
            return "体育|历史类", ""
        if subject == "物理类":
            return "体育|物理类", ""
        return None, "体育科目未知"
    if cat == "艺术类":
        if subject == "美术与设计类":
            return "美术与设计类", ""
        if subject == "舞蹈类":
            return "舞蹈类", ""
        if subject == "播音与主持类":
            return "播音与主持类", ""
        if subject == "书法类":
            return "书法类", ""
        # 注意：官方 xlsx 的「专业组名称」硬截断在 35 字符，方向后缀可能被切断
        # （如「音乐教育类（声乐主」）→ 用前缀容忍匹配
        if subject == "音乐类":
            if "声乐主" in gn:
                return "音乐类|音乐教育类(声乐主项)", ""
            if "器乐主" in gn:
                return "音乐类|音乐教育类(器乐主项)", ""
            if "不分主副" in gn:
                return "音乐类|音乐教育类(不分主副项)", ""
            if "音乐表演" in gn and "声乐" in gn:
                return "音乐类|音乐表演(声乐方向)", ""
            if "音乐表演" in gn and "器乐" in gn:
                return "音乐类|音乐表演(器乐方向)", ""
            if "音乐教育" in gn:
                return None, "音乐教育方向被官方截断(中外合作/公费师范)"
            return None, "音乐类方向未知"
        if subject == "表导演类":
            if "戏剧影视表演" in gn:
                return "表导演类|戏剧影视表演方向", ""
            if "戏剧影视导演" in gn:
                return "表导演类|戏剧影视导演方向", ""
            if "服装表演" in gn:
                return "表导演类|服装表演方向", ""
            return None, "表导演方向被官方截断"
        return None, "艺术类别未知:" + str(subject)
    return None, "非艺体"


data = json.load(io.open("builtin_data.json", encoding="utf-8-sig"))
y26 = data["toudang_groups"]["黑龙江"]["2026"]
allrows = [r for cat, rows in y26.items() for r in rows]

OUT = []
def p(s=""): OUT.append(str(s))

# ---------- A. 艺体类位次 ----------
p("=" * 70)
p("A. 艺体类位次回填")
p("=" * 70)
st = Counter()
examples = []
for cat in ("艺术类", "体育类"):
    for r in y26.get(cat, []):
        if str(r.get("min_section", "")).strip():
            st["已有位次"] += 1
            continue
        if not str(r.get("min", "")).strip():
            st["无分数"] += 1
            continue
        key, note = pick_table(cat, r.get("subject"), r.get("group_name"))
        if not key:
            st["无法定位表:" + note] += 1
            if not DRY:
                r["rank_note"] = note
            continue
        rk, how = rank_of(r.get("min"), key)
        if rk is None:
            st["算位次失败:" + how] += 1
            continue
        st["命中:" + ("精确" if how == "hit" else "区间")] += 1
        if not DRY:
            r["min_section"] = str(rk)
            r["rank_source"] = "yifen2026_artsport"
            r["rank_table"] = key
            r.pop("rank_note", None)
        if len(examples) < 12:
            examples.append((cat, r.get("name"), r.get("subject"),
                             r.get("min"), rk, key, how))
p("统计: %s" % dict(st))
for e in examples:
    p("   %s %s [%s] 综合分=%s -> 位次=%s  表=%s (%s)" % e)

# ---------- B. 物理/历史类补漏位次 ----------
p()
p("=" * 70)
p("B. 普通类缺位次回填（一分段反查）")
p("=" * 70)
st2 = Counter()
ex2 = []
for cat, key in (("物理类", "普通-物理类"), ("历史类", "普通-历史类")):
    for r in y26.get(cat, []):
        if str(r.get("min_section", "")).strip():
            continue
        if not str(r.get("min", "")).strip():
            st2[cat + ":无分数"] += 1
            continue
        rk, how = rank_of(r.get("min"), key)
        if rk is None:
            st2[cat + ":失败"] += 1
            continue
        st2[cat + ":命中"] += 1
        if not DRY:
            r["min_section"] = str(rk)
            r["rank_source"] = "yifen2026_normal"
        if len(ex2) < 10:
            ex2.append((cat, r.get("name"), r.get("min"), rk, how))
p("统计: %s" % dict(st2))
for e in ex2:
    p("   %s %s 分=%s -> 位次=%s (%s)" % e)

if DRY:
    p()
    p("[DRY-RUN] 未写盘")
else:
    bak = "builtin_data_before_p3rank_20260913.json"
    if not os.path.exists(bak):
        shutil.copy("builtin_data.json", bak)
    tmp = "builtin_data.json.tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, "builtin_data.json")
    p()
    p("[写盘完成] 备份=%s" % bak)

io.open("_p3_rank_report.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("\n".join(OUT))
