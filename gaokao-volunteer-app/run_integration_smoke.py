# -*- coding: utf-8 -*-
"""v3.13.30 深度集成冒烟测试（手动运行：真实 159MB builtin_data 全链路）。

不纳入 pytest 常规套件（避免每次加载 159MB 拖慢单测）。
用法：python38 -u run_integration_smoke.py
"""
from __future__ import annotations

import os
import sys
import time
import traceback

PROJ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJ)

from gaokao_app.data_loader import load_builtin_data
from gaokao_app.engine import GaokaoEngine
from gaokao_app.utils import get_latest_score


WALL_TIMEOUT = 150  # 单步累计超过此秒数即中止剩余环节，避免不可见卡死


def section(title):
    if time.time() - section.t0 > WALL_TIMEOUT:
        print(f"\n[ABORT] 已达 {WALL_TIMEOUT}s 墙钟上限，剩余环节跳过")
        raise SystemExit(2)
    print(f"\n{'=' * 60}\n{title}\n{'=' * 60}", flush=True)


def _resolve(prov, engine, cats):
    """在指定省份内找第一个有录取数据且能算出中位分的 省份/科类/中位分。"""
    for cat in cats:
        data = engine._get_admission_data(prov, cat)
        if not data:
            continue
        scores = [s for s in (get_latest_score(d) for d in data) if s]
        if not scores:
            continue
        mid = sorted(scores)[len(scores) // 2]
        return (prov, cat, mid, len(data))
    return None


def pick_workload(engine):
    """优先黑龙江（不依赖字典遍历顺序），否则扫描首个有录取数据的省份。

    带墙钟护栏：单省扫描若耗时过长立即中止，绝不卡死。
    """
    # 1) 首选黑龙江（已知含物理/历史类主数据），直接锁定，跳过全量扫描。
    #    优先 物理类/历史类（数据最肥），其次其余科类。
    if "黑龙江" in engine.provinces:
        base_cats = engine.provinces["黑龙江"].get("categories") or ["物理类", "历史类"]
        ordered = [c for c in ("物理类", "历史类") if c in base_cats] + \
                  [c for c in base_cats if c not in ("物理类", "历史类")]
        wl = _resolve("黑龙江", engine, ordered)
        if wl:
            print(f"  (已优先锁定黑龙江={wl[0]}/{wl[1]} 工作负载，跳过全量省份扫描)")
            return wl

    # 2) 兜底：按字典序扫描首个可用省份（带墙钟护栏）
    deadline = time.time() + WALL_TIMEOUT
    fallback = None
    for prov, pinfo in engine.provinces.items():
        if time.time() > deadline:
            print("  [ABORT] pick_workload 超墙钟上限，停止扫描")
            break
        cats = pinfo.get("categories") or ["物理类", "历史类"]
        wl = _resolve(prov, engine, cats)
        if wl:
            if fallback is None:
                fallback = wl
    return fallback


def main():
    t0 = time.time()
    section.t0 = t0
    section("0. 加载真实内置数据")
    builtin = load_builtin_data()
    print(f"  数据加载完成：{time.time()-t0:.1f}s，顶层键 = {list(builtin.keys())[:12]}")

    engine = GaokaoEngine(builtin)
    print(f"  引擎初始化：{time.time()-t0:.1f}s，省份数 = {len(engine.provinces)}")

    wl = pick_workload(engine)
    if not wl:
        print("  [错误] 未找到任何含录取数据的省份，终止")
        return 1
    prov, cat, score, ndata = wl
    print(f"  选定工作负载：{prov} / {cat} / 分数≈{score}（录取记录 {ndata} 条）")

    fails = []

    # 1) 方案生成（分数模式）
    section("1. generate_plan（分数模式）")
    try:
        plan = engine.generate_plan(province=prov, score=score, category=cat)
        if plan.get("error"):
            print(f"  [WARN] 返回错误字典：{plan}")
            fails.append("generate_plan(score) 返回错误: " + str(plan.get("error")))
        else:
            for tier in ("rush", "stable", "safe"):
                items = plan.get(tier, [])
                assert isinstance(items, list), f"{tier} 非 list"
            print(f"  冲={len(plan['rush'])} 稳={len(plan['stable'])} 保={len(plan['safe'])} "
                  f"模式={plan.get('mode')} 风险项={len(plan.get('risks', []))}")
            # 抽查条目字段完整性
            sample = (plan["rush"] + plan["stable"] + plan["safe"])[:3]
            for it in sample:
                assert isinstance(it, dict)
                assert it.get("school"), "条目缺少 school"
            print(f"  条目字段抽查 OK（共 {len(sample)} 条样例）")
    except Exception as e:
        fails.append("generate_plan(score) 异常: " + repr(e))
        traceback.print_exc()

    # 2) 位次模式（若数据含位次）
    section("2. generate_plan（位次模式）")
    try:
        rk = engine.score_to_rank(prov, cat, score, "2026")
        if rk:
            plan2 = engine.generate_plan(province=prov, score=score, category=cat, rank=rk)
            if plan2.get("error"):
                print(f"  [WARN] 位次模式返回错误：{plan2.get('error')}")
            else:
                print(f"  位次={rk} → 冲{len(plan2['rush'])}/稳{len(plan2['stable'])}/保{len(plan2['safe'])} OK")
        else:
            print("  该省份/科类无一分一段表，跳过位次模式（非缺陷）")
    except Exception as e:
        fails.append("generate_plan(rank) 异常: " + repr(e))
        traceback.print_exc()

    # 3) 位次<->分数 互查往返
    section("3. score_to_rank / rank_to_score 互查")
    try:
        r = engine.score_to_rank(prov, cat, score, "2026")
        if r:
            s = engine.rank_to_score(prov, cat, r, "2026")
            print(f"  score {score} → rank {r} → score {s}（往返一致={s == score}）")
        else:
            print("  无一分一段表，互查用例跳过（非缺陷）")
    except Exception as e:
        fails.append("位次互查异常: " + repr(e))
        traceback.print_exc()

    # 4) 分数区间查询
    section("4. query_schools_by_score_range")
    try:
        res = engine.query_schools_by_score_range(
            province=prov, score=score, category=cat,
            upper_offset=25, lower_offset=30,
        )
        if res.get("error"):
            print(f"  [WARN] {res}")
        else:
            tot = res.get("total_in_range", 0)
            print(f"  区间内院校数 = {tot}，冲{len(res.get('rush', []))}/稳{len(res.get('stable', []))}/保{len(res.get('safe', []))}")
    except Exception as e:
        fails.append("分数区间查询异常: " + repr(e))
        traceback.print_exc()

    # 5) 选科-专业对照
    section("5. query_subject_major / query_major_schools")
    try:
        # 注：subject_major 表仅含 12 个标准三科组合键（物化生/物化政/…），
        # 必须传完整三科；两科组合是预期的「明确报错」负向用例（非崩溃）。
        sm = engine.query_subject_major(["物理", "化学", "生物"])
        assert isinstance(sm, dict), "返回非 dict"
        assert not sm.get("error"), f"三科组合应命中，却报错：{sm.get('error')}"
        assert "coverage" in sm and "majors" in sm, "缺少覆盖率/专业字段"
        print(f"  query_subject_major(物化生) → 覆盖率={sm.get('coverage')} 可报专业数={len(sm.get('majors', []))}")
        # 负向：两科组合应返回 error 字典且流程不崩
        bad = engine.query_subject_major(["物理", "化学"])
        assert isinstance(bad, dict) and bad.get("error"), "两科组合未给出预期 error"
        print(f"  [负向] 两科组合 → 预期 error 字典 OK（{bad.get('error')}）")
        ms = engine.query_major_schools("计算机", province=prov)
        print(f"  query_major_schools(计算机) → 类型={type(ms).__name__} 院校数={len(ms) if isinstance(ms, dict) else '?'}")
    except Exception as e:
        fails.append("选科/专业查询异常: " + repr(e))
        traceback.print_exc()

    # 6) 院校搜索
    section("6. search_schools")
    try:
        kw = "大学" if prov == "黑龙江" else prov[:2]
        found = engine.search_schools(keyword=kw, province=prov, limit=10)
        print(f"  search_schools(keyword={kw!r}) → {len(found)} 条")
    except Exception as e:
        fails.append("院校搜索异常: " + repr(e))
        traceback.print_exc()

    # 7) 等效分折算
    section("7. get_equivalent_scores")
    try:
        eq = engine.get_equivalent_scores(prov, cat, score, "2026", ["2024", "2025"])
        print(f"  等效分（2024/2025）：{eq}")
    except Exception as e:
        fails.append("等效分异常: " + repr(e))
        traceback.print_exc()

    # 8) docx 导出（真实数据，含院校详情）
    section("8. export_plan_to_docx（真实数据全量详情）")
    try:
        from gaokao_app.exporter import export_plan_to_docx
        plan = engine.generate_plan(province=prov, score=score, category=cat)
        if plan.get("error"):
            print(f"  [SKIP] 方案生成失败，跳过导出：{plan.get('error')}")
        else:
            out = os.path.join(PROJ, "_smoke_plan.docx")
            export_plan_to_docx(plan, out, include_detail=True)
            size = os.path.getsize(out)
            print(f"  导出成功：{out}（{size/1024:.1f} KB）")
            assert size > 1000, "docx 体积异常偏小"
            os.remove(out)
            print("  临时文件已清理")
    except Exception as e:
        fails.append("docx 导出异常: " + repr(e))
        traceback.print_exc()

    # 9) k 值分类边界
    section("9. classify_by_k_ratio 边界")
    try:
        for ur, sr in [(0, 100), (100, 0), (100, 200), (200, 100)]:
            r = engine.classify_by_k_ratio(ur, sr)
            print(f"  user_rank={ur} school_rank={sr} → {r['tier']} k={r['k']}")
    except Exception as e:
        fails.append("k 值分类异常: " + repr(e))
        traceback.print_exc()

    section("结论")
    if fails:
        print(f"  [失败] 发现 {len(fails)} 处问题：")
        for f in fails:
            print(f"   - {f}")
        return 1
    print(f"  [通过] 全部 9 大链路在真实数据下运行正常（耗时 {time.time()-t0:.1f}s）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
