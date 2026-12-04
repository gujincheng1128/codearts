# -*- coding: utf-8 -*-
"""第五轮数据补全: gk100.com 文章库 2026 黑龙江组级投档线 → builtin_data.json
策略: 保守只补缺 —— 现有同校同科类不存在的组号新增(batch=本科批);
      已有组不覆盖任何字段; 名单归一化匹配(全角括号/空格)。
"""
import json
import os
import re
import shutil
import sys
import time

APP = r"D:\CodeArts\gz\gaokao-volunteer-app"
RAW = r"D:\AiSof\WorkBuddy\gz\gk100_work\gk100_hlj2026_raw.json"
MAIN = os.path.join(APP, "builtin_data.json")
BACKUP = os.path.join(APP, "builtin_data_before_gk100_20260911.json")
REPORT = os.path.join(APP, "gk100_2026_merge_report.json")

NAME_FIX = str.maketrans({"（": "(", "）": ")", " ": "", "\u3000": ""})


def norm_name(s: str) -> str:
    return re.sub(r"\s+", "", (s or "").translate(NAME_FIX)).lower()


def parse_num(s):
    """'652'→652, '15以内'→15, '—'→None"""
    if s is None:
        return None
    m = re.search(r"\d+", str(s))
    return int(m.group()) if m else None


def parse_group_code(gc: str):
    """'第003组'→'003'; '(深圳)第002组'→'002'; '003组'→'003'; '(04)'→'04'; '(05)(中外合作)'→'05'"""
    if not gc:
        return None
    m = re.search(r"第\s*([0-9A-Za-z]{1,4})\s*组", gc)
    if m:
        return m.group(1).zfill(3) if m.group(1).isdigit() else m.group(1)
    m = re.search(r"[((](\d{2,3})[))]", gc)
    if m:
        return m.group(1).zfill(3) if m.group(1).isdigit() else m.group(1)
    m = re.search(r"(\d{2,3})\s*组", gc)
    if m:
        return m.group(1).zfill(3)
    return None


CAT_MAP = {"物理": "物理类", "历史": "历史类"}

CAMPUS_PAT = re.compile(r"^[（(]([^（）()]{1,12})[）)]")


def resolve_school(school: str, group_raw: str, exist_names: set) -> str:
    """解析校区前缀: '(深圳)第002组' + 哈尔滨工业大学 → 哈尔滨工业大学（深圳）独立校名。
    校区无法匹配已知院校 → 返回 None(跳过, 不污染校本部)。"""
    m = CAMPUS_PAT.match(group_raw or "")
    if not m:
        return school
    campus = m.group(1)
    for cand in (f"{school}({campus})", f"{school}（{campus}）"):
        if norm_name(cand) in exist_names:
            return cand
    # 变体: 校区标注在名字其他位置, 如 'XX大学宣城校区' —— 宽松匹配
    key = norm_name(campus)
    for nn, orig in exist_names.items():
        if key and key in nn and norm_name(school) in nn:
            return orig
    return None


def main():
    raw = json.load(open(RAW, encoding="utf-8"))
    d = json.load(open(MAIN, encoding="utf-8-sig"))
    hlj = d["toudang_groups"]["黑龙江"]["2026"]

    # 现有索引: norm_name -> {cat: {group_code: rec}}; 院校名全集
    exist = {}
    code_by_name = {}  # norm_name -> code(院校招生代码)
    exist_names = {}  # norm_name -> 原始校名
    for cat in ("物理类", "历史类"):
        for rec in hlj.get(cat, []):
            if not isinstance(rec, dict):
                continue
            nn = norm_name(rec.get("name", ""))
            exist.setdefault(nn, {}).setdefault(cat, {})[str(rec.get("group_code") or "")] = rec
            exist_names.setdefault(nn, rec.get("name", ""))
            if rec.get("code"):
                code_by_name.setdefault(nn, rec["code"])
    # 名单校名也纳入匹配全集（校区院校可能暂无数据但名单在册）
    try:
        for s in json.load(open(os.path.join(APP, "schools_moe_2026.json"), encoding="utf-8-sig"))["schools"]:
            exist_names.setdefault(norm_name(s["name"]), s["name"])
    except Exception:
        pass

    stats = {
        "schools_with_data": len(raw),
        "rows_hlj": 0, "rows_parsed": 0,
        "new_schools": 0, "new_groups": 0,
        "filled_min": 0, "filled_sec": 0,
        "skipped_dup": 0, "skipped_conflict": 0, "skipped_nogroup": 0, "skipped_nocat": 0,
        "skipped_campus": 0,
        "new_rows_sample": [],
    }
    new_by_school = {}

    for school, info in raw.items():
        nn_school = norm_name(school)
        header = info.get("header", [])
        # 列定位
        try:
            iprov = next(i for i, h in enumerate(header) if "省份" in h or "高考" in h)
            isub = next(i for i, h in enumerate(header) if "科目" in h)
            igrp = next(i for i, h in enumerate(header) if "专业组" in h or ("组" in h and "批次" not in h))
            ibatch = next((i for i, h in enumerate(header) if "批次" in h and "专业组" not in h), None)
            imin = next(i for i, h in enumerate(header) if "分数" in h)
            isec = next((i for i, h in enumerate(header) if "位次" in h), None)
        except StopIteration:
            continue
        for row in info.get("rows", []):
            stats["rows_hlj"] += 1
            if len(row) <= max(imin, isub):
                continue
            cat = CAT_MAP.get(row[isub])
            if not cat:
                stats["skipped_nocat"] += 1
                continue
            group_raw = row[igrp] if igrp < len(row) else ""
            # 校区归属解析（(深圳)第002组 → 哈尔滨工业大学（深圳））
            target = resolve_school(school, group_raw, exist_names)
            if not target:
                stats["skipped_campus"] += 1
                continue
            nn_target = norm_name(target)
            gc = parse_group_code(group_raw)
            mn = parse_num(row[imin])
            sc = parse_num(row[isec]) if isec is not None and isec < len(row) else None
            if not gc or mn is None:
                stats["skipped_nogroup"] += 1
                continue
            stats["rows_parsed"] += 1
            batch_col = row[ibatch].strip() if ibatch is not None and ibatch < len(row) else ""
            batch = batch_col if batch_col in ("本科批", "专科批") else "本科批"

            school_map = exist.get(nn_target, {})
            cat_map = school_map.setdefault(cat, {})
            rec = cat_map.get(gc)
            if rec is not None:
                # 已有组: 只补空缺
                if not rec.get("min") and mn is not None:
                    rec["min"] = str(mn)
                    rec["source"] = rec.get("source") + "+gk100_2026"
                    stats["filled_min"] += 1
                if not rec.get("min_section") and sc is not None:
                    rec["min_section"] = sc
                    stats["filled_sec"] += 1
                else:
                    stats["skipped_dup"] += 1
                continue
            # 新组
            new_rec = {
                "name": target, "code": code_by_name.get(nn_target, ""),
                "group_code": gc,
                "group_name": f"{target}{cat}第{gc}组",
                "batch": batch, "min": str(mn),
                "min_section": sc if sc is not None else "",
                "ranks": "", "province": "黑龙江",
                "category": cat, "year": "2026",
                "source": "gk100_2026", "subject": cat,
            }
            hlj.setdefault(cat, []).append(new_rec)
            cat_map[gc] = new_rec
            stats["new_groups"] += 1
            new_by_school.setdefault(target, []).append(new_rec)
            if len(stats["new_rows_sample"]) < 15:
                stats["new_rows_sample"].append(new_rec)

    stats["new_schools"] = len(new_by_school)
    stats["new_school_list"] = sorted(new_by_school.keys())

    # 备份 + 原子写回
    if not os.path.exists(BACKUP):
        shutil.copy2(MAIN, BACKUP)
    d["version"] = "3.13.42"
    tmp = MAIN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, MAIN)
    json.dump(stats, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k not in ("new_school_list", "new_rows_sample")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
