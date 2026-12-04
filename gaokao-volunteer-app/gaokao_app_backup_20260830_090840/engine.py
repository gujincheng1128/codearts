"""
高考志愿填报助手 - 核心算法引擎

职责：输入校验、位次查询、冲稳保方案生成、院校搜索、选科查询、数据导入。

方案生成流程：
  generate_plan → _generate_by_score / _generate_by_rank
    → _apply_preferences（偏好打分排序）
    → _build_entry（构建方案条目）
    → classify_tier / _classify_by_rank_ratio（冲稳保分档）

数据流：
  builtin_data → _init_from_builtin → 各子属性（provinces/thresholds/...）
  _get_admission_data → 聚合投档组+用户导入+样本+额外JSON → 缓存

融合特性：
  - 等效分/线差分析（来自 gaokao-assistant）
  - 降级策略：无数据省份回退到相邻省阈值（来自 gaokao-volunteer-plus）
  - 风险提示：方案结构合理性检查（来自 gaokao-volunteer-plus）
  - 公办优先标记（来自 gaokao-volunteer-plus）
"""
from __future__ import annotations


import json
import logging
from typing import Optional, Union

from .models import SearchParams, PlanParams, ScoreRangeParams, ManualRecordParams
from .models import ValidationError, DataNotFoundError

from .config import (
    SCORE_MAX,
    SCORE_HIGH_WARN, SCORE_LOW_WARN, RANK_HIGH_WARN, RANK_LOW_WARN, RANK_MAX,
    RANK_RATIO_LOOSE_MIN, RANK_RATIO_LOOSE_MAX, RANK_RATIO_LOOSE_DATA_THRESHOLD,
    RANK_RATIO_TIER_RUSH_HARD, RANK_RATIO_TIER_RUSH_MID, RANK_RATIO_TIER_RUSH_SOFT,
    RANK_RATIO_TIER_STABLE_MID, RANK_RATIO_TIER_STABLE_SOFT,
    RANK_RATIO_TIER_SAFE_MID, RANK_RATIO_TIER_SAFE_SOFT,
    PLAN_TOTAL_LIMIT,
    SCHOOL_DB_KEY, SCHOOL_SEARCH_LIMIT,
    RUSH_MAX_COUNT, STABLE_MIN_COUNT, SAFE_MIN_COUNT, SAFE_MIN_RATIO,
    RANK_RATIO_MIN, RANK_RATIO_MAX,
    NEIGHBOR_PROVINCES, ZXF_RECOMMEND, ZXF_AVOID, ZXF_INDUSTRY_GAP, ZXF_DECISION_MATRIX,
    ADMISSION_POLICIES, VOLUNTEER_POLICIES, UNIVERSITY_ANALYSIS, EXAM_PREP_TIPS,
    PROVINCE_EXAM_AUTHORITY, LEGAL_DISCLAIMERS, PROMISE_BLACKLIST,
    CHONG_WEN_BAO_K_PARAMS, GROUP_CLEANNESS_RULES, FIVE_STAGE_WORKFLOW,
    THREE_PIERCING_ANALYSIS, DATA_SOURCE_STANDARDS,
    SOURCE_TRUST_LEVELS, CROSS_VERIFICATION_RULES, WARM_TONE_GUIDELINES,
    CONSULTATION_TEMPLATES, ZHANGXUEFENG_QUOTES, ZHANGXUEFENG_STYLE_DNA,
    render_disclaimer,
    USER_DATA_DIR, DATA_FILE, DEFAULT_PROVINCE, DEFAULT_YEAR,
    PREF_REGION_WEIGHT, PREF_MAJOR_WEIGHT, PREF_MAJOR_ALIAS_WEIGHT, MAJOR_ALIAS_MAP,
)
from .data_loader import save_user_data, load_extra_json_files, save_builtin_data
from .utils import (
    normalize_province, fuzzy_match_key,
    get_latest_score, get_latest_rank, dedup_admission,
    match_province_category, classify_tier, try_subject_permutations,
    compute_quality_score,
)

logger = logging.getLogger(__name__)


class GaokaoEngine:
    """高考志愿填报核心算法引擎。"""

    def __init__(self, builtin_data: dict, user_data: Optional[dict] = None):
        builtin_data = builtin_data or {}
        self.builtin_data = builtin_data
        self.user_data = user_data or {}
        self._init_from_builtin(builtin_data)

    def _init_from_builtin(self, builtin_data: dict):
        """从 builtin_data 字典拆分子模块属性，便于按需访问。"""
        from .utils import clear_major_data_cache
        clear_major_data_cache()

        self.provinces = builtin_data.get("provinces", {})
        self.thresholds = builtin_data.get("iqr_thresholds", {})
        self.score_thresholds = builtin_data.get("score_thresholds", {})
        self.inflation = builtin_data.get("inflation", {})
        self.subject_major = builtin_data.get("subject_major", {})
        self.sample_data = builtin_data.get("sample_data", {})
        self.score_tables = builtin_data.get("score_tables", {})
        self.control_scores = builtin_data.get("control_scores", {})
        self.toudang_groups = builtin_data.get("toudang_groups", {})
        self.admission_plans = builtin_data.get("admission_plans", {})
        self.school_database = builtin_data.get("school_database", {})

        self._school_name_map: dict[str, dict] = {
            s["name"]: s for s in self.school_database.get(SCHOOL_DB_KEY, [])
            if s.get("name")
        }
        self._rank_cache: dict[str, Optional[int]] = {}
        self._province_index: dict[str, list[dict]] = {}
        self._nature_index: dict[str, list[dict]] = {}
        self._level_index: dict[str, list[dict]] = {}
        self._admission_cache: dict[tuple[str, str], list] = {}
        self._alias_to_canonical: dict[str, str] = {}
        self._canonical_to_aliases: dict[str, list[str]] = {}
        for _major_name, _aliases in MAJOR_ALIAS_MAP.items():
            self._canonical_to_aliases[_major_name] = _aliases
            for _alias in _aliases:
                self._alias_to_canonical[_alias] = _major_name
        self._rebuild_search_indexes()

    def reload_data(self, builtin_data: Optional[dict] = None):
        """重新加载数据，用于数据更新后刷新引擎状态。

        传入字典时直接使用；不传时从用户数据目录或内置数据文件加载。
        """
        if builtin_data is None:
            builtin_data = self._load_builtin_from_file()
            if builtin_data is None:
                return

        if not isinstance(builtin_data, dict):
            logger.warning("reload_data 入参非字典，已忽略")
            return

        self.builtin_data = builtin_data
        self._init_from_builtin(builtin_data)

    def _load_builtin_from_file(self) -> Optional[dict]:
        """从文件加载内置数据：优先用户数据目录，其次打包内置。使用orjson加速。"""
        user_data_file = USER_DATA_DIR / "builtin_data.json"
        data_path = user_data_file if user_data_file.exists() else DATA_FILE

        try:
            try:
                import orjson
                with open(data_path, 'rb') as f:
                    return orjson.loads(f.read())
            except ImportError:
                pass
            with open(data_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError, ValueError) as e:
            logger.error("重新加载数据失败: %s", e)
            return None

    def _rebuild_search_indexes(self):
        """重建院校搜索索引，加速多条件查询。"""
        self._province_index: dict[str, list[dict]] = {}
        self._nature_index: dict[str, list[dict]] = {}
        self._level_index: dict[str, list[dict]] = {}
        all_schools = self.school_database.get(SCHOOL_DB_KEY, [])
        for s in all_schools:
            prov = s.get("province", "")
            nature = s.get("nature", "")
            level = s.get("level", "")
            self._province_index.setdefault(prov, []).append(s)
            self._nature_index.setdefault(nature, []).append(s)
            self._level_index.setdefault(level, []).append(s)

    # ────────────── 输入校验 ──────────────

    def validate_input(self, province: str, score: int, category: str,
                       rank: Optional[int] = None) -> dict:
        """校验用户输入：省份、分数、科类、位次一致性，返回错误与告警列表。"""
        errors: list[str] = []
        warnings: list[str] = []

        if not province or not isinstance(province, str):
            errors.append("省份不能为空")
            return {"valid": False, "errors": errors, "warnings": warnings}

        province = normalize_province(province)
        if not province or province not in self.provinces:
            errors.append(f"未识别省份「{province}」")

        try:
            score = int(score)
        except (ValueError, TypeError):
            return {"valid": False, "errors": [f"分数格式错误：{score}"], "warnings": warnings}

        if score <= 0 or score > SCORE_MAX:
            errors.append("分数应在 1-750 之间")

        if rank is not None:
            try:
                rank = int(rank)
                if rank <= 0 or rank > RANK_MAX:
                    warnings.append(f"位次 {rank} 超出合理范围(1-{RANK_MAX})，已忽略")
                    rank = None
            except (ValueError, TypeError):
                warnings.append("位次格式错误，已忽略")
                rank = None

        valid_categories = self.provinces.get(province, {}).get("categories", ["物理类", "历史类"])
        if category not in valid_categories:
            errors.append(f"科类应为「物理类」或「历史类」，当前为「{category}」")

        if rank is not None and score > 0:
            expected_rank = self.score_to_rank(province, category, score, "2026")
            if expected_rank is not None and expected_rank > 0:
                ratio = rank / expected_rank
                if ratio > 3:
                    warnings.append(f"分数较高但位次偏低（{rank}），请核实")
                elif ratio < 0.3:
                    warnings.append(f"分数较低但位次偏高（{rank}），请核实")
            else:
                if score >= SCORE_HIGH_WARN and rank > RANK_HIGH_WARN:
                    warnings.append(f"分数较高但位次偏低（{rank}），请核实")
                if score <= SCORE_LOW_WARN and rank < RANK_LOW_WARN:
                    warnings.append(f"分数较低但位次偏高（{rank}），请核实")

        return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings}

    # ────────────── 方案生成 ──────────────

    def generate_plan(self, province: str = "", score: int = 0, category: str = "",
                      rank: Optional[int] = None, include_private: bool = False,
                      preferences: Optional[dict] = None,
                      compare_years: Optional[list] = None,
                      params: Optional[PlanParams] = None) -> dict:
        """生成冲稳保方案：自动选择分数/位次模式。

        支持两种调用方式：
          - 位置参数（向后兼容）
          - dataclass入参: generate_plan(params=PlanParams(...))
        """
        if params is not None:
            province = params.province if params.province else province
            score = params.score if params.score is not None else score
            category = params.category if params.category else category
            rank = params.rank if params.rank is not None else rank
            include_private = params.include_private if params.include_private is not None else include_private
            preferences = params.preferences if params.preferences is not None else preferences
            compare_years = params.compare_years if params.compare_years is not None else compare_years

        try:
            score = int(score)
        except (ValueError, TypeError):
            return ValidationError(f"分数格式错误：{score}").to_dict()

        if rank is not None:
            try:
                rank = int(rank)
                if rank <= 0:
                    rank = None
            except (ValueError, TypeError):
                rank = None

        province = normalize_province(province)
        thresholds = self.get_adaptive_thresholds(province, category)
        admission_data = self._get_admission_data(province, category)

        if not admission_data:
            return {
                "error": f"暂无「{province} {category}」的录取数据",
                "hint": "支持格式：JSON（province_classified.json 或 multi_province/ 格式）",
            }

        admission_data = dedup_admission(admission_data)

        if not include_private:
            admission_data = [
                d for d in admission_data
                if d.get("nature_name", d.get("nature", "")) != "民办"
            ]

        if preferences:
            admission_data = self._apply_preferences(admission_data, preferences, province, category)

        use_rank_mode = (
            rank is not None
            and any(d.get("min_section") or d.get("ranks") for d in admission_data)
        )
        if use_rank_mode:
            return self._generate_by_rank(admission_data, rank, thresholds, province, category, score,
                                          compare_years=compare_years)
        return self._generate_by_score(admission_data, score, thresholds, province, category,
                                       compare_years=compare_years)

    # ────────────── 位次/分数互查 ──────────────

    def score_to_rank(self, province: str, category: str, score: int, year: str) -> Optional[int]:
        """由分数查位次（一分一段表）。"""
        table = self._get_score_table(province, category, year)
        if not table:
            return None
        if isinstance(table, dict):
            result = table.get(score)
            if result is None:
                result = table.get(str(score))
            return result
        if isinstance(table, list):
            for entry in table:
                if not isinstance(entry, dict):
                    continue
                entry_score = entry.get("score")
                if entry_score == score or entry_score == str(score):
                    return entry.get("total")
        return None

    def rank_to_score(self, province: str, category: str, rank: int, year: str) -> Optional[int]:
        """由位次查分数（一分一段表反向查询，带缓存）。"""
        cache_key = f"{province}|{category}|{year}"
        if cache_key in self._rank_cache:
            cached = self._rank_cache[cache_key]
            if cached is not None:
                sorted_items = cached
            else:
                return None
        else:
            table = self._get_score_table(province, category, year)
            if not table:
                self._rank_cache[cache_key] = None
                return None
            if isinstance(table, dict):
                sorted_items = sorted(table.items(),
                                      key=lambda x: int(x[0]) if str(x[0]).isdigit() else 0,
                                      reverse=True)
            elif isinstance(table, list):
                raw = []
                for e in table:
                    if not isinstance(e, dict):
                        continue
                    s = e.get("score", 0)
                    r = e.get("total", 0)
                    raw.append((int(s) if str(s).isdigit() else 0,
                                int(r) if str(r).isdigit() else 0))
                sorted_items = sorted(raw, key=lambda x: x[0], reverse=True)
            else:
                self._rank_cache[cache_key] = None
                return None
            self._rank_cache[cache_key] = sorted_items

        for sc, rk in sorted_items:
            if isinstance(rk, int) and rk >= rank:
                return int(sc) if str(sc).isdigit() else None
        return None

    def get_equivalent_scores(self, province: str, category: str, score: int,
                              current_year: str = "2026",
                              compare_years: Optional[list] = None) -> dict:
        """计算等效分：将当前年份分数折算为比对年份的等效分数。

        原理：当前年分数→位次→比对年位次→比对年分数
        """
        if not compare_years:
            return {}

        current_rank = self.score_to_rank(province, category, score, current_year)
        if current_rank is None:
            return {}

        eq_scores = {}
        for year in compare_years:
            try:
                eq = self.rank_to_score(province, category, current_rank, str(year))
                if eq is not None:
                    eq_scores[str(year)] = eq
            except Exception:
                logger.debug("等效分计算失败: %s年", year, exc_info=True)
        return eq_scores

    def get_control_score(self, province: str, category: str, batch: str, year: str) -> Optional[int]:
        """获取控制线分数（本科批/专科批等）。"""
        try:
            return self.control_scores.get(province, {}).get(str(year), {}).get(category, {}).get(batch)
        except (AttributeError, TypeError):
            return None

    def get_volatility_level(self, province: str, category: str) -> str:
        """获取省份科类的波动性等级。"""
        try:
            return self.thresholds.get(province, {}).get(category, {}).get("volatility", "中等")
        except (AttributeError, TypeError):
            return "中等"

    def get_inflation_adjustment(self, province: str, category: str) -> int:
        """获取通胀调整值（分数膨胀校正）。"""
        for _key, info in self.inflation.items():
            if not isinstance(info, dict):
                continue
            provinces_list = info.get("provinces", [])
            if province in provinces_list:
                return info.get("shift", 0)
        return 0

    def get_adaptive_thresholds(self, province: str, category: str) -> dict:
        """获取自适应冲稳保阈值，含通胀校正与降级策略。

        降级策略：无 IQR 阈值的省份借用相邻省阈值。
        """
        volatility = self.get_volatility_level(province, category)
        base = self.score_thresholds.get(volatility, self.score_thresholds.get("中等", {}))
        inflation_adj = self.get_inflation_adjustment(province, category)

        thresholds = {
            "volatility": volatility,
            "rush": base.get("rush", 25),
            "stable_range": base.get("stable_range", 20),
            "safe": base.get("safe", -25),
            "inflation_adj": inflation_adj,
            "fallback_province": "",
        }

        if volatility == "中等" and province not in self.thresholds:
            for neighbor in NEIGHBOR_PROVINCES.get(province, []):
                neighbor_vol = self.get_volatility_level(neighbor, category)
                if neighbor_vol != "中等":
                    neighbor_base = self.score_thresholds.get(neighbor_vol, {})
                    thresholds.update({
                        "volatility": neighbor_vol,
                        "rush": neighbor_base.get("rush", 25),
                        "stable_range": neighbor_base.get("stable_range", 20),
                        "safe": neighbor_base.get("safe", -25),
                        "fallback_province": neighbor,
                    })
                    break

        return thresholds

    def compute_line_difference(self, province: str, score: int, category: str,
                                year: str = "2026") -> dict:
        """计算线差：考生分数与控制线的差值。"""
        result: dict = {"province": province, "score": score, "category": category}

        bk_score = self.get_control_score(province, category, "本科批", year)
        zk_score = self.get_control_score(province, category, "专科批", year)

        if bk_score is not None:
            result["above_bk"] = score >= bk_score
            result["line_diff_bk"] = score - bk_score
        if zk_score is not None:
            result["line_diff_zk"] = score - zk_score

        return result

    @staticmethod
    def check_plan_risks(plan: dict) -> list[str]:
        """检查方案风险：冲刺过多、稳妥/保底不足、保底比例过低。"""
        risks: list[str] = []
        rush_count = len(plan.get("rush", []))
        stable_count = len(plan.get("stable", []))
        safe_count = len(plan.get("safe", []))
        total = rush_count + stable_count + safe_count

        if rush_count > RUSH_MAX_COUNT:
            risks.append(f"冲刺志愿过多（>{RUSH_MAX_COUNT}所），建议减少冲刺、增加稳妥")
        if stable_count < STABLE_MIN_COUNT:
            risks.append(f"稳妥志愿不足{STABLE_MIN_COUNT}所，录取把握偏低")
        if safe_count < SAFE_MIN_COUNT:
            risks.append(f"保底志愿不足{SAFE_MIN_COUNT}所，存在滑档风险")
        if total > 0 and safe_count / total < SAFE_MIN_RATIO:
            risks.append(f"保底比例不足{int(SAFE_MIN_RATIO*100)}%，建议增加保底院校")

        return risks

    def _get_score_table(self, province: str, category: str, year: str) -> Optional[Union[dict, list]]:
        """获取一分一段表（dict 或 list 格式）。"""
        try:
            return self.score_tables.get(province, {}).get(str(year), {}).get(category)
        except (AttributeError, TypeError):
            return None

    @staticmethod
    def _apply_total_limit(tiers: dict, total_limit: int, ratio: str = "3:4:3") -> dict:
        """按冲稳保比例截断总院校数为 total_limit。如 3:4:3 × 40 = 冲12/稳16/保12。

        ratio 形如 "a:b:c"（正整数）。非法或缺失比例自动回退到默认 3:4:3，避免崩溃。
        """
        if total_limit <= 0:
            return tiers
        if not tiers or not any(tiers.values()):
            return {"冲": [], "稳": [], "保": []}

        # 解析并校验比例；任何异常（非数字、非3段、含非正数）一律回退默认比例
        parts: list[int] = []
        for token in str(ratio).split(":"):
            try:
                value = int(token)
            except (ValueError, TypeError):
                parts = []
                break
            if value <= 0:
                parts = []
                break
            parts.append(value)
        if len(parts) != 3:
            parts = [3, 4, 3]  # 回退默认比例

        total_parts = sum(parts)
        limits = {
            "冲": max(1, total_limit * parts[0] // total_parts),
            "稳": max(1, total_limit * parts[1] // total_parts),
            "保": max(1, total_limit * parts[2] // total_parts),
        }
        return {
            "冲": tiers.get("冲", [])[:limits["冲"]],
            "稳": tiers.get("稳", [])[:limits["稳"]],
            "保": tiers.get("保", [])[:limits["保"]],
        }

    # ────────────── 分数模式 ──────────────

    def _generate_by_score(self, data: list, user_score: int,
                           thresholds: dict, province: str, category: str,
                           compare_years: Optional[list] = None) -> dict:
        """分数模式：以考生分数与院校最低分的差值划分冲稳保。

        规则：冲(diff<-rush) / 稳(-rush≤diff≤stable_range) / 保(stable_range<diff≤safe)
        使用 IQR 自适应阈值替代硬编码值。
        """
        rush_th = thresholds.get("rush", 25)
        stable_range = thresholds.get("stable_range", 20)
        safe_upper = abs(thresholds.get("safe", -80))
        tiers = {"冲": [], "稳": [], "保": []}

        for item in data:
            min_score = get_latest_score(item)
            if min_score is None:
                continue
            diff = user_score - min_score
            entry = self._build_entry(item, min_score=min_score, diff=diff)
            tier_info = classify_tier(diff, rush_th=rush_th, stable_range=stable_range,
                                       safe_upper=safe_upper)
            if tier_info:
                entry.update(tier_info)
                tiers[tier_info["tier"]].append(entry)

        self._dedup_tiers_by_school(tiers)
        self._sort_tiers(tiers)

        limited = self._apply_total_limit(tiers, PLAN_TOTAL_LIMIT)

        plan = {
            "province": province, "category": category,
            "thresholds": thresholds, "mode": "分数模式",
            "inflation_adj": thresholds["inflation_adj"],
            "compare_years": compare_years or [],
            "rush": limited["冲"],
            "stable": limited["稳"],
            "safe": limited["保"],
            "total_available": len(data),
        }
        plan["line_diff"] = self.compute_line_difference(province, user_score, category)
        plan["risks"] = self.check_plan_risks(plan)
        return plan

    def query_schools_by_score_range(self, province: str = None, score: Optional[int] = None, category: str = None,
                                       upper_offset: int = 25, lower_offset: int = 30,
                                       include_private: bool = False,
                                       preferences: Optional[dict] = None,
                                       params: Optional[ScoreRangeParams] = None) -> dict:
        """按分数范围筛选院校：去年线-30 ≤ 考生分 ≤ 去年线+25。

        支持两种调用方式：
          - 位置参数（向后兼容）
          - dataclass入参: query_schools_by_score_range(params=ScoreRangeParams(...))
        """
        if params is not None:
            province = params.province if params.province else province
            score = params.score if params.score is not None else score
            category = params.category if params.category else category
            upper_offset = params.upper_offset if params.upper_offset is not None else upper_offset
            lower_offset = params.lower_offset if params.lower_offset is not None else lower_offset
            include_private = params.include_private if params.include_private is not None else include_private
            preferences = params.preferences if params.preferences is not None else preferences

        if not province:
            return {"error": "省份不能为空", "hint": "请选择考生所在省份"}

        if score is None or not isinstance(score, int):
            try:
                score = int(score)
            except (ValueError, TypeError):
                return ValidationError(f"分数格式错误：{score}").to_dict()

        if not category:
            category = "物理类"

        province = normalize_province(province)
        admission_data = self._get_admission_data(province, category)
        if not admission_data:
            return DataNotFoundError(f"暂无「{province} {category}」的录取数据").to_dict()

        admission_data = dedup_admission(admission_data)

        if not include_private:
            admission_data = [
                d for d in admission_data
                if d.get("nature_name", d.get("nature", "")) != "民办"
            ]

        if preferences:
            admission_data = self._apply_preferences(admission_data, preferences, province, category)

        score_upper = score + upper_offset
        score_lower = score - lower_offset

        tiers = {"冲": [], "稳": [], "保": []}

        for item in admission_data:
            min_score = get_latest_score(item)
            if min_score is None:
                continue
            if min_score < score_lower or min_score > score_upper:
                continue
            school_name = item.get("name", item.get("school", ""))
            if not school_name or not _is_valid_school_name(school_name):
                continue

            diff = score - min_score
            entry = self._build_entry(item, min_score=min_score, diff=diff)
            tier_info = classify_tier(diff)
            if tier_info:
                entry.update(tier_info)
                tiers[tier_info["tier"]].append(entry)
            else:
                if diff > 20:
                    entry.update({"tier": "保", "probability": "95%+"})
                    tiers["保"].append(entry)
                elif diff >= -5:
                    entry.update({"tier": "稳", "probability": "80-90%"})
                    tiers["稳"].append(entry)
                else:
                    entry.update({"tier": "冲", "probability": "<20%"})
                    tiers["冲"].append(entry)

        self._dedup_tiers_by_school(tiers)
        self._sort_tiers(tiers)

        return {
            "province": province,
            "category": category,
            "score": score,
            "score_range": f"{score_lower}-{score_upper}",
            "upper_offset": upper_offset,
            "lower_offset": lower_offset,
            "rush": tiers["冲"],
            "stable": tiers["稳"],
            "safe": tiers["保"],
            "total_in_range": sum(len(v) for v in tiers.values()),
        }

    # ────────────── 位次模式 ──────────────

    def _generate_by_rank(self, data: list, user_rank: Optional[int],
                          thresholds: dict, province: str, category: str,
                          fallback_score: int = 0,
                          compare_years: Optional[list] = None) -> dict:
        """位次模式：以等效分数差划分冲稳保，更贴近真实录取规律。"""
        has_rank_data = any(get_latest_rank(item) is not None for item in data)
        if not has_rank_data:
            return self._fallback_to_score_mode(data, fallback_score, thresholds, province, category,
                                                compare_years, "无位次数据且无有效分数回退")

        safe_rank = user_rank or 0
        if safe_rank <= 0:
            return self._fallback_to_score_mode(data, fallback_score, thresholds, province, category,
                                                compare_years, "位次数据无效（需大于0）")

        target_year = str(compare_years[0]) if compare_years else DEFAULT_YEAR
        user_eq_score = self.rank_to_score(province, category, safe_rank, target_year) or fallback_score
        tiers = {"冲": [], "稳": [], "保": []}

        for item in data:
            entry, tier_info = self._classify_rank_item(
                item, safe_rank, user_eq_score, data, thresholds, province, category, target_year
            )
            if tier_info and entry:
                entry.update(tier_info)
                tiers[tier_info["tier"]].append(entry)

        self._dedup_tiers_by_school(tiers)
        self._sort_tiers(tiers)

        limited = self._apply_total_limit(tiers, PLAN_TOTAL_LIMIT)

        return {
            "province": province, "category": category,
            "thresholds": thresholds, "mode": "位次模式",
            "inflation_adj": thresholds["inflation_adj"],
            "compare_years": compare_years or [],
            "rush": limited["冲"],
            "stable": limited["稳"],
            "safe": limited["保"],
            "total_available": len(data),
        }

    def _fallback_to_score_mode(self, data, fallback_score, thresholds, province, category,
                                 compare_years, error_msg):
        """位次模式回退到分数模式，或返回错误。"""
        if fallback_score and fallback_score > 0:
            return self._generate_by_score(data, fallback_score, thresholds, province, category,
                                           compare_years=compare_years)
        return {
            "error": error_msg,
            "province": province, "category": category,
            "thresholds": thresholds, "mode": "位次模式",
            "compare_years": compare_years or [],
            "rush": [], "stable": [], "safe": [],
            "total_available": len(data),
        }

    def _classify_rank_item(self, item, safe_rank, user_eq_score, data, thresholds, province, category, target_year=None):
        """对单条录取数据按位次模式分类，返回(entry, tier_info)。"""
        min_rank = get_latest_rank(item)
        if min_rank is None or min_rank <= 0:
            return None, None

        rank_ratio = min_rank / max(safe_rank, 1)
        if not self._is_rank_ratio_valid(rank_ratio, len(data)):
            return None, None

        eq_year = target_year or DEFAULT_YEAR
        school_eq_score = self.rank_to_score(province, category, min_rank, str(eq_year))

        if school_eq_score is not None and user_eq_score is not None:
            score_diff = user_eq_score - school_eq_score
            entry = self._build_entry(item, min_rank=min_rank, diff=score_diff)
            rush_th = thresholds.get("rush", 25)
            stable_range = thresholds.get("stable_range", 20)
            safe_upper = abs(thresholds.get("safe", -80))
            tier_info = classify_tier(score_diff, rush_th=rush_th,
                                       stable_range=stable_range, safe_upper=safe_upper)
        else:
            tier_info = self._classify_by_rank_ratio(rank_ratio)
            entry = self._build_entry(item, min_rank=min_rank, diff=0)
            entry["rank_ratio"] = round(rank_ratio, 3)

        return entry, tier_info

    @staticmethod
    def _is_rank_ratio_valid(rank_ratio: float, data_count: int) -> bool:
        """判断位次比是否在有效范围内。"""
        if data_count < RANK_RATIO_LOOSE_DATA_THRESHOLD:
            return RANK_RATIO_LOOSE_MIN <= rank_ratio <= RANK_RATIO_LOOSE_MAX
        return RANK_RATIO_MIN <= rank_ratio <= RANK_RATIO_MAX


    # ────────────── 内部工具方法 ──────────────

    @staticmethod
    def _classify_by_rank_ratio(rank_ratio: float) -> Optional[dict]:
        """位次模式下按位次比分档（无等效分时使用）。"""
        if rank_ratio <= RANK_RATIO_TIER_RUSH_HARD:
            return {"tier": "冲", "probability": "10-30%"}
        if rank_ratio <= RANK_RATIO_TIER_RUSH_MID:
            return {"tier": "冲", "probability": "30-50%"}
        if rank_ratio <= RANK_RATIO_TIER_RUSH_SOFT:
            return {"tier": "冲", "probability": "50-70%"}
        if rank_ratio <= RANK_RATIO_TIER_STABLE_MID:
            return {"tier": "稳", "probability": "70-85%"}
        if rank_ratio <= RANK_RATIO_TIER_STABLE_SOFT:
            return {"tier": "稳", "probability": "80-90%"}
        if rank_ratio <= RANK_RATIO_TIER_SAFE_MID:
            return {"tier": "保", "probability": "90%+"}
        if rank_ratio <= RANK_RATIO_TIER_SAFE_SOFT:
            return {"tier": "保", "probability": "95%+"}
        return None

    def _get_school_province(self, school_name: str) -> str:
        """通过院校名反查所属省份（用于偏好筛选）。"""
        info = self._school_name_map.get(school_name)
        return info.get("province", "") if info else ""

    @staticmethod
    def _dedup_tiers_by_school(tiers: dict):
        """同一院校(同一专业组代码)在同一档位只保留分差最小(最接近)的条目。"""
        for tier_key in ("冲", "稳", "保"):
            seen = {}
            for entry in tiers[tier_key]:
                school = entry.get("school", "")
                group_code = entry.get("group_code", "") or entry.get("group", "")
                dedup_key = (school, group_code)
                if dedup_key not in seen:
                    seen[dedup_key] = entry
                else:
                    old_diff = abs(seen[dedup_key].get("diff", 0))
                    new_diff = abs(entry.get("diff", 0))
                    if new_diff < old_diff:
                        seen[dedup_key] = entry
            tiers[tier_key] = list(seen.values())

    @staticmethod
    def _sort_tiers(tiers: dict):
        """各档排序：偏好分优先，冲按分差降序；稳/保按质量评分优先。"""
        tiers["冲"].sort(key=lambda x: (-x.get("pref_score", 0), -x["diff"]))
        tiers["稳"].sort(key=lambda x: (-x.get("pref_score", 0), -x["quality_score"], x["diff"]))
        tiers["保"].sort(key=lambda x: (-x.get("pref_score", 0), -x["quality_score"], -x["diff"]))

    @staticmethod
    def _get_record_major_text(item: dict) -> str:
        """拼接记录中所有专业相关字段，用于关键词匹配。"""
        fields = ["group_name", "major", "major_name", "special", "subject_req", "group", "notes"]
        return " ".join(str(item.get(f, "")) for f in fields)

    def _search_major_in_admission_plans(
        self, province: str, category: str, keywords: list[str]
    ) -> set:
        """在招生计划中搜索包含关键词的院校名集合。
        
        当招生计划中的院校名称不完整时，尝试从院校库中匹配完整名称。
        """
        matching_schools: set[str] = set()
        for year_data in self.admission_plans.get(province, {}).values():
            records = year_data.get(category, []) if isinstance(year_data, dict) else []
            for r in records:
                major_text = " ".join(
                    str(r.get(f, "")) for f in ["major_name", "group_name", "notes"]
                )
                if any(kw in major_text for kw in keywords):
                    school = r.get("school_name") or r.get("name", "")
                    if school:
                        full_name = self._resolve_school_name(school)
                        matching_schools.add(full_name)
        return matching_schools

    def _resolve_school_name(self, short_name: str) -> str:
        """尝试将不完整的院校名称解析为完整名称。
        
        通过模糊匹配院校库，找到最可能的完整名称。
        """
        if not short_name:
            return short_name
        
        if short_name in self._school_name_map:
            return short_name
        
        candidates = []
        for full_name, info in self._school_name_map.items():
            if short_name in full_name or full_name in short_name:
                candidates.append(full_name)
        
        if len(candidates) == 1:
            return candidates[0]
        elif len(candidates) > 1:
            # 多候选时优先返回以短名自身开头的本部（如"哈尔滨工业大学"优先于"…(深圳)"）
            # 避免硬编码特定省份，保证全国院校解析一致
            if short_name not in ("大学", "学院", "职业"):
                for c in candidates:
                    if c.startswith(short_name):
                        return c
            return candidates[0]
        
        return short_name

    def _build_entry(self, item: dict, *, min_score: int = 0,
                     min_rank: int = 0, diff: int = 0) -> dict:
        """将原始录取记录构建为方案条目，并补充院校库中的元信息。"""
        school_name = item.get("name", item.get("school", "未知院校"))
        city = item.get("city_name", item.get("city", ""))
        nature = item.get("nature_name", item.get("nature", ""))
        f985 = _is_flag(item.get("f985"))
        f211 = _is_flag(item.get("f211"))

        # 用院校库补全缺失字段
        db_info = self._school_name_map.get(school_name)
        if db_info:
            if not city and db_info.get("city"):
                city = db_info["city"]
            if not nature and db_info.get("nature"):
                nature = db_info["nature"]
            if db_info.get("f985") and not f985:
                f985 = True
            if db_info.get("f211") and not f211:
                f211 = True

        school_code = item.get("code", "") or (
            (item.get("lowest_group") or {}).get("code", "")
        )

        pref_score = item.get("_pref_score", 0)

        entry: dict = {
            "school": school_name, "school_code": school_code,
            "city": city, "nature": nature,
            "f985": f985, "f211": f211,
            "batch": item.get("local_batch_name", item.get("batch", "")),
            "diff": diff,
            "quality_score": compute_quality_score(f985, f211, city),
            "pref_score": pref_score,
        }

        if min_score:
            entry["min_score"] = min_score
            entry["scores"] = item.get("scores", {})
        if min_rank:
            entry["min_rank"] = min_rank
            entry["ranks"] = item.get("ranks", {})

        for field, key in [("group", "group_name"), ("group_code", "group_code"),
                           ("subject_req", "subject_req"), ("special", "special"),
                           ("major", "major_name"), ("major_code", "major_code")]:
            val = item.get(key)
            if val:
                entry[field] = val

        return entry

    def _get_admission_data(self, province: str, category: str) -> list:
        """聚合录取数据：优先使用专业级数据(major_toudang)，回退到专业组级(toudang_groups)。

        同一(院校,专业组,专业)跨年份的scores/ranks会合并到同一条记录。
        结果按 (province, category) 缓存，避免重复聚合。
        """
        cache_key = (province, category)
        if cache_key in self._admission_cache:
            return self._admission_cache[cache_key]

        try:
            seen_map: dict[tuple, dict] = {}
            self._merge_major_toudang(seen_map, province, category)
            self._merge_toudang_groups(seen_map, province, category)

            results = list(seen_map.values())
            self._extend_user_data(results, province, category)
            self._extend_sample_data(results, province, category)
            self._extend_extra_json(results, province, category)

            self._admission_cache[cache_key] = results
            return results
        except Exception:
            logger.exception("获取录取数据异常")
            self._admission_cache[cache_key] = []
            return []

    def _merge_major_toudang(self, seen_map: dict, province: str, category: str):
        """聚合专业级投档数据（major_toudang），同键合并scores/ranks。"""
        mt_prov = self.builtin_data.get("major_toudang", {}).get(province, {})
        mt_years = sorted(
            mt_prov.keys(),
            key=lambda y: int(y) if y.isdigit() else 0,
            reverse=True,
        )
        for year in mt_years:
            year_data = mt_prov[year]
            if not isinstance(year_data, dict):
                continue
            matched_key = fuzzy_match_key(year_data, category)
            items = year_data.get(matched_key, [])
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                key = (item.get("name", ""), item.get("group_code", ""),
                       item.get("major_name", ""), item.get("major_code", ""))
                self._merge_item(seen_map, item, key)

    def _merge_toudang_groups(self, seen_map: dict, province: str, category: str):
        """补充专业组级数据（toudang_groups中未被major_toudang覆盖的院校）。"""
        tg_names = {v.get("name", "") for v in seen_map.values()}
        prov_data = self.toudang_groups.get(province, {})
        years_sorted = sorted(
            prov_data.keys(),
            key=lambda y: int(y) if y.isdigit() else 0,
            reverse=True,
        )
        for year in years_sorted:
            year_data = prov_data[year]
            if not isinstance(year_data, dict):
                continue
            matched_key = fuzzy_match_key(year_data, category)
            items = year_data.get(matched_key, [])
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                if item.get("name", "") not in tg_names:
                    key = (item.get("name", ""), item.get("group_code", "") or item.get("group_name", ""),
                           "", "")
                    self._merge_item(seen_map, item, key)

    @staticmethod
    def _merge_item(seen_map: dict, item: dict, key: tuple):
        """合并同键记录的scores/ranks字典。"""
        if key in seen_map:
            existing = seen_map[key]
            for dk in ("scores", "ranks"):
                src = item.get(dk)
                if isinstance(src, dict):
                    dst = existing.setdefault(dk, {})
                    dst.update(src)
        else:
            seen_map[key] = item

    def _extend_user_data(self, results: list, province: str, category: str):
        """追加用户导入数据。"""
        prov_user = self.user_data.get("admission", {}).get(province, {})
        if isinstance(prov_user, dict) and category in prov_user:
            user_items = prov_user[category]
            if isinstance(user_items, list):
                results.extend(user_items)

    def _extend_sample_data(self, results: list, province: str, category: str):
        """追加样本数据（去重）。"""
        prov_sample = self.sample_data.get("admission", {}).get(province, {})
        if isinstance(prov_sample, dict) and category in prov_sample:
            sample_items = prov_sample[category]
            if isinstance(sample_items, list):
                existing_names = {r.get("name", "") + r.get("group_code", "") for r in results}
                for s in sample_items:
                    if not isinstance(s, dict):
                        continue
                    key = s.get("name", "") + s.get("group_code", "")
                    if key not in existing_names:
                        results.append(s)
                        existing_names.add(key)

    @staticmethod
    def _extend_extra_json(results: list, province: str, category: str):
        """追加用户数据目录下的额外JSON文件数据。"""
        extra = load_extra_json_files(province, category, match_province_category)
        if extra:
            results.extend(extra)

    def _apply_preferences(self, data: list, prefs: dict,
                           province: str = "", category: str = "") -> list:
        """按用户偏好过滤录取数据：地域/专业/院校类型。

        核心逻辑：用户勾选了偏好即为硬过滤，只保留匹配的院校；
        过滤后数量不足时才放宽，将不匹配的追加到末尾。
        """
        if not prefs or not data:
            return data

        cities = [c.strip() for c in prefs.get("cities", []) if c.strip()]
        exclude_cities = [c.strip() for c in prefs.get("exclude_cities", []) if c.strip()]
        school_types = prefs.get("school_types", [])
        majors = [kw.strip() for kw in prefs.get("majors", []) if kw.strip()]

        f985_required = "985" in school_types
        f211_required = "211" in school_types

        expanded_majors = self._expand_major_aliases(majors)
        plan_schools = self._find_plan_schools(expanded_majors, province, category)

        has_region_filter = bool(cities)
        has_major_filter = bool(majors)

        matched, unmatched = self._score_and_classify(
            data, cities, exclude_cities, f985_required, f211_required,
            has_region_filter, has_major_filter, expanded_majors, plan_schools,
        )

        matched.sort(key=lambda x: -x.get("_pref_score", 0))
        unmatched.sort(key=lambda x: -x.get("_pref_score", 0))

        if len(matched) < 10 and unmatched:
            matched.extend(unmatched)

        return matched

    def _expand_major_aliases(self, majors: list) -> set:
        """扩展专业关键词的别名映射。"""
        expanded = set(majors)
        for kw in majors:
            if not kw:
                continue
            if kw in self._alias_to_canonical:
                canonical = self._alias_to_canonical[kw]
                expanded.add(canonical)
                expanded.update(self._canonical_to_aliases.get(canonical, []))
            elif kw in self._canonical_to_aliases:
                expanded.update(self._canonical_to_aliases[kw])
        expanded.discard("")
        return expanded

    def _find_plan_schools(self, expanded_majors: set, province: str, category: str) -> set:
        """在招生计划中搜索包含指定专业的院校。"""
        if not expanded_majors or not province or not category or not self.admission_plans:
            return set()
        return self._search_major_in_admission_plans(
            province, category, list(expanded_majors)
        )

    def _score_and_classify(self, data, cities, exclude_cities, f985_required, f211_required,
                            has_region_filter, has_major_filter, expanded_majors, plan_schools):
        """对数据逐条评分并分类为matched/unmatched。"""
        matched = []
        unmatched = []
        for d in data:
            if not isinstance(d, dict):
                continue

            if f985_required and not _is_flag(d.get("f985")):
                continue
            if f211_required and not _is_flag(d.get("f211")):
                continue

            if exclude_cities:
                city_val = d.get("city_name", d.get("city", ""))
                if any(c in city_val for c in exclude_cities):
                    continue

            pref_score = 0
            region_matched = True
            major_matched = True

            if has_region_filter:
                city_val = d.get("city_name", d.get("city", ""))
                school_prov = self._get_school_province(d.get("name", d.get("school", "")))
                region_matched = any(c in city_val or c in school_prov for c in cities)
                if region_matched:
                    pref_score += PREF_REGION_WEIGHT

            if has_major_filter:
                major_matched, pref_score = self._score_major_preference(
                    d, expanded_majors, plan_schools, pref_score
                )

            d["_pref_score"] = pref_score

            if region_matched and major_matched:
                matched.append(d)
            else:
                unmatched.append(d)

        return matched, unmatched

    def _score_major_preference(self, d: dict, expanded_majors: set,
                                plan_schools: set, pref_score: int) -> tuple:
        """计算专业偏好匹配分数，返回(major_matched, pref_score)。"""
        school_name = d.get("name", d.get("school", ""))

        major_text = self._get_record_major_text(d)
        text_match = any(kw in major_text for kw in expanded_majors)

        plan_match = school_name in plan_schools

        school_info = self._school_name_map.get(school_name, {})
        school_desc = school_info.get("description", "")
        school_majors = school_info.get("majors", [])
        if isinstance(school_majors, list):
            school_majors_str = " ".join(str(m) for m in school_majors)
        elif isinstance(school_majors, dict):
            school_majors_str = " ".join(str(v) for v in school_majors.values())
        else:
            school_majors_str = str(school_majors)

        school_match = any(kw in school_desc or kw in school_majors_str for kw in expanded_majors)
        name_match = any(kw in school_name for kw in expanded_majors)

        alias_match = False
        if not (text_match or plan_match or school_match or name_match):
            for alias_kw in expanded_majors:
                if alias_kw in major_text or alias_kw in school_majors_str:
                    alias_match = True
                    break

        if text_match or plan_match or school_match or name_match:
            pref_score += PREF_MAJOR_WEIGHT
            major_matched = True
        elif alias_match:
            pref_score += PREF_MAJOR_ALIAS_WEIGHT
            major_matched = True
        else:
            major_matched = False

        return major_matched, pref_score

    # ────────────── 院校查询 ──────────────

    def search_schools(self, keyword: str = "", province: str = "", city: str = "",
                       nature: str = "", level: str = "", f985: bool = False,
                       f211: bool = False, dual_class: bool = False,
                       kzy_tag: str = "", limit: int = SCHOOL_SEARCH_LIMIT,
                       params: Optional[SearchParams] = None) -> list:
        """多条件院校搜索：使用索引加速精确匹配，keyword/city 为子串过滤。

        支持两种调用方式：
          - 位置参数（向后兼容）: search_schools("哈工大", province="黑龙江")
          - dataclass入参: search_schools(params=SearchParams(keyword="哈工大"))
        """
        if params is not None:
            keyword = params.keyword or keyword
            province = params.province or province
            city = params.city or city
            nature = params.nature or nature
            level = params.level or level
            f985 = params.f985 or f985
            f211 = params.f211 or f211
            dual_class = params.dual_class or dual_class
            kzy_tag = params.kzy_tag or kzy_tag
            limit = params.limit or limit
        if limit <= 0:
            return []

        candidates = self._get_indexed_candidates(province, nature, level)

        results = []
        for s in candidates:
            if keyword and keyword not in s.get("name", ""):
                continue
            if city and city not in s.get("city", ""):
                continue
            if f985 and not s.get("f985"):
                continue
            if f211 and not s.get("f211"):
                continue
            if dual_class and not s.get("dual_class"):
                continue
            if kzy_tag and kzy_tag not in s.get("kzy_tags", []):
                continue
            results.append(s)
            if len(results) >= limit:
                break
        return results

    def _get_indexed_candidates(self, province: str, nature: str, level: str) -> list:
        """从索引中取最窄的候选集，减少后续过滤次数。"""
        all_schools = self.school_database.get(SCHOOL_DB_KEY, [])
        if not all_schools:
            return []

        candidates_list = []
        if province:
            candidates_list.append(self._province_index.get(province, []))
        if nature:
            candidates_list.append(self._nature_index.get(nature, []))
        if level:
            candidates_list.append(self._level_index.get(level, []))

        if not candidates_list:
            return all_schools
        if len(candidates_list) == 1:
            return candidates_list[0]

        candidates_list.sort(key=len)
        smallest = candidates_list[0]
        others = [set(id(s) for s in lst) for lst in candidates_list[1:]]
        return [s for s in smallest if all(id(s) in oset for oset in others)]

    @property
    def school_name_map(self) -> dict[str, dict]:
        """院校名称→信息字典的只读映射（公共接口，替代直接访问 _school_name_map）。"""
        return self._school_name_map

    def get_school_info(self, name: str) -> Optional[dict]:
        """按院校名精确查询院校信息。"""
        return self._school_name_map.get(name)

    def get_school_stats(self) -> dict:
        """统计院校数据库总数及各标签数量。"""
        all_schools = self.school_database.get(SCHOOL_DB_KEY, [])
        f985 = f211 = dual = has_kzy_code = has_kzy_rank = 0
        provinces = set()
        kzy_tag_counts = {}
        for s in all_schools:
            if s.get("f985"):
                f985 += 1
            if s.get("f211"):
                f211 += 1
            if s.get("dual_class"):
                dual += 1
            if s.get("kzy_code"):
                has_kzy_code += 1
            if s.get("kzy_rank"):
                has_kzy_rank += 1
            if s.get("province"):
                provinces.add(s["province"])
            for t in s.get("kzy_tags", []):
                kzy_tag_counts[t] = kzy_tag_counts.get(t, 0) + 1
        return {
            "total": len(all_schools),
            "f985": f985, "f211": f211, "dual_class": dual,
            "provinces": len(provinces),
            "has_kzy_code": has_kzy_code, "has_kzy_rank": has_kzy_rank,
            "kzy_tag_counts": kzy_tag_counts,
        }

    # ────────────── 选科查询 ──────────────

    def query_subject_major(self, subjects: list) -> dict:
        """查询选科组合对应的专业覆盖率与可报/受限专业。"""
        if not subjects:
            return {"subjects": [], "error": "未选择科目"}
        result = try_subject_permutations(self.subject_major, subjects)
        if result:
            return result
        return {"subjects": subjects, "error": "未找到匹配的选科组合"}

    def query_major_schools(self, major_name: str, province: str = "") -> dict:
        """查询开设指定专业的所有院校及其历年录取数据。

        Args:
            major_name: 专业名称关键词
            province: 省份（默认使用内置数据中的省份）

        Returns:
            {school_name: {"years": {year: {"min", "min_section", "category"}}, "categories": set}}
        """
        if not major_name:
            return {}
        province = normalize_province(province)
        mt_data = self.builtin_data.get("major_toudang", {}).get(province, {})

        major_info = {}
        for year in mt_data:
            for cat in mt_data.get(year, {}):
                for item in mt_data[year].get(cat, []):
                    if major_name in item.get("major_name", "") or item.get("major_name", "") in major_name:
                        school_name = item.get("name", "")
                        if school_name not in major_info:
                            major_info[school_name] = {"years": {}, "categories": set()}
                        major_info[school_name]["years"][year] = {
                            "min": item.get("min", 0),
                            "min_section": item.get("min_section", 0),
                            "category": cat
                        }
                        major_info[school_name]["categories"].add(cat)
        return major_info

    def query_major_catalog(self, level: str = "本科", category: str = "",
                            keyword: str = "") -> list:
        """查询专业目录：按层次(本科/专科)、学科门类、关键词搜索。"""
        if level == "专科":
            catalog = self.builtin_data.get("major_catalog_zk", [])
        else:
            catalog = self.builtin_data.get("major_catalog_bk", [])

        results = []
        for cat in catalog:
            if category and cat.get("category_name") != category:
                continue
            for cls in cat.get("classes", []):
                for major in cls.get("majors", []):
                    if keyword and keyword not in major.get("name", ""):
                        continue
                    results.append({
                        "name": major.get("name", ""),
                        "code": major.get("code", ""),
                        "category": cat.get("category_name", ""),
                        "category_code": cat.get("category_code", ""),
                        "class_name": cls.get("class_name", ""),
                        "class_code": cls.get("class_code", ""),
                        "level": level,
                    })
        return results

    # ────────────── 数据导入 ──────────────

    def import_data(self, file_path: str) -> dict:
        """导入外部 JSON 数据：支持 list 与 dict 两种格式，安全合并不覆盖。"""
        if not file_path:
            return {"success": False, "count": 0, "message": "文件路径为空"}
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            logger.error("导入数据失败（文件读取/解析）: %s", e)
            return {"success": False, "count": 0, "message": f"导入失败: {e}"}

        try:
            count = 0
            if isinstance(data, list):
                # list 格式：每条记录按 province/category 归类
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    province = item.get("province", "")
                    category = item.get("local_type_name", item.get("category", ""))
                    if not province:
                        continue
                    self.user_data.setdefault("admission", {}).setdefault(
                        province, {}).setdefault(category, []).append(item)
                    count += 1
            elif isinstance(data, dict):
                # dict 格式：按 key 安全合并（不直接覆盖已有数据）
                for key, value in data.items():
                    if key not in self.user_data:
                        self.user_data[key] = value
                    elif isinstance(self.user_data[key], dict) and isinstance(value, dict):
                        self.user_data[key].update(value)
                    elif isinstance(self.user_data[key], list) and isinstance(value, list):
                        self.user_data[key].extend(value)
                    else:
                        self.user_data[key] = value
                count = sum(len(v) if isinstance(v, list) else 1 for v in data.values())
            else:
                return {"success": False, "count": 0, "message": "数据格式不支持（需为 list 或 dict）"}

            if count > 0:
                save_user_data(self.user_data)
            return {"success": True, "count": count, "message": f"成功导入 {count} 条数据"}
        except Exception as e:
            logger.exception("导入数据失败（数据处理）")
            return {"success": False, "count": 0, "message": f"导入失败: {e}"}

    def add_manual_toudang_record(self, province: str = DEFAULT_PROVINCE, year: str = "",
                                   category: str = "", school_name: str = "",
                                   major_name: str = "", min_score: int = 0,
                                   min_section: int = 0, batch: str = "本科批",
                                   params: Optional[ManualRecordParams] = None) -> dict:
        """手动添加一条院校专业录取记录到 builtin_data.json。

        支持两种调用方式：
          - 位置参数（向后兼容）
          - dataclass入参: add_manual_toudang_record(params=ManualRecordParams(...))
        """
        if params is not None:
            province = params.province if params.province else province
            year = params.year if params.year else year
            category = params.category if params.category else category
            school_name = params.school_name if params.school_name else school_name
            major_name = params.major_name if params.major_name else major_name
            min_score = params.min_score if params.min_score is not None else min_score
            min_section = params.min_section if params.min_section is not None else min_section
            batch = params.batch if params.batch else batch
        if not school_name or not school_name.strip():
            return {"success": False, "message": "院校名称不能为空"}
        if not major_name or not major_name.strip():
            return {"success": False, "message": "专业名称不能为空"}
        if not year or not str(year).strip():
            return {"success": False, "message": "年份不能为空"}
        if not category or not category.strip():
            return {"success": False, "message": "科类不能为空"}
        try:
            min_score = int(min_score)
            if not (0 <= min_score <= 750):
                return {"success": False, "message": f"分数 {min_score} 不在有效范围(0-750)"}
        except (ValueError, TypeError):
            return {"success": False, "message": "分数格式错误，须为整数"}
        try:
            min_section = int(min_section)
            if min_section < 0:
                return {"success": False, "message": "位次不能为负数"}
        except (ValueError, TypeError):
            return {"success": False, "message": "位次格式错误，须为整数"}
        try:

            user_data_file = USER_DATA_DIR / "builtin_data.json"
            data_path = user_data_file if user_data_file.exists() else DATA_FILE

            with open(data_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            mt = data.setdefault("major_toudang", {}).setdefault(province, {})
            year_data = mt.setdefault(str(year), {})
            cat_list = year_data.setdefault(category, [])

            new_record = {
                "name": school_name,
                "major_name": major_name,
                "min": min_score,
                "min_section": min_section,
                "batch": batch,
                "year": str(year),
                "category": category,
                "source": "manual",
            }

            cat_list.append(new_record)

            save_builtin_data(data)

            self.reload_data()

            logger.info("手动添加录取记录: %s %s %s %s", school_name, major_name, year, category)
            return {"success": True, "message": f"已添加 {school_name} - {major_name} ({year}年{category})"}
        except Exception as e:
            logger.exception("手动添加录取记录失败")
            return {"success": False, "message": f"添加失败: {e}"}

    def query_manual_schools(self, province: str = DEFAULT_PROVINCE) -> list:
        """查询已手动添加的院校记录，用于在对话框中展示已有数据。"""
        try:
            mt = self.builtin_data.get("major_toudang", {}).get(province, {})
            results = []
            for year, year_data in mt.items():
                for category, items in year_data.items():
                    for item in items:
                        if item.get("source") == "manual":
                            results.append({
                                "year": year,
                                "category": category,
                                "name": item.get("name", ""),
                                "major_name": item.get("major_name", ""),
                                "min": item.get("min"),
                                "min_section": item.get("min_section"),
                                "batch": item.get("batch", ""),
                            })
            return results
        except (AttributeError, TypeError, KeyError):
            return []

    # ────────────── 张雪峰推荐（v1.23 扩充）──────────────

    def query_zxf_recommend(self, category: str = "", score: int = 0, tier: str = "") -> list[dict]:
        """张雪峰专业推荐查询（来自 gaokao-assistant + 张雪峰志愿指南）。"""
        results: list[dict] = []
        for item in ZXF_RECOMMEND:
            cats = item.get("categories", [])
            if cats and category and category not in cats:
                continue
            if tier and item.get("tier") != tier:
                continue
            if score and item.get("min_score") and score < item["min_score"]:
                continue
            results.append(item)
        return results

    def query_zxf_avoid(self) -> list[dict]:
        """张雪峰劝退的天坑专业。"""
        return list(ZXF_AVOID)

    def query_industry_gap(self) -> list[dict]:
        """行业人才缺口预测（2025-2030）。"""
        return list(ZXF_INDUSTRY_GAP)

    def query_decision_matrix(self) -> list[dict]:
        """选专业决策矩阵（按分数段推荐）。"""
        return list(ZXF_DECISION_MATRIX)

    # ────────────── 招生政策与志愿指南（v1.23 新增）──────────────

    def get_admission_policies(self) -> dict:
        """获取招生政策大全。"""
        return ADMISSION_POLICIES

    def get_volunteer_policies(self) -> dict:
        """获取志愿填报政策。"""
        return VOLUNTEER_POLICIES

    def get_university_analysis(self) -> dict:
        """获取院校与专业深度分析。"""
        return UNIVERSITY_ANALYSIS

    def get_exam_prep_tips(self) -> dict:
        """获取高考备考与心理健康指南。"""
        return EXAM_PREP_TIPS

    # ────────────── 法务合规与考试院（v1.24 新增，来自 gaokao-zhiyuan-assistant）──────────────

    def get_province_exam_authority(self, province: str = "") -> dict:
        """获取省份教育考试院信息；不传 province 返回全部 31 省映射。"""
        if not province:
            return PROVINCE_EXAM_AUTHORITY
        return PROVINCE_EXAM_AUTHORITY.get(province, {})

    def render_legal_disclaimer(self, template_key: str, province: str = "") -> str:
        """渲染法务声明（按省份替换占位符）。

        template_key: 'B_personal_info' | 'C_volunteer_disclaimer' | 'D_table_header' | 'final_conclusion'
        """
        template = LEGAL_DISCLAIMERS.get(template_key, "")
        return render_disclaimer(template, province) if province else template

    def compliance_check(self, text: str) -> dict:
        """合规自检：扫描文本是否含承诺性词汇黑名单。

        返回：{"passed": bool, "hits": [str, ...], "suggestion": str}
        """
        hits = []
        for word in PROMISE_BLACKLIST:
            if word in text:
                hits.append(word)
        return {
            "passed": len(hits) == 0,
            "hits": hits,
            "suggestion": ("未发现承诺性违规词汇" if not hits
                           else f"检测到 {len(hits)} 个承诺性词汇：{', '.join(hits)}；"
                                "建议改为\"AI 辅助生成 + 综合判断\"口径"),
        }

    # ────────────── k 值位次比冲稳保算法（v1.24 新增，作为 IQR 补充方法）──────────────

    def classify_by_k_ratio(self, user_rank: int, school_rank: int, loss_tolerance: str = "适中") -> dict:
        """用 k = R_school / R_user 判定冲稳保档位。

        user_rank: 考生一分一段位次（数字越小越靠前）
        school_rank: 目标专业组/专业近年录取位次（建议取近 3 年加权中位）
        loss_tolerance: '保守' | '适中' | '激进'，调节冲档下界

        返回：{"tier": "chong/wen/bao/too_chong", "k": float, "desc": str, "uncertainty_note": str}
        """
        if user_rank <= 0 or school_rank <= 0:
            return {"tier": "invalid", "k": 0.0, "desc": "位次无效", "uncertainty_note": ""}

        k = school_rank / user_rank
        ranges = CHONG_WEN_BAO_K_PARAMS["ranges"]
        chong_low = CHONG_WEN_BAO_K_PARAMS["loss_tolerance_adjust"].get(loss_tolerance, 0.80)

        if k < chong_low:
            tier = "too_chong"
        elif k < ranges["chong"]["k_max"]:
            tier = "chong"
        elif k <= ranges["wen"]["k_max"]:
            tier = "wen"
        else:
            tier = "bao"

        desc = ranges.get(tier, {}).get("desc", "")
        uncertainty = ("基于近 2-3 年数据的参考判断，非录取保证。"
                       "大小年波动、招生计划变动、位次不等于分数比对、"
                       "专业组位次与院校位次的区别均会影响实际结果。")
        return {"tier": tier, "k": round(k, 4), "desc": desc, "uncertainty_note": uncertainty}

    def evaluate_group_cleanness(self, group_majors: list, acceptable: set, neutral: set, rejected: set) -> dict:
        """评估专业组干净度，给出服从调剂建议。

        group_majors: 专业组内专业名列表
        acceptable/neutral/rejected: 用户对专业的分类集合
        """
        has_rejected = any(m in rejected for m in group_majors)
        has_neutral = any(m in neutral for m in group_majors)
        if has_rejected:
            key = "has_rejected"
        elif has_neutral:
            key = "has_neutral"
        else:
            key = "all_acceptable"
        return {"level": key, **GROUP_CLEANNESS_RULES[key]}

    def get_five_stage_workflow(self) -> list:
        """获取 5 阶段闭环引导流程。"""
        return FIVE_STAGE_WORKFLOW

    def get_three_piercing_analysis(self) -> dict:
        """获取三大穿透分析框架。"""
        return THREE_PIERCING_ANALYSIS

    def get_data_source_standards(self) -> dict:
        """获取数据来源标注规范。"""
        return DATA_SOURCE_STANDARDS

    # ────────────── 咨询规范与方法论（v1.25 新增，来自 dumate-gaokao-assistant）──────────────

    def get_source_trust_levels(self) -> dict:
        """获取权威信源分级体系（A/B/C三级）。"""
        return SOURCE_TRUST_LEVELS

    def get_cross_verification_rules(self) -> list:
        """获取交叉验证规则。"""
        return list(CROSS_VERIFICATION_RULES)

    def get_warm_tone_guidelines(self) -> dict:
        """获取温暖语气输出规范（6大原则 + 词汇黑名单 + 替换建议）。"""
        return WARM_TONE_GUIDELINES

    def warm_tone_check(self, text: str) -> dict:
        """温暖语气自检：扫描文本是否含语气黑名单词汇。

        返回：{"passed": bool, "hits": [...], "suggestions": {...}}
        """
        hits = []
        suggestions = {}
        for word in WARM_TONE_GUIDELINES.get("vocab_blacklist", []):
            if word in text:
                hits.append(word)
                repl = WARM_TONE_GUIDELINES.get("replacement_map", {}).get(word)
                if repl:
                    suggestions[word] = repl
        return {
            "passed": len(hits) == 0,
            "hits": hits,
            "suggestions": suggestions,
            "total_guidelines": len(WARM_TONE_GUIDELINES.get("principles", [])),
        }

    def get_consultation_templates(self) -> dict:
        """获取咨询输出模板（志愿报告结构/院校信息卡/专业信息卡/对比表）。"""
        return CONSULTATION_TEMPLATES

    # ────────────── 张雪峰风格语录与表达 DNA（v1.25 新增，来自 zhangxuefeng-skill）──────────────

    def get_zhangxuefeng_quotes(self, category: str = "") -> list | dict:
        """获取张雪峰经典语录精选。

        category: ''(全部) / 'education_value' / 'major_choice' / 'life_truth' / 'encouragement'
        """
        if not category:
            return ZHANGXUEFENG_QUOTES
        return ZHANGXUEFENG_QUOTES.get(category, [])

    def get_zhangxuefeng_style_dna(self) -> dict:
        """获取张雪峰表达风格 DNA（分析参考用）。"""
        return ZHANGXUEFENG_STYLE_DNA


def _is_flag(value) -> bool:
    """将 985/211 标识字段转为布尔值：1/True/'1' 为 True，其余为 False。"""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return str(value).strip() in ("1", "True", "true", "yes")


def _is_valid_school_name(name: str) -> bool:
    """检查院校名是否有效：至少包含2个CJK字符，无控制字符或私用区字符。"""
    if not name or len(name) < 2:
        return False
    cjk_count = 0
    for c in name:
        co = ord(c)
        if co < 32 and c not in '\t\n\r':
            return False
        if 0xE000 <= co <= 0xF8FF:
            return False
        if 0x4E00 <= co <= 0x9FFF or 0x3400 <= co <= 0x4DBF:
            cjk_count += 1
    return cjk_count >= 2
