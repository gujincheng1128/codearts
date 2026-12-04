# -*- coding: utf-8 -*-
"""检视 lzk2026 xlsx 结构 + 抽取（校名,组号,投档分,轮次）映射。"""
import io
import os

import openpyxl

SRC = r"D:/opencode/gz/高考/sj/lzk2026"
OUT = []
def p(s=""): OUT.append(str(s))

ROUND_MAP = {
    "bk": ("本科批", None), "tq": ("提前批", None),
    "zc1": ("本科批征集", "第一次"), "zc2": ("本科批征集", "第二次"),
    "zc3": ("本科批征集", "第三次"), "zcZ": ("本科批征集", "最后一次"),
    "zkA": ("专科提前批A段", None), "zk": ("专科批", None),
}

for fn in sorted(os.listdir(SRC)):
    if not fn.endswith(".xlsx"):
        continue
    key = fn.split("_")[0]
    batch, rnd = ROUND_MAP.get(key, (key, None))
    wb = openpyxl.load_workbook(os.path.join(SRC, fn), read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    p("=" * 60)
    p("[%s] 批次=%s 轮次=%s  行数=%d" % (fn, batch, rnd, len(rows)))
    for r in rows[:4]:
        p("   " + " | ".join("" if c is None else str(c)[:22] for c in r))
    wb.close()

io.open("_lzk_probe.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("OK")
