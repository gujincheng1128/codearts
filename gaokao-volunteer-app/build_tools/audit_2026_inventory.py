# -*- coding: utf-8 -*-
"""2026 数据盘点：现有数据包含哪些、缺少哪些（黑龙江为主，兼顾全国）。

只读分析，不修改任何文件。
"""
import collections
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
MAIN = "builtin_data.json"

out = []
def p(s=""):
    out.append(str(s))
    print(s, flush=True)


d = json.load(open(MAIN, encoding="utf-8-sig"))

p("=" * 72)
p("一、主数据总览")
p("=" * 72)
p(f"数据文件        : builtin_data.json")
p(f"文件体积        : {os.path.getsize(MAIN)/1048576:.1f} MB")
p(f"数据内 version  : {d.get('version')}")
tg_all = d.get("toudang_groups", {})
mt_all = d.get("major_toudang", {})
sdb = d.get("school_database", {})
p(f"院校库          : source={sdb.get('source')} total={sdb.get('total')} all={len(sdb.get('all') or [])}")
p(f"覆盖省份        : toudang_groups {len(tg_all)} 个 / major_toudang {len(mt_all)} 个")

# 各省年份覆盖
p()
p("各省「组级 / 专业级」年份覆盖矩阵（★=有数据）：")
p(f"{'省份':<6}{'组级年份':<28}{'专业级年份':<28}")
for prov in sorted(set(tg_all) | set(mt_all)):
    ty = sorted(tg_all.get(prov, {}).keys()) if isinstance(tg_all.get(prov), dict) else []
    my = sorted(mt_all.get(prov, {}).keys()) if isinstance(mt_all.get(prov), dict) else []
    p(f"{prov:<6}{('/'.join(ty) or '—'):<28}{('/'.join(my) or '—'):<28}")

# ── 黑龙江 2026 ──
p()
p("=" * 72)
p("二、黑龙江 2026 —— 已包含哪些")
p("=" * 72)
tg26 = tg_all.get("黑龙江", {}).get("2026", {})
mt26 = mt_all.get("黑龙江", {}).get("2026", {})

total_tg = sum(len(v) for v in tg26.values() if isinstance(v, list))
total_mt = sum(len(v) for v in mt26.values() if isinstance(v, list))
p(f"组级记录合计    : {total_tg}   分科类: " +
  ", ".join(f"{k} {len(v)}" for k, v in tg26.items() if isinstance(v, list)))
p(f"专业级记录合计  : {total_mt}   分科类: " +
  ", ".join(f"{k} {len(v)}" for k, v in mt26.items() if isinstance(v, list)))


def tg_stats(cat, arr):
    n = len(arr)
    no_min = sum(1 for r in arr if not r.get("min"))
    no_sec = sum(1 for r in arr if not r.get("min_section"))
    no_batch = sum(1 for r in arr if not str(r.get("batch") or "").strip())
    no_gc = sum(1 for r in arr if not str(r.get("group_code") or "").strip())
    return n, no_min, no_sec, no_batch, no_gc


p()
p("组级数据完整度（黑龙江 2026）：")
p(f"{'科类':<8}{'记录':<7}{'缺分数':<8}{'缺位次':<8}{'缺批次':<8}{'缺组号':<8}")
for cat in ("物理类", "历史类"):
    arr = tg26.get(cat, [])
    if not arr:
        continue
    n, a, b, c, e = tg_stats(cat, arr)
    p(f"{cat:<8}{n:<7}{a:<8}{b:<8}{c:<8}{e:<8}")

p()
p("组级批次分布（黑龙江 2026）：")
bc = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in tg26.get(cat, []):
        bc[(r.get("batch") or "(空/未标批次)")] += 1
for b, c in bc.most_common():
    p(f"  {b:<22} {c}")

p()
p("组级数据来源分布（黑龙江 2026）：")
sc = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in tg26.get(cat, []):
        src = str(r.get("source") or "?")
        for part in src.split("+"):
            if part.strip():
                sc[part.strip()] += 1
for s, c in sc.most_common(12):
    p(f"  {s:<28} {c}")

# 覆盖院校
tg_names = set()
for cat in ("物理类", "历史类"):
    for r in tg26.get(cat, []):
        if r.get("name"):
            tg_names.add(r["name"])
mt_names = set()
for cat in mt26:
    for r in mt26[cat]:
        if isinstance(r, dict) and r.get("name"):
            mt_names.add(r["name"])
cov = tg_names | mt_names
p()
p(f"组级覆盖院校    : {len(tg_names)} 所")
p(f"专业级覆盖院校  : {len(mt_names)} 所")
p(f"2026 综合覆盖   : {len(cov)} 所（组级 ∪ 专业级）")

# ── 全国名单核对 ──
p()
p("=" * 72)
p("三、对照全国高校名单 —— 缺少哪些")
p("=" * 72)
moe = []
try:
    moe = json.load(open("schools_moe_2026.json", encoding="utf-8-sig"))["schools"]
except Exception as e:
    p(f"（未能读取 schools_moe_2026.json: {e}）")

if moe:
    NAME_FIX = str.maketrans({"（": "(", "）": ")", " ": "", "\u3000": ""})

    def norm(s):
        return re.sub(r"\s+", "", (s or "").translate(NAME_FIX)).lower()

    moe_norm = {norm(s["name"]): s for s in moe}
    cov_norm = {norm(n) for n in cov}
    hit = [moe_norm[k] for k in moe_norm if k in cov_norm]
    miss = [v for k, v in moe_norm.items() if k not in cov_norm]
    outside = [n for n in cov if norm(n) not in moe_norm]
    p(f"全国名单（截至2026-06-17）: {len(moe)} 所")
    p(f"  名单内已覆盖 2026 黑龙江 : {len(hit)} 所 ({len(hit)/len(moe)*100:.1f}%)")
    p(f"  名单内【尚无数据】       : {len(miss)} 所")
    p(f"  名单外（军校/分校区/变体）: {len(outside)} 所")

    lvl = collections.Counter((m.get("level") or m.get("level_name") or "?") for m in miss)
    p()
    p("  无数据院校层次分布: " + ", ".join(f"{k} {v}" for k, v in lvl.most_common()))

    prov_cnt = collections.Counter()
    for m in miss:
        nm = m.get("name") or ""
        if "黑龙江" in nm or "哈尔滨" in nm or "齐齐哈尔" in nm or "大庆" in nm or "牡丹江" in nm \
           or "佳木斯" in nm or "绥化" in nm or "黑河" in nm or "鸡西" in nm or "鹤岗" in nm \
           or "双鸭山" in nm or "伊春" in nm or "七台河" in nm or "大兴安岭" in nm:
            prov_cnt["省内院校"] += 1
    p(f"  无数据院校中【省内院校】: {prov_cnt.get('省内院校', 0)} 所（应为 0，若>0 说明有遗漏）")

    # 名单外明细
    p()
    p("  名单外院校示例（前 20）: " + "、".join(sorted(outside)[:20]))

# ── 专业级完整度 ──
p()
p("=" * 72)
p("四、专业级（黑龙江 2026）完整度")
p("=" * 72)
p(f"{'科类':<8}{'记录':<8}{'缺分数':<8}{'缺位次':<8}{'缺批次':<8}")
for cat in ("物理类", "历史类"):
    arr = mt26.get(cat, [])
    if not arr:
        continue
    n = len(arr)
    a = sum(1 for r in arr if not r.get("min"))
    b = sum(1 for r in arr if not r.get("min_section"))
    c = sum(1 for r in arr if not str(r.get("batch") or "").strip())
    p(f"{cat:<8}{n:<8}{a:<8}{b:<8}{c:<8}")

# 专业级批次
p()
p("专业级批次分布: ")
bc2 = collections.Counter()
for cat in ("物理类", "历史类"):
    for r in mt26.get(cat, []):
        bc2[(r.get("batch") or "(空)")] += 1
for b, c in bc2.most_common(10):
    p(f"  {b:<22} {c}")

# ── 其它结构 ──
p()
p("=" * 72)
p("五、辅助数据模块")
p("=" * 72)
st = d.get("score_tables", {}).get("黑龙江", {})
p(f"score_tables.黑龙江 : 年份 {sorted(st.keys()) if isinstance(st, dict) else '—'}")
ap = d.get("admission_plans", {}).get("黑龙江", {})
if isinstance(ap, dict):
    tot = sum(len(v) for v in ap.values() if isinstance(v, list))
    p(f"admission_plans.黑龙江: 键 {list(ap.keys())[:8]} 行数 {tot}")
cs = d.get("control_scores", {})
if "黑龙江" in cs:
    p(f"control_scores.黑龙江: {json.dumps(cs['黑龙江'], ensure_ascii=False)[:220]}")

PY = os.path.join(BASE, "build_tools", "audit_2026_inventory_report.txt")
with open(PY, "w", encoding="utf-8") as f:
    f.write("\n".join(out))
p()
p(f"[报告已存: {PY}]")
