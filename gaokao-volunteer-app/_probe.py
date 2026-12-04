# -*- coding: utf-8 -*-
"""健壮性探针：对 utils / data_loader / exporter / models 的公开函数喂异常入参，
找出会抛未受控异常（非 GaokaoError 家族）的薄弱点。只读探测，不改数据。

用法: python _probe.py
"""
from __future__ import annotations

import math
import os
import sys
import traceback

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
sys.path.insert(0, ROOT)

BAD = (None, "", "   ", 0, -1, 3.5, float("nan"), float("inf"), True, False,
       [], {}, [1, 2], {"a": 1}, object(), b"x", 99999999999999,
       "物理类", "历史类", "黑龙江")

from gaokao_app import utils, data_loader, models  # noqa: E402

TARGETS = [
    (utils, "city_key"), (utils, "is_flag"), (utils, "safe_div"),
    (utils, "classify_tier"), (utils, "normalize_province"),
    (utils, "normalize_category"), (utils, "fuzzy_get"), (utils, "fuzzy_match_key"),
    (utils, "get_latest_score"), (utils, "get_latest_rank"),
    (utils, "dedup_admission"), (utils, "match_province_category"),
    (utils, "make_subject_key"), (utils, "try_subject_permutations"),
    (utils, "compute_quality_score"), (utils, "build_school_tags"),
    (utils, "build_school_tag_symbol"), (utils, "parse_founded_year"),
    (utils, "parse_former_names"), (utils, "primary_rank"),
    (utils, "build_school_facts"), (utils, "format_subject_result"),
    (utils, "format_tier"), (utils, "count_user_records"),
    (utils, "count_plan_records"), (utils, "analyze_trend"),
    (utils, "format_diff"), (utils, "extract_major_data"),
    (data_loader, "_extract_matching_records"), (data_loader, "save_user_data"),
    (data_loader, "save_builtin_data"),
]

SAFE_EXC = (TypeError,)   # 显式允许的: 纯 DWIM 参数错误（但我们要统计它）


def main():
    hits = {}
    for mod, name in TARGETS:
        fn = getattr(mod, name, None)
        if fn is None:
            print("[缺失] %s.%s" % (mod.__name__, name))
            continue
        for bad in BAD:
            for nargs in (1, 2, 3):
                if nargs == 1:
                    args = (bad,)
                elif nargs == 2:
                    args = (bad, bad)
                else:
                    args = (bad, bad, bad)
                try:
                    fn(*args)
                except Exception as e:  # noqa: BLE001
                    cls = type(e).__name__
                    key = (mod.__name__, name, cls)
                    if key not in hits:
                        hits[key] = (nargs, repr(bad)[:40], str(e)[:90])
                    break
    print("=== 异常入参探测结果（未受控异常）===")
    if not hits:
        print("全部通过：所有函数对异常入参均无抛出。")
    for (mod, name, cls), (nargs, bad, msg) in sorted(hits.items()):
        print("  %-14s %-28s %-16s args=%d bad=%s\n      %s" % (
            mod, name, cls, nargs, bad, msg))

    # 专项：不安全除法/序
    print("\n=== 补充专项 ===")
    checks = [
        ("safe_div(1,0)", lambda: utils.safe_div(1, 0)),
        ("safe_div(0,0)", lambda: utils.safe_div(0, 0)),
        ("classify_tier(nan)", lambda: utils.classify_tier(float("nan"))),
        ("is_flag('2')", lambda: utils.is_flag("2")),
        ("city_key(123)", lambda: utils.city_key(123)),
        ("normalize_province(True)", lambda: utils.normalize_province(True)),
        ("match_province_category({'province':'黑龙江'},None,'物理类')",
         lambda: utils.match_province_category({"province": "黑龙江"}, None, "物理类")),
        ("get_latest_score({'scores':{'2026':'abc'}})",
         lambda: utils.get_latest_score({"scores": {"2026": "abc"}})),
        ("count_plan_records(None)", lambda: utils.count_plan_records(None)),
        ("analyze_trend({})", lambda: utils.analyze_trend({})),
    ]
    for label, call in checks:
        try:
            r = call()
            print("  OK   %-58s -> %r" % (label, r))
        except Exception as e:  # noqa: BLE001
            print("  RAISE %-58s -> %s: %s" % (label, type(e).__name__, str(e)[:80]))


if __name__ == "__main__":
    main()
