"""
GEPA 遗传算法框架测试

验证 GEPA 框架的基本功能：种群初始化、进化过程、适应度评价。
"""
import sys

sys.path.insert(0, r"D:\CodeArts\gz\gaokao-volunteer-app")

from gaokao_app.config import RANK_RATIO_MAX, RANK_RATIO_MIN, SCHOOL_DB_KEY
from gaokao_app.engine import GaokaoEngine
from gaokao_app.evolution import (
    crossover,
    evaluate_fitness,
    gaussian_mutation,
    mutate_chromosome,
    random_gene,
    run_gepa_evolution,
    tournament_selection,
)


def test_basic_operations():
    """测试：基础遗传算法操作"""
    print("1. 基础操作测试")
    
    # 测试随机基因
    gene = random_gene()
    assert RANK_RATIO_MIN <= gene <= RANK_RATIO_MAX, f"Gene {gene} out of range"
    print(f"   ✓ random_gene: {gene:.4f} (在 [{RANK_RATIO_MIN}, {RANK_RATIO_MAX}] 范围内)")
    
    # 测试高斯突变
    original = 1.0
    mutated = gaussian_mutation(original)
    assert RANK_RATIO_MIN <= mutated <= RANK_RATIO_MAX, f"Mutated gene {mutated} out of range"
    print(f"   ✓ gaussian_mutation: {original} -> {mutated:.4f}")
    
    # 测试染色体突变
    chromosome = [0.8, 1.2, 1.5]
    mutated_chrom = mutate_chromosome(chromosome, mut_rate=1.0)
    assert len(mutated_chrom) == len(chromosome)
    print(f"   ✓ mutate_chromosome: {len(mutated_chrom)} 个基因处理完成")
    
    # 测试锦标赛选择
    population = [[0.5], [0.7], [0.3], [1.0]]
    fitnesses = [0.5, 0.7, 0.3, 1.0]
    parent = tournament_selection(population, fitnesses, k=3)
    assert parent in population, f"Selected parent {parent} not in population"
    print("   ✓ tournament_selection: 选择了有效父母")
    
    # 测试交叉
    parent1 = [0.8, 1.2]
    parent2 = [0.3, 0.9]
    child1, child2 = crossover(parent1, parent2, cross_rate=1.0)
    assert len(child1) == len(parent1)
    assert len(child2) == len(parent2)
    print(f"   ✓ crossover: 子代长度正确 ({len(child1)}, {len(child2)})")
    
    print("   ✓ 所有基础操作测试通过\n")


def test_evaluate_fitness():
    """测试：适应度评价"""
    print("2. 适应度评价测试")
    
    # 构建 engine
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
    
    # 测试染色体适应度
    chromosome = [1.0]
    fitness = evaluate_fitness(chromosome, engine, test_province="黑龙江", test_score=500,
                               test_category="物理类")
    assert isinstance(fitness, float), f"Fitness should be float, got {type(fitness)}"
    print(f"   ✓ evaluate_fitness: {fitness:.2f}")
    
    print("   ✓ 适应度评价测试通过\n")


def test_gepa_evolution():
    """测试：完整 GEPA 进化流程"""
    print("3. GEPA 进化流程测试")
    
    # 构建 engine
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
    
    # 运行简短进化 (2代 x 种群10)
    result = run_gepa_evolution(
        engine, population_size=10, generations=2,
        province="黑龙江", score=500, category="物理类"
    )
    
    # 验证结果结构
    assert "best_chromosome" in result, "Result should contain best_chromosome"
    assert "best_fitness" in result, "Result should contain best_fitness"
    assert "final_params" in result, "Result should contain final_params"
    assert "history" in result, "Result should contain history"
    
    # 验证染色体在合法范围内
    if result["best_chromosome"]:
        for gene in result["best_chromosome"]:
            assert RANK_RATIO_MIN <= gene <= RANK_RATIO_MAX, \
                f"Gene {gene} out of range [{RANK_RATIO_MIN}, {RANK_RATIO_MAX}]"
    
    print(f"   ✓ 最优染色体: {result['best_chromosome']}")
    print(f"   ✓ 最优适应度: {result['best_fitness']:.2f}")
    print(f"   ✓ 最终参数: {result['final_params']}")
    print(f"   ✓ 进化历史代数: {len(result['history'])} 代")
    
    print("   ✓ GEPA 进化流程测试通过\n")


def test_framework_import():
    """测试：框架导入"""
    print("4. 框架导入测试")
    
    # 验证所有主要函数都可以导入
    print("   ✓ 所有模块函数成功导入")
    
    print("   ✓ 框架导入测试通过\n")


if __name__ == "__main__":
    print("=== GEPA 遗传算法框架测试 ===\n")
    
    test_basic_operations()
    test_evaluate_fitness()
    test_gepa_evolution()
    test_framework_import()
    
    print("=== 所有 GEPA 框架测试通过 ===")