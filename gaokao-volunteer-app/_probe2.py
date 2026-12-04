# -*- coding: utf-8 -*-
"""健壮性探针 2：GaokaoEngine（轻量数据）+ exporter 的边界入参探测。

用空/最小 builtin 结构构造引擎，避免加载 166MB 主数据；只读探测。
"""
from __future__ import annotations

import sys

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
sys.path.insert(0, ROOT)

from gaokao_app.engine import GaokaoEngine  # noqa: E402

MIN = {
    "provinces": {
        "黑龙江": {"categories": ["物理类", "历史类"],
                  "control_scores": {"物理类": {"2026": {"本科批": 360}}}},
    },
    "school_database": {"total": 0, "all": []},
    "score_tables": {},
    "sample_data": {"admission": {}, "schools": []},
}

BAD1 = (None, "", "   ", 0, -1, 3.5, float("nan"), True, [], {}, [None], {"x": None},
        "黑龙江", "物理类", 99999999, "不存在省", object())

CASES = [
    ("validate_input", 4),
    ("search_schools", 1),
    ("get_school_info", 1),
    ("get_school_history", 1),
    ("get_school_stats", 0),
    ("score_to_rank", 2),
    ("rank_to_score", 2),
    ("get_equivalent_scores", 2),
    ("get_control_score", 2),
    ("get_volatility_level", 2),
    ("get_inflation_adjustment", 2),
    ("get_adaptive_thresholds", 2),
    ("compute_line_difference", 3),
    ("query_schools_by_score_range", 3),
    ("query_subject_major", 1),
    ("query_major_schools", 1),
    ("query_major_catalog", 2),
    ("query_manual_schools", 0),
    ("compliance_check", 1),
    ("warm_tone_check", 1),
    ("classify_by_k_ratio", 2),
    ("evaluate_group_cleanness", 1),
    ("generate_plan", 1),
]


def main():
    eng = GaokaoEngine(MIN)
    hits = {}
    for name, nargs in CASES:
        fn = getattr(eng, name, None)
        if fn is None:
            print("[缺失]", name)
            continue
        for bad in BAD1:
            try:
                if nargs == 0:
                    fn()
                elif nargs == 1:
                    fn(bad)
                elif nargs == 2:
                    fn(bad, bad)
                elif nargs == 3:
                    fn(bad, bad, bad)
                else:
                    fn(bad, bad, bad, bad)
            except Exception as e:  # noqa: BLE001
                cls = type(e).__name__
                key = (name, cls)
                if key not in hits:
                    hits[key] = (repr(bad)[:36], str(e)[:100])
    print("=== GaokaoEngine 边界探测 ===")
    if not hits:
        print("全部通过")
    for (name, cls), (bad, msg) in sorted(hits.items()):
        print("  %-30s %-18s bad=%s\n      %s" % (name, cls, bad, msg))


if __name__ == "__main__":
    main()
