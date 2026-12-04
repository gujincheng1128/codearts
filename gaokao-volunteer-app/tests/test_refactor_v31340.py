# -*- coding: utf-8 -*-
"""v3.13.40 重构与加固回归测试。

覆盖本轮从 data_updater 抽取的 EOL 公共片段（URL/限速/分数解析/记录构建/
校名收集/去重播种），以及 engine._validate_manual_fields 的缺键边界加固。
"""
import pytest

from gaokao_app import data_updater as du
from gaokao_app.engine import GaokaoEngine

# ── 1. _eol_url：URL 构造 ──

def test_eol_url_basic():
    url = du._eol_url('apidata/api/gk/score/special', 2026, 1, 20, '物理类')
    assert 'uri=apidata/api/gk/score/special' in url
    assert 'year=2026' in url and 'page=1' in url and 'size=20' in url
    assert f'local_province_id={du.HLJ_PROVINCE_ID}' in url
    # 中文科类必须 URL 编码后拼接
    assert '物理类' not in url
    assert 'local_type_name=%' in url


def test_eol_url_without_category():
    url = du._eol_url('apidata/api/gk/score/special', 2026, 3, 20)
    assert 'local_type_name' not in url


def test_eol_url_province_override():
    url = du._eol_url('apidata/api/gk/score/special', 2026, 1, 20, '历史类', province_id=11)
    assert 'local_province_id=11' in url


def test_eol_url_param_order_stable():
    """URL 参数顺序须与此前内联拼接一致（服务端签名/缓存依赖顺序）。"""
    url = du._eol_url('u', 2026, 2, 20, '物理类')
    assert url.index('local_province_id') < url.index('uri=') < url.index('year=')


# ── 2. _eol_rate_limit_wait：退避上限 ──

@pytest.mark.parametrize('n,expect', [(1, 90), (2, 180), (7, 630), (10, 900)])
def test_eol_rate_limit_wait(n, expect):
    assert du._eol_rate_limit_wait(n) == min(expect, 600)


def test_eol_rate_limit_wait_capped():
    assert du._eol_rate_limit_wait(100) == 600


# ── 3. _eol_parse_score：分数/位次解析 ──

def test_parse_score_normal():
    assert du._eol_parse_score({'min': 520, 'min_section': 12000}) == (520, 12000)


def test_parse_score_numeric_strings():
    assert du._eol_parse_score({'min': '520', 'min_section': '12000'}) == (520, 12000)


@pytest.mark.parametrize('item', [
    {},                       # 完全缺失
    {'min': '-'},             # 占位符
    {'min': ''},
    {'min': None},
    {'min': 'abc'},           # 非法数字
    {'min': []},              # 不可转换类型
])
def test_parse_score_invalid_returns_none(item):
    assert du._eol_parse_score(item) == (None, None)


@pytest.mark.parametrize('rank', ['-', '', None, 0, 'abc'])
def test_parse_score_rank_missing_but_score_valid(rank):
    """位次缺失/非法属常见情况，分数仍应保留。"""
    assert du._eol_parse_score({'min': 500, 'min_section': rank}) == (500, None)


@pytest.mark.parametrize('item', [None, [], 'x', 123])
def test_parse_score_non_dict(item):
    assert du._eol_parse_score(item) == (None, None)


# ── 4. _eol_special_record / _eol_school_record：记录构建 ──

def test_special_record_basic():
    item = {'name': ' 测试大学 ', 'spname': '计算机', 'local_type_name': '物理类',
            'local_batch_name': '本科批'}
    rec = du._eol_special_record(item, 2026, 520, 12000)
    assert rec['name'] == '测试大学'          # 名称去空白
    assert rec['major_name'] == '计算机'
    assert rec['min'] == 520 and rec['min_section'] == 12000
    assert rec['batch'] == '本科批' and rec['year'] == '2026'
    assert rec['category'] == '物理类' and rec['province'] == '黑龙江'
    assert rec['source'] == 'eol_special'
    assert rec['scores'] == {'2026': 520}
    assert rec['ranks'] == {'2026': 12000}


@pytest.mark.parametrize('lt,expect', [
    ('历史类', '历史类'), ('文科', '历史类'), ('物理类', '物理类'),
    ('理科', '物理类'), ('', '物理类'),
])
def test_special_record_category_normalize(lt, expect):
    rec = du._eol_special_record({'local_type_name': lt}, 2026, 500, None)
    assert rec['category'] == expect


def test_special_record_without_series():
    rec = du._eol_special_record({'name': 'A'}, 2026, 500, 100, with_series=False)
    assert 'scores' not in rec and 'ranks' not in rec


def test_special_record_rank_none_no_ranks():
    rec = du._eol_special_record({'name': 'A'}, 2026, 500, None)
    assert rec['scores'] == {'2026': 500} and 'ranks' not in rec


@pytest.mark.parametrize('item', [None, [], 'x'])
def test_special_record_non_dict(item):
    rec = du._eol_special_record(item, 2026, 500, None)
    assert isinstance(rec, dict) and rec['name'] == ''


def test_school_record_basic():
    rec = du._eol_school_record('某大学', 2026, '历史类', 480, 5000, '本科批')
    assert rec['major_name'] == '院校分数线'
    assert rec['min'] == 480 and rec['min_section'] == 5000
    assert rec['local_type_name'] == '历史类'
    assert rec['source'] == 'eol_school'
    assert rec['scores'] == {'2026': 480}


def test_school_record_without_series():
    """Step2 旧路径不写 scores/ranks，须保持该差异（with_series=False）。"""
    rec = du._eol_school_record('某大学', 2026, '物理类', 480, None, '本科批',
                                with_series=False)
    assert 'scores' not in rec and 'ranks' not in rec


# ── 5. _collect_school_names / _seed_mt_dedup：脏数据容错 ──

def test_collect_school_names_normal():
    mt = {'2026': {'物理类': [{'name': 'A'}, {'name': 'B'}]},
          '2025': {'历史类': [{'name': 'A'}]}}
    assert du._collect_school_names(mt) == {'A', 'B'}


@pytest.mark.parametrize('mt', [
    {}, {'2026': []}, {'2026': None}, {'2026': {'物理类': None}},
    {'2026': {'物理类': ['坏记录', None]}}, [], None,
])
def test_collect_school_names_dirty(mt):
    assert isinstance(du._collect_school_names(mt), set)


def test_seed_mt_dedup_normal():
    mt = {'2026': {'物理类': [{'name': 'A', 'major_name': '计算机',
                              'min': 500, 'batch': '本科批'}]}}
    d = du._seed_mt_dedup(mt)
    assert ('A', '计算机', '500', '本科批') in d[('2026', '物理类')]


@pytest.mark.parametrize('mt', [
    {}, {'2026': []}, {'2026': {'物理类': None}},
    {'2026': {'物理类': [None, 'x']}}, None,
])
def test_seed_mt_dedup_dirty(mt):
    d = du._seed_mt_dedup(mt)
    assert isinstance(d, dict)


# ── 6. engine._validate_manual_fields：缺键不崩 ──

def _engine():
    return GaokaoEngine({'school_database': {'all': []}})


def test_validate_manual_fields_ok():
    fields = {'school_name': 'A', 'major_name': 'B', 'year': '2026',
              'category': '物理类', 'min_score': '520', 'min_section': '1000'}
    ok, msg = _engine()._validate_manual_fields(fields)
    assert ok is True and msg == ''
    assert fields['min_score'] == 520 and fields['min_section'] == 1000


@pytest.mark.parametrize('missing', [
    'school_name', 'major_name', 'year', 'category', 'min_score', 'min_section',
])
def test_validate_manual_fields_missing_key_no_crash(missing):
    """字段缺失必须返回 (False, 提示) 而非抛 KeyError。"""
    fields = {'school_name': 'A', 'major_name': 'B', 'year': '2026',
              'category': '物理类', 'min_score': '520', 'min_section': '1000'}
    fields.pop(missing)
    ok, msg = _engine()._validate_manual_fields(fields)
    assert ok is False and isinstance(msg, str) and msg


def test_validate_manual_fields_empty_dict():
    ok, msg = _engine()._validate_manual_fields({})
    assert ok is False and msg == '院校名称不能为空'


def test_validate_manual_fields_out_of_range():
    fields = {'school_name': 'A', 'major_name': 'B', 'year': '2026',
              'category': '物理类', 'min_score': '900', 'min_section': '1'}
    ok, msg = _engine()._validate_manual_fields(fields)
    assert ok is False and '有效范围' in msg
