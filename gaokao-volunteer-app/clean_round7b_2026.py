# -*- coding: utf-8 -*-
"""清洗补遗（v3.13.44 第二轮）：major_name 空格伪影归一 + 剩余归属/垃圾行处理。

- 去掉 major_name 中的空白字符（源表格 OCR 伪影，如 '监狱 学'→'监狱学'、'人文科 学验班'→'人文科学试验班'）
- 归一后仍命中警校专业关键词的『昆山杜克大学』记录 → 中央司法警官学院
- major_name 为空或 '第组' 的垃圾行删除
备份 + 原子写回。
"""
import json
import os
import re
import shutil
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)
MAIN = "builtin_data.json"
BACKUP = "builtin_data_before_clean_round7b_20260913.json"


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


POLICE_KW = ("监狱学", "司法警察学", "安全防范工程", "数据警务技术", "侦查学")


def main():
    import orjson
    with open(MAIN, "rb") as f:
        d = orjson.loads(f.read())
    if not os.path.exists(BACKUP):
        shutil.copy2(MAIN, BACKUP)
        log(f"已备份 → {BACKUP}")

    mt26 = d["major_toudang"]["黑龙江"]["2026"]
    names_fixed = reassigned = dropped = 0

    for cat in list(mt26.keys()):
        keep = []
        for r in mt26.get(cat, []):
            if not isinstance(r, dict):
                keep.append(r)
                continue
            maj = str(r.get("major_name") or "")
            clean = re.sub(r"\s+", "", maj)
            if clean != maj:
                r["major_name"] = clean
                names_fixed += 1
            # 垃圾行
            if r.get("name") == "昆山杜克大学" and clean in ("", "第组"):
                dropped += 1
                continue
            # 归一后仍命中警校专业
            if r.get("name") == "昆山杜克大学" and any(k in clean for k in POLICE_KW):
                r["name"] = "中央司法警官学院"
                r["source"] = str(r.get("source") or "") + "+归属修复"
                r["group_name"] = f"中央司法警官学院{cat}{r.get('group_code') or ''}"
                reassigned += 1
            keep.append(r)
        mt26[cat] = keep

    st = {"mt_major_name_cleaned": names_fixed, "mt_reassigned": reassigned,
          "mt_garbage_dropped": dropped,
          "mt_total": sum(len(mt26.get(c, [])) for c in ("物理类", "历史类"))}

    tmp = MAIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(d))
    os.replace(tmp, MAIN)
    log("✅ 完成：" + json.dumps(st, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
