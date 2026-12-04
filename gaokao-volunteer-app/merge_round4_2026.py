# -*- coding: utf-8 -*-
"""
2026 黑龙江数据 —— 第四轮补全合并（v3.13.41）

数据源（均为官方龙招港口径，此前未利用）：
  D:\\opencode\\gz\\高考\\sj\\lzk2026\\  16 个分批次投档线文件
    bk = 本科批、tq = 提前批、zc1/zc2/zc3/zcZ/zkA/zk = 专科各段
    字段：科类 | 院校代号 | 院校名称 | 专业组代号 | 专业组名称 | 投档分数 | 单科…

合并策略（保守，只补缺不覆盖）：
  - 判重键 = (科类, 归一化校名, 投档分)：同校同科类不同专业组（分数不同）视为不同记录，
    相比第三轮“同校同科类一律跳过”可多补进同校其它专业组。
  - 位次由《黑龙江省2026年普通高考X类文化课一分段统计表》换算（分数→累计人数）。
  - 已有记录一律不改，避免与 eol 口径冲突。
"""
import os
import re
import shutil
import time

import openpyxl
import xlrd

BASE = os.path.dirname(os.path.abspath(__file__))
BUILTIN = os.path.join(BASE, "builtin_data.json")
SJ = r"D:\opencode\gz\高考\sj"
LZ = os.path.join(SJ, "lzk2026")

RANK_FILES = {
    "物理类": os.path.join(SJ, "黑龙江省2026年普通高考物理类文化课一分段统计表.xls"),
    "历史类": os.path.join(SJ, "黑龙江省2026年普通高考历史类文化课一分段统计表.xls"),
}

# 文件名前缀 → 官方批次
BATCH_MAP = {
    "bk": "本科批",
    "tq": "提前批",
    "zc1": "专科批", "zc2": "专科批", "zc3": "专科批", "zcZ": "专科批",
    "zkA": "专科批", "zk": "专科批",
}


def log(m):
    print(m, flush=True)


def norm(s):
    return re.sub(r"\s+", "", str(s or "")).replace("（", "(").replace("）", ")")


def to_int(v):
    if v in (None, "", "-", "null"):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def load_rank_tables():
    """返回 {科类: (升序分段列表, {分段: 累计人数})}"""
    out = {}
    for cat, fp in RANK_FILES.items():
        if not os.path.exists(fp):
            log(f"  [警告] 缺一分段表 {fp}")
            continue
        sh = xlrd.open_workbook(fp).sheet_by_index(0)
        segs = {}
        for i in range(sh.nrows):
            row = [c.value for c in sh.row(i)]
            if len(row) < 3:
                continue
            m = re.match(r"^(\d+)", str(row[0]).strip())
            if not m:
                continue
            cum = to_int(row[2])
            if cum:
                segs[int(m.group(1))] = cum
        out[cat] = (sorted(segs), segs)
        log(f"  一分段表 {cat}: {len(segs)} 个分段")
    return out


def score_to_rank(tabs, cat, score):
    """分数 → 位次（取 ≤ 分数的最高分段的累计人数）。"""
    if cat not in tabs or score is None:
        return None
    segs, mapping = tabs[cat]
    if not segs:
        return None
    best = None
    for s in segs:
        if s <= score:
            best = s
        else:
            break
    if best is None:
        return mapping[segs[-1]]
    return mapping[best]


def load_official_rows():
    """读取 lzk2026 全部 16 个分批次文件。"""
    rows = []
    per_file = {}
    for fn in sorted(os.listdir(LZ)):
        if not fn.endswith(".xlsx"):
            continue
        prefix = fn.split("_")[0]
        batch = BATCH_MAP.get(prefix, "专科批")
        wb = openpyxl.load_workbook(os.path.join(LZ, fn), read_only=True)
        ws = wb[wb.sheetnames[0]]
        n = 0
        for r in ws.iter_rows(min_row=3, values_only=True):
            if not r or len(r) < 6 or not r[2]:
                continue
            score = to_int(r[5])
            if score is None:
                continue
            rows.append({
                "cat": str(r[0]).strip(),
                "code": str(r[1] or "").strip(),
                "name": str(r[2]).strip(),
                "group_code": str(r[3] or "").strip(),
                "group_name": str(r[4] or "").strip(),
                "min": score,
                "batch": batch,
                "src_file": fn,
            })
            n += 1
        wb.close()
        per_file[fn] = n
        log(f"  {fn}: {n} 行")
    return rows, per_file


def main():
    import orjson

    log("加载 builtin_data.json …")
    with open(BUILTIN, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    builtin = orjson.loads(raw)

    tg26 = builtin.setdefault("toudang_groups", {}).setdefault("黑龙江", {}).setdefault("2026", {})

    stamp = time.strftime("%Y%m%d_%H%M")
    bak = os.path.join(BASE, f"builtin_data.json.bak_before_round4_{stamp}")
    if not os.path.exists(bak):
        shutil.copy(BUILTIN, bak)
        log(f"已备份 → {os.path.basename(bak)}")

    # 现有覆盖索引：(科类, 校名, 投档分)
    covered = set()
    for cat, recs in tg26.items():
        if not isinstance(recs, list):
            continue
        for r in recs:
            if isinstance(r, dict) and r.get("name"):
                s = to_int(r.get("min"))
                if s is not None:
                    covered.add((cat, norm(r["name"]), s))

    tabs = load_rank_tables()
    log("读取官方分批次投档线 …")
    rows, per_file = load_official_rows()
    log(f"  合计 {len(rows)} 条（{len(per_file)} 个文件）")

    added = 0
    skipped = 0
    no_rank = 0
    per_cat = {}
    per_batch = {}

    for r in rows:
        cat = r["cat"]
        if cat not in ("物理类", "历史类"):
            continue
        key = (cat, norm(r["name"]), r["min"])
        if key in covered:
            skipped += 1
            continue
        covered.add(key)  # 官方表内部同校同分组也只入一次
        rank = score_to_rank(tabs, cat, r["min"])
        if not rank:
            no_rank += 1
        rec = {
            "name": r["name"],
            "code": r["code"],
            "group_code": r["group_code"],
            "group_name": r["group_name"],
            "min": r["min"],
            "min_section": rank if rank else "",
            "ranks": str(rank) if rank else "",
            "batch": r["batch"],
            "province": "黑龙江",
            "category": cat,
            "year": 2026,
            "source": "hljea_2026_pctdx",
            "src_file": r["src_file"],
        }
        tg26.setdefault(cat, []).append(rec)
        added += 1
        per_cat[cat] = per_cat.get(cat, 0) + 1
        per_batch[r["batch"]] = per_batch.get(r["batch"], 0) + 1

    log(f"\n官方分批次投档线：新增 {added} 条，已存在跳过 {skipped} 条，无位次 {no_rank} 条")
    log(f"  按科类: {per_cat}")
    log(f"  按批次: {per_batch}")

    tmp = BUILTIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(builtin, option=orjson.OPT_NON_STR_KEYS))
    os.replace(tmp, BUILTIN)
    log("已写回 builtin_data.json")

    for cat in ("物理类", "历史类"):
        log(f"  2026 {cat} 组级合计: {len(tg26.get(cat, []))} 条")


if __name__ == "__main__":
    main()
