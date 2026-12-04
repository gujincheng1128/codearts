"""
高考志愿填报助手 - data_updater 模块单元测试

覆盖不依赖网络的纯函数和静态方法：
- _dedup_append / _dedup_append_nested: 去重追加逻辑
- _dedup_items: 列表去重
- _parse_score_value / _parse_section_value: 分数/位次解析
- _normalize_category: 科类标准化
- _get_covered_schools: 已覆盖院校提取
- _get_existing_schools_by_year: 按年份获取已有院校
- _count_school_levels: 院校层次统计
- _stats_major_toudang: 专业投档统计
- _decode_simple_font: 字体解码
- _merge_crawl_to_builtin: 爬取数据合并
- 模块级常量验证
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gaokao_app.data_updater import (
    _CRAWL_YEARS,
    _CRAWL_YEARS_FULL,
    _EOL_API_RATE_LIMIT,
    _EOL_API_SUCCESS,
    _EOL_SCHOOL_PAGE_SIZE,
    _EOL_SPECIAL_PAGE_SIZE,
    _USER_AGENT,
    DataUpdater,
)


class TestModuleConstants(unittest.TestCase):
    def test_user_agent_format(self):
        self.assertIn('Mozilla', _USER_AGENT)
        self.assertIn('Chrome', _USER_AGENT)

    def test_eol_api_codes(self):
        self.assertEqual(_EOL_API_SUCCESS, '0000')
        self.assertEqual(_EOL_API_RATE_LIMIT, '1069')

    def test_page_sizes(self):
        self.assertEqual(_EOL_SPECIAL_PAGE_SIZE, 20)
        self.assertEqual(_EOL_SCHOOL_PAGE_SIZE, 100)

    def test_crawl_years(self):
        # v3.13.57：抓取年份起点与数据年 2026 对齐（原为 2025 起，会跳过当年数据）
        self.assertEqual(_CRAWL_YEARS, ['2026', '2025', '2024', '2023', '2022'])
        self.assertEqual(_CRAWL_YEARS_FULL, [2026, 2025, 2024, 2023, 2022, 2021, 2020])


class TestDedupAppend(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_append_new_entry(self):
        entries = []
        rec = {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}
        result = self.updater._dedup_append(entries, rec)
        self.assertTrue(result)
        self.assertEqual(len(entries), 1)

    def test_skip_duplicate(self):
        entries = [{'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}]
        rec = {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}
        result = self.updater._dedup_append(entries, rec)
        self.assertFalse(result)
        self.assertEqual(len(entries), 1)

    def test_update_section_on_duplicate(self):
        entries = [{'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}]
        rec = {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批', 'min_section': 100}
        self.updater._dedup_append(entries, rec)
        self.assertEqual(entries[0]['min_section'], 100)

    def test_no_update_section_when_existing_has_value(self):
        entries = [{'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批', 'min_section': 99}]
        rec = {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批', 'min_section': 100}
        self.updater._dedup_append(entries, rec)
        self.assertEqual(entries[0]['min_section'], 99)

    def test_different_min_not_duplicate(self):
        entries = [{'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}]
        rec = {'name': '北大', 'major_name': '计算机', 'min': 670, 'batch': '本科批'}
        result = self.updater._dedup_append(entries, rec)
        self.assertTrue(result)
        self.assertEqual(len(entries), 2)

    def test_custom_key_fields(self):
        entries = []
        rec = {'name': '北大', 'spname': '计算机', 'min': 680}
        result = self.updater._dedup_append(entries, rec, key_fields=('name', 'spname'))
        self.assertTrue(result)


class TestDedupAppendNested(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_append_to_nested_structure(self):
        data = {}
        rec = {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}
        result = self.updater._dedup_append_nested(data, '2025', '物理类', rec)
        self.assertTrue(result)
        self.assertIn('2025', data)
        self.assertIn('物理类', data['2025'])
        self.assertEqual(len(data['2025']['物理类']), 1)

    def test_append_integer_year(self):
        data = {}
        rec = {'name': '北大', 'major_name': '计算机', 'min': 680, 'batch': '本科批'}
        self.updater._dedup_append_nested(data, 2025, '物理类', rec)
        self.assertIn('2025', data)


class TestDedupItems(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_empty_list(self):
        self.assertEqual(self.updater._dedup_items([]), [])

    def test_none_input(self):
        self.assertEqual(self.updater._dedup_items(None), [])

    def test_dedup_by_id(self):
        items = [
            {'id': '1', 'name': 'A'},
            {'id': '1', 'name': 'A'},
            {'id': '2', 'name': 'B'},
        ]
        result = self.updater._dedup_items(items)
        self.assertEqual(len(result), 2)

    def test_dedup_by_composite_key(self):
        items = [
            {'name': 'A', 'spname': 'CS', 'year': '2025', 'sg_name': 'g1'},
            {'name': 'A', 'spname': 'CS', 'year': '2025', 'sg_name': 'g1'},
        ]
        result = self.updater._dedup_items(items)
        self.assertEqual(len(result), 1)

    def test_skip_non_dict(self):
        items = ['not_a_dict', {'id': '1', 'name': 'A'}]
        result = self.updater._dedup_items(items)
        self.assertEqual(len(result), 1)


class TestParseScoreValue(unittest.TestCase):
    def test_normal_int(self):
        self.assertEqual(DataUpdater._parse_score_value('680'), 680)

    def test_float_string(self):
        self.assertEqual(DataUpdater._parse_score_value('680.5'), 680)

    def test_dash(self):
        self.assertIsNone(DataUpdater._parse_score_value('-'))

    def test_empty(self):
        self.assertIsNone(DataUpdater._parse_score_value(''))

    def test_none(self):
        self.assertIsNone(DataUpdater._parse_score_value(None))

    def test_non_numeric(self):
        self.assertIsNone(DataUpdater._parse_score_value('abc'))


class TestParseSectionValue(unittest.TestCase):
    def test_normal_int(self):
        self.assertEqual(DataUpdater._parse_section_value('100'), 100)

    def test_zero_returns_none(self):
        self.assertIsNone(DataUpdater._parse_section_value(0))

    def test_zero_string_returns_zero(self):
        self.assertEqual(DataUpdater._parse_section_value('0'), 0)

    def test_dash(self):
        self.assertIsNone(DataUpdater._parse_section_value('-'))


class TestNormalizeCategory(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_wuli(self):
        self.assertEqual(self.updater._normalize_category('物理'), '物理类')

    def test_likel(self):
        self.assertEqual(self.updater._normalize_category('历史'), '历史类')

    def test_wenke(self):
        self.assertEqual(self.updater._normalize_category('文科'), '历史类')

    def test_like(self):
        self.assertEqual(self.updater._normalize_category('理科'), '物理类')

    def test_already_normalized(self):
        self.assertEqual(self.updater._normalize_category('物理类'), '物理类')


class TestGetCoveredSchools(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_empty_data(self):
        result = self.updater._get_covered_schools({})
        self.assertEqual(result, set())

    def test_extract_names(self):
        builtin = {
            'toudang_groups': {
                '黑龙江': {
                    '2025': {
                        '物理类': [
                            {'name': '北大', 'min': 680},
                            {'name': '清华', 'min': 685},
                        ]
                    }
                }
            },
            'major_toudang': {}
        }
        result = self.updater._get_covered_schools(builtin)
        self.assertEqual(result, {'北大', '清华'})

    def test_skip_empty_name(self):
        builtin = {
            'major_toudang': {
                '黑龙江': {
                    '2025': {
                        '物理类': [
                            {'name': '', 'min': 680},
                            {'name': '北大', 'min': 680},
                        ]
                    }
                }
            }
        }
        result = self.updater._get_covered_schools(builtin)
        self.assertEqual(result, {'北大'})


class TestGetExistingSchoolsByYear(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_empty(self):
        result = self.updater._get_existing_schools_by_year({})
        self.assertEqual(result, {})

    def test_by_year(self):
        mt = {
            '2025': {
                '物理类': [{'name': '北大'}, {'name': '清华'}],
                '历史类': [{'name': '北大'}],
            },
            '2024': {
                '物理类': [{'name': '北大'}],
            }
        }
        result = self.updater._get_existing_schools_by_year(mt)
        self.assertEqual(result['2025'], {'北大', '清华'})
        self.assertEqual(result['2024'], {'北大'})


class TestCountSchoolLevels(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_empty(self):
        bk, zk = self.updater._count_school_levels({})
        self.assertEqual((bk, zk), (0, 0))

    def test_count(self):
        builtin = {
            'school_database': {
                'all': [
                    {'name': 'A', 'level': '本科'},
                    {'name': 'B', 'level': '本科'},
                    {'name': 'C', 'level': '专科'},
                ]
            }
        }
        bk, zk = self.updater._count_school_levels(builtin)
        self.assertEqual((bk, zk), (2, 1))


class TestStatsMajorToudang(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_empty(self):
        result = self.updater._stats_major_toudang({})
        self.assertEqual(result['total'], 0)

    def test_stats(self):
        mt = {
            '2025': {
                '物理类': [
                    {'name': '北大', 'min_section': 100},
                    {'name': '清华', 'min_section': None},
                ]
            }
        }
        result = self.updater._stats_major_toudang(mt)
        self.assertEqual(result['total'], 2)
        self.assertEqual(result['with_rank'], 1)
        self.assertIn('北大', result['schools'])


class TestDecodeSimpleFont(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_empty(self):
        self.assertIsNone(self.updater._decode_simple_font(None))
        self.assertEqual(self.updater._decode_simple_font(''), '')

    def test_decode_font_codes(self):
        self.assertEqual(self.updater._decode_simple_font('a0a1a2'), '012')

    def test_mixed_text(self):
        self.assertEqual(self.updater._decode_simple_font('score: a5a6'), 'score: 56')

    def test_plain_digits(self):
        self.assertEqual(self.updater._decode_simple_font('680'), '680')


class TestMergeCrawlToBuiltin(unittest.TestCase):
    def setUp(self):
        self.updater = DataUpdater(builtin_file='dummy.json')

    def test_merge_new_records(self):
        builtin = {
            'toudang_groups': {'黑龙江': {}},
            'major_toudang': {'黑龙江': {}},
        }
        crawl_cache = {
            '北大': [
                {'name': '北大', 'year': '2025', 'category': '物理类', 'min': 680, 'min_section': 100, 'batch': '本科批'},
            ]
        }
        tg_a, mt_u = self.updater._merge_crawl_to_builtin(builtin, crawl_cache)
        self.assertEqual(tg_a, 1)
        tg_2025 = builtin['toudang_groups']['黑龙江'].get('2025', {}).get('物理类', [])
        self.assertEqual(len(tg_2025), 1)
        self.assertEqual(tg_2025[0]['name'], '北大')

    def test_merge_duplicate_skipped(self):
        builtin = {
            'toudang_groups': {
                '黑龙江': {
                    '2025': {
                        '物理类': [{'name': '北大', 'min': 680, 'batch': '本科批'}]
                    }
                }
            },
            'major_toudang': {'黑龙江': {}},
        }
        crawl_cache = {
            '北大': [
                {'name': '北大', 'year': '2025', 'category': '物理类', 'min': 680, 'batch': '本科批'},
            ]
        }
        tg_a, mt_u = self.updater._merge_crawl_to_builtin(builtin, crawl_cache)
        self.assertEqual(tg_a, 0)

    def test_merge_updates_section(self):
        builtin = {
            'toudang_groups': {
                '黑龙江': {
                    '2025': {
                        '物理类': [{'name': '北大', 'min': 680, 'batch': '本科批'}]
                    }
                }
            },
            'major_toudang': {'黑龙江': {}},
        }
        crawl_cache = {
            '北大': [
                {'name': '北大', 'year': '2025', 'category': '物理类', 'min': 680, 'min_section': 100, 'batch': '本科批'},
            ]
        }
        tg_a, mt_u = self.updater._merge_crawl_to_builtin(builtin, crawl_cache)
        self.assertEqual(tg_a, 0)
        tg_entry = builtin['toudang_groups']['黑龙江']['2025']['物理类'][0]
        self.assertEqual(tg_entry.get('min_section'), 100)

    def test_empty_crawl_cache(self):
        builtin = {
            'toudang_groups': {'黑龙江': {}},
            'major_toudang': {'黑龙江': {}},
        }
        tg_a, mt_u = self.updater._merge_crawl_to_builtin(builtin, {})
        self.assertEqual(tg_a, 0)


if __name__ == '__main__':
    unittest.main()