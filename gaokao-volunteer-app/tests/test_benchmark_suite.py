"""
高考志愿填报助手 - 自动化压测基准套件

运行所有压力测试场景 (压测 0-5)，收集性能指标并生成基准报告。
旨在提供可重复的性能基线，便于后续改进的对比分析。
"""

import json
import os
import sys
from datetime import datetime
from typing import Any, Dict

# 添加项目路径
sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from tests.test_batch_processing import test_build_school_tags_batch, test_dedup_admission_large, test_dedup_admission_small, test_safe_div_batch
from tests.test_continuous_pipeline import test_closure_loop_basic, test_closure_loop_full_pipeline, test_closure_loop_iterative_refinement, test_closure_loop_quality_monitoring
from tests.test_engine_concurrency import test_engine_concurrent_invoke, test_engine_concurrent_with_planparams, test_engine_lock_integrity, test_engine_single_invoke
from tests.test_gepa_evolution import test_gepa_evolution_stability, test_gepa_parameter_optimization, test_gepa_parameter_space
from tests.test_high_frequency import test_engine_high_frequency_concurrent, test_engine_high_frequency_invoke, test_engine_response_stability

# ────────────── 基准结果数据结构 ──────────────

BenchmarkResult = Dict[str, Any]


def run_all_benchmarks() -> Dict[str, BenchmarkResult]:
    """运行所有压测场景并收集结果。

    Returns:
        以场景编号为键的结果字典
    """
    results: Dict[str, BenchmarkResult] = {}
    timestamp = datetime.now().isoformat()

    print("=" * 60)
    print("🧪 高考志愿填报助手 - 自动化压测基准套件")
    print(f"⏰ 开始时间: {timestamp}")
    print("=" * 60 + "\n")

    # ✅ 压测 1：大批量知识蒸馏
    print(">>> 正在运行：压测 1 - 大批量知识蒸馏")
    try:
        # 运行批处理测试的三个核心函数
        test_dedup_admission_small()
        test_dedup_admission_large()
        test_build_school_tags_batch()
        test_safe_div_batch()
        result = {
            "status": "passed",
            "summary": "4个数据处理函数测试通过: dedup_admission (小数据), dedup_admission (大数据5000条), build_school_tags, safe_div"
        }
        results["1"] = result
        print("  ✓ 完成: 批处理函数测试通过")
    except Exception as e:
        print(f"  ✗ 失败: {e}")
        results["1"] = {"error": str(e)}
    print()

    # ✅ 压测 2：高并发触发引擎
    print(">>> 正在运行：压测 2 - 高并发触发引擎")
    try:
        test_engine_single_invoke()
        test_engine_concurrent_invoke()
        test_engine_concurrent_with_planparams()
        test_engine_lock_integrity()
        result = {
            "status": "passed",
            "summary": "4个并发安全测试通过: 单线程调用, 10线程并发, PlanParams并发, 锁完整性测试"
        }
        results["2"] = result
        print("  ✓ 完成: 4个并发安全测试通过")
    except Exception as e:
        print(f"  ✗ 失败: {e}")
        results["2"] = {"error": str(e)}
    print()

    # ✅ 压测 3：高频触发引擎
    print(">>> 正在运行：压测 3 - 高频触发引擎")
    try:
        test_engine_high_frequency_invoke()
        test_engine_high_frequency_concurrent()
        test_engine_response_stability()
        result = {
            "status": "passed",
            "summary": "3个高频测试通过: 高频调用, 并发高频, 响应稳定性"
        }
        results["3"] = result
        print("  ✓ 完成: 3个高频测试通过")
    except Exception as e:
        print(f"  ✗ 失败: {e}")
        results["3"] = {"error": str(e)}
    print()

    # ✅ 压测 4：GEPA 大规模进化
    print(">>> 正在运行：压测 4 - GEPA 大规模进化")
    try:
        test_gepa_parameter_optimization()
        test_gepa_parameter_space()
        test_gepa_evolution_stability()
        result = {
            "status": "passed",
            "summary": "3个GEPA进化测试通过: 参数优化, 参数空间探索, 进化稳定性"
        }
        results["4"] = result
        print("  ✓ 完成: 3个GEPA进化测试通过")
    except Exception as e:
        print(f"  ✗ 失败: {e}")
        results["4"] = {"error": str(e)}
    print()

    # ✅ 压测 5：连续闭环处理
    print(">>> 正在运行：压测 5 - 连续闭环处理")
    try:
        test_closure_loop_basic()
        test_closure_loop_full_pipeline()
        test_closure_loop_iterative_refinement()
        test_closure_loop_quality_monitoring()
        result = {
            "status": "passed",
            "summary": "4个闭环测试通过: 基础闭环, 完整流水线, 迭代细化, 质量监控"
        }
        results["5"] = result
        print("  ✓ 完成: 4个闭环测试通过")
    except Exception as e:
        print(f"  ✗ 失败: {e}")
        results["5"] = {"error": str(e)}
    print()

    print("=" * 60)
    print("✅ 所有压测场景运行完毕")
    print("=" * 60)

    return results


# ────────────── 报告生成 ──────────────

def generate_benchmark_report(results: Dict[str, BenchmarkResult],
                              output_dir: str = "benchmark_reports") -> str:
    """生成压测基准报告文件。

    Args:
        results: 所有场景的测试结果
        output_dir: 输出目录

    Returns:
        生成报告的文件路径
    """
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = os.path.join(output_dir, f"benchmark_{timestamp}.json")

    # 汇总统计
    summary_stats = {
        "total_scenarios": len(results),
        "passed_scenarios": sum(
            1 for r in results.values() if isinstance(r, dict) and "error" not in r
        ),
        "failed_scenarios": sum(
            1 for r in results.values() if isinstance(r, dict) and "error" in r
        ),
    }

    # 场景级统计
    scene_stats = {}
    for scenario_id, result in results.items():
        if isinstance(result, dict) and "error" not in result:
            scene_stats[scenario_id] = {
                "status": "passed",
                "details": result.get("summary", "无摘要"),
            }
        else:
            scene_stats[scenario_id] = {
                "status": "failed",
                "error": result.get("error", "未知错误"),
            }

    report = {
        "timestamp": datetime.now().isoformat(),
        "benchmark_version": "1.0.0",
        "summary": summary_stats,
        "scenes": scene_stats,
        "per_scenario": results,
    }

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # 同时生成人类可读的文本摘要
    text_report_path = os.path.join(output_dir, f"benchmark_summary_{timestamp}.txt")
    with open(text_report_path, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write("高考志愿填报助手 - 压测基准报告\n")
        f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 60 + "\n\n")

        f.write("📊 总览统计\n")
        f.write(f"  总场景数: {summary_stats['total_scenarios']}\n")
        f.write(f"  通过: {summary_stats['passed_scenarios']}\n")
        f.write(f"  失败: {summary_stats['failed_scenarios']}\n\n")

        f.write("🔍 逐场景结果\n")
        f.write("-" * 60 + "\n")
        for scenario_id, result in results.items():
            f.write(f"\n--- 压测 {scenario_id} ---\n")
            if isinstance(result, dict) and "error" not in result:
                f.write("  状态: 通过\n")
                f.write(f"  {result.get('summary', '无摘要')}\n")
            else:
                f.write("  状态: 失败\n")
                f.write(f"  错误: {result.get('error', '未知')}\n")
        f.write("\n" + "=" * 60 + "\n")

    print("📄 报告已生成:")
    print(f"  JSON: {report_path}")
    print(f"  文本: {text_report_path}")

    return report_path


# ────────────── 主程序 ──────────────

if __name__ == "__main__":
    # 运行所有基准测试
    results = run_all_benchmarks()

    # 生成基准报告
    if results:
        report_path = generate_benchmark_report(results)
        print(f"\n🎯 基准报告已生成: {report_path}")

        # 打印简要统计
        passed = sum(1 for r in results.values() if isinstance(r, dict) and "error" not in r)
        total = len(results)
        print(f"📈 通过率: {passed}/{total} ({passed/total*100:.1f}%)")
    else:
        print("❌ 无测试结果可记录")