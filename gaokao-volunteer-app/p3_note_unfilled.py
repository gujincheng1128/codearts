# -*- coding: utf-8 -*-
"""p3_note_unfilled.py —— 为「官方投档分栏空白」的记录补 data_note 说明

背景：
  官方龙招港《2026年普通高校招生普通本科批平行志愿投档分数线》表中，
  部分专业组（多为艺术类民办院校 / 生源不足院校）的「投档分数」栏**本身即为空白**
  （行内 语数之和/外语 等各列均为 0）。这属于官方口径的「本轮未投出」，
  并非我方抓取遗漏。

  为了在 GUI 中把「数据空洞」与「官方未公布」区分开，给这些记录补 data_note。

口径（严格）：
  仅当 min 为空 AND source 以 hlj_lzk2026_toudang_rank 开头 → 打标。
  绝不动有分数的记录。

用法：
  set P3_DRY=1  → 只统计不落盘
"""
import json
import os
import shutil
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "builtin_data.json")
DRY = os.environ.get("P3_DRY") == "1"

NOTE = "官方投档分数线栏为空白（该专业组本轮未投出/线上生源不足），按官方口径留空"

# 备份文件名带日期
BACKUP = os.path.join(BASE, "builtin_data_before_p3note_20260913.json")


def main():
    with open(DATA, "r", encoding="utf-8-sig") as f:
        d = json.load(f)

    hl = d["toudang_groups"].get("黑龙江", {}).get("2026", {})
    if not hl:
        print("[FAIL] 未取到黑龙江 2026 数据")
        return 2

    hit = 0
    detail = []
    for cat, rows in hl.items():
        for r in rows:
            if r.get("min") not in (None, ""):
                continue
            src = str(r.get("source") or "")
            if not src.startswith("hlj_lzk2026_toudang_rank"):
                continue
            # 已有说明的跳过
            if r.get("data_note"):
                continue
            r["data_note"] = NOTE
            hit += 1
            detail.append((r.get("name"), r.get("group_code"), cat, r.get("batch")))

    print("[统计] 本次打标记录数 = %d" % hit)
    for x in detail[:40]:
        print("   ", " | ".join(str(v) for v in x))

    if DRY:
        print("[DRY] 未落盘")
        return 0

    # 备份 + 原子写
    if not os.path.exists(BACKUP):
        shutil.copyfile(DATA, BACKUP)
        print("[备份] -> %s" % os.path.basename(BACKUP))
    else:
        print("[备份] 已存在，跳过")

    tmp = DATA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, DATA)

    with open(DATA, "r", encoding="utf-8-sig") as f:
        chk = json.load(f)
    n2 = sum(
        1
        for rows in chk["toudang_groups"]["黑龙江"]["2026"].values()
        for r in rows
        if r.get("data_note") == NOTE
    )
    print("[复核] 落盘后带该说明的记录数 = %d" % n2)
    print("[OK] 写入完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
