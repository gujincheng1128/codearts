"""v3.13.33 健壮性与边界加固测试。

覆盖本轮修复的残余薄弱点：
1. add_manual_toudang_record：带 BOM 的 builtin_data.json 可正常写入（utf-8-sig / orjson BOM 剥离）
2. query_major_schools：脏数据（非 dict 年份节点 / 非 list 条目 / 非 dict item）不抛异常
3. _extend_user_data / _extend_sample_data：admission 节点为 list 等非常规结构时不崩溃
4. _merge_major_toudang / _merge_toudang_groups：major_toudang / toudang_groups 为 list 时不崩溃
5. search_schools：非字符串 keyword（None / 数字）不抛 TypeError
6. validate_input：位次比率异常分支不触发 TypeError（ratio None 防护）
"""
import json

import pytest

from gaokao_app import engine as engine_mod
from gaokao_app.engine import GaokaoEngine

BUILTIN_BOM_JSON = {
    "major_toudang": {"黑龙江": {"2025": {"物理类": [
        {"name": "测试大学", "major_name": "软件工程", "min": 500, "min_section": 20000},
    ]}}},
}


@pytest.fixture()
def engine():
    return GaokaoEngine({
        "provinces": {"黑龙江": {"categories": ["物理类", "历史类"]}},
        "school_database": {"schools": []},
        "major_toudang": {"黑龙江": {"2025": {"物理类": [
            {"name": "测试大学", "major_name": "软件工程", "min": 500},
        ]}}},
    })


# ── 1. add_manual_toudang_record：BOM 文件兼容 ──

def test_add_manual_record_bom_file(tmp_path, monkeypatch):
    from gaokao_app import data_loader
    data_file = tmp_path / "builtin_data.json"
    raw = json.dumps(BUILTIN_BOM_JSON, ensure_ascii=False).encode("utf-8")
    data_file.write_bytes(b"\xef\xbb\xbf" + raw)  # 带 UTF-8 BOM

    # engine 读数据用 engine.USER_DATA_DIR/DATA_FILE；
    # save_builtin_data 落盘用 data_loader.USER_DATA_DIR，两处需同步指向临时目录
    monkeypatch.setattr(engine_mod, "USER_DATA_DIR", tmp_path)
    monkeypatch.setattr(engine_mod, "DATA_FILE", data_file)
    monkeypatch.setattr(data_loader, "USER_DATA_DIR", tmp_path)

    eng = GaokaoEngine(dict(BUILTIN_BOM_JSON))
    result = eng.add_manual_toudang_record(
        province="黑龙江", year="2026", category="物理类",
        school_name="新大学", major_name="人工智能", min_score=520,
    )
    assert result["success"] is True, result
    # 落盘文件（原子写入 data_loader.USER_DATA_DIR/builtin_data.json）应包含新记录
    with open(tmp_path / "builtin_data.json", "r", encoding="utf-8-sig") as f:
        saved = json.load(f)
    records = saved["major_toudang"]["黑龙江"]["2026"]["物理类"]
    assert any(r["name"] == "新大学" for r in records)


# ── 2. query_major_schools：脏数据防护 ──

def test_query_major_schools_dirty_data(engine):
    eng = GaokaoEngine({
        "major_toudang": {
            "黑龙江": {  # year_data 内含非 list / item 非 dict / 年份节点非 dict
                "2025": {"物理类": ["脏数据", {"name": "A大学", "major_name": "计算机"}, None]},
                "2026": "整年节点损坏",
            },
            "吉林": [1, 2, 3],  # 省节点为 list
        },
        # major_toudang 整体为 list 的极端情况由 dirty_root 用例覆盖
    })
    result = eng.query_major_schools("计算机", "黑龙江")
    assert isinstance(result, dict)
    assert "A大学" in result


def test_query_major_schools_root_not_dict():
    eng = GaokaoEngine({"major_toudang": ["不是字典"]})
    assert eng.query_major_schools("计算机", "黑龙江") == {}


# ── 3. 用户/样本数据节点非常规结构 ──

def test_user_admission_node_is_list(engine):
    eng = GaokaoEngine({"provinces": {}}, user_data={"admission": ["坏结构"]})
    # 不抛异常即可（内部防护后返回空或部分数据）
    data = eng._get_admission_data("黑龙江", "物理类")
    assert isinstance(data, list)


def test_sample_data_node_is_list(engine):
    eng = GaokaoEngine({"provinces": {}, "sample_data": {"admission": ["坏结构"]}})
    data = eng._get_admission_data("黑龙江", "物理类")
    assert isinstance(data, list)


# ── 4. 投档根节点为 list ──

def test_merge_roots_are_list():
    eng = GaokaoEngine({
        "provinces": {},
        "major_toudang": ["坏"],
        "toudang_groups": ["坏"],
    })
    data = eng._get_admission_data("黑龙江", "物理类")
    assert data == []


def test_toudang_groups_province_node_is_list():
    eng = GaokaoEngine({
        "provinces": {},
        "toudang_groups": {"黑龙江": ["坏"]},
    })
    data = eng._get_admission_data("黑龙江", "物理类")
    assert data == []


# ── 5. search_schools 非字符串 keyword ──

def test_search_schools_nonstr_keyword():
    eng = GaokaoEngine({"school_database": {"all": [
        {"name": "测试大学", "province": "黑龙江", "city": "哈尔滨"},
    ]}})
    # None keyword 视为空（不过滤），数字 keyword 转字符串后安全匹配
    assert len(eng.search_schools(None)) == 1
    assert eng.search_schools(123) == []
    assert len(eng.search_schools("测试")) == 1


# ── 6. validate_input 位次比率分支 ──

def test_validate_input_rank_mismatch_only_warns(engine):
    # 分数-位次一致性校验分支不应抛 TypeError，只产生告警
    result = engine.validate_input("黑龙江", 600, "物理类", rank=999999)
    assert result["valid"] is True
    assert isinstance(result["warnings"], list)


def test_validate_input_bad_types(engine):
    # 各字段异常类型组合不应崩溃
    assert engine.validate_input(None, "abc", 123)["valid"] is False
    assert engine.validate_input("不存在的省", 600, "物理类")["valid"] is False
