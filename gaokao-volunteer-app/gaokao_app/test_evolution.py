"""高考志愿填报助手 - GEPAEngine 单元/回归测试

使用精简测试数据，不依赖 225MB builtin_data.json，可在无 customtkinter 环境下运行。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import importlib.util
import types as _types

APP_DIR = os.path.dirname(os.path.abspath(__file__))
GAOKAO_APP_DIR = APP_DIR
if "gaokao_app" not in sys.modules:
    _stub = _types.ModuleType("gaokao_app")
    _stub.__path__ = [GAOKAO_APP_DIR]
    _stub.__file__ = os.path.join(GAOKAO_APP_DIR, "__init__.py")
    sys.modules["gaokao_app"] = _stub


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


engine_mod = _load("gaokao_app.engine", os.path.join(GAOKAO_APP_DIR, "engine.py"))
evolution_mod = _load("gaokao_app.evolution", os.path.join(GAOKAO_APP_DIR, "evolution.py"))

GaokaoEngine = engine_mod.GaokaoEngine
GEPAEngine = evolution_mod.GEPAEngine
run_gepa_evolution = evolution_mod.run_gepa_evolution
evaluate_fitness = evolution_mod.evaluate_fitness

BUILTIN = {
    "provinces": {
        "黑龙江": {"name": "黑龙江", "type": "省", "categories": ["物理类", "历史类"]},
    },
    "iqr_thresholds": {},
    "score_thresholds": {"中等": {"rush": 25, "stable_range": 20, "safe": -25}},
    "inflation": {},
    "subject_major": {},
    "sample_data": {"admission": {}, "schools": []},
    "score_tables": {},
    "control_scores": {},
    "toudang_groups": {},
    "admission_plans": {},
    "major_toudang": {},
    "school_database": {
        "all": [
            {"name": "测试大学A", "province": "黑龙江", "nature": "公办", "level": "本科",
             "code": "10001", "city_name": "哈尔滨市", "f985": 1, "f211": 0},
        ]
    },
}


def test_gepa_init():
    gepa = GEPAEngine(population_size=10, generations=5)
    assert gepa.population_size == 10
    assert gepa.generations == 5
    assert gepa.mutation_rate == 0.2
    assert gepa.crossover_rate == 0.8
    print("✅ test_gepa_init 通过")


def test_gepa_initialize_population():
    gepa = GEPAEngine(population_size=6, generations=3)
    pop = gepa.initialize_population(chromosome_length=1)
    assert len(pop) == 6
    assert all(len(c) == 1 for c in pop)
    print("✅ test_gepa_initialize_population 通过")


def test_gepa_evolve():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    gepa = GEPAEngine(population_size=6, generations=3)
    best_chrom, best_fit = gepa.evolve(
        eng, test_province="黑龙江", test_score=560, test_category="物理类",
    )
    assert isinstance(best_chrom, list)
    assert len(best_chrom) == 1
    assert best_fit >= 0.0
    print("✅ test_gepa_evolve 通过")


def test_run_gepa_evolution():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = run_gepa_evolution(
        eng, population_size=6, generations=3,
        province="黑龙江", score=560, category="物理类",
    )
    assert "best_chromosome" in result
    assert "best_fitness" in result
    assert "history" in result
    assert "generations" in result
    assert result["generations"] == 3
    print("✅ test_run_gepa_evolution 通过")


def test_evaluate_fitness():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    fit = evaluate_fitness([1.0], eng, test_province="黑龙江", test_score=560, test_category="物理类")
    assert fit >= 0.0
    print("✅ test_evaluate_fitness 通过")


def test_evolve_parameter_names():
    """验证 evolve() 签名使用 test_province/test_score/test_category，与调用方一致。"""
    import inspect
    sig = inspect.signature(GEPAEngine.evolve)
    params = list(sig.parameters.keys())
    assert "test_province" in params, f"evolve 缺少 test_province 参数，实际: {params}"
    assert "test_score" in params, f"evolve 缺少 test_score 参数，实际: {params}"
    assert "test_category" in params, f"evolve 缺少 test_category 参数，实际: {params}"
    print("✅ test_evolve_parameter_names 通过")


if __name__ == "__main__":
    test_gepa_init()
    test_gepa_initialize_population()
    test_gepa_evolve()
    test_run_gepa_evolution()
    test_evaluate_fitness()
    test_evolve_parameter_names()
    print("\n🎉 所有 GEPA 单元测试通过")
