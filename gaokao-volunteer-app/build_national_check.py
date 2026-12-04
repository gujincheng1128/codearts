# -*- coding: utf-8 -*-
"""依据《全国普通高等学校名单》核对 2026 年黑龙江省招生录取数据覆盖情况。

产出（xlsx，多 sheet）：
  01_逐校核对总表   全国名单每所院校 → 是否有 2026 黑龙江数据 + 数据概要
  02_专业级明细     2026 黑龙江专业级录取记录（挂接学校标识码）
  03_组级明细       2026 黑龙江组级/院校级投档记录（挂接学校标识码）
  04_无数据名单     名单中在 2026 黑龙江无录取记录的院校
  05_名单外有数据   本地有数据但不在全国名单中的院校（校区/变体/特殊院校）
用法: python build_national_check.py
"""
import json
import os
import re
import sys
import time

import xlrd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = os.path.dirname(os.path.abspath(__file__))
XLS = r"D:\opencode\gz\高考\sj\全国普通高等学校名单.xls"
BUILTIN = os.path.join(BASE, "builtin_data.json")
OUT = os.path.join(BASE, "2026黑龙江招生数据_按全国高校名单核对.xlsx")
JSON_OUT = os.path.join(BASE, "crawl", "national_check_2026.json")


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def norm(s):
    return re.sub(r"\s+", "", str(s or "")).replace("（", "(").replace("）", ")")


def to_int(v):
    if v in (None, "", "-", "null"):
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def read_national():
    wb = xlrd.open_workbook(XLS)
    sh = wb.sheet_by_index(0)
    schools, cur_prov = [], ""
    for i in range(3, sh.nrows):
        row = [c.value for c in sh.row(i)]
        name = str(row[1]).strip() if len(row) > 1 else ""
        if not name:
            m = re.match(r"^(.+?)（\d+所）", str(row[0]).strip())
            if m:
                cur_prov = m.group(1)
            continue
        code = str(row[2]).strip() if len(row) > 2 else ""
        if code.endswith(".0"):
            code = code[:-2]
        schools.append({
            "name": name, "code": code,
            "dept": str(row[3]).strip() if len(row) > 3 else "",
            "loc": str(row[4]).strip() if len(row) > 4 else "",
            "level": str(row[5]).strip() if len(row) > 5 else "",
            "grp_prov": cur_prov,
        })
    return schools


HDR_FILL = PatternFill("solid", fgColor="2F5597")
HDR_FONT = Font(color="FFFFFF", bold=True)
OK_FILL = PatternFill("solid", fgColor="E2EFDA")
NO_FILL = PatternFill("solid", fgColor="FCE4E4")


def write_sheet(ws, headers, rows, widths=None, fill_col=None):
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for r in rows:
        ws.append(r)
    if fill_col:  # (col_index, val, fill)
        ci, val, fill = fill_col
        for ri, r in enumerate(rows, start=2):
            if r[ci] == val:
                for c in range(1, len(headers) + 1):
                    ws.cell(row=ri, column=c).fill = fill
    ws.freeze_panes = "A2"
    for i, h in enumerate(headers, start=1):
        w = (widths or {}).get(h, max(10, min(28, len(str(h)) * 2 + 4)))
        ws.column_dimensions[get_column_letter(i)].width = w


def main():
    import orjson
    log("读取全国普通高等学校名单 …")
    schools = read_national()
    log(f"  全国普通高校 {len(schools)} 所")

    log("加载 builtin_data.json …")
    with open(BUILTIN, "rb") as f:
        builtin = orjson.loads(f.read())
    mt26 = builtin["major_toudang"]["黑龙江"]["2026"]
    tg26 = builtin["toudang_groups"]["黑龙江"]["2026"]

    # ── 数据侧聚合 ──
    mt_by_name, tg_by_name = {}, {}
    for cat, recs in mt26.items():
        for r in recs:
            if isinstance(r, dict) and r.get("name"):
                mt_by_name.setdefault(r["name"], []).append((cat, r))
    for cat, recs in tg26.items():
        for r in recs:
            if isinstance(r, dict) and r.get("name"):
                tg_by_name.setdefault(r["name"], []).append((cat, r))

    code_by_norm = {}
    for s in schools:
        code_by_norm.setdefault(norm(s["name"]), s)

    def summarize(name):
        """返回 (专业级条数, 组级条数, 科类, 批次, 最低分区间, 位次区间, 来源)"""
        mt = mt_by_name.get(name, [])
        tg = tg_by_name.get(name, [])
        scores, ranks = [], []
        for _, r in mt + tg:
            v = to_int(r.get("min"))
            if v:
                scores.append(v)
            s = to_int(r.get("min_section"))
            if s:
                ranks.append(s)
        cats = sorted({c for c, _ in mt + tg})
        batches = sorted({(r.get("batch") or "") for _, r in mt + tg if r.get("batch")})
        srcs = sorted({(r.get("source") or "") for _, r in mt + tg if r.get("source")})
        def rng(v):
            if not v:
                return ""
            return f"{min(v)}" if min(v) == max(v) else f"{min(v)}~{max(v)}"
        return (len(mt), len(tg), "/".join(cats), "/".join(batches)[:60],
                rng(scores), rng(ranks), "/".join(srcs)[:60])

    # ── Sheet1 逐校核对总表 ──
    rows1, hit, miss = [], 0, 0
    matched_data_names = set()
    for s in schools:
        key = norm(s["name"])
        # 精确（归一后）+ 变体（校名+括号/校区）
        data_name = None
        for n in list(mt_by_name) + list(tg_by_name):
            kn = norm(n)
            if kn == key or (kn.startswith(key) and kn[len(key):len(key) + 1] in ("(", "-", "·")) \
                    or (key.startswith(kn) and key[len(kn):len(kn) + 1] in ("(", "-", "·")):
                data_name = n
                break
        if data_name:
            hit += 1
            matched_data_names.add(data_name)
            n_mt, n_tg, cats, batches, srange, rrange, srcs = summarize(data_name)
            rows1.append([s["name"], s["code"], s["loc"], s["level"], s["dept"], "有",
                          n_mt, n_tg, cats, batches, srange, rrange, srcs, data_name])
        else:
            miss += 1
            rows1.append([s["name"], s["code"], s["loc"], s["level"], s["dept"], "无",
                          0, 0, "", "", "", "", "", ""])
    log(f"  名单逐校比对: 有数据 {hit} / 无数据 {miss}")

    # ── Sheet2/3 明细（挂接标识码）──
    def detail_rows(by_name):
        out = []
        for name, items in by_name.items():
            s = code_by_norm.get(norm(name)) or {}
            for cat, r in items:
                out.append([
                    s.get("name", ""), s.get("code", ""), name,
                    r.get("major_name", ""), cat,
                    r.get("batch", "") or r.get("group_name", ""),
                    to_int(r.get("min")), to_int(r.get("min_section")),
                    r.get("source", ""), r.get("year", 2026),
                ])
        out.sort(key=lambda x: (x[1] == "", x[0], x[4], -(x[6] or 0)))
        return out

    rows2 = detail_rows(mt_by_name)
    rows3 = detail_rows(tg_by_name)
    log(f"  明细: 专业级 {len(rows2)} 条 / 组级 {len(rows3)} 条")

    # ── Sheet4 无数据名单 ──
    rows4 = [[r[0], r[1], r[2], r[3], r[4]] for r in rows1 if r[5] == "无"]

    # ── Sheet5 名单外有数据院校 ──
    rows5 = []
    all_data_names = set(mt_by_name) | set(tg_by_name)
    for n in sorted(all_data_names - matched_data_names):
        n_mt, n_tg, cats, batches, srange, rrange, srcs = summarize(n)
        rows5.append([n, len(mt_by_name.get(n, [])), len(tg_by_name.get(n, [])),
                      cats, batches, srange, rrange, srcs])
    log(f"  名单外有数据院校: {len(rows5)}")

    wb = Workbook()
    ws1 = wb.active
    ws1.title = "01_逐校核对总表"
    write_sheet(ws1,
                ["学校名称", "学校标识码", "所在地", "办学层次", "主管部门",
                 "2026黑龙江是否有数据", "专业级条数", "组级条数", "科类", "批次",
                 "最低分区间", "位次区间", "数据来源", "本地数据校名"],
                rows1,
                widths={"学校名称": 30, "主管部门": 22, "批次": 24, "数据来源": 26,
                        "本地数据校名": 26},
                fill_col=(5, "无", NO_FILL))

    ws2 = wb.create_sheet("02_专业级明细")
    write_sheet(ws2, ["名单校名", "学校标识码", "数据校名", "专业名称", "科类",
                      "批次", "最低分", "位次", "来源", "年份"], rows2,
                widths={"名单校名": 26, "数据校名": 26, "专业名称": 26, "来源": 22})

    ws3 = wb.create_sheet("03_组级明细")
    write_sheet(ws3, ["名单校名", "学校标识码", "数据校名", "专业组", "科类",
                      "批次", "最低分", "位次", "来源", "年份"], rows3,
                widths={"名单校名": 26, "数据校名": 26, "专业组": 26, "来源": 22})

    ws4 = wb.create_sheet("04_无2026黑龙江数据")
    write_sheet(ws4, ["学校名称", "学校标识码", "所在地", "办学层次", "主管部门"],
                rows4, widths={"学校名称": 30, "主管部门": 22})

    ws5 = wb.create_sheet("05_名单外有数据院校")
    write_sheet(ws5, ["数据校名", "专业级条数", "组级条数", "科类", "批次",
                      "最低分区间", "位次区间", "来源"], rows5,
                widths={"数据校名": 30, "来源": 26})

    wb.save(OUT)
    log(f"✅ 已生成 {OUT}")

    stats = {"national_total": len(schools), "has_data": hit, "no_data": miss,
             "mt_records": len(rows2), "tg_records": len(rows3),
             "extra_schools": len(rows5)}
    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    log(f"统计: {stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
