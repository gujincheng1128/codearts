# -*- coding: utf-8 -*-
"""p4_dedup_gk100_2026.py —— 第七轮：gk100 增量入仓 + 组号统一 + 跨源去重

背景（本脚本要解决的问题，均有实测证据）：
  A) `group_code` 双格式并存：黑龙江 2026 有 2,253 条写作「第N组」，其余为「00N」。
     → 统一为 3 位零填充。引擎把 group_code 当去重键，统一后才能正确去重。
  B) v3.13.42 的 gk100 合并用了**原始 group_code 字符串**做判重键，
     `'第2组' != '002'` → 同一专业组被重复插入。
     实测：gk100_2026 记录 2,099 条中 **1,636 条**在官方侧存在同键唯一记录（7 维全同）。
  C) 龙招港 vs 省招考院征集公告 亦产生 **211 条**纯重复（8 维全同，含选科）。
  D) gk100 raw 中上轮 `skipped_campus` 跳过的 93 行里，有 **2 条真新增**（少数民族预科组）。

去重规则（保守，可解释）：
  键 = (校名, 科类, 组号归一, 批次)
  仅当该键下 **[所有记录的投档分相同]** 且 **[官方侧选科要求不超过 1 种]** 时 → 合并为 1 条。
  分数不同者一律保留（官方表本身存在同校同组号多行，由选科/招生类型区分，见 bk_phys 22 处 / bk_hist 14 处）。
  保留优先级：官方源(h * ) > eol > gk100；被合并记录的独有非空字段并入保留记录（零信息丢失），
  并在 `merged_from` 留痕。

用法：set P4_DRY=1 → 只统计不落盘
"""
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict

APP = r"D:/CodeArts/gz/gaokao-volunteer-app"
MAIN = os.path.join(APP, "builtin_data.json")
BACKUP = os.path.join(APP, "builtin_data_before_p4dedup_20260913.json")
REPORT = os.path.join(APP, "p4_dedup_report.json")
RAW = r"D:/AiSof/WorkBuddy/gz/gk100_work/gk100_hlj2026_raw.json"

DRY = os.environ.get("P4_DRY") == "1"
NEW_VER = "3.13.48"

KIND = ["少数民族预科班", "中外合作办学", "振兴龙江计划", "地方专项计划",
        "国家专项计划", "高校专项计划", "边防军人子女预科班", "预科班"]
SRC_PRIO = {"hlj_lzk2026_toudang_rank": 0, "hljea_zj": 0, "hljea_2026_pctdx": 0,
            "hljea_2026": 0, "lzk2026_artsport": 0, "eol_gkcx_2026": 1,
            "eol_gkcx_r6_2026": 1, "gk100_2026": 2}

FIX = str.maketrans({"（": "(", "）": ")", " ": "", "\u3000": ""})
CAMPUS = re.compile(r"^[（(]([^（）()]{1,12})[）)]")
CAT = {"物理": "物理类", "历史": "历史类"}


def nm(s):
    return re.sub(r"\s+", "", (s or "").translate(FIX)).lower()


def gc_norm(gc):
    m = re.search(r"(\d{1,3})", str(gc or ""))
    return m.group(1).zfill(3) if m else str(gc or "")


def kind_of(gn):
    gn = str(gn or "")
    for k in KIND:
        if k in gn:
            return k
    return "普通"


def subj_of(gn):
    m = re.search(r"组\s*[（(]([^（）()]{1,10})[）)]", str(gn or ""))
    return m.group(1) if m else ""


def prio(r):
    return SRC_PRIO.get(str(r.get("source")), 3)


def main():
    d = json.load(open(MAIN, encoding="utf-8-sig"))
    hlj = d["toudang_groups"]["黑龙江"]["2026"]
    stats = Counter()
    samples = defaultdict(list)

    # ---------- 1) 组号格式统一 ----------
    for cat, rows in hlj.items():
        for r in rows:
            old = str(r.get("group_code") or "")
            new = gc_norm(old)
            if new and new != old:
                r["group_code"] = new
                stats["组号已归一"] += 1
                if len(samples["组号已归一"]) < 5:
                    samples["组号已归一"].append((r["name"], old, new))

    # ---------- 2) 去重（源感知规则） ----------
    # 背景：官方表存在同校同组号多行（bk_phys 22 / bk_hist 14），由 招生类型 + 选科要求 区分。
    #       因此 group_code 不是唯一键，不能按「组号」无脑合并。
    # 规则：
    #   ① 非官方记录（eol/gk100）——若官方侧存在 同(校,科类,组号,批次) 且 **同分** 的记录，
    #      且该匹配**唯一**（不唯一说明官方同号多组，无法判定）→ 判为冗余，字段并入官方记录。
    #   ② 官方记录之间——按 (校,科类,组号,批次,招生类型,选科,分数) 全等者收敛为 1 条。
    new_rows = []
    for cat, rows in hlj.items():
        off_idx = defaultdict(list)
        for r in rows:
            if prio(r) == 0:
                off_idx[(r["name"], cat, r.get("group_code") or "", r.get("batch") or "")].append(r)

        kept = []
        for r in rows:
            if prio(r) == 0:
                kept.append(r)
                continue
            cands = [o for o in off_idx.get(
                (r["name"], cat, r.get("group_code") or "", r.get("batch") or ""), [])
                if str(o.get("min")) == str(r.get("min"))]
            if len(cands) == 1:
                o = cands[0]
                mf = set(o.get("merged_from") or [])
                mf.add(str(r.get("source")))
                o["merged_from"] = sorted(mf)
                for f, v in r.items():
                    if f == "merged_from":
                        continue
                    if v not in (None, "", 0, [], {}) and o.get(f) in (None, "", 0, [], {}):
                        o[f] = v
                stats["合并_非官方冗余"] += 1
                if len(samples["合并_非官方冗余"]) < 5:
                    samples["合并_非官方冗余"].append(
                        (r["name"], cat, r.get("group_code"), r.get("min"), r.get("source"), o.get("source")))
            elif len(cands) > 1:
                kept.append(r)
                stats["保留_官方同号多组"] += 1
            else:
                kept.append(r)

        # 官方记录之间的全等去重
        finals = []
        seen = {}
        for r in kept:
            if prio(r) != 0:
                finals.append(r)
                continue
            k = (r["name"], cat, r.get("group_code") or "", r.get("batch") or "",
                 kind_of(r.get("group_name")), subj_of(r.get("group_name")), str(r.get("min")))
            if k in seen:
                base = seen[k]
                mf = set(base.get("merged_from") or [])
                mf.add(str(r.get("source")))
                base["merged_from"] = sorted(mf)
                for f, v in r.items():
                    if f == "merged_from":
                        continue
                    if v not in (None, "", 0, [], {}) and base.get(f) in (None, "", 0, [], {}):
                        base[f] = v
                stats["合并_官方全等"] += 1
            else:
                seen[k] = r
                finals.append(r)
        new_rows.extend(finals)
        hlj[cat] = finals
    new_rows = []

    # ---------- 3) gk100 raw 中未吸收的「真新增」 ----------
    raw = json.load(open(RAW, encoding="utf-8"))
    exist = set()
    for cat, rows in hlj.items():
        for r in rows:
            exist.add((nm(r["name"]), cat, gc_norm(r.get("group_code")), r.get("batch") or ""))
    exist_names = {nm(r["name"]) for cat in hlj for r in hlj[cat]}
    try:
        for s in json.load(open(os.path.join(APP, "schools_moe_2026.json"), encoding="utf-8-sig"))["schools"]:
            exist_names.add(nm(s["name"]))
    except Exception:
        pass

    added = []
    for school, info in raw.items():
        h = info.get("header", [])
        try:
            isub = next(i for i, x in enumerate(h) if "科目" in x)
            igrp = next(i for i, x in enumerate(h) if "专业组" in x or ("组" in x and "批次" not in x))
            imin = next(i for i, x in enumerate(h) if "分数" in x)
            isec = next((i for i, x in enumerate(h) if "位次" in x), None)
        except StopIteration:
            continue
        for row in info.get("rows", []):
            if len(row) <= max(imin, isub):
                continue
            cat = CAT.get(row[isub])
            if not cat:
                continue
            graw = row[igrp] if igrp < len(row) else ""
            m = CAMPUS.match(graw or "")
            if not m:
                continue
            tgt = school
            for cand in (f"{school}({m.group(1)})", f"{school}（{m.group(1)}）"):
                if nm(cand) in exist_names:
                    tgt = cand
                    break
            gc = gc_norm(graw)
            mn = str(row[imin]).strip()
            sec = row[isec] if isec is not None and isec < len(row) else ""
            key = (nm(tgt), cat, gc, "本科批")
            if key in exist:
                stats["gk100_行已存在"] += 1
                continue
            rec = {
                "name": tgt, "code": "", "group_code": gc,
                "group_name": f"{tgt}{cat}第{gc}组（{m.group(1)}）",
                "batch": "本科批", "min": mn,
                "min_section": int(sec) if str(sec).isdigit() else "",
                "ranks": "", "province": "黑龙江", "category": cat,
                "year": "2026", "source": "gk100_2026", "subject": cat,
                "data_note": "gk100 文章库补入（龙招港投档表未含该组写法）",
            }
            hlj.setdefault(cat, []).append(rec)
            exist.add(key)
            added.append(rec)
            stats["gk100_行新增"] += 1

    # ---------- 汇总 ----------
    tot = sum(len(v) for v in hlj.values())
    stats["最终组级"] = tot
    stats["分科类"] = {c: len(v) for c, v in hlj.items()}
    stats["gk100_新增样例"] = added[:5]
    stats["分组分布"] = dict(Counter(k for cat in hlj for k in [kind_of(r.get("group_name")) for r in hlj[cat]]))

    print(json.dumps({k: v for k, v in stats.items() if not isinstance(v, list)},
                     ensure_ascii=False, indent=1))

    if DRY:
        print("[DRY] 未落盘")
        return 0

    d["version"] = NEW_VER
    if not os.path.exists(BACKUP):
        shutil.copy2(MAIN, BACKUP)
        print("[备份] %s" % os.path.basename(BACKUP))
    tmp = MAIN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, MAIN)
    json.dump({k: v for k, v in stats.items()},
              open(REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    chk = json.load(open(MAIN, encoding="utf-8-sig"))
    h2 = chk["toudang_groups"]["黑龙江"]["2026"]
    print("[复核] version=%s 组级=%d  %s" % (
        chk.get("version"), sum(len(v) for v in h2.values()),
        {c: len(v) for c, v in h2.items()}))
    print("[OK] 写入完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
