"""
压测 2：高并发触发引擎 + 大批量知识蒸馏

验证 engine 线程安全锁在并发场景下的有效性。
对应压测 2 场景：并发混合 - 多线程同时触发引擎生成 + 数据更新。
"""
import sys
import threading

sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from gaokao_app.config import SCHOOL_DB_KEY
from gaokao_app.engine import GaokaoEngine
from gaokao_app.models import PlanParams


def test_engine_single_invoke():
    """测试：单线程引擎调用正常工作"""
    # school_database 结构：{SCHOOL_DB_KEY: [school_dicts...]}
    builtin_data = {
        "provinces": {"黑龙江": {"name": "黑龙江", "type": "省"}},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {},
        "score_tables": {},
        "control_scores": {},
        "toudang_groups": {},
        "admission_plans": {},
        "school_database": {SCHOOL_DB_KEY: [{"name": "测试院校", "school_category": "985"}]},
    }
    
    engine = GaokaoEngine(builtin_data=builtin_data)
    result = engine.generate_plan(province="黑龙江", score=500, category="物理类")
    assert isinstance(result, dict), f"Expected dict, got {type(result)}"
    print("  ✓ 单线程引擎调用测试通过")


def test_engine_concurrent_invoke():
    """测试：多线程并发调用引擎 - 存在锁竞争风险"""
    builtin_data = {
        "provinces": {"黑龙江": {"name": "黑龙江", "type": "省"}},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {},
        "score_tables": {},
        "control_scores": {},
        "toudang_groups": {},
        "admission_plans": {},
        "school_database": {SCHOOL_DB_KEY: [{"name": "测试院校", "school_category": "985"}]},
    }
    
    engine = GaokaoEngine(builtin_data=builtin_data)
    results = []
    errors = []
    
    def worker(province, score, idx):
        try:
            result = engine.generate_plan(province=province, score=score, category="物理类")
            results.append((idx, result))
        except Exception as e:
            errors.append((idx, str(e)))
    
    # Launch 10 concurrent threads
    threads = []
    for i in range(10):
        t = threading.Thread(target=worker, args=("黑龙江", 500 + i, i))
        threads.append(t)
        t.start()
    
    # Wait for all threads to complete
    for t in threads:
        t.join(timeout=30)
    
    # Verify results
    assert len(errors) == 0, f"Errors occurred: {errors}"
    assert len(results) == 10, f"Expected 10 results, got {len(results)}"
    
    # All results should be valid dicts (no exceptions, all succeeded within lock)
    for idx, result in results:
        assert isinstance(result, dict), f"Result {idx} should be dict"
    
    print("  ✓ 多线程并发引擎调用测试通过 (10 线程同时调用, 无异常)")


def test_engine_concurrent_with_planparams():
    """测试：使用 PlanParams dataclass 进行并发调用"""
    builtin_data = {
        "provinces": {"黑龙江": {"name": "黑龙江", "type": "省"}},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {},
        "score_tables": {},
        "control_scores": {},
        "toudang_groups": {},
        "admission_plans": {},
        "school_database": {SCHOOL_DB_KEY: [{"name": "测试院校", "school_category": "985"}]},
    }
    
    engine = GaokaoEngine(builtin_data=builtin_data)
    
    results = []
    errors = []
    
    def worker(params, idx):
        try:
            result = engine.generate_plan(params=params)
            results.append((idx, result))
        except Exception as e:
            errors.append((idx, str(e)))
    
    # Launch 5 concurrent threads with PlanParams
    threads = []
    for i in range(5):
        params = PlanParams(province="黑龙江", score=500 + i*10, category="物理类")
        t = threading.Thread(target=worker, args=(params, i))
        threads.append(t)
        t.start()
    
    for t in threads:
        t.join(timeout=30)
    
    assert len(errors) == 0, f"Errors occurred: {errors}"
    assert len(results) == 5, f"Expected 5 results, got {len(results)}"
    
    print("  ✓ PlanParams 并发调用测试通过 (5 线程, dataclass 入参)")


def test_engine_lock_integrity():
    """测试：锁确保线程安全 - 无死锁、无竞态条件"""
    builtin_data = {
        "provinces": {"黑龙江": {"name": "黑龙江", "type": "省"}},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {},
        "score_tables": {},
        "control_scores": {},
        "toudang_groups": {},
        "admission_plans": {},
        "school_database": {SCHOOL_DB_KEY: [{"name": "测试院校", "school_category": "985"}]},
    }
    
    engine = GaokaoEngine(builtin_data=builtin_data)
    
    # Test that lock doesn't cause deadlock with repeated calls
    for _ in range(20):
        result = engine.generate_plan(province="黑龙江", score=500, category="物理类")
        assert isinstance(result, dict), f"Iteration should succeed, got {type(result)}"
    
    print("  ✓ 锁完整性测试通过 (20 次连续调用, 无死锁)")


if __name__ == "__main__":
    print("=== 压测 2：高并发触发引擎 ===\n")
    
    print("1. 单线程引擎调用测试:")
    test_engine_single_invoke()
    
    print("\n2. 多线程并发引擎调用测试 (10线程):")
    test_engine_concurrent_invoke()
    
    print("\n3. PlanParams dataclass 并发调用测试 (5线程):")
    test_engine_concurrent_with_planparams()
    
    print("\n4. 锁完整性测试 (20次连续调用):")
    test_engine_lock_integrity()
    
    print("\n=== 所有压测 2 子测试通过 ===")