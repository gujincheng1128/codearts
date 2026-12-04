"""
压测 1：大批量数据处理

验证核心数据处理函数在大数据集下的性能和正确性。
对应压测 1 场景：批量数据处理 - 同时处理大量院校记录。
"""
import sys
import time

sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from gaokao_app.utils import build_school_tags, dedup_admission, safe_div


def test_dedup_admission_small():
    """测试：小数据集去重"""
    data = [
        {"name": "院校A", "group_code": "A", "major_name": "数学", "local_type_name": "物理"},
        {"name": "院校B", "group_code": "B", "major_name": "物理", "local_type_name": "物理"},
        {"name": "院校A", "group_code": "A", "major_name": "数学", "local_type_name": "物理"},
    ]
    result = dedup_admission(data)
    assert len(result) == 2, f"Expected 2 items, got {len(result)}"
    print("  ✓ 小数据集去重测试通过")


def test_dedup_admission_large():
    """测试：大数据集去重 - 模拟大批量记录场景"""
    import random
    data = []
    names = [f"院校{i}" for i in range(1000)]
    for i in range(5000):
        data.append({
            "name": random.choice(names),
            "group_code": f"Group{i % 10}",
            "major_name": f"专业{i % 50}",
            "local_type_name": "物理",
        })

    start = time.time()
    result = dedup_admission(data)
    elapsed = time.time() - start

    print(f"  大数据集 ({len(data)} 条) 去重: 结果 {len(result)} 条, 耗时 {elapsed:.3f}s")

    assert len(result) > 0, "Result should not be empty"
    assert len(result) <= len(data), "Result should not exceed input"
    assert elapsed < 30.0, f"Should complete within 30s, took {elapsed:.1f}s"
    print("  ✓ 大数据集去重测试通过")


def test_build_school_tags_batch():
    """测试：批量构建院校标签"""
    schools = [
        {"name": "测试院校", "school_category": "985", "is_211": True, "is_kzy": False},
        {"name": "测试院校2", "school_category": "211", "is_211": True, "is_kzy": False},
        {"name": "测试院校3", "school_category": "普通", "is_211": False, "is_kzy": False},
    ]
    tags = [build_school_tags(s) for s in schools]
    assert len(tags) == len(schools), f"Expected {len(schools)} tags, got {len(tags)}"
    print("  ✓ 批量构建院校标签测试通过")


def test_safe_div_batch():
    """测试：批量安全除法"""
    numerators = [10, 20, 0, 100]
    denominators = [2, 4, 0, 10]
    results = [safe_div(n, d) for n, d in zip(numerators, denominators)]
    assert len(results) == 4, f"Expected 4 results, got {len(results)}"
    assert results[0] == 5.0, f"Expected 5.0, got {results[0]}"
    assert results[2] == 0.0, f"Expected 0.0 (default) for div by zero, got {results[2]}"
    print("  ✓ 批量安全除法测试通过")


if __name__ == "__main__":
    print("=== 压测 1：大批量数据处理 ===\n")
    test_dedup_admission_small()
    test_dedup_admission_large()
    test_build_school_tags_batch()
    test_safe_div_batch()
    print("\n=== 所有压测 1 子测试通过 ===")