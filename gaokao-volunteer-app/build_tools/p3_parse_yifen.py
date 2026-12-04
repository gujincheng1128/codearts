# -*- coding: utf-8 -*-
"""P3: 解析 16 个一分段统计表 -> yifen_maps.json

输出结构: { table_key: [[score_int, cum_int], ...] }（按分数降序）
"""
import io
import json
import os

import xlrd

BASE = r"D:/CodeArts/gz/gaokao-volunteer-app"
YF = os.path.join(BASE, "_yifen")

# 附件序号 -> table_key
KEYMAP = {
    1: "普通-历史类", 2: "普通-物理类",
    3: "美术与设计类",
    4: "音乐类|音乐教育类(声乐主项)",
    5: "音乐类|音乐教育类(器乐主项)",
    6: "音乐类|音乐教育类(不分主副项)",
    7: "音乐类|音乐表演(器乐方向)",
    8: "音乐类|音乐表演(声乐方向)",
    9: "舞蹈类",
    10: "播音与主持类",
    11: "表导演类|戏剧影视表演方向",
    12: "表导演类|戏剧影视导演方向",
    13: "表导演类|服装表演方向",
    14: "书法类",
    15: "体育|历史类",
    16: "体育|物理类",
}


def find_header(sh):
    """返回 (header_row, col_score, col_cnt, col_cum)"""
    for r in range(min(sh.nrows, 12)):
        vals = [str(sh.cell_value(r, c)).strip() for c in range(sh.ncols)]
        if "分段" in vals:
            cs = vals.index("分段")
            cc = vals.index("分段人数") if "分段人数" in vals else cs + 1
            cu = vals.index("累计人数") if "累计人数" in vals else cs + 2
            return r, cs, cc, cu
    return None


maps = {}
report = []
for fn in sorted(os.listdir(YF)):
    if not fn.endswith(".xls"):
        continue
    idx = int(fn.split("__")[0])
    key = KEYMAP.get(idx)
    if not key:
        continue
    wb = xlrd.open_workbook(os.path.join(YF, fn))
    sh = wb.sheet_by_index(0)
    h = find_header(sh)
    if not h:
        report.append("%s: 未找到表头" % fn)
        continue
    hr, cs, cc, cu = h
    pairs = []
    for r in range(hr + 1, sh.nrows):
        try:
            s = float(sh.cell_value(r, cs))
            cum = float(sh.cell_value(r, cu))
        except (ValueError, TypeError):
            continue
        if s <= 0 or cum <= 0:
            continue
        pairs.append([int(round(s)), int(round(cum))])
    # 去重保序（按分数降序）
    seen = {}
    for s, cum in pairs:
        seen[s] = cum
    pairs = sorted(seen.items(), key=lambda x: -x[0])
    maps[key] = pairs
    report.append("%-28s 段数=%-4d 最高=%s(累计%s)  最低=%s(累计%s)"
                  % (key, len(pairs), pairs[0][0], pairs[0][1],
                     pairs[-1][0], pairs[-1][1]))

json.dump(maps, io.open(os.path.join(BASE, "_yifen_maps.json"), "w", encoding="utf-8"),
          ensure_ascii=False)
print("\n".join(report))
print("\n共 %d 张表 -> _yifen_maps.json" % len(maps))
