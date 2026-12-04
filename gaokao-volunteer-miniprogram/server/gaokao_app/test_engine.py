"""高考志愿填报助手 - GaokaoEngine 单元/回归测试

使用精简测试数据，不依赖 225MB builtin_data.json，可在无 customtkinter 环境下运行。
"""
from __future__ import annotations

import os
import sys
import threading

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
models_mod = _load("gaokao_app.models", os.path.join(GAOKAO_APP_DIR, "models.py"))

GaokaoEngine = engine_mod.GaokaoEngine
ValidationError = models_mod.ValidationError
DataNotFoundError = models_mod.DataNotFoundError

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
            {"name": "测试大学B", "province": "黑龙江", "nature": "民办", "level": "本科",
             "code": "10002", "city_name": "哈尔滨市", "f985": 0, "f211": 0},
        ]
    },
}


def test_engine_init():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    assert eng.builtin_data == BUILTIN
    assert len(eng._school_name_map) == 2
    assert "测试大学A" in eng._school_name_map
    assert "测试大学B" in eng._school_name_map
    print("✅ test_engine_init 通过")


def test_generate_plan_validation_empty_province():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = eng.generate_plan(province="", score=560, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    print("✅ test_generate_plan_validation_empty_province 通过")


def test_generate_plan_validation_invalid_score():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = eng.generate_plan(province="黑龙江", score="abc", category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    print("✅ test_generate_plan_validation_invalid_score 通过")


def test_generate_plan_no_admission_data():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    # 黑龙江无录取数据，应返回错误而非崩溃
    result = eng.generate_plan(province="黑龙江", score=560, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    print("✅ test_generate_plan_no_admission_data 通过")


def test_circuit_breaker_open():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    eng._circuit_open = True
    eng._circuit_open_since = 0
    result = eng.generate_plan(province="黑龙江", score=560, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    assert result.get("code") == "CIRCUIT_BREAKER_OPEN"
    print("✅ test_circuit_breaker_open 通过")


def test_io_threshold_exceeded():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    eng._io_operation_count = eng._max_io_operations + 1
    result = eng.generate_plan(province="黑龙江", score=560, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    assert result.get("code") == "IO_THRESHOLD_EXCEEDED"
    print("✅ test_io_threshold_exceeded 通过")


def test_search_schools():
    eng = GaokaoEngine(builtin_data=BUILTIN)
    results = eng.search_schools(keyword="测试大学", province="黑龙江")
    assert isinstance(results, list)
    assert len(results) >= 1
    print("✅ test_search_schools 通过")


def test_generate_plan_score_zero():
    """分数为 0 的边界值：应返回验证错误，不进入数据查询。"""
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = eng.generate_plan(province="黑龙江", score=0, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    assert result.get("code") == "VALIDATION"
    print("✅ test_generate_plan_score_zero 通过")


def test_generate_plan_score_max_exceeded():
    """分数超过 750 的边界值：应返回验证错误。"""
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = eng.generate_plan(province="黑龙江", score=751, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    assert result.get("code") == "VALIDATION"
    print("✅ test_generate_plan_score_max_exceeded 通过")


def test_generate_plan_score_negative():
    """负分数：应返回验证错误。"""
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = eng.generate_plan(province="黑龙江", score=-1, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    assert result.get("code") == "VALIDATION"
    print("✅ test_generate_plan_score_negative 通过")


def test_generate_plan_unknown_province():
    """未识别省份：应返回错误而非崩溃。"""
    eng = GaokaoEngine(builtin_data=BUILTIN)
    result = eng.generate_plan(province="火星省", score=560, category="物理类")
    assert isinstance(result, dict)
    assert "error" in result
    print("✅ test_generate_plan_unknown_province 通过")


def test_concurrent_admission_cache():
    """并发调用 _get_admission_data：缓存锁应防止竞态，不崩溃。"""
    eng = GaokaoEngine(builtin_data=BUILTIN)
    errors = []

    def worker():
        try:
            for _ in range(5):
                _ = eng._get_admission_data("黑龙江", "物理类", max_years=3)
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(errors) == 0, f"并发缓存出现异常：{errors}"
    # 缓存应已填充
    assert len(eng._admission_cache) >= 1
    print("✅ test_concurrent_admission_cache 通过")


def test_params_merge_positional_fallback():
    """params 为空字符串时，应回退到位置参数。

    params.province="" 回退到位置参数 province="黑龙江"；
    黑龙江无录取数据，应返回 DATA_NOT_FOUND（证明 province 正确回退），
    而不是因 province 为空而返回 VALIDATION。
    """
    eng = GaokaoEngine(builtin_data=BUILTIN)
    from gaokao_app.models import PlanParams
    params = PlanParams(province="", score=560, category="物理类")
    result = eng.generate_plan(
        province="黑龙江", score=560, category="物理类",
        params=params,
    )
    assert isinstance(result, dict)
    assert "error" in result
    # province 正确回退到 "黑龙江"，因无录取数据返回 DATA_NOT_FOUND
    assert result.get("code") == "DATA_NOT_FOUND", f"预期 DATA_NOT_FOUND，实际：{result.get('code')}"
    print("✅ test_params_merge_positional_fallback 通过")


if __name__ == "__main__":
    test_engine_init()
    test_generate_plan_validation_empty_province()
    test_generate_plan_validation_invalid_score()
    test_generate_plan_no_admission_data()
    test_circuit_breaker_open()
    test_io_threshold_exceeded()
    test_search_schools()
    test_generate_plan_score_zero()
    test_generate_plan_score_max_exceeded()
    test_generate_plan_score_negative()
    test_generate_plan_unknown_province()
    test_concurrent_admission_cache()
    test_params_merge_positional_fallback()
    print("\n🎉 所有 GaokaoEngine 单元测试通过")
