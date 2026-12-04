# -*- coding: utf-8 -*-
"""v3.13.50 健壮性/边界加固专项测试。

覆盖本轮加固点：
  - data_loader.load_builtin_data 对 UTF-8 BOM 的容错（不静默丢失数据）
  - utils.format_tier 对条目字段为 None/数字等非字符串的容错（不再抛 TypeError）
以及核心纯函数的边界用例（safe_div / classify_tier / analyze_trend /
normalize_province / normalize_category / format_diff）。
"""
import os
import tempfile

from gaokao_app import data_loader, utils
from gaokao_app.config_paths import __version__

# ────────────── 数据加载：BOM 容错 ──────────────

def _write_minimal_builtin(path: str, with_bom: bool):
    import json
    minimal = {
        "provinces": {},
        "iqr_thresholds": {},
        "score_thresholds": {},
        "inflation": {},
        "subject_major": {},
        "sample_data": {"admission": {}, "schools": []},
        "score_tables": {},
        "school_database": {},
        "version": "3.13.79",
    }
    raw = json.dumps(minimal, ensure_ascii=False).encode("utf-8")
    if with_bom:
        raw = b"\xef\xbb\xbf" + raw
    with open(path, "wb") as f:
        f.write(raw)


def test_load_builtin_data_accepts_utf8_bom():
    """含 UTF-8 BOM 的数据文件应被正常解析，而非静默返回空结构。"""
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "builtin_data.json")
    _write_minimal_builtin(path, with_bom=True)
    try:
        saved = data_loader.DATA_FILE
        data_loader.DATA_FILE = __import__("pathlib").Path(path)
        try:
            data = data_loader.load_builtin_data()
        finally:
            data_loader.DATA_FILE = saved
    finally:
        pass
    assert isinstance(data, dict)
    assert data.get("version") == __version__


def test_load_builtin_data_no_bom_still_works():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "builtin_data.json")
    _write_minimal_builtin(path, with_bom=False)
    saved = data_loader.DATA_FILE
    data_loader.DATA_FILE = __import__("pathlib").Path(path)
    try:
        data = data_loader.load_builtin_data()
    finally:
        data_loader.DATA_FILE = saved
    assert data.get("version") == __version__


# ────────────── format_tier 对非字符串字段的容错 ──────────────

def test_format_tier_tolerates_non_string_fields():
    """条目字段为 None / int / bool 等非字符串时不应抛异常。"""
    items = [
        {
            "school": 123,            # 数字而非字符串
            "school_code": None,      # 缺失
            "city": True,             # 布尔
            "nature": 0,
            "group": None,
            "probability": None,
            "diff": 12,
        },
        {
            "school": "哈尔滨工业大学",
            "major": None,            # 缺失 major 也不应 KeyError
        },
    ]
    out = utils.format_tier("冲", items, "40-60%")
    assert isinstance(out, str)
    assert "哈尔滨工业大学" in out


# ────────────── 核心纯函数边界用例 ──────────────

def test_safe_div_guards_all_bad_inputs():
    assert utils.safe_div(0, 0) == 0.0
    assert utils.safe_div(None, 5) == 0.0
    assert utils.safe_div(10, None) == 0.0
    assert utils.safe_div("a", 5) == 0.0
    assert utils.safe_div(10, 0, default=-1.0) == -1.0
    assert utils.safe_div(float("inf"), 1) == 0.0
    assert utils.safe_div(1, float("nan")) == 0.0
    assert utils.safe_div(6, 3) == 2.0


def test_classify_tier_boundaries():
    # 远超上界 → 不推荐
    assert utils.classify_tier(200) is None
    # 保档区间
    assert utils.classify_tier(50)["tier"] == "保"
    # 稳档
    assert utils.classify_tier(0)["tier"] == "稳"
    # 冲档（轻度）
    assert utils.classify_tier(-10)["tier"] == "冲"
    # 远低于下限 → 不推荐
    assert utils.classify_tier(-100) is None
    # 非法输入
    assert utils.classify_tier(None) is None
    assert utils.classify_tier("x") is None


def test_analyze_trend_edge_cases():
    assert utils.analyze_trend([], [], "分数") == "数据不足"
    assert utils.analyze_trend([2023], [480], "分数") == "数据不足"
    assert utils.analyze_trend([2023, 2024], [None, 500], "分数") == "数据不足"
    # 上升趋势
    assert "上升" in utils.analyze_trend([2023, 2024, 2025], [480, 500, 520], "分数")
    # 位次模式方向反转：位次数值递增（变差）应判为下降
    assert "下降" in utils.analyze_trend([2023, 2024, 2025], [480, 500, 520], "位次")


def test_normalize_province_robust():
    assert utils.normalize_province(None) == ""
    assert utils.normalize_province(123) == ""
    assert utils.normalize_province(True) == ""
    assert utils.normalize_province("黑龙江省") == "黑龙江"
    assert utils.normalize_province("黑龙江") == "黑龙江"


def test_normalize_category_robust():
    assert utils.normalize_category(None) == "物理类"
    assert utils.normalize_category(123) == "物理类"
    assert utils.normalize_category("历史类") == "历史类"
    assert utils.normalize_category("文科") == "历史类"
    assert utils.normalize_category("物理") == "物理类"


def test_format_diff_robust():
    assert utils.format_diff(None) == "-"
    assert utils.format_diff(True) == "-"
    assert utils.format_diff(12) == "+12"
    assert utils.format_diff(-5) == "-5"
    assert utils.format_diff(12.34) == "+12.3"
    assert utils.format_diff("bad") == "-"
    assert utils.format_diff(None, 1.234) == "位次比1.23"
    assert utils.format_diff(None, 1.234, compact=True) == "R1.2"
