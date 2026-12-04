"""
高考志愿填报助手 - v3.12.0 去重性能重构专项测试

锁定本次重构的正确性：
- 统一去重工具 _seed_dedup_caches / _merge_kzy_record / _append_dedup_tg / _merge_eol_record(带缓存)
  等价于原 O(n²) ``any()`` 线性扫描/逐次重建集合逻辑。
- 边界与异常输入不崩溃：空列表、None 记录、缺字段、重复记录、跨年份/科类隔离。
- 性能语义：大量数据时判重为 O(1)（通过去重集合增长验证，避免重复条目）。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaokao_app.data_updater import DataUpdater


def _old_merge_kzy(mt_prov, tg_prov, rec):
    """复刻 v3.11.0 原始 O(n²) kzhiyuan 合并逻辑，作为等价性基准。"""
    yr = str(rec.get('year', ''))
    cat = rec.get('category', '物理类')
    if not yr or rec.get('min') is None:
        return 0
    added = 0
    mt_list = mt_prov.setdefault(yr, {}).setdefault(cat, [])
    dup_key = (rec.get('name', ''), rec.get('major_name', ''), rec.get('min'), rec.get('batch', ''))
    found = any(
        (e.get('name', ''), e.get('major_name', ''), e.get('min'), e.get('batch', '')) == dup_key
        for e in mt_list
    )
    if not found:
        mt_list.append(rec)
        added += 1
    tg_list = tg_prov.setdefault(yr, {}).setdefault(cat, [])
    tg_key = (rec.get('name', ''), rec.get('min'))
    tg_found = any((e.get('name', ''), e.get('min')) == tg_key for e in tg_list)
    if not tg_found:
        tg_list.append({k: rec.get(k) for k in ('name', 'min', 'min_section', 'batch', 'source', 'province', 'category')})
        tg_list[-1]['year'] = yr
    return added


class TestSeedDedupCaches(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_seed_from_existing(self):
        mt = {'2025': {'物理类': [
            {'name': 'A', 'major_name': 'x', 'min': 600, 'batch': '本科批'},
            {'name': 'A', 'major_name': 'y', 'min': 600, 'batch': '本科批'},
        ]}}
        tg = {'2025': {'物理类': [
            {'name': 'A', 'min': 600},
            {'name': 'B', 'min': 590},
        ]}}
        mt_dedup, tg_dedup = self.updater._seed_dedup_caches(mt, tg)
        self.assertEqual(mt_dedup[('2025', '物理类')], {
            ('A', 'x', 600, '本科批'), ('A', 'y', 600, '本科批')})
        # tg 去重键对 min 做 str() 归一
        self.assertEqual(tg_dedup[('2025', '物理类')], {('A', '600'), ('B', '590')})

    def test_seed_handles_non_dict_year(self):
        mt = {'2025': "不是字典"}
        tg = {}
        # 不应抛异常
        mt_dedup, tg_dedup = self.updater._seed_dedup_caches(mt, tg)
        self.assertIn(('2025', '物理类'), mt_dedup)
        self.assertEqual(mt_dedup[('2025', '物理类')], set())

    def test_seed_handles_non_list_entries(self):
        mt = {'2024': {'历史类': "不是列表"}}
        tg = {}
        mt_dedup, tg_dedup = self.updater._seed_dedup_caches(mt, tg)
        self.assertEqual(mt_dedup[('2024', '历史类')], set())

    def test_seed_ignores_non_dict_items(self):
        mt = {'2024': {'物理类': [{'name': 'A', 'major_name': 'x', 'min': 1, 'batch': 'b'}, "字符串", None, 123]}}
        tg = {}
        mt_dedup, _ = self.updater._seed_dedup_caches(mt, tg)
        self.assertEqual(mt_dedup[('2024', '物理类')], {('A', 'x', 1, 'b')})


class TestMergeKzyRecordEquivalence(unittest.TestCase):
    """新 _merge_kzy_record 必须与原 O(n²) 逻辑产出完全一致。"""

    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def _run(self, recs):
        old_mt, old_tg = {}, {}
        new_mt, new_tg = {}, {}
        for r in recs:
            _old_merge_kzy(old_mt, old_tg, dict(r))
        new_mt_dedup, new_tg_dedup = self.updater._seed_dedup_caches(new_mt, new_tg)
        for r in recs:
            self.updater._merge_kzy_record(new_mt, new_tg, dict(r), new_mt_dedup, new_tg_dedup)
        return old_mt, new_mt, old_tg, new_tg

    def test_identical_structure(self):
        recs = [
            {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批', 'year': '2025', 'category': '物理类', 'source': 'kzhiyuan_major'},
            {'name': '清华', 'major_name': '软件工程', 'min': 675, 'batch': '本科批', 'year': '2025', 'category': '物理类', 'source': 'kzhiyuan_major'},
            {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批', 'year': '2025', 'category': '物理类', 'source': 'kzhiyuan_major'},
            {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批', 'year': '2024', 'category': '历史类', 'source': 'kzhiyuan_major'},
        ]
        old_mt, new_mt, old_tg, new_tg = self._run(recs)
        self.assertEqual(old_mt, new_mt, "major_toudang 合并结果不一致")
        self.assertEqual(old_tg, new_tg, "toudang_groups 合并结果不一致")

    def test_no_duplicate_added(self):
        recs = [{'name': 'A', 'major_name': 'm', 'min': 600, 'batch': '本科批', 'year': '2025', 'category': '物理类', 'source': 's'} for _ in range(10)]
        _, new_mt, _, new_tg = self._run(recs)
        self.assertEqual(len(new_mt['2025']['物理类']), 1)
        self.assertEqual(len(new_tg['2025']['物理类']), 1)

    def test_invalid_record_skipped(self):
        recs = [
            {'name': 'A', 'major_name': 'm', 'min': None, 'batch': 'b', 'year': '2025', 'category': '物理类'},  # 缺 min
            {'name': 'B', 'major_name': 'm', 'min': 600, 'batch': 'b', 'year': '', 'category': '物理类'},       # 缺 year
        ]
        _, new_mt, _, new_tg = self._run(recs)
        self.assertEqual(new_mt, {})
        self.assertEqual(new_tg, {})

    def test_year_category_isolation(self):
        recs = [
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'year': '2025', 'category': '物理类'},
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'year': '2025', 'category': '历史类'},
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'year': '2024', 'category': '物理类'},
        ]
        old_mt, new_mt, old_tg, new_tg = self._run(recs)
        self.assertEqual(old_mt, new_mt)
        self.assertEqual(old_tg, new_tg)
        self.assertEqual(len(new_mt['2025']['物理类']), 1)
        self.assertEqual(len(new_mt['2025']['历史类']), 1)
        self.assertEqual(len(new_mt['2024']['物理类']), 1)


class TestAppendDedupTg(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_append_new(self):
        tg_entry = []
        tg_dedup = {}
        rec = {'name': 'A', 'min': 600, 'min_section': 10, 'batch': 'b', 'source': 's', 'province': '黑', 'category': '物理类', 'year': '2025'}
        added = self.updater._append_dedup_tg(tg_entry, rec, tg_dedup, ('2025', '物理类'))
        self.assertTrue(added)
        self.assertEqual(len(tg_entry), 1)

    def test_skip_duplicate(self):
        tg_entry = [{'name': 'A', 'min': 600, 'year': '2025'}]
        tg_dedup = {('2025', '物理类'): {('A', '600')}}
        rec = {'name': 'A', 'min': 600, 'year': '2025'}
        added = self.updater._append_dedup_tg(tg_entry, rec, tg_dedup, ('2025', '物理类'))
        self.assertFalse(added)
        self.assertEqual(len(tg_entry), 1)

    def test_min_int_and_str_normalized(self):
        # 去重键对 min 做 str 归一：600 与 '600' 视为同一条
        tg_entry = [{'name': 'A', 'min': 600, 'year': '2025'}]
        tg_dedup = {('2025', '物理类'): {('A', '600')}}
        rec = {'name': 'A', 'min': '600', 'year': '2025'}
        added = self.updater._append_dedup_tg(tg_entry, rec, tg_dedup, ('2025', '物理类'))
        self.assertFalse(added)

    def test_min_as_string_key(self):
        # tg 去重键对 min 做 str() 归一，600 与 '600' 应判重
        tg_entry = [{'name': 'A', 'min': 600, 'year': '2025'}]
        tg_dedup = {('2025', '物理类'): {('A', '600')}}
        rec = {'name': 'A', 'min': '600', 'year': '2025'}
        added = self.updater._append_dedup_tg(tg_entry, rec, tg_dedup, ('2025', '物理类'))
        self.assertFalse(added)


class TestMergeEolRecordWithCache(unittest.TestCase):
    """_merge_eol_record 带缓存路径须与原无缓存路径产出一致。"""

    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def _run(self, recs):
        no_cache_mt, no_cache_tg = {}, {}
        cache_mt, cache_tg = {}, {}
        for r in recs:
            self.updater._merge_eol_record(no_cache_mt, no_cache_tg, dict(r))
        mt_dedup, tg_dedup = self.updater._seed_dedup_caches(cache_mt, cache_tg)
        for r in recs:
            self.updater._merge_eol_record(cache_mt, cache_tg, dict(r), mt_dedup, tg_dedup)
        return no_cache_mt, cache_mt, no_cache_tg, cache_tg

    def test_identical(self):
        recs = [
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'category': '物理类', 'year': '2025', 'source': 'eol.cn'},
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'category': '物理类', 'year': '2025', 'source': 'eol.cn'},
            {'name': 'B', 'major_name': 'm', 'min': 590, 'batch': 'b', 'category': '物理类', 'year': '2025', 'source': 'eol.cn', 'average': 595},
        ]
        old_mt, new_mt, old_tg, new_tg = self._run(recs)
        self.assertEqual(old_mt, new_mt)
        self.assertEqual(old_tg, new_tg)

    def test_field_merge_on_duplicate(self):
        recs = [
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'category': '物理类', 'year': '2025', 'source': 'eol.cn'},
            {'name': 'A', 'major_name': 'm', 'min': 600, 'batch': 'b', 'category': '物理类', 'year': '2025', 'source': 'eol.cn', 'average': 610, 'school_code': 'X1'},
        ]
        old_mt, new_mt, old_tg, new_tg = self._run(recs)
        self.assertEqual(old_mt, new_mt)
        # 补充字段应被合并进首条
        self.assertEqual(new_mt['2025']['物理类'][0].get('average'), 610)
        self.assertEqual(new_mt['2025']['物理类'][0].get('school_code'), 'X1')

    def test_invalid_record_returns_zero(self):
        self.assertEqual(self.updater._merge_eol_record({}, {}, {'name': 'A'}, None, None), 0)
        self.assertEqual(self.updater._merge_eol_record({}, {}, {'min': 600}, None, None), 0)


class TestDedupPerformanceSmoke(unittest.TestCase):
    """大数据量下，带缓存去重不应产生重复条目（O(1) 判重正确性）。"""

    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_large_volume_no_duplicates(self):
        mt, tg = {}, {}
        mt_dedup, tg_dedup = self.updater._seed_dedup_caches(mt, tg)
        n = 500
        for i in range(n):
            rec = {'name': f'S{i%50}', 'major_name': f'M{i%20}', 'min': 500 + (i % 100),
                   'batch': '本科批', 'category': '物理类', 'year': '2025', 'source': 'kzhiyuan_major'}
            self.updater._merge_kzy_record(mt, tg, rec, mt_dedup, tg_dedup)
        # 理论上最多 50*20*100 = 100000 种组合，但 min 仅 100 种 → 上限 50*20*100
        total = len(mt['2025']['物理类'])
        # 关键断言：无任何重复键
        seen = set()
        for e in mt['2025']['物理类']:
            k = (e.get('name', ''), e.get('major_name', ''), e.get('min'), e.get('batch', ''))
            self.assertNotIn(k, seen, "出现了重复去重键，判重失效")
            seen.add(k)
        self.assertEqual(len(seen), total)


if __name__ == '__main__':
    unittest.main()
