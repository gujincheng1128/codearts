"""
边界条件与异常分支测试（v3.13.11 新增）
覆盖：空值/非数字输入、缺失文件、结构异常数据、极端分数，
验证核心纯函数与数据加载在异常输入下不崩溃、返回安全值。
"""
import types

import gaokao_app.utils as U
from gaokao_app import data_loader

# ────────────── 纯函数边界 ──────────────

def test_classify_tier_none_safe():
    # 边界处理：None 输入不应抛 TypeError
    assert U.classify_tier(None) is None

def test_classify_tier_non_numeric_safe():
    assert U.classify_tier("abc") is None
    assert U.classify_tier([1, 2]) is None

def test_classify_tier_normal():
    assert U.classify_tier(90) is None          # 超过 safe_upper(80)
    assert U.classify_tier(30)["tier"] == "保"
    assert U.classify_tier(0)["tier"] == "稳"
    assert U.classify_tier(-30)["tier"] == "冲"

def test_normalize_province_empty():
    assert U.normalize_province("") == ""
    assert U.normalize_province(None) == ""
    assert U.normalize_province("黑龙江省") == "黑龙江"

def test_get_latest_value_bad_input():
    assert U.get_latest_value(None, "scores", ("min",)) is None
    assert U.get_latest_value("notdict", "scores", ("min",)) is None
    assert U.get_latest_value({}, "scores", ("min",)) is None

def test_dedup_admission_skips_non_dict():
    data = [{"name": "A"}, "garbage", None, {"name": "A"}, {"name": "B"}]
    out = U.dedup_admission(data)
    assert len(out) == 2
    assert all(isinstance(x, dict) for x in out)

def test_dedup_admission_empty():
    assert U.dedup_admission([]) == []
    assert U.dedup_admission(None) == []

def test_match_province_category_non_dict():
    assert U.match_province_category(None, "黑龙江", "物理类") is False
    assert U.match_province_category("x", "黑龙江", "物理类") is False

def test_count_user_records_robust():
    assert U.count_user_records(None) == 0
    assert U.count_user_records("bad") == 0
    assert U.count_user_records({}) == 0


# ────────────── 数据加载容错 ──────────────

def test_load_builtin_data_missing_file(monkeypatch):
    # 指向不存在的文件，应返回安全空结构而非崩溃
    monkeypatch.setattr(data_loader, "DATA_FILE",
                        types.SimpleNamespace(exists=lambda: False))
    data = data_loader.load_builtin_data()
    assert isinstance(data, dict)
    assert "provinces" in data

def test_load_builtin_data_corrupt_json(monkeypatch, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ this is not valid json", encoding="utf-8")
    monkeypatch.setattr(data_loader, "DATA_FILE", bad)
    data = data_loader.load_builtin_data()
    assert isinstance(data, dict)
    assert "provinces" in data   # 容错：损坏文件返回空结构

def test_load_user_data_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)
    assert data_loader.load_user_data() == {}


# ────────────── 引擎空数据容错 ──────────────

def test_engine_with_empty_data():
    # 空数据构造引擎不应崩溃
    eng = __import__("gaokao_app.engine", fromlist=["GaokaoEngine"]).GaokaoEngine({}, {})
    assert eng is not None
    # 空查询返回安全结果
    res = eng.search_schools("") if hasattr(eng, "search_schools") else None
    # 不强制断言具体结构，仅验证不抛异常
