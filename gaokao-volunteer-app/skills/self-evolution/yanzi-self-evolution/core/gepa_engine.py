"""
GEPA 提示优化引擎 - 遗传进化提示优化
融合 DSPy + GEPA 遗传算法的 Prompt 优化框架

核心机制:
1. 变异 (Mutation): 对 Prompt 进行结构化修改
2. 交叉 (Crossover): 组合多个 Prompt 的优秀片段
3. 选择 (Selection): 基于评估分数选择最优变体
4. 进化 (Evolution): 多代迭代优化

数据来源:
- DSPy: 声明式优化框架
- GEPA: 遗传进化提示优化
- 胡霞核心: 策略提取与评估
"""

import json
import re
import random
import hashlib
from pathlib import Path
from typing import Dict, List, Any, Optional, Callable, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict


# ==================== 数据类 ====================

@dataclass
class PromptVariant:
    """Prompt 变体"""
    variant_id: str
    content: str
    version: str
    evaluation_score: float = 0.0
    confidence: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    generation_history: List[str] = field(default_factory=list)  # 父代 ID


@dataclass
class EvaluationResult:
    """评估结果"""
    prompt_id: str
    score: float              # 0-1 总分
    metrics: Dict[str, float] = field(default_factory=dict)  # 细分指标
    feedback: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class OptimizationResult:
    """优化结果"""
    original_prompt: str
    optimized_prompt: str
    improvement: float
    generations: int
    final_score: float
    variant_history: List[PromptVariant]
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


# ==================== GEPA 引擎 ====================

class GEPAEngine:
    """
    遗传进化提示优化引擎
    
    核心算法:
    1. 初始化种群: 生成多个 Prompt 变体
    2. 评估: 对每个变体进行评分
    3. 选择: 保留高分变体
    4. 交叉: 组合优秀变体的片段
    5. 变异: 对部分变体进行随机修改
    6. 迭代: 重复 2-5 直到收敛
    
    参数:
    - population_size: 种群大小
    - mutation_rate: 变异率
    - crossover_rate: 交叉率
    - max_generations: 最大代数
    - convergence_threshold: 收敛阈值
    """
    
    def __init__(
        self,
        population_size: int = 10,
        mutation_rate: float = 0.3,
        crossover_rate: float = 0.5,
        max_generations: int = 20,
        convergence_threshold: float = 0.05,
        evaluator: Callable = None
    ):
        """
        初始化 GEPA 引擎
        
        Args:
            population_size: 种群大小 (变体数量)
            mutation_rate: 变异率
            crossover_rate: 交叉率
            max_generations: 最大进化代数
            convergence_threshold: 收敛阈值 (分数变化低于此值则停止)
            evaluator: 评估函数 (可选, 默认使用内置评估)
        """
        self.population_size = population_size
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate
        self.max_generations = max_generations
        self.convergence_threshold = convergence_threshold
        self.evaluator = evaluator or self._default_evaluator
        
        # 种群: 当前代的变体列表
        self._population: List[PromptVariant] = []
        
        # 历史记录
        self._history: List[Dict[str, Any]] = []
        
        # 统计
        self._stats = {
            "total_optimizations": 0,
            "total_generations": 0,
            "avg_improvement": 0.0
        }
    
    def optimize(
        self,
        original_prompt: str,
        task_description: str,
        evaluation_data: List[Dict] = None,
        constraints: Dict[str, Any] = None
    ) -> OptimizationResult:
        """
        执行遗传优化
        
        Args:
            original_prompt: 原始 Prompt
            task_description: 任务描述
            evaluation_data: 评估数据 (输入输出对)
            constraints: 约束条件
            
        Returns:
            优化结果
        """
        constraints = constraints or {}
        
        # 第 1 步: 初始化种群
        population = self._initialize_population(
            original_prompt,
            task_description,
            constraints
        )
        
        self._population = population
        generation_history = []
        best_score = 0.0
        best_variant = None
        
        print(f"[GEPA] 开始优化 - 初始种群: {len(population)}")
        
        # 第 2-6 步: 进化循环
        for generation in range(self.max_generations):
            self._stats["total_generations"] += 1
            
            # 评估当前种群
            for variant in population:
                result = self.evaluator(variant, evaluation_data)
                variant.evaluation_score = result.score
                variant.metadata['metrics'] = result.metrics
                variant.metadata['feedback'] = result.feedback
            
            # 找最佳变体
            current_best = max(population, key=lambda v: v.evaluation_score)
            
            if current_best.evaluation_score > best_score:
                best_score = current_best.evaluation_score
                best_variant = current_variant
            
            # 记录历史
            generation_history.append({
                "generation": generation,
                "best_score": current_best.evaluation_score,
                "best_variant_id": current_best.variant_id,
                "avg_score": sum(v.evaluation_score for v in population) / len(population)
            })
            
            # 检查收敛
            if generation > 0:
                prev_best = generation_history[-2]["best_score"] if len(generation_history) >= 2 else 0
                if abs(current_best.evaluation_score - prev_best) < self.convergence_threshold:
                    print(f"[GEPA] 第 {generation} 代收敛, 分数: {current_best.evaluation_score:.4f}")
                    break
            
            # 选择
            selected = self._selection(population)
            
            # 交叉
            if random.random() < self.crossover_rate and len(selected) >= 2:
                population = self._crossover(selected, population_size=self.population_size)
            else:
                population = selected.copy()
            
            # 变异
            population = self._mutation(population)
        
        # 最终评估
        final_best = max(population, key=lambda v: v.evaluation_score)
        
        self._stats["total_optimizations"] += 1
        improvement = final_best.evaluation_score - (self._history[-1]['final_score'] if self._history else 0)
        self._stats["avg_improvement"] = improvement
        
        result = OptimizationResult(
            original_prompt=original_prompt,
            optimized_prompt=final_best.content,
            improvement=final_best.evaluation_score - (
                next(
                    (h['original_score'] for h in reversed(self._history) if h['original_score'] is not None),
                    0
                )
            ),
            generations=generation + 1,
            final_score=final_best.evaluation_score,
            variant_history=population,
            created_at=datetime.now().isoformat()
        )
        
        # 记录历史
        self._history.append({
            "original_score": 0.0,  # 初始分数
            "final_score": final_best.evaluation_score,
            "improvement": improvement,
            "generations": generation + 1,
            "timestamp": datetime.now().isoformat()
        })
        
        print(f"[GEPA] 优化完成 - 代数: {generation + 1}, 最佳分数: {final_best.evaluation_score:.4f}")
        
        return result
    
    def _initialize_population(
        self,
        original_prompt: str,
        task_description: str,
        constraints: Dict[str, Any]
    ) -> List[PromptVariant]:
        """
        初始化种群: 生成多个变体
        
        策略:
        1. 原始 Prompt
        2. 简化版
        3. 结构化版
        4. 示例增强版
        5. 约束强化版
        6. 随机变异
        """
        population = []
        
        # 变体 1: 原始
        population.append(PromptVariant(
            variant_id=self._generate_id("v1"),
            content=original_prompt,
            version="0.0",
            metadata={"type": "original"}
        ))
        
        # 变体 2: 简化
        simplified = self._simplify_prompt(original_prompt)
        population.append(PromptVariant(
            variant_id=self._generate_id("v2"),
            content=simplified,
            version="0.1",
            metadata={"type": "simplified"}
        ))
        
        # 变体 3: 结构化
        structured = self._structure_prompt(original_prompt, task_description)
        population.append(PromptVariant(
            variant_id=self._generate_id("v3"),
            content=structured,
            version="0.2",
            metadata={"type": "structured"}
        ))
        
        # 变体 4: 示例增强
        exemplified = self._add_examples(original_prompt, task_description)
        population.append(PromptVariant(
            variant_id=self._generate_id("v4"),
            content=exemplified,
            version="0.3",
            metadata={"type": "exemplified"}
        ))
        
        # 变体 5-10: 随机变异
        for i in range(5, self.population_size + 1):
            variant = self._mutate_prompt(original_prompt, seed=i)
            population.append(variant)
        
        return population
    
    def _simplify_prompt(self, prompt: str) -> str:
        """简化 Prompt"""
        # 移除冗余描述
        simplified = prompt
        
        # 合并相近段落
        simplified = re.sub(r'\n{3,}', '\n\n', simplified)
        
        # 简化列表格式
        simplified = re.sub(r'\n\s*-\s+', '\n  - ', simplified)
        
        # 保留核心指令
        lines = simplified.split('\n')
        key_lines = [
            line for line in lines
            if any(kw in line.lower() for kw in ['必须', '应该', '不要', '优先', '注意'])
        ]
        
        if key_lines:
            return '\n'.join(key_lines[:20])
        
        return simplified
    
    def _structure_prompt(self, prompt: str, task_desc: str) -> str:
        """结构化 Prompt"""
        structured = f"""# 系统角色
你是一个专业的 AI 助手, 专注于 {task_desc or '高质量任务执行'}。

## 核心原则
1. 简洁高效
2. 准确可靠
3. 用户友好

## 执行步骤
{prompt}

## 输出要求
- 使用 Markdown 格式
- 保持结构清晰
- 包含必要的解释
"""
        return structured
    
    def _add_examples(self, prompt: str, task_desc: str) -> str:
        """添加示例"""
        exemplified = f"""{prompt}

## 示例

### 示例 1: 基本任务
**输入**: 用户请求
**处理**: 执行步骤
**输出**: 结果

### 示例 2: 复杂任务
**输入**: 用户请求
**处理**: 分解步骤, 逐步执行
**输出**: 分步结果
"""
        return exemplified
    
    def _mutate_prompt(self, prompt: str, seed: int = 0) -> PromptVariant:
        """变异 Prompt"""
        random.seed(seed)
        
        mutations = [
            self._reorder_sections,
            self._modify_tone,
            self._add_constraints,
            self._change_format
        ]
        
        mutation_func = random.choice(mutations)
        mutated = mutation_func(prompt)
        
        return PromptVariant(
            variant_id=self._generate_id(f"mutant_{seed}"),
            content=mutated,
            version=f"{seed}.0",
            metadata={"type": "mutated", "mutation": mutation_func.__name__}
        )
    
    def _reorder_sections(self, prompt: str) -> str:
        """重新排列段落顺序"""
        sections = prompt.split('\n\n')
        random.shuffle(sections)
        return '\n\n'.join(sections)
    
    def _modify_tone(self, prompt: str) -> str:
        """修改语气"""
        tone_mods = [
            ("请尽量", "必须"),
            ("建议", "推荐"),
            ("可以", "应该"),
            ("尝试", "务必"),
        ]
        
        result = prompt
        for old, new in tone_mods:
            if random.random() < 0.5:
                result = result.replace(old, new)
        
        return result
    
    def _add_constraints(self, prompt: str) -> str:
        """添加约束"""
        constraints = [
            "\n## 约束条件\n- 回答长度不超过 500 字\n- 必须包含关键步骤",
            "\n## 质量要求\n- 确保准确性\n- 避免模糊描述",
            "\n## 格式要求\n- 使用 Markdown\n- 列表优先",
        ]
        
        result = prompt
        if random.random() < 0.5:
            result += random.choice(constraints)
        
        return result
    
    def _change_format(self, prompt: str) -> str:
        """改变格式"""
        if '# ' not in prompt:
            return "# 系统提示\n\n" + prompt
        return prompt
    
    # ==================== 选择 ====================

    def _selection(self, population: List[PromptVariant]) -> List[PromptVariant]:
        """
        选择精英个体 (Tournament Selection)
        
        策略:
        - 保留前 20% 最优
        - 其余随机选择
        """
        sorted_pop = sorted(population, key=lambda v: v.evaluation_score, reverse=True)
        
        # 精英保留
        elite_count = max(1, len(sorted_pop) // 5)
        elite = sorted_pop[:elite_count]
        
        # 随机选择
        remaining = random.sample(
            sorted_pop[elite_count:],
            min(len(sorted_pop) - elite_count, self.population_size - elite_count)
        )
        
        return elite + remaining
    
    # ==================== 交叉 ====================

    def _crossover(
        self,
        parents: List[PromptVariant],
        population_size: int
    ) -> List[PromptVariant]:
        """
        交叉: 组合两个父代的片段
        
        策略:
        - 段落级交叉 (Swap Sections)
        - 随机选择 2 个父代
        """
        if len(parents) < 2:
            return parents.copy()
        
        children = []
        
        for i in range(0, len(parents) - 1, 2):
            parent1 = parents[i]
            parent2 = parents[i + 1]
            
            # 段落级交叉
            sections1 = parent1.content.split('\n\n')
            sections2 = parent2.content.split('\n\n')
            
            # 随机选择交叉点
            if sections1 and sections2:
                crossover_point = random.randint(1, min(len(sections1), len(sections2)) - 1)
                
                child_content = '\n\n'.join(sections1[:crossover_point] + sections2[crossover_point:])
                
                child = PromptVariant(
                    variant_id=self._generate_id("cross"),
                    content=child_content,
                    version=f"{parent1.version}_{parent2.version}",
                    metadata={
                        "type": "crossover",
                        "parents": [parent1.variant_id, parent2.variant_id]
                    },
                    generation_history=[parent1.variant_id, parent2.variant_id]
                )
                children.append(child)
        
        # 补充到 population_size
        while len(children) < population_size:
            children.append(random.choice(parents))
        
        return children[:population_size]
    
    # ==================== 变异 ====================

    def _mutation(self, population: List[PromptVariant]) -> List[PromptVariant]:
        """
        变异: 对部分个体进行随机修改
        
        策略:
        - 按 mutation_rate 概率变异
        - 保持种群多样性
        """
        mutated = []
        
        for variant in population:
            if random.random() < self.mutation_rate:
                # 应用变异
                new_content = self._mutate_prompt(variant.content, seed=int(time.time()))
                variant.content = new_content
                variant.version = f"{variant.version}-mut"
                variant.evaluation_score = 0.0  # 重置分数
                variant.metadata['mutated'] = True
                mutated.append(variant)
            else:
                mutated.append(variant)
        
        return mutated
    
    # ==================== 评估 ====================

    def _default_evaluator(
        self,
        variant: PromptVariant,
        evaluation_data: List[Dict] = None
    ) -> EvaluationResult:
        """
        默认评估函数
        
        评估指标:
        1. 简洁性 (Simplicity): 长度适中, 无冗余
        2. 清晰度 (Clarity): 指令明确, 无歧义
        3. 完整性 (Completeness): 覆盖核心需求
        4. 约束性 (Constraint): 有质量要求
        5. 示例性 (Examples): 有示例辅助
        """
        content = variant.content
        score = 0.0
        metrics = {}
        
        # 1. 简洁性 (0-1)
        length = len(content)
        if 100 <= length <= 5000:
            simplicity = 1.0
        elif length < 100:
            simplicity = 0.3
        elif length > 10000:
            simplicity = 0.5
        else:
            simplicity = 0.8
        metrics['simplicity'] = simplicity
        score += simplicity * 0.2
        
        # 2. 清晰度 (0-1)
        has_instructions = bool(re.search(r'(?:必须|应该|请|优先|注意|步骤)', content))
        has_structure = bool(re.search(r'#|##|1\.|-\s', content))
        clarity = (0.6 if has_instructions else 0.3) + (0.3 if has_structure else 0.0)
        clarity = min(clarity, 1.0)
        metrics['clarity'] = clarity
        score += clarity * 0.3
        
        # 3. 完整性 (0-1)
        has_role = bool(re.search(r'(?:角色|助手|AI|你是一名)', content))
        has_principles = bool(re.search(r'(?:原则|准则|规范)', content))
        has_steps = bool(re.search(r'(?:步骤|流程|执行)', content))
        completeness = 0.3 * (1 if has_role else 0) + 0.3 * (1 if has_principles else 0) + 0.4 * (1 if has_steps else 0)
        metrics['completeness'] = completeness
        score += completeness * 0.2
        
        # 4. 约束性 (0-1)
        has_constraints = bool(re.search(r'(?:约束|限制|不要|禁止|避免)', content))
        has_quality = bool(re.search(r'(?:质量|准确|精确|完整)', content))
        constraint = 0.5 * (1 if has_constraints else 0) + 0.5 * (1 if has_quality else 0)
        metrics['constraint'] = constraint
        score += constraint * 0.15
        
        # 5. 示例性 (0-1)
        has_examples = bool(re.search(r'(?:示例|example|case|示范)', content))
        metrics['examples'] = 1.0 if has_examples else 0.0
        score += metrics['examples'] * 0.05
        
        # 综合评分
        score = round(min(score, 1.0), 4)
        
        return EvaluationResult(
            prompt_id=variant.variant_id,
            score=score,
            metrics=metrics,
            feedback=f"简洁:{simplicity:.2f} 清晰:{clarity:.2f} 完整:{completeness:.2f} 约束:{constraint:.2f} 示例:{metrics['examples']:.1f}"
        )
    
    def set_custom_evaluator(self, evaluator: Callable):
        """设置自定义评估函数"""
        self.evaluator = evaluator
    
    # ==================== 辅助方法 ====================

    def _generate_id(self, prefix: str = "var") -> str:
        """生成唯一 ID"""
        ts = datetime.now().strftime('%Y%m%d%H%M%S')
        suffix = hashlib.md5(str(time.time()).encode()).hexdigest()[:6]
        return f"{prefix}_{ts}_{suffix}"
    
    def get_population(self) -> List[PromptVariant]:
        """获取当前种群"""
        return self._population.copy()
    
    def get_history(self) -> List[Dict]:
        """获取优化历史"""
        return self._history.copy()
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return self._stats.copy()
    
    def reset(self):
        """重置引擎"""
        self._population.clear()
        self._history.clear()
        self._stats = {
            "total_optimizations": 0,
            "total_generations": 0,
            "avg_improvement": 0.0
        }
    
    def __repr__(self):
        return f"GEPAEngine(pop={self.population_size}, gen={self.max_generations})"


# ==================== 高级功能 ====================

class EvolutionaryPromptOptimizer:
    """
    进化式 Prompt 优化器 - 高层 API
    
    提供:
    1. 自动化优化流程
    2. 多任务优化
    3. 版本管理
    4. A/B 测试
    """
    
    def __init__(
        self,
        gpa_engine: GEPAEngine = None,
        output_dir: str = None
    ):
        """
        初始化优化器
        
        Args:
            gpa_engine: GEPA 引擎实例
            output_dir: 输出目录
        """
        self.gpa_engine = gpa_engine or GEPAEngine()
        self.output_dir = Path(output_dir) if output_dir else Path(__file__).parent.parent / "prompts"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # 版本管理
        self._versions: Dict[str, str] = {}
    
    def optimize_prompt(
        self,
        prompt: str,
        task: str,
        name: str = "default",
        **kwargs
    ) -> OptimizationResult:
        """
        优化 Prompt
        
        Args:
            prompt: 原始 Prompt
            task: 任务描述
            name: 命名
            **kwargs: 传递给 GEPA 的参数
            
        Returns:
            优化结果
        """
        result = self.gpa_engine.optimize(
            original_prompt=prompt,
            task_description=task,
            **kwargs
        )
        
        # 保存优化结果
        version = f"{name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        result_file = self.output_dir / f"{version}.json"
        
        with open(result_file, 'w', encoding='utf-8') as f:
            json.dump({
                'original_prompt': result.original_prompt,
                'optimized_prompt': result.optimized_prompt,
                'improvement': result.improvement,
                'generations': result.generations,
                'final_score': result.final_score,
                'created_at': result.created_at,
                'variants_count': len(result.variant_history)
            }, f, ensure_ascii=False, indent=2)
        
        self._versions[name] = version
        
        return result
    
    def compare_variants(
        self,
        variant1: PromptVariant,
        variant2: PromptVariant,
        evaluation_data: List[Dict] = None
    ) -> Dict:
        """
        对比两个变体
        
        Args:
            variant1: 变体 1
            variant2: 变体 2
            evaluation_data: 评估数据
            
        Returns:
            对比结果
        """
        eval1 = self.gpa_engine.evaluator(variant1, evaluation_data)
        eval2 = self.gpa_engine.evaluator(variant2, evaluation_data)
        
        return {
            "variant1": {
                "id": variant1.variant_id,
                "score": eval1.score,
                "metrics": eval1.metrics,
                "length": len(variant1.content)
            },
            "variant2": {
                "id": variant2.variant_id,
                "score": eval2.score,
                "metrics": eval2.metrics,
                "length": len(variant2.content)
            },
            "winner": "variant1" if eval1.score > eval2.score else "variant2",
            "score_diff": abs(eval1.score - eval2.score)
        }
    
    def get_best_prompt(self, name: str = None) -> Optional[str]:
        """获取最佳 Prompt"""
        target_name = name or list(self._versions.keys())[-1]
        version = self._versions.get(target_name)
        if not version:
            return None
        
        version_file = self.output_dir / f"{version}.json"
        if version_file.exists():
            with open(version_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get('optimized_prompt')
        
        return None


# ==================== 测试 ====================

if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    
    print("=" * 60)
    print("GEPA 提示优化引擎测试")
    print("=" * 60)
    
    # 原始 Prompt
    original = """你是一名 AI 助手。你需要回答用户的问题。

要求:
- 回答要准确
- 回答要详细
- 保持友好"""
    
    # 创建优化器
    optimizer = EvolutionaryPromptOptimizer()
    
    # 执行优化
    print("\n[测试] 开始优化...")
    result = optimizer.optimize_prompt(
        prompt=original,
        task="通用问答",
        name="test_optimization"
    )
    
    print(f"\n优化结果:")
    print(f"  原始分数: 0.0")
    print(f"  优化分数: {result.final_score:.4f}")
    print(f"  改善: {result.improvement:.4f}")
    print(f"  进化代数: {result.generations}")
    
    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
