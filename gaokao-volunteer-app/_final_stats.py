# -*- coding: utf-8 -*-
"""产出 2026 全国补全后的最终覆盖统计（只读）。"""
import orjson, time, os

ROOT = r'D:\CodeArts\gz\gaokao-volunteer-app'
CUR = os.path.join(ROOT, 'builtin_data.json')
BASE = os.path.join(ROOT, 'builtin_data_before_merge_20260923.json')
B76 = os.path.join(ROOT, 'builtin_data_before_v31376.json')


def load(p):
    t = time.time()
    d = orjson.loads(open(p, 'rb').read())
    return d, time.time() - t


def stat(d):
    mt = d.get('major_toudang', {})
    out = {}
    for prov, v in mt.items():
        if not isinstance(v, dict):
            continue
        y = v.get('2026')
        if not isinstance(y, dict):
            continue
        out[prov] = {c: (len(a) if isinstance(a, list) else 0) for c, a in y.items()}
    return out


cur, t1 = load(CUR)
s_cur = stat(cur)
base, _ = load(BASE)
s_base = stat(base)
b76, _ = load(B76)
s_76 = stat(b76)

print('=== 主数据 ===')
print('  当前 builtin_data.json : %.1f MB   version=%s   载入 %.1fs'
      % (os.path.getsize(CUR) / 1048576, cur.get('version'), t1))
print('  合并前基线(二次)      : %.1f MB' % (os.path.getsize(BASE) / 1048576))
print('  v3.13.76 初版基线     : %.1f MB' % (os.path.getsize(B76) / 1048576))
print()

tot_cur = sum(sum(v.values()) for v in s_cur.values())
tot_b76 = sum(sum(v.values()) for v in s_76.values())
print('=== 2026 major_toudang 总量 ===')
print('  v3.13.76 : %d 省 / %d 条' % (len(s_76), tot_b76))
print('  v3.13.78 : %d 省 / %d 条   (+%d)' % (len(s_cur), tot_cur, tot_cur - tot_b76))
print()

print('=== 全省明细（2026）===')
print('  %-6s %8s %8s %8s   %s' % ('省份', 'v76', 'v78', '净增', '科类明细'))
for prov in sorted(s_cur):
    a = sum(s_76.get(prov, {}).values())
    b = sum(s_cur[prov].values())
    det = ' / '.join('%s%d' % (k, v) for k, v in sorted(s_cur[prov].items()))
    print('  %-6s %8d %8d %+8d   %s' % (prov, a, b, b - a, det))

# 仍处截断阈值的组合
print()
print('=== 疑似仍受限组合（条数 ∈ [3900, 4400] 且源侧估计 > 上限）===')
import json
PLAN = os.path.join(ROOT, '_shard_plan_targets.json')
for prov in sorted(s_cur):
    for cat, n in sorted(s_cur[prov].items()):
        if 3900 <= n <= 4400:
            print('   %-6s %-5s %d' % (prov, cat, n))

print()
print('=== 非 2026 键（应完全未变）===')
for k in sorted(cur):
    if k == 'major_toudang':
        continue
    same = orjson.dumps(cur[k], option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SORT_KEYS) == \
           orjson.dumps(b76[k], option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SORT_KEYS)
    n = len(cur[k]) if hasattr(cur[k], '__len__') else 1
    print('   %-20s %-4s len=%s' % (k, '同' if same else '异', n))
