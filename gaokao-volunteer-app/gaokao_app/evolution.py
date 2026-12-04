"""
高考志愿填报助手 - GEPA 遗传算法框架

基于遗传算法优化冲稳保参数（RANK_RATIO 等阈值），实现自适应调整。
框架设计为无外部依赖，仅使用 Python 标准库，便于在各种环境中运行。

染色体编码：RANK_RATIO_MIN..RANK_RATIO_MAX 之间的实数值
适应度函数：方案推荐院校数量 / 质量评分
进化操作：轮盘赋选 + 高斯突变 + 单点交叉
"""

from __future__ import annotations

import logging
import random
from typing import Any, Dict, List, Optional, Tuple, Union

from .config import (
    RANK_RATIO_MAX,
    RANK_RATIO_MIN,
)
from .engine import GaokaoEngine
from .models import PlanParams

logger = logging.getLogger(__name__)


class _GEPAStopSignal(RuntimeError):
    """GEPA 进化终止信号：I/O 熔断等不可恢复状态，必须向主循环传播。

    evaluate_fitness 的兜底 except 会吞掉普通异常返回 fitness=0，
    本信号类型被显式放行——否则熔断被折叠成适应度 0，进化后半程
    在纯噪声中"收敛"且无任何提示（v3.13.100 F-12）。
    """

# ────────────── 基因类型定义 ──────────────

GeneType = float  # RANK_RATIO 类型为实数


# ────────────── 个体基因操作 ──────────────

def random_gene(min_val: float = RANK_RATIO_MIN, max_val: float = RANK_RATIO_MAX) -> GeneType:
    """随机生成一个基因值。"""
    return random.uniform(min_val, max_val)


def tournament_selection(population: List[List[GeneType]],
                         fitnesses: List[float],
                         k: int = 3) -> List[GeneType]:
    """锦标赛选择：从种群中随机选取 k 个个体，适应度最高者被选为父母。

    Args:
        population: 种群
        fitnesses: 适应度值列表
        k: 锦标赛规模

    Returns:
        选中的父母基因序列
    """
    if not population:
        raise ValueError("tournament_select: population 不能为空")
    # k > 种群数（小种群或配置过大）时 random.sample 抛 ValueError；
    # 钳制到种群规模，最小 1。
    k = max(1, min(k, len(population)))
    indices = random.sample(range(len(population)), k)
    best_idx = max(indices, key=lambda i: fitnesses[i])
    return population[best_idx]


def crossover(parent1: List[GeneType], parent2: List[GeneType],
              cross_rate: float = 0.8) -> Tuple[List[GeneType], List[GeneType]]:
    """单点交叉：以 probability 将两个父母的基因序列交叉，产生子代。

    Args:
        parent1: 父母1
        parent2: 父母2
        cross_rate: 交叉率

    Returns:
        子代1、子代2
    """
    if random.random() > cross_rate:
        return parent1[:], parent2[:]

    # 单点交叉：仅当染色体长度 > 1 时才进行交叉
    if len(parent1) <= 1:
        return parent1[:], parent2[:]

    cross_point = random.randint(1, len(parent1) - 1)
    child1 = parent1[:cross_point] + parent2[cross_point:]
    child2 = parent2[:cross_point] + parent1[cross_point:]
    return child1, child2


def gaussian_mutation(gene: GeneType, min_val: float = RANK_RATIO_MIN,
                      max_val: float = RANK_RATIO_MAX, mu: float = 0.0,
                      sigma: float = 0.1) -> GeneType:
    """高斯突变：以正态分布扰动基因值，并截断到合法范围。

    Args:
        gene: 待突变的基因
        min_val: 最小值
        max_val: 最大值
        mu: 正态分布均值
        sigma: 正态分布标准差

    Returns:
        突变后的基因
    """
    mutated = gene + random.gauss(mu, sigma)
    return max(min_val, min(max_val, mutated))


def mutate_chromosome(chromosome: List[GeneType], min_val: float = RANK_RATIO_MIN,
                      max_val: float = RANK_RATIO_MAX, mut_rate: float = 0.2,
                      mu: float = 0.0, sigma: float = 0.1) -> List[GeneType]:
    """对染色体中的每个基因独立进行突变。

    Args:
        chromosome: 待突变的染色体
        min_val: 最小值
        max_val: 最大值
        mut_rate: 每个基因突变的概率
        mu: 正态分布均值
        sigma: 正态分布标准差

    Returns:
        突变后的染色体
    """
    mutated = []
    for gene in chromosome:
        if random.random() < mut_rate:
            mutated.append(gaussian_mutation(gene, min_val, max_val, mu, sigma))
        else:
            mutated.append(gene)
    return mutated


# ────────────── 适应度评价 ──────────────

def evaluate_fitness(chromosome: List[GeneType], engine: GaokaoEngine,
                     test_province: str = "黑龙江", test_score: int = 500,
                     test_category: str = "物理类",
                     return_details: bool = False) -> Union[float, Tuple[float, dict]]:
    """评价染色体的适应度。

    通过在给定分数/省份下生成方案并统计推荐院校数量来评价。
    较大的 RANK_RATIO 值倾向于产生更“冒险”的方案（冲刺多），
    较小的 RANK_RATIO 值倾向于产生更“保守”的方案（稳妥多）。

    适应度函数设计目标：在冲刺与稳妥之间寻找平衡。

    Args:
        chromosome: 染色体（RANK_RATIO 参数序列）
        engine: 高考志愿填报引擎实例
        test_province: 测试省份
        test_score: 测试分数
        test_category: 测试科类
        return_details: 是否返回详细信息

    Returns:
        适应度值（较大更好）
    """
    # 将染色体中的第一个基因作为当前世代的 RANK_RATIO 参数
    # 后续基因可用于其他参数（如上下界偏移等）
    rank_ratio = chromosome[0] if chromosome else 1.0

    # 基于当前阈值生成方案并统计质量
    try:
        # 创建带有优化参数的 PlanParams
        params = PlanParams(
            province=test_province,
            score=test_score,
            category=test_category,
        )

        # 预先初始化细节字段：generate_plan 失败分支也走 return_details 返回，
        # 若只在 else 分支定义，失败时会 UnboundLocalError。
        school_count = 0
        quality_bonus = 0.0

        # 使用 engine 生成方案。
        # v3.13.100 修复（F-1 GEPA 基因接线）：此前 rank_ratio 计算后从未
        # 传入 generate_plan，所有染色体适应度完全相同，进化退化为随机
        # 选择（"假进化"）。现通过引擎新增的 rank_ratio_override 参数把
        # 基因真正接入位次分档逻辑。
        result = engine.generate_plan(
            params=params,
            rank_ratio_override=rank_ratio if chromosome else None,
        )

        if not isinstance(result, dict) or "error" in result:
            # v3.13.100 修复（F-12）：I/O 熔断导致的失败必须向进化主循环
            # 抛出可识别的终止信号——旧行为把熔断折叠成 fitness=0，
            # 进化后半程在纯噪声中"收敛"，best_chromosome 不可复现且无提示。
            # 注意：必须用专用异常类型并让下方 except 原样放行——
            # RuntimeError 会被本函数自身的兜底 except 捕获吞掉。
            code = result.get("code") if isinstance(result, dict) else None
            if code in ("CIRCUIT_BREAKER_OPEN", "IO_THRESHOLD_EXCEEDED"):
                raise _GEPAStopSignal(f"GEPA 评估触发引擎熔断({code})，进化中止")
            # 方案生成失败，给予低适应度
            fitness = 0.0
        else:
            # generate_plan 返回 {"rush": [...], "stable": [...], "safe": [...]}，
            # 无 "schools" 键，需三档累加得到推荐院校总数。
            rush = result.get("rush", []) or []
            stable = result.get("stable", []) or []
            safe = result.get("safe", []) or []
            schools = rush + stable + safe
            # 计算基础适应度：推荐院校数量
            school_count = len(schools) if schools else 0

            # 质量加分：院校985/211比例
            quality_bonus = 0.0
            if schools:
                for school in schools:
                    # 简化的质量评分
                    status = school.get("school_status", "")
                    if status in ("985", "211", "双一流"):
                        quality_bonus += 1.0

            # 综合适应度：院校数 + 质量加权
            fitness = school_count + 0.1 * quality_bonus

        if return_details:
            return fitness, {
                "rank_ratio": rank_ratio,
                "school_count": school_count,
                "quality_bonus": quality_bonus,
            }
        return fitness

    except _GEPAStopSignal:
        # v3.13.100 修复（F-12）：熔断终止信号必须原样放行——
        # 若落入下方兜底 except，会被折叠成 fitness=0 而失去终止语义。
        raise
    except Exception as e:
        # v3.13.100 修复（F-6）：任何异常均返回最低适应度，但必须记录日志——
        # 旧写法静默吞掉（数据损坏/代码缺陷全部折叠为 fitness=0），
        # 进化全程无任何可观测信号，与引擎侧"except 后至少 logger"的
        # 风格不对称。return_details=True 时保持二元组契约，
        # 否则调用方解包 ``fitness, detail = ...`` 会 ValueError。
        logger.debug("fitness 评估失败: %s", e, exc_info=True)
        if return_details:
            return 0.0, {
                "rank_ratio": 0.0,
                "school_count": 0,
                "quality_bonus": 0.0,
                "error": True,
            }
        return 0.0


# ────────────── 进化引擎 ──────────────

class GEPAEngine:
    """GEPA 遗传算法引擎。

    负责管理种群、进化操作和终止条件。
    """

    def __init__(self, population_size: int = 20, generations: int = 10,
                 mutation_rate: float = 0.2, crossover_rate: float = 0.8,
                 tournament_size: int = 3,
                 gene_min: float = RANK_RATIO_MIN, gene_max: float = RANK_RATIO_MAX):
        # v3.13.100 修复（F-17）：population_size/generations 无下界校验——
        # population_size=0 时 initialize_population 返回 []，evolve 中
        # indexed_sorted[i] 抛 IndexError、max(range(len([]))) 抛 ValueError。
        # 统一下界钳制为 1。
        try:
            self.population_size = max(1, int(population_size))
        except (TypeError, ValueError):
            self.population_size = 20
        try:
            self.generations = max(1, int(generations))
        except (TypeError, ValueError):
            self.generations = 10
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate
        self.tournament_size = tournament_size
        self.gene_min = gene_min
        self.gene_max = gene_max

        self.history: List[Dict[str, Any]] = []

    def initialize_population(self, chromosome_length: int = 1) -> List[List[GeneType]]:
        """初始化种群：随机生成 population_size 条染色体。

        Args:
            chromosome_length: 每条染色体的基因数量

        Returns:
            初始种群
        """
        population = []
        for _ in range(self.population_size):
            chromosome = [random_gene(self.gene_min, self.gene_max) for _ in range(chromosome_length)]
            population.append(chromosome)
        return population

    def evolve(self, engine: GaokaoEngine, test_province: str = "黑龙江",
               test_score: int = 500, test_category: str = "物理类",
               save_history: bool = True) -> Tuple[List[GeneType], float]:
        """运行完整进化过程。

        Args:
            engine: 高考志愿填报引擎实例
            test_province: 测试省份
            test_score: 测试分数
            test_category: 测试科类
            save_history: 是否保存进化历史

        Returns:
            最优染色体、最优适应度
        """
        # 初始化种群
        population = self.initialize_population(chromosome_length=1)

        best_chromosome: Optional[List[GeneType]] = None
        best_fitness: float = -float('inf')

        for generation in range(self.generations):
            # 计算种群适应度
            fitnesses = []
            for chromosome in population:
                fit = evaluate_fitness(chromosome, engine, test_province, test_score, test_category)
                fitnesses.append(fit)

                # 更新最优
                if fit > best_fitness:
                    best_fitness = fit
                    best_chromosome = chromosome[:]

            # 记录历史
            if save_history:
                avg_fitness = sum(fitnesses) / len(fitnesses) if fitnesses else 0
                self.history.append({
                    "generation": generation,
                    "best_fitness": best_fitness,
                    "avg_fitness": avg_fitness,
                    "best_chromosome": best_chromosome[:] if best_chromosome else [],
                })

            # 精英保留：保留最优个体到下一代
            elite_count = 1
            elites = []
            if elite_count > 0:
                # 选取适应度前 elite_count 个个体
                indexed = list(enumerate(fitnesses))
                indexed_sorted = sorted(indexed, key=lambda x: x[1], reverse=True)
                for i in range(elite_count):
                    elites.append(population[indexed_sorted[i][0]][:])

            # 生成新种群
            new_population = elites[:]  # 保留精英

            while len(new_population) < self.population_size:
                # 父母选择
                parent1 = tournament_selection(population, fitnesses, self.tournament_size)
                parent2 = tournament_selection(population, fitnesses, self.tournament_size)

                # 交叉
                child1, child2 = crossover(parent1, parent2, self.crossover_rate)

                # 突变
                child1 = mutate_chromosome(child1, self.gene_min, self.gene_max,
                                           self.mutation_rate)
                child2 = mutate_chromosome(child2, self.gene_min, self.gene_max,
                                           self.mutation_rate)

                new_population.append(child1)
                if len(new_population) < self.population_size:
                    new_population.append(child2)

            population = new_population

        # 最终适应度评估
        final_fitnesses = []
        for chromosome in population:
            fit = evaluate_fitness(chromosome, engine, test_province, test_score, test_category)
            final_fitnesses.append(fit)

        # 返回最优个体
        best_idx = max(range(len(final_fitnesses)), key=lambda i: final_fitnesses[i])
        return population[best_idx][:], final_fitnesses[best_idx]

    def get_history(self) -> List[Dict[str, Any]]:
        """获取进化历史。

        Returns:
            包含每代最佳适应度、平均适应度和最优染色体的历史列表
        """
        return self.history


# ────────────── 便捷函数 ──────────────

def run_gepa_evolution(engine: GaokaoEngine, population_size: int = 20,
                       generations: int = 10, province: str = "黑龙江",
                       score: int = 500, category: str = "物理类") -> Dict[str, Any]:
    """运行 GEPA 进化并返回结果摘要。

    Args:
        engine: 高考志愿填报引擎实例
        population_size: 种群规模
        generations: 进化代数
        province: 测试省份
        score: 测试分数
        category: 测试科类

    Returns:
        包含进化结果的字典
    """
    gepa = GEPAEngine(population_size=population_size, generations=generations)
    best_chromosome, best_fitness = gepa.evolve(
        engine, test_province=province, test_score=score, test_category=category
    )

    return {
        "best_chromosome": best_chromosome,
        "best_fitness": best_fitness,
        "population_size": population_size,
        "generations": generations,
        "history": gepa.get_history(),
        "final_params": {"rank_ratio": best_chromosome[0] if best_chromosome else 1.0},
    }


# ────────────── 演示主程序 ──────────────

if __name__ == "__main__":
    import sys
    sys.path.insert(0, r"./")

    from gaokao_app.config import SCHOOL_DB_KEY
    from gaokao_app.engine import GaokaoEngine

    # 构建 minimal engine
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

    print("=== GEPA 遗传算法演示 ===\n")

    # 运行进化
    result = run_gepa_evolution(
        engine, population_size=15, generations=5,
        province="黑龙江", score=500, category="物理类"
    )

    print("\n=== 进化结果 ===")
    print(f"最优染色体 (RANK_RATIO): {result['best_chromosome']}")
    print(f"最优适应度: {result['best_fitness']:.2f}")
    print(f"进化参数: {result['final_params']}")
    print("\n历代进化:")
    for entry in result["history"]:
        print(f"  代 {entry['generation'] + 1}: 最佳 {entry['best_fitness']:.2f}, 平均 {entry['avg_fitness']:.2f}")