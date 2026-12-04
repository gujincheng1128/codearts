#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""提前批/特殊类型 查询工具

用法：
    python tools/query_early_batch.py --province 黑龙江 --category 物理类 --year 2025
    python tools/query_early_batch.py --province 北京 --category 综合 --year 2025 --show-records
    python tools/query_early_batch.py --all-provinces --year 2025
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import orjson
from gaokao_app.engine import GaokaoEngine


def load_engine():
    """加载引擎和内置数据"""
    data_path = Path(__file__).parent.parent / "builtin_data.json"
    with open(data_path, "rb") as f:
        builtin_data = orjson.loads(f.read())
    return GaokaoEngine(builtin_data), builtin_data


def query_control_scores(engine: GaokaoEngine, province: str, category: str, year: str):
    """查询控制线（特殊类型 = 提前批控制线）"""
    score = engine.get_control_score(province, category, "特殊类型", year)
    if score is not None:
        print(f"✅ {province} {category} {year} 特殊类型控制线: {score} 分")
    else:
        print(f"❌ {province} {category} {year} 无特殊类型控制线数据")
    return score


def query_early_records(builtin_data: dict, province: str, category: str, year: str):
    """查询提前批录取记录（本科提前批）"""
    mt = builtin_data.get("major_toudang", {})
    prov_data = mt.get(province, {})
    year_data = prov_data.get(str(year), {})
    cat_data = year_data.get(category, [])

    early_records = [r for r in cat_data if r.get("batch") == "本科提前批"]

    if not early_records:
        print(f"❌ {province} {category} {year} 无本科提前批录取记录")
        return []

    print(f"\n📋 {province} {category} {year} 本科提前批录取记录 ({len(early_records)} 条):")
    print("-" * 100)
    print(f"{'院校':<20} {'专业':<25} {'最低分':>6} {'最低位次':>8} {'组号':<8} {'选科要求'}")
    print("-" * 100)

    for r in early_records:
        school = r.get("name", "")[:18]
        major = r.get("major_name", "")[:23]
        min_score = r.get("min", 0)
        min_section = r.get("min_section", 0)
        group_code = r.get("group_code", "")
        subject = r.get("subject_req", "")[:20]
        print(f"{school:<20} {major:<25} {min_score:>6} {min_section:>8} {group_code:<8} {subject}")

    return early_records


def query_all_provinces(engine: GaokaoEngine, builtin_data: dict, year: str):
    """查询所有省份的提前批控制线"""
    print(f"\n=== {year} 年全国提前批控制线 (特殊类型) ===")
    print("-" * 60)

    mt = builtin_data.get("major_toudang", {})
    provinces_with_early = set()

    # 先找有提前批录取记录的省份
    for prov, years in mt.items():
        year_data = years.get(str(year), {})
        for cat, records in year_data.items():
            for r in records:
                if r.get("batch") == "本科提前批":
                    provinces_with_early.add((prov, cat))

    for prov, cat in sorted(provinces_with_early):
        score = engine.get_control_score(prov, cat, "特殊类型", year)
        if score:
            print(f"{prov:<6} {cat:<6} : {score} 分")
        else:
            print(f"{prov:<6} {cat:<6} : 无数据")


def main():
    parser = argparse.ArgumentParser(description="提前批/特殊类型查询工具")
    parser.add_argument("--province", "-p", help="省份（如：黑龙江、北京）")
    parser.add_argument("--category", "-c", help="科类（如：物理类、历史类、综合）")
    parser.add_argument("--year", "-y", default="2025", help="年份（默认 2025）")
    parser.add_argument("--show-records", "-r", action="store_true", help="显示录取记录详情")
    parser.add_argument("--all-provinces", "-a", action="store_true", help="查询所有省份控制线")
    args = parser.parse_args()

    engine, builtin_data = load_engine()

    if args.all_provinces:
        query_all_provinces(engine, builtin_data, args.year)
        return

    if not args.province or not args.category:
        parser.error("需要指定 --province 和 --category，或使用 --all-provinces")

    # 查询控制线
    query_control_scores(engine, args.province, args.category, args.year)

    # 查询录取记录
    if args.show_records:
        query_early_records(builtin_data, args.province, args.category, args.year)

    # 计算线差（如果分数已知）
    print(f"\n💡 使用 compute_line_difference 计算提前批线差:")
    print(f"   engine.compute_line_difference('{args.province}', 分数, '{args.category}', '{args.year}', batches=['特殊类型', '本科批', '专科批'])")


if __name__ == "__main__":
    main()