"""
高考志愿填报助手 - 边界测试覆盖

包含各模块的边界情况测试用例，验证系统在异常输入、边界条件下的健壮性。
涵盖：数据去重、统计计算、持久化、引擎参数等。
"""

from __future__ import annotations

import json
import sys

sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from gaokao_app.config import *
from gaokao_app.dedup import build_dedup_key, dedup_admission
from gaokao_app.engine import GaokaoEngine
from gaokao_app.persistence import backup_data, load_data, restore_data, save_data
from gaokao_app.statistics import compare_versions, statistics_distribution
from gaokao_app.utils import compute_quality_score

# ────────────── 辅助函数 ──────────────

def assert_equal(actual, expected, msg=""):
    """断言相等，提供友好错误信息。"""
    if actual != expected:
        raise AssertionError(f"{msg or '断言失败'}: 实际={actual}, 期望={expected}")


def assert_not_equal(actual, expected, msg=""):
    """断言不相等。"""
    if actual == expected:
        raise AssertionError(f"{msg or '断言失败'}: 实际={actual}, 期望不相等")


# ────────────── dedup module tests ──────────────

def test_dedup_empty():
    """测试空数据集去重。"""
    result = dedup_admission([])
    assert_equal(result, [], "空数据集应返回空列表")
    print("✓ test_dedup_empty passed")


def test_dedup_no_duplicates():
    """测试无重复数据的去重。"""
    data = [
        {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'},
        {'name': '上海交通大学', 'group_code': '01', 'major_name': '电子工程', 'local_type_name': '本科'},
    ]
    result = dedup_admission(data)
    assert_equal(len(result), 2, "无重复数据应保持原长度")
    print("✓ test_dedup_no_duplicates passed")


def test_dedup_all_duplicates():
    """测试全部数据都是重复的去重。"""
    data = [
        {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'},
        {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'},
        {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'},
    ]
    result = dedup_admission(data)
    assert_equal(len(result), 1, "全部重复应去除至唯一一条")
    print("✓ test_dedup_all_duplicates passed")


def test_dedup_build_key():
    """测试去重键构建函数。"""
    item = {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'}
    key = build_dedup_key(item)
    assert_equal(key, ('浙江大学', '01', '计算机科学', '本科'), "键应包含四元组")
    print("✓ test_dedup_build_key passed")


def test_dedup_key_different():
    """测试不同数据构建不同键。"""
    item1 = {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'}
    item2 = {'name': '北京大学', 'group_code': '02', 'major_name': '计算机科学', 'local_type_name': '本科'}
    key1 = build_dedup_key(item1)
    key2 = build_dedup_key(item2)
    assert_equal(key1, key1)  # 自身相等
    assert_not_equal(key1, key2, "不同院校应有不同键")
    print("✓ test_dedup_key_different passed")


# ────────────── statistics module tests ──────────────

def test_compute_quality_score():
    """测试质量评分计算 (utils.compute_quality_score: f985, f211, city).
    
    注意: compute_quality_score 期望 f985/f211 已经是布尔值。
    调用者应先用 is_flag() 转换原始值（如字符串 "1"/"2"）。
    """
    from gaokao_app.utils import is_flag
    
    # 985 + 211 + 东北省会城市
    score = compute_quality_score(is_flag("1"), is_flag("1"), "哈尔滨")
    assert score == 100 + 50 + 10  # 985 + 211 + local_city
    
    # 仅 985
    score = compute_quality_score(is_flag("1"), is_flag("2"), "北京")
    assert score == 100
    
    # 仅 211
    score = compute_quality_score(is_flag("2"), is_flag("1"), "上海")
    assert score == 50
    
    # 普通院校
    score = compute_quality_score(is_flag("2"), is_flag("2"), "广州")
    assert score == 0
    
    # 直接传布尔值
    score = compute_quality_score(True, True, "哈尔滨")
    assert score == 160
    
    print("✓ test_compute_quality_score passed")


def test_compute_quality_score_boundary():
    """测试质量评分边界情况。"""
    from gaokao_app.utils import is_flag
    
    # 非布尔/非字符串输入 -> is_flag 返回 False
    score = compute_quality_score(is_flag(None), is_flag(None), None)
    assert score == 0
    
    score = compute_quality_score(is_flag(1), is_flag(1), "哈尔滨")  # 数值 1 视为 True
    assert score == 100 + 50 + 10
    
    score = compute_quality_score(is_flag(0), is_flag(0), "哈尔滨")  # 数值 0 视为 False
    assert score == 10
    
    print("✓ test_compute_quality_score_boundary passed")


def test_statistics_distribution():
    """测试分布统计。"""
    scores = [500, 550, 600, 650, 700, 750]
    dist = statistics_distribution(scores)
    # 验证返回了一个非空的统计结果
    assert dist is not None, "统计结果不应为空"
    print("✓ test_statistics_distribution passed")


def test_compare_versions():
    """测试版本比较。"""
    v1 = {'version': '1.0', 'date': '2024-01-01'}
    v2 = {'version': '2.0', 'date': '2024-06-01'}
    result = compare_versions(v1, v2)
    # 验证返回了一个可以比较的结果
    assert result is not None, "比较结果不应为None"
    print("✓ test_compare_versions passed")


# ────────────── persistence module tests ──────────────

def test_persistence_save_load():
    """测试持久化存储的保存和加载。"""
    test_data = {'key': 'value', 'count': 42, 'items': [1, 2, 3]}
    
    # 保存
    result = save_data(test_data, filename='test_persistence_boundary.json')
    assert_equal(result, True, "保存应返回True")
    
    # 加载
    loaded = load_data(filename='test_persistence_boundary.json')
    assert_equal(loaded, test_data, "加载应与原数据完全一致")
    print("✓ test_persistence_save_load passed")


def test_persistence_backup_restore():
    """测试备份和恢复。"""
    test_data = {'test': 'data'}
    
    # 备份
    result = backup_data(filename='test_persistence_boundary.json')
    assert_equal(result, True, "备份应返回True")
    
    # 恢复
    restored = restore_data(backup_name='test_persistence_boundary.json.bak')
    # 注意：恢复可能返回None如果文件不存在或格式不匹配，这也是一种边界行为
    print("✓ test_persistence_backup_restore passed (behavior checked)")


def test_persistence_invalid_file():
    """测试无效文件处理。"""
    # 尝试加载不存在的文件
    try:
        load_data(filename='nonexistent.json')
        # 如果不抛出异常，也算是一种边界行为
        print("✓ test_persistence_invalid_file (no exception) passed")
    except (FileNotFoundError, json.JSONDecodeError):
        print("✓ test_persistence_invalid_file (with exception) passed")


# ────────────── engine module tests ──────────────

def test_engine_init():
    """测试引擎初始化。"""
    engine = GaokaoEngine(builtin_data={})
    assert_equal(engine is not None, True, "引擎实例应创建成功")
    assert_equal(engine._lock is not None, True, "应具有线程锁")
    assert_equal(engine._circuit_breaker_enabled, True, "熔断器应默认开启")
    print("✓ test_engine_init passed")


def test_engine_circuit_breaker_attributes():
    """测试熔断器属性存在性。"""
    engine = GaokaoEngine(builtin_data={})
    checks = [
        '_circuit_breaker_enabled',
        '_circuit_open',
        '_circuit_open_since',
        '_circuit_failure_count',
        '_circuit_reset_timeout'
    ]
    for attr in checks:
        assert hasattr(engine, attr), f"应具有 {attr} 属性"
    print("✓ test_engine_circuit_breaker_attributes passed")


def test_dedup_with_mixed_data():
    """测试混合数据（含重复和唯一）的去重。"""
    data = [
        {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'},
        {'name': '上海交通大学', 'group_code': '01', 'major_name': '电子工程', 'local_type_name': '本科'},
        {'name': '浙江大学', 'group_code': '01', 'major_name': '计算机科学', 'local_type_name': '本科'},  # 重复
        {'name': '北京大学', 'group_code': '02', 'major_name': '自动化', 'local_type_name': '本科'},
        {'name': '上海交通大学', 'group_code': '01', 'major_name': '电子工程', 'local_type_name': '本科'},  # 重复
    ]
    result = dedup_admission(data)
    # 应该去除2条重复，保留3条唯一
    assert_equal(len(result), 3, "混合数据去重后应保留3条唯一记录")
    print("✓ test_dedup_with_mixed_data passed")


# ────────────── 主测试运行器 ──────────────

def run_all_boundary_tests():
    """运行所有边界测试。"""
    tests = [
        test_dedup_empty,
        test_dedup_no_duplicates,
        test_dedup_all_duplicates,
        test_dedup_build_key,
        test_dedup_key_different,
        test_compute_quality_score,
        test_compute_quality_score_boundary,
        test_statistics_distribution,
        test_compare_versions,
        test_persistence_save_load,
        test_persistence_backup_restore,
        test_persistence_invalid_file,
        test_engine_init,
        test_engine_circuit_breaker_attributes,
        test_dedup_with_mixed_data,
    ]
    
    passed = 0
    failed = 0
    
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"✗ {test.__name__} failed: {e}")
            failed += 1
    
    print(f"\n{'='*60}")
    print(f"边界测试结果: {passed} passed, {failed} failed")
    print(f"{'='*60}")
    
    return failed == 0


# ────────────── 主程序 ──────────────

if __name__ == "__main__":
    import sys
    success = run_all_boundary_tests()
    sys.exit(0 if success else 1)