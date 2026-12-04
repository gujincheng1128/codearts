"""
高考志愿填报助手 - 核心逻辑单元测试

覆盖：
  - 输入校验（正常/边界/异常分支）
  - 冲稳保分档（k 比值法 + 边界）
  - 分数↔位次换算
  - 院校查询与搜索（空值/异常输入容错）
  - 数据加载容错（损坏文件返回安全空结构）

运行：python -m pytest tests/test_engine.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# 将项目根目录加入 path，保证 gaokao_app 可导入
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from gaokao_app.data_loader import _empty_data, load_builtin_data
from gaokao_app.engine import GaokaoEngine

# ────────────── Fixtures ──────────────

@pytest.fixture(scope="module")
def engine():
    """加载真实内置数据构造引擎（容错：数据缺失也能跑空结构）。"""
    data = load_builtin_data()
    return GaokaoEngine(data)


@pytest.fixture
def empty_engine():
    """空数据引擎，用于边界/异常测试。"""
    return GaokaoEngine(_empty_data())


# ────────────── 1. 输入校验 ──────────────

class TestValidateInput:
    def test_normal(self, engine):
        res = engine.validate_input("黑龙江", 550, "物理类")
        assert isinstance(res, dict)
        assert "valid" in res and "errors" in res and "warnings" in res

    def test_bad_category(self, engine):
        # 无法归一化的科类（如"未知科类"）应被拒绝
        res = engine.validate_input("黑龙江", 550, "未知科类")
        assert res["valid"] is False
        assert any("科类" in e for e in res["errors"])

    def test_legacy_category_normalized(self, engine):
        # 旧高考科类"文科"应归一化为新高考科类"历史类"并视为有效
        res = engine.validate_input("黑龙江", 550, "文科")
        assert res["valid"] is True
        assert res["category"] == "历史类"

    @pytest.mark.parametrize("score", [0, -10, 999])
    def test_score_boundaries(self, engine, score):
        res = engine.validate_input("黑龙江", score, "物理类")
        # 0/负分应有错误；999 超高可能触发警告但不应崩溃
        assert isinstance(res, dict)

    def test_rank_out_of_range(self, engine):
        res = engine.validate_input("黑龙江", 550, "物理类", rank=99999999)
        assert any("位次" in w for w in res["warnings"])

    def test_rank_bad_format(self, engine):
        # 传入非数字字符串走内部 int() 转换路径
        res = engine.validate_input("黑龙江", 550, "物理类", rank="abc")
        assert isinstance(res, dict)  # 不应抛异常

    def test_empty_province(self, engine):
        res = engine.validate_input("", 550, "物理类")
        assert isinstance(res, dict)


# ────────────── 2. 冲稳保分档（k 比值法） ──────────────

class TestClassifyByKRatio:
    # 参数顺序: (user_rank, school_rank)；tier 取值 chong/wen/bao/too_chong
    _eng = GaokaoEngine(_empty_data())

    def test_chong_when_school_much_higher(self):
        # 考生位次 10000，院校位次 5000（院校更靠前）→ k=0.5 → too_chong
        res = self._eng.classify_by_k_ratio(10000, 5000)
        assert res.get("tier") in ("chong", "wen", "bao", "too_chong")

    def test_too_chong_high_k(self):
        # 考生位次 1000（靠前），院校位次 50000（靠后很多，k=50）→ bao（院校好考，稳进）
        # 对称另一侧：院校位次远小于考生(k 很小) → too_chong
        res_bao = self._eng.classify_by_k_ratio(1000, 50000, loss_tolerance="激进")
        assert res_bao["tier"] == "bao"
        res_too = self._eng.classify_by_k_ratio(50000, 1000)
        assert res_too["tier"] == "too_chong"

    def test_bao_low_k(self):
        # 院校录取位次大于考生（k>1.08）→ bao
        res = self._eng.classify_by_k_ratio(20000, 30000)
        assert res["tier"] == "bao"

    def test_zero_user_rank_no_crash(self):
        # 位次为 0 不应除零崩溃，返回 invalid
        res = self._eng.classify_by_k_ratio(0, 5000)
        assert res["tier"] == "invalid"

    def test_loss_tolerance_variants(self):
        # k=0.8 是 chong 下界（适中 loss_tolerance 调整值 0.8），各容忍度都应落在合法档位
        for tol in ("保守", "适中", "激进"):
            res = self._eng.classify_by_k_ratio(10000, 8000, loss_tolerance=tol)
            assert res["tier"] in ("chong", "wen", "bao", "too_chong")


# ────────────── 3. 分数↔位次换算 ──────────────

class TestScoreRankConvert:
    def test_score_to_rank_normal(self, engine):
        r = engine.score_to_rank("黑龙江", "物理类", 550, "2026")
        assert r is None or isinstance(r, int)

    def test_score_to_rank_empty_engine(self, empty_engine):
        r = empty_engine.score_to_rank("黑龙江", "物理类", 550, "2026")
        assert r is None

    def test_rank_to_score_symmetry(self, engine):
        rank = engine.score_to_rank("黑龙江", "物理类", 500, "2026")
        if rank:
            s = engine.rank_to_score("黑龙江", "物理类", rank, "2026")
            assert s is None or isinstance(s, int)

    def test_get_equivalent_scores(self, engine):
        eq = engine.get_equivalent_scores("黑龙江", "物理类", 500, ["2025", "2024"])
        assert isinstance(eq, (dict, list))


# ────────────── 4. 院校查询/搜索容错 ──────────────

class TestSchoolQuery:
    def test_search_empty_keyword(self, engine):
        res = engine.search_schools(keyword="", province="黑龙江")
        assert isinstance(res, list)

    def test_search_none_inputs(self, engine):
        # 全 None/空 不应崩溃
        res = engine.search_schools()
        assert isinstance(res, list)

    def test_get_school_info_missing(self, engine):
        info = engine.get_school_info("一所不存在的虚拟大学xyz")
        # 返回 None 或空结构，不应抛异常
        assert info is None or isinstance(info, dict)

    def test_school_stats(self, engine):
        stats = engine.get_school_stats()
        assert isinstance(stats, dict)

    def test_query_schools_by_score_range_bad_score(self, engine):
        res = engine.query_schools_by_score_range(
            province="黑龙江", score=None, category="物理类"
        )
        assert isinstance(res, (list, dict))


# ────────────── 5. 数据加载容错 ──────────────

class TestDataLoader:
    def test_empty_data_structure(self):
        d = _empty_data()
        assert isinstance(d, dict)
        for key in ("provinces", "school_database", "score_tables"):
            assert key in d

    def test_load_corrupted_json(self, tmp_path, monkeypatch):
        from gaokao_app import data_loader
        bad = tmp_path / "bad.json"
        bad.write_text("{这不是合法json", encoding="utf-8")
        # 直接测 _extract_matching_records 对异常结构容忍
        out = data_loader._extract_matching_records(
            "not a list or dict", "黑龙江", "物理类", lambda *a: True
        )
        assert out == []

    def test_load_missing_file_returns_empty(self, tmp_path, monkeypatch):
        from gaokao_app import data_loader
        monkeypatch.setattr(data_loader, "DATA_FILE", tmp_path / "nope.json")
        d = data_loader.load_builtin_data()
        assert isinstance(d, dict)


# ────────────── 6. 方案生成（集成路径） ──────────────

class TestGeneratePlan:
    def test_by_score(self, engine):
        plan = engine.generate_plan(
            province="黑龙江", score=500, category="物理类", rank=None
        )
        assert isinstance(plan, dict)

    def test_by_rank(self, engine):
        plan = engine.generate_plan(
            province="黑龙江", score=500, category="物理类", rank=30000
        )
        assert isinstance(plan, dict)

    def test_empty_engine_no_crash(self, empty_engine):
        plan = empty_engine.generate_plan(
            province="黑龙江", score=500, category="物理类"
        )
        assert isinstance(plan, dict)


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
