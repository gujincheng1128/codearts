# -*- coding: utf-8 -*-
"""数据质检修复（v3.13.44）：黑龙江 2026 校名/归属清洗。

修复项（均为改名/改归属，**不删除任何有效记录**）：
  A) 数据内 version 字段 → 与 APP_VERSION 同步
  B) 校名括号归一：半角 () → 全角（）（与教育部名单一致），不改记录数、不去重
  C) 残串校名修复（19 条）：
       '长春工业大学人文信息学3169吉林动画学' → '长春工业大学人文信息学院'
       '西师范大学科学技术学3715四川文化艺术学' → '四川文化艺术学院'
  D) 归属错配修复：'昆山杜克大学' 名下 24 条教务警类专业 → '中央司法警官学院'
     （证据：专业组号 第4-8组/第1-3组 与中央司法警官学院完全一致；专业均为警校专业）
     含「试验班」的记录保留在昆山杜克大学；仅删除 major_name 为空的垃圾行。

备份 + 原子写回。不做去重（不同批次/来源的同组号属合法记录）。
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
BACKUP = "builtin_data_before_clean_round7_20260913.json"
NEW_VERSION = "3.13.44"


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def norm_name(s):
    """半角括号→全角，去除空白；保留全角括号"""
    return re.sub(r"\s+", "", (s or "").translate(str.maketrans({"(": "（", ")": "）"})))


REPAIR_NAME = {
    "长春工业大学人文信息学3169吉林动画学": "长春工业大学人文信息学院",
    "西师范大学科学技术学3715四川文化艺术学": "四川文化艺术学院",
}
POLICE_MAJOR_KW = ("监狱学", "司法警察学", "安全防范工程", "数据警务技术", "侦查学")


def main():
    import orjson
    log("加载 builtin_data.json …")
    with open(MAIN, "rb") as f:
        d = orjson.loads(f.read())
    if not os.path.exists(BACKUP):
        shutil.copy2(MAIN, BACKUP)
        log(f"已备份 → {BACKUP}")

    tg26 = d["toudang_groups"]["黑龙江"]["2026"]
    mt26 = d["major_toudang"]["黑龙江"]["2026"]
    st = {}

    # ── B) 组级校名归一 ──
    n = 0
    for cat in ("物理类", "历史类"):
        for r in tg26.get(cat, []):
            if not isinstance(r, dict):
                continue
            old = r.get("name") or ""
            new = norm_name(old)
            if new != old:
                r["name"] = new
                n += 1
            if r.get("group_name"):
                r["group_name"] = norm_name(r["group_name"])
    st["tg_name_normalized"] = n

    # ── B/D) 专业级校名归一 + 残串修复 + 归属修复 ──
    n2 = fixed = reassigned = dropped = 0
    for cat in list(mt26.keys()):
        keep = []
        for r in mt26.get(cat, []):
            if not isinstance(r, dict):
                keep.append(r)
                continue
            old = r.get("name") or ""
            new = norm_name(old)
            if new != old:
                n2 += 1
            r["name"] = new
            if r.get("group_name"):
                r["group_name"] = norm_name(r["group_name"])

            nm = r["name"]
            maj = str(r.get("major_name") or "").strip()

            if nm == "昆山杜克大学" and not maj:
                dropped += 1
                continue

            if nm in REPAIR_NAME:
                r["name"] = REPAIR_NAME[nm]
                nm = r["name"]
                fixed += 1

            if nm == "昆山杜克大学" and any(k in maj for k in POLICE_MAJOR_KW):
                r["name"] = "中央司法警官学院"
                r["source"] = str(r.get("source") or "") + "+归属修复"
                r["group_name"] = f"中央司法警官学院{cat}{r.get('group_code') or ''}"
                reassigned += 1
            keep.append(r)
        mt26[cat] = keep
    st["mt_name_normalized"] = n2
    st["mt_name_repaired"] = fixed
    st["mt_reassigned"] = reassigned
    st["mt_garbage_dropped"] = dropped

    # ── A) 版本字段 ──
    st["version_before"] = d.get("version")
    d["version"] = NEW_VERSION

    st["after"] = {
        "tg": {c: len(tg26.get(c, [])) for c in ("物理类", "历史类")},
        "mt": {c: len(mt26.get(c, [])) for c in ("物理类", "历史类")},
    }
    st["after"]["tg_total"] = sum(st["after"]["tg"].values())
    st["after"]["mt_total"] = sum(st["after"]["mt"].values())

    tmp = MAIN + ".tmp"
    with open(tmp, "wb") as f:
        f.write(orjson.dumps(d))
    os.replace(tmp, MAIN)
    log(f"✅ 已写回 {MAIN} ({os.path.getsize(MAIN)/1048576:.1f} MB)")
    json.dump(st, open("clean_round7_report.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    log(json.dumps(st, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
