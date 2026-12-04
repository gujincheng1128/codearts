# -*- coding: utf-8 -*-
"""补全产物 vs 根主数据 只读比对（v3.13.76）。

补全落点 (.gaokao-volunteer/builtin_data.json) 是「根主数据 + 2026 新增」的
完整快照。合并前必须先证明：**除 2026 补全部分外，其余内容逐字节一致**，
否则说明补全链路改动了不该动的字段。

本脚本只读、不写任何文件，输出：
  * 顶层键集合差异
  * 非 major_toudang 顶层键的内容哈希差异
  * major_toudang 各「省/年/科类」条数对照与净增
  * 结论（能否安全合并）

用法：python _wd_merge_check.py
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import orjson  # noqa: E402

BASE = os.path.join(ROOT, "builtin_data_before_v31376.json")   # 改前基线
CUR = os.path.join(ROOT, "builtin_data.json")                  # 当前根主数据
NEW = os.path.join(ROOT, ".gaokao-volunteer", "builtin_data.json")  # 补全产物


def load(p):
    with open(p, "rb") as f:
        raw = f.read()
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
    return orjson.loads(raw), raw


def digest(obj):
    return hashlib.sha256(orjson.dumps(obj, option=orjson.OPT_SORT_KEYS
                                       | orjson.OPT_NON_STR_KEYS)).hexdigest()[:16]


def main():
    for p in (BASE, CUR, NEW):
        if not os.path.exists(p):
            print(f"缺失: {p}")
            return 2
        print(f"{os.path.getsize(p)/1048576:7.1f} MB  {p}")

    base, _ = load(BASE)
    cur, cur_raw = load(CUR)
    new, _ = load(NEW)

    print()
    print("=" * 70)
    print("① 顶层键集合")
    kb, kc, kn = set(base), set(cur), set(new)
    print(f"  基线 {len(kb)} | 根 {len(kc)} | 产物 {len(kn)}")
    if kc != kn:
        print(f"  ⚠️ 根 vs 产物 顶层键差异: 仅根有 {sorted(kc - kn)} | 仅产物有 {sorted(kn - kc)}")
    else:
        print("  ✅ 根 与 产物 顶层键一致")

    print()
    print("② 非 major_toudang 顶层键逐项哈希（根 vs 产物）")
    # ``version`` 是打包标量，由 ``_bump_all_versions.py`` 统一管理（权威源
    # ``gaokao_app/config_paths.py``）。落点副本天然滞后一个版本（递增发生在
    # 合并**之后**），因此它是**预期差异**，不构成"补全改动了不该改的字段"。
    # 若不排除，二次合并会永远报 ❌ 不可合并（v3.13.77 实测踩到）。
    EXPECTED_DIFF = {"version"}
    diff_keys = []
    for k in sorted(kc & kn):
        if k == "major_toudang":
            continue
        d1, d2 = digest(cur.get(k)), digest(new.get(k))
        same = d1 == d2
        if not same:
            if k in EXPECTED_DIFF:
                print(f"  ◻︎ {k:<22} {d1} / {d2}  （预期差异：版本号，合并后由递增脚本重写）")
                print(f"       根={cur.get(k)!r}  产物={new.get(k)!r}")
                continue
            diff_keys.append(k)
        print(f"  {'✅' if same else '❌'} {k:<22} {d1} / {d2}")
    if diff_keys:
        print(f"  ⚠️ 有差异的键: {diff_keys} —— 需人工确认（补全不应改动这些）")
    else:
        print("  ✅ 全部一致（补全未改动 2026 之外的内容）")

    print()
    print("③ major_toudang 逐「省/年/科类」条数（只列有差异的）")
    mb = base.get("major_toudang", {})
    mn = new.get("major_toudang", {})
    provs = sorted(set(mb) | set(mn))
    total_add = 0
    diffs = []
    for prov in provs:
        yb = mb.get(prov, {}) if isinstance(mb.get(prov), dict) else {}
        yn = mn.get(prov, {}) if isinstance(mn.get(prov), dict) else {}
        for yr in sorted(set(yb) | set(yn)):
            cb = yb.get(yr, {}) if isinstance(yb.get(yr), dict) else {}
            cn = yn.get(yr, {}) if isinstance(yn.get(yr), dict) else {}
            for cat in sorted(set(cb) | set(cn)):
                nb = len(cb.get(cat) or [])
                nn = len(cn.get(cat) or [])
                if nb != nn:
                    diffs.append((prov, yr, cat, nb, nn, nn - nb))
                    if yr == "2026":
                        total_add += nn - nb
    if diffs:
        print(f"  {'省份':<8}{'年':<7}{'科类':<7}{'基线':>8}{'产物':>8}{'净增':>8}")
        for prov, yr, cat, nb, nn, d in diffs:
            flag = "" if yr == "2026" and d >= 0 else "   ⚠️"
            print(f"  {prov:<8}{yr:<7}{cat:<7}{nb:>8}{nn:>8}{d:>+8}{flag}")
    else:
        print("  （无差异）")
    print(f"  → 2026 净增合计: {total_add} 条")

    print()
    print("=" * 70)
    print("④ 结论")
    ok = (kc == kn) and not diff_keys and all(
        yr == "2026" and d >= 0 for _p, yr, _c, _b, _n, d in diffs)
    if ok:
        print("  ✅ 可安全合并：顶层键一致、非 2026 键逐值一致、2026 只增不减")
    else:
        print("  ❌ 不可直接合并 —— 见上方 ⚠️ 项，需逐项排查")
    print(f"  根主数据 4 省以外是否已被改动: "
          f"{'否' if not diff_keys else '是（需排查）'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
