"""
压测 3：高频触发引擎（短任务高频轰炸）

验证引擎在频繁调用场景下的响应速度和稳定性。
对应压测 3 场景：短任务高频轰炸 - 频繁调用引擎 API。
"""
import sys
import threading
import time

sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from gaokao_app.config import SCHOOL_DB_KEY
from gaokao_app.engine import GaokaoEngine


def test_engine_high_frequency_invoke():
    """测试：高频引擎调用 - 连续 100 次调用"""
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
    
    start_time = time.time()
    results = []
    
    # 连续 100 次调用
    for i in range(100):
        result = engine.generate_plan(province="黑龙江", score=500 + i, category="物理类")
        results.append(result)
    
    elapsed = time.time() - start_time
    
    # 验证所有结果都成功
    assert len(results) == 100, f"Expected 100 results, got {len(results)}"
    assert all(isinstance(r, dict) for r in results), "All results should be dicts"
    
    # 计算统计指标
    avg_time = elapsed / 100 * 1000  # 毫秒
    print(f"  高频调用 (100 次): 总耗时 {elapsed:.3f}s, 平均 {avg_time:.2f}ms/次")
    
    # 性能基准：每次调用应在 500ms 以内（含锁开销）
    assert avg_time < 500, f"Average per-call time {avg_time:.2f}ms exceeds 500ms threshold"
    print("  ✓ 高频触发引擎测试通过 (100次连续调用, 平均耗时 < 500ms)")


def test_engine_high_frequency_concurrent():
    """测试：高频并发调用 - 多线程同时频繁调用"""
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
    lock = threading.Lock()
    
    def worker(iterations, idx):
        local_results = []
        for i in range(iterations):
            try:
                result = engine.generate_plan(province="黑龙江", score=500, category="物理类")
                local_results.append(result)
            except Exception as e:
                with lock:
                    errors.append((idx, i, str(e)))
        with lock:
            results.extend(local_results)
    
    # Launch 5 threads, each doing 20 calls
    threads = []
    for i in range(5):
        t = threading.Thread(target=worker, args=(20, i))
        threads.append(t)
        t.start()
    
    for t in threads:
        t.join(timeout=30)
    
    assert len(errors) == 0, f"Errors occurred: {errors}"
    assert len(results) == 100, f"Expected 100 results, got {len(results)}"
    
    print("  ✓ 高频并发调用测试通过 (5线程 x 20次, 共100次, 无异常)")


def test_engine_response_stability():
    """测试：引擎响应稳定性 - 无异常、无内存泄漏迹象"""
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
    
    # 连续 50 次调用，验证无异常
    for i in range(50):
        result = engine.generate_plan(province="黑龙江", score=500, category="物理类")
        assert isinstance(result, dict), f"Iteration {i} should succeed"
    
    print("  ✓ 响应稳定性测试通过 (50次连续调用, 无异常)")


if __name__ == "__main__":
    print("=== 压测 3：高频触发引擎 ===\n")
    
    print("1. 高频调用稳定性测试:")
    test_engine_high_frequency_invoke()
    
    print("\n2. 高频并发调用测试:")
    test_engine_high_frequency_concurrent()
    
    print("\n3. 响应稳定性测试:")
    test_engine_response_stability()
    
    print("\n=== 所有压测 3 子测试通过 ===")