# -*- coding: utf-8 -*-
"""P2: 统一同组多分口径

对每组 (科类, 院校, 组号, 细批次)：
1. 来源优先级：官方龙招港体系 > gaokao.cn(eol) > 第三方(gk100)
2. 主分 = 最高优先级里分数最高的一条（多轮投档时取首轮高分）
3. 其它分数写入主记录的 alt_scores（保留证据，不丢信息）
4. 只保留主记录，消除"同组多分"歧义
"""
import os, re, json, shutil, datetime, collections

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
DATA = os.path.join(APP, "builtin_data.json")
stamp = datetime.datetime.now().strftime("%Y%m%d")

PRIORITY = {
    # 官方（黑龙江招生考试院 / 龙招港）
    "hljea_2026_pctdx": 0, "hljea_2026_zyztdx": 0, "hljea_zj": 0,
    "hlj_lzk2026_toudang_rank": 0, "hlj_lzk2026_junjing": 0,
    "lzk_hl_cn": 0, "龙招港2026征集投档线": 0, "lzk2026_artsport": 0,
    # gaokao.cn
    "eol_gkcx_r6_2026": 1, "eol_gkcx_2026": 1,
    # 第三方
    "gk100_2026": 2,
}
DEFAULT_PRI = 3

def num(v):
    try:
        f = float(v)
        return int(f) if f == int(f) else f
    except (TypeError, ValueError):
        return None

def fine_batch(r):
    lb = str(r.get("local_batch_name") or "").strip()
    return lb or str(r.get("batch") or "").strip()

d = json.load(open(DATA, encoding="utf-8-sig"))
tg = d["toudang_groups"]["黑龙江"]["2026"]

bak = os.path.join(APP, f"builtin_data_before_p2_{stamp}.json")
if not os.path.exists(bak):
    shutil.copy2(DATA, bak); print("已备份 ->", os.path.basename(bak))

stat = collections.Counter()
resolved = []           # 差异台账
before_total = 0

for cat in list(tg.keys()):
    arr = tg.get(cat, [])
    if not isinstance(arr, list):
        continue
    before_total += len(arr)
    groups = collections.defaultdict(list)
    keep_other = []      # 无组号记录原样保留
    for r in arr:
        if not isinstance(r, dict):
            continue
        gc = str(r.get("group_code") or "").strip()
        if not gc:
            keep_other.append(r)
            continue
        # 判重维度含「院校代号」：同校名下多代号（本部/专项/预科）组号独立编号
        groups[(r.get("name", ""), str(r.get("code") or "").strip(), gc, fine_batch(r))].append(r)

    new_arr = list(keep_other)
    for key, recs in groups.items():
        if len(recs) == 1:
            new_arr.append(recs[0])
            continue
        stat["multi_groups"] += 1
        # 排序：优先级升序，分数降序
        ranked = sorted(recs, key=lambda r: (PRIORITY.get(str(r.get("source") or ""), DEFAULT_PRI),
                                             -(num(r.get("min")) or 0)))
        main = dict(ranked[0])
        alt = []
        seen_scores = {num(main.get("min"))}
        for r in ranked[1:]:
            s = num(r.get("min"))
            if s is None or s in seen_scores:
                stat["dropped_exact_dup"] += 1
                continue
            seen_scores.add(s)
            alt.append({"score": s, "section": r.get("min_section"),
                        "source": str(r.get("source") or "(空)"),
                        "batch": r.get("batch")})
            stat["alt_kept"] += 1
        if alt:
            main["alt_scores"] = alt
        # 记录有真实分歧的（两个不同来源给出不同分）
        srcs = {str(r.get("source") or "(空)") for r in recs}
        if len(srcs) > 1 or len(alt) > 0:
            resolved.append({"cat": cat, "name": key[0], "code": key[1], "group_code": key[2], "batch": key[3],
                             "kept": {"score": num(main.get("min")), "source": str(main.get("source") or "(空)")},
                             "alt": alt})
        stat["groups_collapsed"] += 1
        stat["records_removed"] += len(recs) - 1
        new_arr.append(main)
    tg[cat] = new_arr

after_total = sum(len(tg[c]) for c in tg if isinstance(tg.get(c), list))
print("=== P2 统一结果 ===")
for k, v in stat.most_common():
    print(f"   {k}: {v}")
print(f"\n记录数: {before_total} -> {after_total}  (净减 {before_total - after_total})")
print("有差异并已归一的组:", len(resolved))

# 一致性复查
bad = 0
for cat in ("物理类", "历史类", "艺术类", "体育类"):
    idx = collections.defaultdict(set)
    for r in tg.get(cat, []):
        if not isinstance(r, dict): continue
        gc = str(r.get("group_code") or "").strip()
        if not gc: continue
        s = num(r.get("min"))
        if s is not None:
            idx[(r.get("name", ""), str(r.get("code") or "").strip(), gc, fine_batch(r))].add(s)
    dup = {k: v for k, v in idx.items() if len(v) > 1}
    if dup:
        bad += len(dup)
        print(f"   残留冲突 [{cat}]: {len(dup)} 组, 样例 {list(dup.items())[:3]}")
print("残留同组多分:", bad)

d["version"] = "3.13.45"
DRY = os.environ.get("P2_DRY") == "1"
if DRY:
    print("\n[DRY-RUN] 未写回。前 8 条归一样本:")
    for x in resolved[:8]:
        print("   ", json.dumps(x, ensure_ascii=False)[:220])
else:
    tmp = DATA + ".tmp"
    try:
        import orjson; open(tmp, "wb").write(orjson.dumps(d))
    except ImportError:
        json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, DATA)
    json.dump(resolved, open(os.path.join(APP, "p2_resolved_report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("已写回, MB:", round(os.path.getsize(DATA) / 1048576, 1))
