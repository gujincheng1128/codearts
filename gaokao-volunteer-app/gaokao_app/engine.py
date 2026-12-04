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
import threading
from typing import List, Optional, Union

from .config import (
    ADMISSION_POLICIES,
    CHONG_WEN_BAO_K_PARAMS,
    CONSULTATION_TEMPLATES,
    CROSS_VERIFICATION_RULES,
    DATA_FILE,
    DATA_SOURCE_STANDARDS,
    DATA_SPARSE_THRESHOLD,
    DEFAULT_LOWER_OFFSET,
    DEFAULT_PROVINCE,
    DEFAULT_SCORE_THRESHOLDS,
    DEFAULT_UPPER_OFFSET,
    DEFAULT_YEAR,
    EXAM_PREP_TIPS,
    FIVE_STAGE_WORKFLOW,
    GROUP_CLEANNESS_RULES,
    LEGAL_DISCLAIMERS,
    MAJOR_ALIAS_MAP,
    NEIGHBOR_PROVINCES,
    PLAN_TOTAL_LIMIT,
    PREF_MAJOR_ALIAS_WEIGHT,
    PREF_MAJOR_WEIGHT,
    PREF_REGION_WEIGHT,
    PROMISE_BLACKLIST,
    PROVINCE_EXAM_AUTHORITY,
    RANK_HIGH_WARN,
    RANK_LOW_WARN,
    RANK_MAX,
    RANK_RATIO_LOOSE_DATA_THRESHOLD,
    RANK_RATIO_LOOSE_MAX,
    RANK_RATIO_LOOSE_MIN,
    RANK_RATIO_MAX,
    RANK_RATIO_MIN,
    RANK_RATIO_TIER_RUSH_HARD,
    RANK_RATIO_TIER_RUSH_MID,
    RANK_RATIO_TIER_RUSH_SOFT,
    RANK_RATIO_TIER_SAFE_MID,
    RANK_RATIO_TIER_SAFE_SOFT,
    RANK_RATIO_TIER_STABLE_MID,
    RANK_RATIO_TIER_STABLE_SOFT,
    RUSH_MAX_COUNT,
    SAFE_MIN_COUNT,
    SAFE_MIN_RATIO,
    SCHOOL_DB_KEY,
    SCHOOL_SEARCH_LIMIT,
    SCORE_HIGH_WARN,
    SCORE_LOW_WARN,
    SCORE_MAX,
    SCORE_MIN,
    SOURCE_TRUST_LEVELS,
    STABLE_MIN_COUNT,
    THREE_PIERCING_ANALYSIS,
    UNIVERSITY_ANALYSIS,
    USER_DATA_DIR,
    VOLUNTEER_POLICIES,
    WARM_TONE_GUIDELINES,
    ZHANGXUEFENG_QUOTES,
    ZHANGXUEFENG_STYLE_DNA,
    ZXF_AVOID,
    ZXF_DECISION_MATRIX,
    ZXF_INDUSTRY_GAP,
    ZXF_RECOMMEND,
    render_disclaimer,
)
from .data_loader import load_extra_json_files, save_builtin_data, save_user_data
from .models import (
    DataNotFoundError,
    ManualRecordParams,
    PlanParams,
    ScoreRangeParams,
    SearchParams,
    ValidationError,
)
from .utils import (
    SCHOOL_STATUS_LABELS,
    _as_finite_number,
    _coerce_int,
    classify_tier,
    compute_quality_score,
    count_user_records,
    dedup_admission,
    fuzzy_match_key,
    get_latest_rank,
    get_latest_score,
    is_flag,
    match_province_category,
    normalize_province,
    parse_former_names,
    primary_rank,
    safe_div,
    try_subject_permutations,
)

logger = logging.getLogger(__name__)

# 未指定科类时的默认取值（新高考以物理类为多数派）
DEFAULT_CATEGORY = "物理类"
# 分数区间查询的档位上界：考生分高出院校线超过该值属浪费志愿位，不予推荐
_RANGE_SAFE_UPPER = 80
# 方案条目字段映射：(输出字段名, 原始记录键名)。仅当原值非空时写入条目。
_ENTRY_FIELD_MAP = (
    ("group", "group_name"),
    ("group_code", "group_code"),
    ("subject_req", "subject_req"),
    ("special", "special"),
    ("major", "major_name"),
    ("major_code", "major_code"),
)


class GaokaoEngine:
    """高考志愿填报核心算法引擎。"""

    def __init__(self, builtin_data: dict, user_data: Optional[dict] = None):
        builtin_data = builtin_data or {}
        self.builtin_data = builtin_data
        self.user_data = user_data or {}
        self._lock = threading.Lock()
        # 录取数据缓存专用锁：_get_admission_data 在 generate_plan 的 lock 块
        # 之外调用，需独立锁保护缓存读写，防止多线程重复计算或竞态
        self._admission_cache_lock = threading.Lock()
        # 质量监控属性
        self._quality_history: list = []  # 每轮质量指标历史
        self._io_operation_count: int = 0  # I/O 操作计数
        self._max_io_operations: int = 1000  # 最大I/O操作阈值（GEPA 大规模进化需数百次评估，阈值需足够高）
        self._quality_threshold: float = 0.3  # 质量阈值（推荐院校数/上限）
        self._quality_degradation_limit: int = 5  # 质量退化允许轮数
        self._consecutive_low_quality_count: int = 0  # 连续低质量计数
        self._initial_school_count: Optional[int] = None  # 基准轮次的院校数
        self._initial_round: bool = True  # 是否为基准轮次
        # 熔断器属性
        self._circuit_breaker_enabled: bool = True  # 熔断器开关
        self._circuit_open: bool = False  # 熔断器状态：True=开路，False=闭路
        self._circuit_open_since: Optional[int] = None  # 熔断开始的轮次
        self._circuit_failure_count: int = 0  # 连续IO阈值超 failure计数
        self._circuit_reset_timeout: int = 10  # 熔断重置阈值（轮次）
        # 录取数据聚合年份上限：只处理最近 N 年，避免遍历全量历史（黑龙江单省物理类单年最高超 2 万条）
        self._admission_max_years: int = 3
        self._init_from_builtin(builtin_data)

    def _log(self, message: str) -> None:
        """轻量级日志记录，供引擎内部状态变更调用。"""
        logger.info(message)

    def _init_from_builtin(self, builtin_data: dict):
        """从 builtin_data 字典拆分子模块属性，便于按需访问。"""
        from .utils import clear_major_data_cache

        clear_major_data_cache()

        self.provinces = builtin_data.get("provinces", {})
        self.thresholds = builtin_data.get("iqr_thresholds", {})
        self.score_thresholds = builtin_data.get("score_thresholds", {})
        # 分数阈值优先取代码中 DEFAULT_SCORE_THRESHOLDS（便于审核与版本控制，不再嵌在 235MB 数据文件内）；
        # builtin_data 中的值仅作为缺失波动档位的补充。
        for _vol, _th in DEFAULT_SCORE_THRESHOLDS.items():
            if _vol not in self.score_thresholds:
                self.score_thresholds[_vol] = dict(_th)
        self.inflation = builtin_data.get("inflation", {})
        self.subject_major = builtin_data.get("subject_major", {})
        self.sample_data = builtin_data.get("sample_data", {})
        self.score_tables = builtin_data.get("score_tables", {})
        self.control_scores = builtin_data.get("control_scores", {})
        self.toudang_groups = builtin_data.get("toudang_groups", {})
        self.admission_plans = builtin_data.get("admission_plans", {})
        self.school_database = builtin_data.get("school_database", {})

        self._school_name_map: dict[str, dict] = {s["name"]: s for s in self.school_database.get(SCHOOL_DB_KEY, []) if s.get("name")}
        # 曾用名别名表（v3.13.61）：旧名 → 库内条目。
        # 权威源只收录**现名**，而投档数据横跨多年用的是**当年旧名**
        # （湖州师范学院→湖州师范大学、华北科技学院→应急管理大学 …）。
        # 没有这张表，旧名查不到城市/985/建校年份/排名，且**静默无提示**。
        # 冲突保护：别名若已被某条目的现名占用，一律不建立（宁缺勿错）。
        self._school_alias_map: dict[str, dict] = {}
        for s in self.school_database.get(SCHOOL_DB_KEY, []):
            for alias in parse_former_names(s):
                if alias in self._school_name_map:
                    continue
                self._school_alias_map.setdefault(alias, s)
        self._rank_cache: dict[str, Optional[int]] = {}
        self._province_index: dict[str, list[dict]] = {}
        self._nature_index: dict[str, list[dict]] = {}
        self._level_index: dict[str, list[dict]] = {}
        self._admission_cache: dict[tuple[str, str], list] = {}
        # 短名→完整院校名的解析缓存，避免逐条扫描招生计划时重复遍历院校库
        self._resolve_name_cache: dict[str, str] = {}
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

                with open(data_path, "rb") as f:
                    return orjson.loads(f.read())
            except ImportError:
                pass
            with open(data_path, "r", encoding="utf-8-sig") as f:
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

    def _validate_province(self, province) -> tuple[str, list[str]]:
        """校验并归一化省份，返回 (归一化省份, 错误列表)。

        省份为空或非字符串时返回空字符串与对应错误（阻断后续校验）；
        非空但无法识别时仍返回归一化值与错误（不阻断后续校验）。
        """
        errors: list[str] = []
        if not province or not isinstance(province, str):
            errors.append("省份不能为空")
            return "", errors
        province = normalize_province(province)
        if not province or province not in self.provinces:
            errors.append(f"未识别省份「{province}」，请从下拉列表中选择")
        return province, errors

    def _validate_score(self, score) -> tuple[Optional[int], list[str]]:
        """校验分数类型与范围，返回 (类型化分数, 错误列表)。

        分数无法解析为整数时返回 (None, 错误)，由调用方决定是否阻断；
        解析成功但超出 1-SCORE_MAX 范围时返回 (分数, 错误)。
        """
        errors: list[str] = []
        typed_score = _coerce_int(score)
        if typed_score is None:
            errors.append(f"分数格式错误：{score!r}（须为 1-750 的整数）")
            return None, errors
        if typed_score <= 0 or typed_score > SCORE_MAX:
            errors.append(f"分数应在 1-{SCORE_MAX} 之间，当前={typed_score}")
        return typed_score, errors

    def _validate_rank(self, rank) -> tuple[Optional[int], list[str]]:
        """校验位次（可选字段），返回 (类型化位次或 None, 告警列表)。

        位次为空时返回 (None, [])；位次非法或超范围时返回 (None, 告警)
        （容错降级，不阻断）；合法时返回 (位次, [])。
        """
        warnings: list[str] = []
        if rank is not None and rank != "":
            typed_rank = _coerce_int(rank)
            if typed_rank is None:
                warnings.append("位次格式错误，已忽略（须为正整数）")
                return None, warnings
            if typed_rank <= 0 or typed_rank > RANK_MAX:
                warnings.append(f"位次 {typed_rank} 超出合理范围(1-{RANK_MAX})，已忽略")
                return None, warnings
            return typed_rank, warnings
        return None, warnings

    def _validate_category(self, category, province) -> tuple[str, list[str]]:
        """校验并归一化科类，返回 (科类, 错误列表)。

        空值或缺省时回退到 DEFAULT_CATEGORY；仅接受「已知别名」
        （文/理/历史/物理/文史/理工）的归一化，其余任意字符串一律视为
        无效科类，避免被静默误判为物理/历史类。
        """
        errors: list[str] = []
        valid_categories = self.provinces.get(province, {}).get("categories", ["物理类", "历史类"])
        if not category or not isinstance(category, str):
            category = DEFAULT_CATEGORY
        category = category.strip()
        if not category:
            category = DEFAULT_CATEGORY
        if valid_categories and category not in valid_categories:
            from .utils import normalize_category

            normalized = normalize_category(category)
            is_known_alias = any(kw in category for kw in ("文", "理", "历史", "物理", "文史", "理工"))
            if is_known_alias and normalized in valid_categories:
                category = normalized
            else:
                valid_str = "、".join(valid_categories)
                errors.append(f"科类应为「{valid_str}」之一，当前为「{category}」")
        return category, errors

    def _check_score_rank_consistency(self, province, category, score, rank) -> list[str]:
        """校验分数与位次的一致性，返回告警列表。

        优先用一分一段表换算预期位次并比较比值；无一分一段表时退化为
        经验阈值告警；任何计算异常均被捕获并降级为 debug 日志。
        """
        warnings: list[str] = []
        if rank is not None and score and score > 0:
            try:
                expected_rank = self.score_to_rank(province, category, score, DEFAULT_YEAR)
                if expected_rank is not None and expected_rank > 0:
                    ratio = safe_div(rank, expected_rank, default=None)
                    if ratio is not None and ratio > 3:
                        warnings.append(f"分数较高但位次偏低（{rank}），请核实是否输入错误")
                    elif ratio is not None and ratio < 0.3:
                        warnings.append(f"分数较低但位次偏高（{rank}），请核实是否输入错误")
                else:
                    # 无一分一段表时退化为经验阈值告警
                    if score >= SCORE_HIGH_WARN and rank > RANK_HIGH_WARN:
                        warnings.append(f"高分段位次 {rank} 可能偏大，请核实")
                    if score <= SCORE_LOW_WARN and rank < RANK_LOW_WARN:
                        warnings.append(f"低分段位次 {rank} 可能偏小，请核实")
            except (ZeroDivisionError, TypeError, ValueError) as e:
                logger.debug("分数-位次一致性校验跳过: %s", e)
        return warnings

    def validate_input(self, province: str, score: int, category: str, rank: Optional[int] = None) -> dict:
        """校验用户输入：省份、分数、科类、位次一致性，返回错误与告警列表。

        任何字段的类型异常 / 范围异常 / 缺失值都会被捕获并转成可读错误，
        不会抛出未处理异常到 GUI 层。
        """
        errors: list[str] = []
        warnings: list[str] = []

        # ---- 省份 ----
        province, prov_errors = self._validate_province(province)
        errors.extend(prov_errors)
        if not province:
            return {"valid": False, "errors": errors, "warnings": warnings}

        # ---- 分数 ----
        typed_score, score_errors = self._validate_score(score)
        errors.extend(score_errors)
        if typed_score is None:
            return {"valid": False, "errors": errors, "warnings": warnings}

        # ---- 位次（可选，容错降级：非法/超范围时忽略并告警）----
        rank, rank_warnings = self._validate_rank(rank)
        warnings.extend(rank_warnings)

        # ---- 科类 ----
        category, cat_errors = self._validate_category(category, province)
        errors.extend(cat_errors)

        # ---- 分数-位次一致性校验（含多层降级避免无参考值时报错） ----
        warnings.extend(self._check_score_rank_consistency(province, category, typed_score, rank))

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "province": province,
            "score": typed_score,
            "category": category,
            "rank": rank,
        }

    # ────────────── 方案生成 ──────────────

    def generate_plan(
        self,
        province: str = "",
        score: int = 0,
        category: str = "",
        rank: Optional[int] = None,
        include_private: bool = False,
        preferences: Optional[dict] = None,
        compare_years: Optional[list] = None,
        params: Optional[PlanParams] = None,
        rank_ratio_override: Optional[float] = None,
    ) -> dict:
        """生成冲稳保方案：自动选择分数/位次模式。

        支持两种调用方式：
          - 位置参数（向后兼容）
          - dataclass入参: generate_plan(params=PlanParams(...))

        rank_ratio_override（v3.13.100 GEPA 接线）：位次模式下按该系数
        缩放考生位次后再分档——大于 1 使考生位次相对靠后、方案更"冒险"，
        小于 1 则更"保守"。仅 GEPA 进化评估使用；常规调用传 None（默认）。
        """
        # 合并 dataclass 入参：params 中的非空字段优先，避免 params 传入后被忽略
        province, score, category, rank, include_private, preferences, compare_years = _merge_plan_params(
            params,
            province,
            score,
            category,
            rank,
            include_private,
            preferences,
            compare_years,
        )

        with self._lock:
            # 质量监控：计数 I/O 操作和记录质量指标
            self._io_operation_count += 1
            self._quality_history.append(
                {
                    "round": len(self._quality_history) + 1,
                    "score": score,
                    "school_count": 0,
                }
            )

            # Ⅰ. 熔断器检查
            if self._circuit_breaker_enabled and self._circuit_open:
                # 熔断器已打开：检查是否达到重置超时
                if self._circuit_open_since is not None and self._io_operation_count - self._circuit_open_since >= self._circuit_reset_timeout:
                    # 达到重置超时：重置熔断器，恢复正常处理
                    self._circuit_open = False
                    self._circuit_failure_count = 0
                    self._circuit_open_since = None
                    self._io_operation_count = 0  # 恢复后重置计数，避免立即再次触发 I/O 阈值
                    self._log("熔断器自动恢复（超时重置，I/O 计数已重置）")
                else:
                    # 熔断器未达到重置超时：直接拒绝请求
                    return {"error": "系统熔断：当前处于熔断状态，请稍后重试", "code": "CIRCUIT_BREAKER_OPEN", "hint": "系统正在保护中，请稍候后再试"}

            # Ⅱ. I/O 操作计数与质量监控（原有代码继续）
            # 检查 I/O 操作是否超过阈值
            if self._io_operation_count > self._max_io_operations:
                # 超过阈值，记录警告并返回早期结果
                warning = f"I/O操作次数({self._io_operation_count})超过最大阈值({self._max_io_operations})，触发熔断。"
                self._circuit_open = True
                self._circuit_open_since = self._io_operation_count
                self._circuit_failure_count += 1
                self._quality_history[-1]["io_warning"] = warning
                return {"error": warning, "code": "IO_THRESHOLD_EXCEEDED", "hint": "建议重置系统或检查数据变化是否持续"}

        typed_score = _coerce_int(score)
        if typed_score is None:
            return ValidationError(f"分数格式错误：{score}").to_dict()
        # 分数范围边界校验：防止 score=0 或超出 750 的脏数据进入后续计算。
        # v3.13.95 修复（E-6）：错误消息旧写法 "应在 0-750 之间" 与判断
        # （score<=0 拒绝）自相矛盾——提示 0 合法、判断却拒绝。统一为 1-750 口径，
        # 与 models.PlanParams.validate 的下界修复配套。
        if typed_score <= SCORE_MIN or typed_score > SCORE_MAX:
            return ValidationError(f"分数应在 {SCORE_MIN + 1}-{SCORE_MAX} 之间，当前={typed_score}").to_dict()

        typed_rank = _coerce_int(rank)
        rank = typed_rank if (typed_rank is not None and typed_rank > 0) else None

        province = normalize_province(province)
        if not province:
            return ValidationError("省份不能为空，请输入有效的省份名称").to_dict()
        # 显式传入年份上限，避免隐式依赖实例属性，提高可读性
        admission_data = self._get_admission_data(province, category, max_years=self._admission_max_years)
        if not admission_data:
            return DataNotFoundError(
                f"暂无「{province} {category}」的录取数据",
                hint="支持格式：JSON（province_classified.json 或 multi_province/ 格式）",
            ).to_dict()

        admission_data = self._filter_admission(admission_data, include_private, preferences, province, category)
        thresholds = self.get_adaptive_thresholds(province, category)

        use_rank_mode = rank is not None and self._has_rank_data(admission_data)
        if use_rank_mode:
            return self._generate_by_rank(admission_data, rank, thresholds, province, category, typed_score,
                                          compare_years=compare_years, rank_ratio_override=rank_ratio_override)
        return self._generate_by_score(admission_data, typed_score, thresholds, province, category, compare_years=compare_years)

    @staticmethod
    def _has_rank_data(admission_data: list) -> bool:
        """判断数据集中是否存在可用位次信息（用于选择位次模式）。"""
        return any(isinstance(d, dict) and (d.get("min_section") or d.get("ranks")) for d in admission_data)

    def _filter_admission(self, admission_data: list, include_private: bool, preferences: Optional[dict], province: str, category: str) -> list:
        """录取数据通用预处理：去重 → 过滤民办 → 应用偏好打分。"""
        data = dedup_admission(admission_data)
        if not include_private:
            data = [d for d in data if not _is_private(d)]
        if preferences:
            data = self._apply_preferences(data, preferences, province, category)
        return data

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
                    # v3.13.95 修复（E-1）：21 省 list 格式一分一段表的实际键是
                    # cumulative（累计人数），旧代码读不存在的 total 键，导致
                    # 这些省份位次查询/等效分折算静默失效。total 仅作旧格式兜底；
                    # cumulative 为 null（如上海表部分条目）视为缺失。
                    rank = entry.get("cumulative")
                    if rank is None:
                        rank = entry.get("total")
                    return rank if isinstance(rank, int) else None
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
                # v3.13.100 修复（E-3 同族）：dict 分支此前只 sorted 键、值原样保留，
                # 位次值为 JSON 字符串（如 "12345"）时 592 行 isinstance(rk, int)
                # 恒 False → 返回 None，位次→分数折算静默失效（与已修的 list
                # 分支 E-1 完全同族）。构建时对值同样做数字归一。
                sorted_items = sorted(
                    ((int(k) if str(k).isdigit() else 0,
                      int(v) if str(v).isdigit() else 0) for k, v in table.items()),
                    key=lambda x: x[0],
                    reverse=True,
                )
            elif isinstance(table, list):
                raw = []
                for e in table:
                    if not isinstance(e, dict):
                        continue
                    s = e.get("score", 0)
                    # v3.13.95 修复（E-1）：list 格式实际键为 cumulative，
                    # total 为旧格式兜底；None 经 str().isdigit() 守卫自然归 0
                    r = e.get("cumulative")
                    if r is None:
                        r = e.get("total", 0)
                    raw.append((int(s) if str(s).isdigit() else 0, int(r) if str(r).isdigit() else 0))
                sorted_items = sorted(raw, key=lambda x: x[0], reverse=True)
            else:
                self._rank_cache[cache_key] = None
                return None
            self._rank_cache[cache_key] = sorted_items

        for sc, rk in sorted_items:
            if isinstance(rk, int) and rk >= rank:
                return int(sc) if str(sc).isdigit() else None
        return None

    def get_equivalent_scores(self, province: str, category: str, score: int, current_year: str = "2026", compare_years: Optional[list] = None) -> dict:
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

        v3.13.74 边界加固：``province`` / ``category`` 非字符串（None / list）时
        按未知省份处理并返回默认阈值，而不是让它们作为 dict 键抛出
        ``TypeError: unhashable type: 'list'``。
        """
        province = province if isinstance(province, str) else ""
        category = category if isinstance(category, str) else ""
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
                    thresholds.update(
                        {
                            "volatility": neighbor_vol,
                            "rush": neighbor_base.get("rush", 25),
                            "stable_range": neighbor_base.get("stable_range", 20),
                            "safe": neighbor_base.get("safe", -25),
                            "fallback_province": neighbor,
                        }
                    )
                    break

        return thresholds

    def compute_line_difference(
        self,
        province: str,
        score: int,
        category: str,
        year: str = "2026",
        batches: Optional[List[str]] = None,
    ) -> dict:
        """计算线差：考生分数与控制线的差值。

        又称「线差」，即考生实际分数减去该批次控制线分数。
        正值表示超过了控制线，负值表示未达到控制线。

        Args:
            province: 省份（已归一化，如「黑龙江」）
            score: 考生总分（整数，1-750）
            category: 科类（如「物理类」、「历史类」）
            year: 年份，默认 2026
            batches: 要计算的批次列表。默认为 ``["本科批", "专科批"]``。
                      也可传入 ``["提前批", "本科批", "专科批"]`` 等任意组合。
                      非字符串列表时会自动回退到默认值，确保接口健壮。

        Returns:
            字典，包含以下键：
            - ``province``, ``score``, ``category``, ``year``：原始输入信息
            - ``line_diff_<批次名称>``：考生分数减去控制线的差值
              - 正值：考生分数高于控制线
              - 负值：考生分数低于控制线
            - ``above_<批次名称>``：是否高于控制线（``score >= ctrl_score``）
            - ``control_score_<批次名称>``：该批次的控制线分数

        Note:
            - 控制线必须为正整数；若控制线非法（None、布尔值、非数值或≤0），
              该批次将被跳过，不计算线差。
            - 若批次名称经过 strip 后为空字符串，将被自动跳过。
            - 返回的字典始终包含基础信息键，即使所有批次都被跳过。
        """
        # 边界处理：None 自动回退为默认批次列表；
        # 单个字符串自动包装为列表；非迭代对象（如数字、None）也回退默认。
        if batches is None:
            batches = ["本科批", "专科批"]
        elif isinstance(batches, str):
            batches = [batches]
        else:
            # 尝试过滤：只保留合法的非空字符串批次名称
            try:
                batches = [b for b in batches if isinstance(b, str) and b.strip()]
            except TypeError:
                # 传入的不是可迭代对象（如整数、对象），直接使用默认值，
                # 避免因类型错误导致程序崩溃或产生错误结果
                batches = ["本科批", "专科批"]

        # 基础结果结构，始终包含原始输入信息
        result: dict = {
            "province": province,
            "score": score,
            "category": category,
            "year": year,
        }

        for batch in batches:
            # 去除批次名称两端的空白字符
            batch = batch.strip()
            # 若去除空白后为空，跳过本次循环
            if not batch:
                continue

            # 简化批次键名：将 "本科批" 映射为 "本科"，
            # 纯 "批" 字不会产生空 key，作为安全兜底
            batch_key = batch.replace("批", "") or batch

            # 获取该批次的控制线分数
            ctrl_score = self.get_control_score(province, category, batch, year)

            # 控制线合法性校验（边界加固）：
            # - 排除布尔值（True/False 在 Python 中是 int 的子类，易混淆）
            # - 排除非数值类型（确保后续减法操作安全）
            # - 排除 ≤ 0 的值（0 或负数控制线会导致虚假的巨大线差，或 TypeError
            #   当尝试 "score" - "0" 时）
            if isinstance(ctrl_score, bool) or not isinstance(ctrl_score, (int, float)) or ctrl_score <= 0:
                # 控制线不合法，跳过本批次计算，继续处理下一批次
                continue

            # 计算线差：考生分数减去控制线
            result[f"line_diff_{batch_key}"] = score - ctrl_score
            # 判断是否高于控制线
            result[f"above_{batch_key}"] = score >= ctrl_score
            # 记录控制线分数用于显示
            result[f"control_score_{batch_key}"] = ctrl_score

        return result

    @staticmethod
    def check_plan_risks(plan: dict) -> list[str]:
        """检查方案风险：冲刺过多、稳妥/保底不足、保底比例过低、数据量不足。"""
        risks: list[str] = []
        rush_count = len(plan.get("rush", []))
        stable_count = len(plan.get("stable", []))
        safe_count = len(plan.get("safe", []))
        total = rush_count + stable_count + safe_count
        total_available = plan.get("total_available", 0)

        if rush_count > RUSH_MAX_COUNT:
            risks.append(f"冲刺志愿过多（>{RUSH_MAX_COUNT}所），建议减少冲刺、增加稳妥")
        if stable_count < STABLE_MIN_COUNT:
            risks.append(f"稳妥志愿不足{STABLE_MIN_COUNT}所，录取把握偏低")
        if safe_count < SAFE_MIN_COUNT:
            risks.append(f"保底志愿不足{SAFE_MIN_COUNT}所，存在滑档风险")
        if total > 0 and safe_count / total < SAFE_MIN_RATIO:
            risks.append(f"保底比例不足{int(SAFE_MIN_RATIO * 100)}%，建议增加保底院校")
        if total_available > 0 and total_available < DATA_SPARSE_THRESHOLD:
            risks.append(f"该省份录取数据仅{total_available}条，数据覆盖不足，方案参考性有限，建议联网补全数据")

        return risks

    def _get_score_table(self, province: str, category: str, year: str) -> Optional[Union[dict, list]]:
        """获取一分一段表（dict 或 list 格式）。

        v3.13.95 增强：增加科类归一与无年份表回退链。真实数据扫描（21 省实测）：
        list 格式省份入库时 year 为空串、科类用"综合/理科/物理"简称
        （如北京 score_tables["北京"][""]["综合"]），旧实现只做精确匹配，
        这些省份的一分一段表永远查不到 → 位次查询/等效分折算整条链路静默失效。
        回退顺序：精确(年,科类) → 去后缀科类 → 无年份表，均不命中返回 None。
        """
        try:
            ptab = self.score_tables.get(province)
            if not isinstance(ptab, dict):
                return None
            # 科类候选：GUI 科类名原名 + 去"类"后缀（"综合类"→"综合"）
            cat_candidates = [category]
            if isinstance(category, str) and category.endswith("类"):
                cat_candidates.append(category[:-1])
            # 年份候选：精确年份在前，无年份汇总表兜底在后
            year_candidates = [str(year)] if str(year) else [""]
            if "" not in year_candidates:
                year_candidates.append("")
            for yk in year_candidates:
                ytab = ptab.get(yk)
                if not isinstance(ytab, dict):
                    continue
                for cat in cat_candidates:
                    table = ytab.get(cat)
                    if table is not None:
                        return table
            return None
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
            "冲": tiers.get("冲", [])[: limits["冲"]],
            "稳": tiers.get("稳", [])[: limits["稳"]],
            "保": tiers.get("保", [])[: limits["保"]],
        }

    # ────────────── 分数模式 ──────────────

    def _generate_by_score(self, data: list, user_score: int, thresholds: dict, province: str, category: str, compare_years: Optional[list] = None) -> dict:
        """分数模式：以考生分数与院校最低分的差值划分冲稳保。

        核心逻辑：
        - 计算 ``diff = 考生分 - 院校最低分``
        - 根据 ``diff`` 的大小将院校划分为三档：冲、稳、保
        - 使用 IQR 自适应阈值（由 ``thresholds`` 提供），而非硬编码固定值

        分档规则（阈值由参数驱动，支持 IQR 自适应）：
          - 保：``stable_range < diff ≤ safe_upper``          概录取概率 90%+
          - 稳：``-STABLE_LOWER ≤ diff ≤ stable_range``      概录取概率 80-90%
          - 冲：``-rush_th ≤ diff < -STABLE_LOWER``          概录取概率 40-60%
          - 冲：``-rush_th*2 ≤ diff < -rush_th``              概录取概率 20-40%
          - 不推荐：``diff > safe_upper`` 或 ``diff < -rush_th*2``

        流程：
          1. 初始化三个空档位：``冲``、``稳``、``保``
          2. 遍历所有院校数据，获取每所院校的最低分
          3. 计算考生分与院校最低分的差值 ``diff``
          4. 使用 ``classify_tier`` 根据阈值将院校归入对应档位
          5. 去除重复录取条目（按院校+专业去重）
          6. 对每个档位的院校按分数从高到低排序
          7. 按照 ``PLAN_TOTAL_LIMIT`` 总计划限制截断总数量
          8. 构建方案字典，包含阈值、各档院校列表、风险提示等
          9. 计算线差和风险检查，完整返回方案概览

        边界与健壮性：
          - 若院校数据项缺少最低分（``min_score is None``），自动跳过该条目，
            避免 diff 计算失败
          - ``classify_tier`` 返回 ``None`` 时，该院校不归入任何档位，
            也不会中断主循环
          - ``_dedup_tiers_by_school`` 和 ``_sort_tiers`` 负责去重与排序，
            确保输出质量
          - ``_apply_total_limit`` 确保方案总数不超过设定上限

        Note:
          - 该方法是 ``generate_plan`` 的核心子模块，支持分数模式与 rank 模式
          - ``compare_years`` 参数目前未在本函数内使用，保留供统一接口扩展
          - 所有数值转换均由 ``get_latest_score`` 和 ``classify_tier`` 内部的
            ``_as_finite_number`` 保证，不会因脏数据导致程序崩溃
        """
        # 获取冲刺阈值：IQR 自适应阈值优先，默认 25 分
        rush_th = thresholds.get("rush", 25)
        # 稳妥阈值上限：IQR 自适应阈值，默认 20 分
        stable_range = thresholds.get("stable_range", 20)
        # 保档阈值上限（取绝对值，因为 safe 为负数，如 -80）
        safe_upper = abs(thresholds.get("safe", -80))
        # 初始化三个档位的空列表
        tiers: dict[str, list] = {"冲": [], "稳": [], "保": []}

        # 遍历所有院校录取数据，计算每所院校的 diff 并归档
        for item in data:
            # 获取院校的最新最低分；若无法提取则跳过该条目
            min_score = get_latest_score(item)
            if min_score is None:
                # 无法获得有效最低分，静默跳过而非抛出异常，确保主循环不受影响
                continue

            # 计算考生分数与院校最低分的差值
            # diff > 0 表示考生分高于院校最低分，越大越稳妥
            # diff < 0 表示考生分低于院校最低分，绝对值越大越冲刺
            diff = user_score - min_score

            # 构建院校条目字典，包含最低分、差值等信息
            entry = self._build_entry(item, min_score=min_score, diff=diff)
            # 根据差值和阈值判断院校档位（冲/稳/保）
            tier_info = classify_tier(diff, rush_th=rush_th, stable_range=stable_range, safe_upper=safe_upper)
            # 若 classify_tier 返回非 None（有效档位），则记录 tier 信息并加入对应列表
            if tier_info:
                entry.update(tier_info)
                tiers[tier_info["tier"]].append(entry)

        # 按院校去重：仅做单档位内的同校去重（同一档位中同一院校的重复条目
        # 合并保留一条）；跨档位（如冲与保同时出现同校）不去重——跨档位
        # 去重会抹掉院校在不同档位的录取差异信息，v3.13.100 修正注释口径。
        self._dedup_tiers_by_school(tiers)
        # 对每个档位的院校列表按分数从高到低排序，便于前端展示
        self._sort_tiers(tiers)

        # 根据总计划限制截断各档院校数量，防止方案过长影响使用体验
        limited = self._apply_total_limit(tiers, PLAN_TOTAL_LIMIT)

        # 构建完整的方案字典
        plan: dict = {
            "province": province,
            "category": category,
            "thresholds": thresholds,
            "mode": "分数模式",
            # 通胀调整值：分数膨胀校正，用于前端展示
            "inflation_adj": thresholds["inflation_adj"],
            # 用于等效分对比的年份列表
            "compare_years": compare_years or [],
            # 各档院校列表（已去重、排序、截断）
            "rush": limited["冲"],
            "stable": limited["稳"],
            "safe": limited["保"],
            # 总可用院校数（原始数据条目数，未去重前的计数）
            "total_available": len(data),
        }
        # 计算考生分数与各批次控制线的线差，用于前端展示
        plan["line_diff"] = self.compute_line_difference(province, user_score, category)
        # 检查方案风险：冲刺过多、稳妥不足、保底不足、数据量不足等
        plan["risks"] = self.check_plan_risks(plan)
        return plan

    def query_schools_by_score_range(
        self,
        province: Optional[str] = None,
        score: Optional[int] = None,
        category: Optional[str] = None,
        upper_offset: int = DEFAULT_UPPER_OFFSET,
        lower_offset: int = DEFAULT_LOWER_OFFSET,
        include_private: bool = False,
        preferences: Optional[dict] = None,
        params: Optional[ScoreRangeParams] = None,
    ) -> dict:
        """按分数范围筛选院校：默认「院校去年线-下探 ≤ 考生分 ≤ 去年线+上浮」。

        支持两种调用方式：
          - 位置参数（向后兼容）
          - dataclass 入参：query_schools_by_score_range(params=ScoreRangeParams(...))

        返回成功结构含 province/category/score/score_range/rush/stable/safe/total_in_range；
        入参非法或无数据时返回 {"error": ..., "hint": ...}，不抛异常。
        """
        (province, score, category, upper_offset, lower_offset, include_private, preferences) = _merge_range_params(
            params,
            province,
            score,
            category,
            upper_offset,
            lower_offset,
            include_private,
            preferences,
        )

        if not province:
            return ValidationError("省份不能为空", hint="请选择考生所在省份").to_dict()

        typed_score = _coerce_int(score)
        if typed_score is None:
            return ValidationError(f"分数格式错误：{score}").to_dict()
        # v3.13.100 修复（F-16）：与 generate_plan 的校验口径对齐。
        # 旧写法只判格式不判范围——score=-5 时 score_lower 更负、区间异常
        # 扩大，score=5000 恒空。复用 1-750 范围校验，两入口口径一致。
        if typed_score <= SCORE_MIN or typed_score > SCORE_MAX:
            return ValidationError(f"分数应在 {SCORE_MIN + 1}-{SCORE_MAX} 之间，当前={typed_score}").to_dict()

        category = category or DEFAULT_CATEGORY
        province = normalize_province(province)

        admission_data = self._get_admission_data(province, category)
        if not admission_data:
            return DataNotFoundError(f"暂无「{province} {category}」的录取数据").to_dict()

        typed_lower = _coerce_int(lower_offset)
        if typed_lower is None:
            typed_lower = DEFAULT_LOWER_OFFSET
        typed_upper = _coerce_int(upper_offset)
        if typed_upper is None:
            typed_upper = DEFAULT_UPPER_OFFSET
        score_lower = typed_score - typed_lower
        score_upper = typed_score + typed_upper
        tiers = self._classify_score_range_items(
            admission_data,
            typed_score,
            score_lower,
            score_upper,
            include_private,
            preferences,
            province,
            category,
        )

        return {
            "province": province,
            "category": category,
            "score": typed_score,
            "score_range": f"{score_lower}-{score_upper}",
            "upper_offset": upper_offset,
            "lower_offset": lower_offset,
            "rush": tiers["冲"],
            "stable": tiers["稳"],
            "safe": tiers["保"],
            "total_in_range": sum(len(v) for v in tiers.values()),
        }

    def _classify_score_range_items(self, admission_data: list, user_score: int, score_lower: int, score_upper: int, include_private: bool, preferences: Optional[dict], province: str, category: str) -> dict:
        """筛选候选记录并归入冲/稳/保三档。

        流水线：通用预处理（去重/民办/偏好）→ 分数区间 → 分档 → 同校去重 → 排序。
        单条记录构建失败仅跳过该条并记日志，不影响整批查询结果。
        """
        data = self._filter_admission(admission_data, include_private, preferences, province, category)

        tiers = {"冲": [], "稳": [], "保": []}
        for item in data:
            min_score = get_latest_score(item)
            if min_score is None or not (score_lower <= min_score <= score_upper):
                continue
            school_name = item.get("name", item.get("school", ""))
            if not school_name or not _is_valid_school_name(school_name):
                continue

            diff = user_score - min_score
            try:
                entry = self._build_entry(item, min_score=min_score, diff=diff)
            except Exception as e:
                logger.warning("构建方案条目失败，已跳过「%s」: %s", school_name, e)
                continue

            tier_info = classify_tier(diff, safe_upper=_RANGE_SAFE_UPPER)
            if tier_info is None:
                # 分差超出合理上界（浪费志愿位）时剔除；仅极低分差补入冲刺档
                if diff > _RANGE_SAFE_UPPER:
                    continue
                tier_info = {"tier": "冲", "probability": "<20%"}
            entry.update(tier_info)
            tiers[tier_info["tier"]].append(entry)

        self._dedup_tiers_by_school(tiers)
        self._sort_tiers(tiers)
        return tiers

    # ────────────── 位次模式 ──────────────

    def _generate_by_rank(self, data: list, user_rank: Optional[int], thresholds: dict, province: str, category: str,
                          fallback_score: int = 0, compare_years: Optional[list] = None,
                          rank_ratio_override: Optional[float] = None) -> dict:
        """位次模式：以等效分数差划分冲稳保，更贴近真实录取规律。

        核心思想：
        - 通过考生位次 ``user_rank`` 与院校历史最低位次 ``min_rank`` 的比较，
          判断院校是属于「冲」还是「稳」还是「保」
        - 通过等效分数 ``user_eq_score``（将考生位次折算为对应年份的预估分数）
          与院校等效分 ``school_eq_score`` 的差值，结合既有的 ``classify_tier``
          阈值体系，实现与分数模式一致的三段式分档

        判断流程：
          1. **预检查**：``has_rank_data = any(get_latest_rank(item) is not None for item in data)``
             确认数据集中是否真的存在有效位次信息（``min_section`` / ``ranks`` 字段）
          2. 若无位次数据，调用 ``_fallback_to_score_mode`` 回退到分数模式，
             并附带说明性错误提示
          3. 校验 ``user_rank`` 是否合法（>0），否则同样回退到分数模式
          4. 计算等效分：``user_eq_score = rank_to_score(province, category, safe_rank, target_year)``
             - 将考生位次折算为该省该科类该年份的预估分数
          5. 遍历每所院校，计算 ``score_diff = user_eq_score - school_eq_score``
             - score_diff > 0：考生分数高于院校预估分，倾向于「保」
             - score_diff < 0：考生分数低于院校预估分，倾向于「冲」
          6. 使用 ``classify_tier`` 根据 diff 的大小将院校划分为冲/稳/保
          7. 去重、排序、总限制截断，返回完整方案字典

        关键参数：
          - ``user_rank``: 考生位次。若为 None、0 或负数，视为无效数据，
            自动回退到分数模式
          - ``thresholds``: 自适应阈值字典，包含 ``rush``、``stable_range``、
            ``safe`` 三个关键键的阈值控制档位边界
          - ``fallback_score``: 回退使用的分数值，当位次模式不可用时，
            与 ``_generate_by_score`` 的 ``user_score`` 参数等价
          - ``compare_years``: 比较年份列表。若提供，``target_year`` 取其首元素；
            若不提供，使用常量 ``DEFAULT_YEAR = "2026"``

        返回结构：
          字典键包括 ``province``, ``category``, ``thresholds``, ``mode`` (= "位次模式")、
          ``inflation_adj``, ``compare_years``, ``rush``, ``stable``, ``safe``,
          ``total_available``。各档院校列表经去重、排序后按 ``PLAN_TOTAL_LIMIT`` 截断。

        边界与健壮性：
          - **无位次数据时**：不抛出异常，而是优雅回退到 ``_generate_by_score``
            ，确保主流程永不因缺失字段而崩溃
          - **无效位次值(user_rank ≤ 0)**：同理回退，附带清晰的错误提示
          - **单条院校缺少位次信息**：``_classify_rank_item`` 中会跳过该条目，
            不影响其他院校的判定
          - **等效分计算失败**：通过 ``or fallback_score`` 兜底，确保始终有
            一个分数基准参考 ``classify_tier`` 的判定
        """
        # 预检查：确认数据集中是否真的存在有效位次信息
        # 通过检查任意一条记录的 get_latest_rank() 是否不为 None 来判断
        has_rank_data = any(get_latest_rank(item) is not None for item in data)
        if not has_rank_data:
            # 数据集中无位次信息，回退到分数模式
            return self._fallback_to_score_mode(data, fallback_score, thresholds, province, category, compare_years, "数据集中无有效位次信息，自动回退到分数模式")

        # 确保 user_rank 为合法正整数；若无效（None、0、负数），回退到分数模式
        safe_rank = user_rank if (user_rank is not None and user_rank > 0) else None
        if safe_rank is None:
            return self._fallback_to_score_mode(data, fallback_score, thresholds, province, category, compare_years, "位次数据无效（需大于0），自动回退到分数模式")

        # v3.13.100 GEPA 基因接线：rank_ratio_override 缩放考生位次后再分档。
        # 系数 >1 使位次相对靠后（相对院校更"冲"），<1 更"保守"——
        # 与 evolution.evaluate_fitness 中 RANK_RATIO 基因的语义约定一致。
        # 此前该基因从未参与适应度计算，GEPA 进化退化为随机选择。
        if rank_ratio_override is not None:
            try:
                ratio = float(rank_ratio_override)
            except (TypeError, ValueError):
                ratio = 0.0
            if ratio > 0 and ratio != 1.0:
                safe_rank = max(1, int(round(safe_rank * ratio)))

        # 确定目标年份：优先使用 compare_years 的第一元素，否则使用常量 DEFAULT_YEAR
        target_year = str(compare_years[0]) if (compare_years and len(compare_years) > 0) else DEFAULT_YEAR

        # 将考生位次折算为等效分数：
        # 通过 rank_to_score(province, category, safe_rank, target_year)
        # 返回考生在目标年份的预估分数，作为后续判定的基准
        user_eq_score = self.rank_to_score(province, category, safe_rank, target_year) or fallback_score

        # 初始化三个档位的空列表：冲、稳、保
        tiers: dict[str, list] = {"冲": [], "稳": [], "保": []}

        # 遍历每条院校录取数据，计算其档位
        for item in data:
            # 调用 _classify_rank_item 进行单条院校的位次分类判定
            # 返回值为 (entry字典, tier_info信息字典或None)
            entry, tier_info = self._classify_rank_item(item, safe_rank, user_eq_score, data, thresholds, province, category, target_year)
            # 若既有有效的 entry 又有确定的 tier_info，则记录 tier 信息并加入对应列表
            if tier_info and entry:
                entry.update(tier_info)
                tiers[tier_info["tier"]].append(entry)

        # 按院校去重：仅做单档位内的同校去重（与分数模式语义一致，
        # 跨档位不去重，v3.13.100 修正注释口径）。
        self._dedup_tiers_by_school(tiers)
        # 对每个档位的院校列表按分数从高到低排序，便于前端展示
        self._sort_tiers(tiers)

        # 根据总计划限制 ``PLAN_TOTAL_LIMIT`` 对各档院校数量进行截断
        limited = self._apply_total_limit(tiers, PLAN_TOTAL_LIMIT)

        # 组装方案字典，结构与 _generate_by_score 完全一致。
        # v3.13.97 修复：位次分支此前直接 return 字面量字典，遗漏 line_diff / risks。
        # GUI（线差展示 gui.py:3055、风险提示 gui.py:3105）对两种模式均读取这两个键，
        # 位次模式下因缺键导致线差恒空、风险提示永不显示。此处补齐以对齐分数模式。
        plan: dict = {
            "province": province,
            "category": category,
            "thresholds": thresholds,
            "mode": "位次模式",
            # 通胀调整值：分数膨胀校正，用于前端展示
            "inflation_adj": thresholds["inflation_adj"],
            # 用于等效分对比的年份列表（若原入口未提供则回退默认）
            "compare_years": compare_years or [],
            # 各档院校列表（已去重、排序、按总限制截断）
            "rush": limited["冲"],
            "stable": limited["稳"],
            "safe": limited["保"],
            # 总可用院校数（原始数据条目数，未去重前的计数）
            "total_available": len(data),
        }
        # 线差基准用考生真实分数（fallback_score 即 generate_plan 传入的 typed_score），
        # 而非等效分——线差展示的是"考生分超出控制线多少"，与分档基准无关。
        plan["line_diff"] = self.compute_line_difference(province, fallback_score, category)
        # 风险检查与分数模式共用同一实现，保证冲/稳/保比例告警口径一致。
        plan["risks"] = self.check_plan_risks(plan)
        return plan

    def _fallback_to_score_mode(self, data, fallback_score, thresholds, province, category, compare_years, error_msg):
        """位次模式回退到分数模式，或返回错误。

        当位次模式无法进行（无位次数据或无效位次）时，
        使用分数模式生成方案，确保始终返回可用的方案结果。

        入参：
          - data: 录取数据列表
          - fallback_score: 回退分数值，对应 _generate_by_score 的 user_score
          - thresholds: 自适应阈值字典
          - province: 省份
          - category: 科类
          - compare_years: 比较年份列表
          - error_msg: 回退时的错误说明文字，用于前端展示

        返回：
          - 若 ``fallback_score`` 合法（>0），调用 ``_generate_by_score`` 生成完整方案
          - 否则返回包含错误信息的最小字典，各档列表为空
        """
        # 如果有有效的回退分数（>0），则使用分数模式生成方案
        if fallback_score and fallback_score > 0:
            return self._generate_by_score(data, fallback_score, thresholds, province, category, compare_years=compare_years)
        # 否则返回包含错误信息的最小字典，各档列表为空
        return {
            "error": error_msg,
            "province": province,
            "category": category,
            "thresholds": thresholds,
            "mode": "位次模式",
            "compare_years": compare_years or [],
            "rush": [],
            "stable": [],
            "safe": [],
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
            tier_info = classify_tier(score_diff, rush_th=rush_th, stable_range=stable_range, safe_upper=safe_upper)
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

    def _school_info(self, school_name: str) -> Optional[dict]:
        """按校名取院校库条目 —— **现名优先，其次曾用名**。

        全项目**唯一**的院校库条目获取入口。**不要**再直接
        ``self._school_name_map.get(name)``：那样会漏掉曾用名，
        而投档数据里的旧名（华北科技学院 / 湖州师范学院 …）恰恰只能靠别名命中，
        漏掉的表现是**静默取不到城市/985/建校年份/排名**（不报错、不告警）。

        对应地，`tests/test_robustness_v31361.py` 有静态守卫禁止裸用 `_school_name_map.get`。
        """
        if not isinstance(school_name, str):
            return None
        info = self._school_name_map.get(school_name)
        if info is not None:
            return info
        # 别名表是**可选增强**：轻型/桩引擎（只注入 ``_school_name_map`` 的测试替身、
        # 或未来某个不跑完整 ``__init__`` 的子类）可能没建它。
        # 此时必须**退化为「仅现名」**，绝不能让 AttributeError 冒泡——
        # 那会连带把整批院校静默跳过（v3.13.61 全量 pytest 实测踩到）。
        alias_map = getattr(self, "_school_alias_map", None)
        return alias_map.get(school_name) if isinstance(alias_map, dict) else None

    def _get_school_province(self, school_name: str) -> str:
        """通过院校名反查所属省份（用于偏好筛选）。"""
        info = self._school_info(school_name)
        return info.get("province", "") if info else ""

    def _school_has_flag(self, school_name: str, field: str) -> bool:
        """查院校库中某校是否带指定标识（``f985`` / ``f211`` / ``dual_class``）。

        必须回退到院校库：原始录取记录几乎不携带 985/211 标识
        （实测 `toudang_groups` 20.4 万条中 **0 条**带 `f985`），
        只看记录会让「仅看 985/211」的筛选**恒返回空**。
        """
        info = self._school_info(school_name)
        if not isinstance(info, dict):
            return False
        return _is_flag(info.get(field))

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
        """各档排序：偏好分优先；冲按分差降序（越接近越靠前），稳/保按质量评分优先。

        排序键一律用 get 兜底（缺失按 0 处理），避免个别脏数据缺字段导致
        KeyError 中断整个排序流程。
        """
        tiers["冲"].sort(key=lambda x: (-x.get("pref_score", 0), -x.get("diff", 0)))
        tiers["稳"].sort(key=lambda x: (-x.get("pref_score", 0), -x.get("quality_score", 0), x.get("diff", 0)))
        tiers["保"].sort(key=lambda x: (-x.get("pref_score", 0), -x.get("quality_score", 0), -x.get("diff", 0)))

    @staticmethod
    def _get_record_major_text(item: dict) -> str:
        """拼接记录中所有专业相关字段，用于关键词匹配。"""
        fields = ["group_name", "major", "major_name", "special", "subject_req", "group", "notes"]
        return " ".join(str(item.get(f, "")) for f in fields)

    def _search_major_in_admission_plans(self, province: str, category: str, keywords: list[str]) -> set:
        """在招生计划中搜索包含关键词的院校名集合。

        当招生计划中的院校名称不完整时，尝试从院校库中匹配完整名称。
        """
        matching_schools: set[str] = set()
        # v3.13.100 加固（F-19）：首层取值与第二层（isinstance(year_data, dict)）
        # 防护对称——admission_plans[province] 非 dict 时旧写法 .values() 直接
        # AttributeError 并穿透 generate_plan。
        prov_plans = self.admission_plans.get(province, {})
        if not isinstance(prov_plans, dict):
            return matching_schools
        for year_data in prov_plans.values():
            records = year_data.get(category, []) if isinstance(year_data, dict) else []
            for r in records:
                major_text = " ".join(str(r.get(f, "")) for f in ["major_name", "group_name", "notes"])
                if any(kw in major_text for kw in keywords):
                    school = r.get("school_name") or r.get("name", "")
                    if school:
                        full_name = self._resolve_school_name(school)
                        matching_schools.add(full_name)
        return matching_schools

    def _resolve_school_name(self, short_name: str) -> str:
        """将不完整的院校名称解析为完整名称，结果按短名缓存。

        招生计划常含数万条记录，若每条都遍历院校库做子串匹配，复杂度为 O(N×M)
        （记录数 × 院校数），会显著拖慢搜索。缓存后同一短名仅匹配一次。
        """
        if not short_name:
            return short_name

        cached = self._resolve_name_cache.get(short_name)
        if cached is not None:
            return cached

        resolved = self._match_school_name(short_name)
        self._resolve_name_cache[short_name] = resolved
        return resolved

    def _match_school_name(self, short_name: str) -> str:
        """在院校库中匹配完整名称：精确命中优先，否则取子串包含的唯一/最优候选。"""
        if short_name in self._school_name_map:
            return short_name
        # v3.13.61：曾用名精确命中（旧名 → 现名）。必须在子串匹配**之前**，
        # 否则「湖州师范学院」会走到子串分支并可能命中无关院校。
        # 与 _school_info 一致：轻型引擎/测试替身可能未建别名表，getattr 降级
        # 为「仅现名」，绝不让 AttributeError 冒泡打断整批院校解析。
        alias_map = getattr(self, "_school_alias_map", None)
        alias_hit = alias_map.get(short_name) if alias_map else None
        if alias_hit is not None and alias_hit.get("name"):
            return alias_hit["name"]

        candidates = [full_name for full_name in self._school_name_map if isinstance(full_name, str) and (short_name in full_name or full_name in short_name)]

        if not candidates:
            return short_name
        if len(candidates) == 1:
            return candidates[0]

        # 多候选时优先返回以短名自身开头的本部（如"哈尔滨工业大学"优先于"…(深圳)"）
        # 避免硬编码特定省份，保证全国院校解析一致
        if short_name not in ("大学", "学院", "职业"):
            for candidate in candidates:
                if candidate.startswith(short_name):
                    return candidate
        return candidates[0]

    def _build_entry(self, item: dict, *, min_score: int = 0, min_rank: int = 0, diff: int = 0) -> dict:
        """将原始录取记录构建为方案条目，并补充院校库中的元信息。"""
        school_name = item.get("name", item.get("school", "未知院校"))
        city = item.get("city_name", item.get("city", ""))
        nature = item.get("nature_name", item.get("nature", ""))
        f985 = _is_flag(item.get("f985"))
        f211 = _is_flag(item.get("f211"))

        # 用院校库补全缺失字段（v3.13.61：改用 _school_info，旧名也能命中）
        # v3.13.60：院校库 `city` 为规范全称（「哈尔滨市」），`city_name` 是历史别名；
        # 两键都读，避免历史上只读 `city` 时 city_name 有值却填不上。
        db_info = self._school_info(school_name)
        if db_info:
            if not city:
                city = db_info.get("city") or db_info.get("city_name") or ""
            if not nature:
                nature = db_info.get("nature", "")
            if db_info.get("f985") and not f985:
                f985 = True
            if db_info.get("f211") and not f211:
                f211 = True

        # v3.13.95 加固（E-3）：lowest_group 若为字符串/列表等非 dict 类型，
        # 旧写法 (item.get(...) or {}).get(...) 会抛 AttributeError。
        # 该调用点（_generate_by_score/_classify_rank_item 路径）无 try 包裹，
        # 单条脏记录会让整次 generate_plan 崩溃。
        _lg = item.get("lowest_group")
        school_code = item.get("code", "") or (_lg.get("code", "") if isinstance(_lg, dict) else "")

        pref_score = item.get("_pref_score", 0)

        entry: dict = {
            "school": school_name,
            "school_code": school_code,
            "city": city,
            "nature": nature,
            "f985": f985,
            "f211": f211,
            "batch": item.get("local_batch_name", item.get("batch", "")),
            "diff": diff,
            "quality_score": compute_quality_score(f985, f211, city),
            "pref_score": pref_score,
        }

        if min_score:
            entry["min_score"] = min_score
            _sc = item.get("scores", {})
            entry["scores"] = _sc if isinstance(_sc, dict) else {}
        if min_rank:
            entry["min_rank"] = min_rank
            _rk = item.get("ranks", {})
            entry["ranks"] = _rk if isinstance(_rk, dict) else {}

        for field, key in _ENTRY_FIELD_MAP:
            val = item.get(key)
            if val:
                entry[field] = val

        return entry

    def _get_admission_data(self, province: str, category: str, max_years: Optional[int] = None) -> list:
        """聚合录取数据：优先使用专业级数据(major_toudang)，回退到专业组级(toudang_groups)。

        同一(院校,专业组,专业)跨年份的scores/ranks会合并到同一条记录。
        结果按 (province, category, max_years) 缓存，避免重复聚合。

        Args:
            max_years: 只保留最近 N 年的数据（按年份倒序取）。None 表示使用
                实例属性 ``_admission_max_years``（默认 3 年），None 或 0 表示全量。
        """
        if max_years is None:
            max_years = self._admission_max_years
        cache_key = (province, category, max_years)
        # 第一次检查（无锁快路径，GIL 保证单次 dict 查找原子）
        if cache_key in self._admission_cache:
            return self._admission_cache[cache_key]
        # 缓存未命中，加锁后双重检查，防止多线程重复计算或缓存竞态
        with self._admission_cache_lock:
            if cache_key in self._admission_cache:
                return self._admission_cache[cache_key]
            try:
                seen_map: dict[tuple, dict] = {}
                self._merge_major_toudang(seen_map, province, category, max_years=max_years)
                self._merge_toudang_groups(seen_map, province, category, max_years=max_years)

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

    def set_admission_max_years(self, years: int) -> None:
        """设置录取数据聚合的最近年份上限，并清空已有缓存。

        Args:
            years: 最近 N 年。0 或负数表示全量所有年份。
        """
        try:
            self._admission_max_years = max(0, int(years))
        except (TypeError, ValueError):
            logger.warning("set_admission_max_years 入参无效: %r，保持原值 %d", years, self._admission_max_years)
            return
        self._admission_cache.clear()
        logger.info("录取数据聚合年份上限已设为 %d 年，缓存已清空", self._admission_max_years)

    def _merge_major_toudang(self, seen_map: dict, province: str, category: str, max_years: Optional[int] = None):
        """聚合专业级投档数据（major_toudang），同键合并scores/ranks。

        仅处理最近 max_years 年（按年份倒序），None/0 表示全量。
        """
        mt_root = self.builtin_data.get("major_toudang", {})
        mt_prov = mt_root.get(province, {}) if isinstance(mt_root, dict) else {}
        if not isinstance(mt_prov, dict):
            return
        mt_years = sorted(
            mt_prov.keys(),
            # v3.13.100 加固（F-7）：年份键可能是 int（orjson OPT_NON_STR_KEYS
            # 允许非字符串键写盘），y.isdigit() 对 int 抛 AttributeError 且被
            # 上层 except 吞掉后整省缓存为空。统一 str() 归一。
            key=lambda y: int(y) if str(y).isdigit() else 0,
            reverse=True,
        )
        if max_years:
            mt_years = mt_years[:max_years]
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
                key = (item.get("name", ""), item.get("group_code", ""), item.get("major_name", ""), item.get("major_code", ""))
                self._merge_item(seen_map, item, key)

    def _merge_toudang_groups(self, seen_map: dict, province: str, category: str, max_years: Optional[int] = None):
        """补充专业组级数据（toudang_groups中未被major_toudang覆盖的院校）。

        仅处理最近 max_years 年（按年份倒序），None/0 表示全量。
        """
        covered_names = {v.get("name", "") for v in seen_map.values()}
        prov_data = self.toudang_groups.get(province, {})
        years_sorted = sorted(
            prov_data.keys(),
            # v3.13.100 加固（F-7）：年份键 str() 归一，防护与 _merge_major_toudang 对称
            key=lambda y: int(y) if str(y).isdigit() else 0,
            reverse=True,
        )
        if max_years:
            years_sorted = years_sorted[:max_years]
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
                name = item.get("name", "")
                # 该校已由专业级数据覆盖 → 不再从组级补充（保持原有语义）
                if name and name in covered_names:
                    continue
                key = (name, item.get("group_code", "") or item.get("group_name", ""), item.get("batch", ""), "")
                if key in seen_map:
                    continue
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
        """追加用户导入数据。

        v3.13.100 加固（F-8）：手编 JSON 可能使列表混入字符串/None 元素，
        下游对记录逐条 .get 会 AttributeError 且被 _get_admission_data 吞掉
        → 整省数据被缓存为空。入库前过滤非 dict 元素。
        """
        prov_user = self.user_data.get("admission", {}).get(province, {})
        if isinstance(prov_user, dict) and category in prov_user:
            user_items = prov_user[category]
            if isinstance(user_items, list):
                results.extend(i for i in user_items if isinstance(i, dict))

    def _extend_sample_data(self, results: list, province: str, category: str):
        """追加样本数据（去重）。"""
        sample_adm = self.sample_data.get("admission") if isinstance(self.sample_data, dict) else None
        prov_sample = sample_adm.get(province) if isinstance(sample_adm, dict) else None
        if isinstance(prov_sample, dict) and category in prov_sample:
            sample_items = prov_sample[category]
            if isinstance(sample_items, list):
                # v3.13.95 修复（E-2）：导入数据可能含 "name": null，
                # r.get("name", "") 返回 None 使 None+"" 抛 TypeError——
                # 异常被 _get_admission_data 吞掉后该省全部科类被缓存为空数据，
                # 功能静默失效。改用 or 归一空值兜底。
                existing_names = {(r.get("name") or "") + (r.get("group_code") or "") for r in results}
                for s in sample_items:
                    if not isinstance(s, dict):
                        continue
                    key = (s.get("name") or "") + (s.get("group_code") or "")
                    if key not in existing_names:
                        results.append(s)
                        existing_names.add(key)

    @staticmethod
    def _extend_extra_json(results: list, province: str, category: str):
        """追加用户数据目录下的额外JSON文件数据。"""
        extra = load_extra_json_files(province, category, match_province_category)
        if extra:
            results.extend(extra)

    def _apply_preferences(self, data: list, prefs: dict, province: str = "", category: str = "") -> list:
        """按用户偏好过滤录取数据：地域/专业/院校类型。

        核心逻辑：用户勾选了偏好即为硬过滤，只保留匹配的院校；
        过滤后数量不足时才放宽，将不匹配的追加到末尾。
        """
        if not prefs or not data:
            return data

        # v3.13.95 加固（E-4）：preferences 各字段做类型归一。
        # 旧写法 prefs.get("cities", []) 的默认值仅在键缺失时生效：
        # 传入 {"cities": None} 会迭代 None 抛 TypeError 使 generate_plan 崩溃；
        # 传入字符串会被逐字拆开，造成单字误匹配的偏好过滤错误。
        def _as_str_list(value) -> list:
            """把 None / 字符串 / 可迭代 / 其他类型归一为干净的字符串列表。"""
            if value is None:
                return []
            if isinstance(value, str):
                return [value.strip()] if value.strip() else []
            if isinstance(value, (list, tuple, set)):
                return [v.strip() for v in value if isinstance(v, str) and v.strip()]
            return []

        cities = _as_str_list(prefs.get("cities"))
        exclude_cities = _as_str_list(prefs.get("exclude_cities"))
        majors = _as_str_list(prefs.get("majors"))
        school_types = prefs.get("school_types")
        if not isinstance(school_types, (list, tuple, set)):
            # 字符串单值视为单项列表；其余非法类型（None/数字等）归空
            school_types = [school_types] if isinstance(school_types, str) else []

        f985_required = "985" in school_types
        f211_required = "211" in school_types

        expanded_majors = self._expand_major_aliases(majors)
        plan_schools = self._find_plan_schools(expanded_majors, province, category)

        has_region_filter = bool(cities)
        has_major_filter = bool(majors)

        matched, unmatched = self._score_and_classify(
            data,
            cities,
            exclude_cities,
            f985_required,
            f211_required,
            has_region_filter,
            has_major_filter,
            expanded_majors,
            plan_schools,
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
        return self._search_major_in_admission_plans(province, category, list(expanded_majors))

    def _score_and_classify(self, data, cities, exclude_cities, f985_required, f211_required, has_region_filter, has_major_filter, expanded_majors, plan_schools):
        """对数据逐条评分并分类为matched/unmatched。

        v3.13.100 修复（F-3）：data 是 _admission_cache 的缓存引用（dedup
        只过滤不拷贝），旧写法直接 d["_pref_score"] = ... 会把偏好分写穿
        缓存条目——第二次不带 preferences 的查询会读到残留偏好分，
        冲稳保排序被上一次的偏好污染。改为浅拷贝后打分，缓存条目零写入。
        """
        matched = []
        unmatched = []
        for d in data:
            if not isinstance(d, dict):
                continue
            d = dict(d)  # 浅拷贝：隔离缓存条目，偏好分只写入本次查询的副本

            school_name = d.get("name", d.get("school", ""))
            if f985_required and not (_is_flag(d.get("f985")) or self._school_has_flag(school_name, "f985")):
                continue
            if f211_required and not (_is_flag(d.get("f211")) or self._school_has_flag(school_name, "f211")):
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
                major_matched, pref_score = self._score_major_preference(d, expanded_majors, plan_schools, pref_score)

            d["_pref_score"] = pref_score

            if region_matched and major_matched:
                matched.append(d)
            else:
                unmatched.append(d)

        return matched, unmatched

    def _score_major_preference(self, d: dict, expanded_majors: set, plan_schools: set, pref_score: int) -> tuple:
        """计算专业偏好匹配分数，返回(major_matched, pref_score)。"""
        school_name = d.get("name", d.get("school", ""))

        major_text = self._get_record_major_text(d)
        text_match = any(kw in major_text for kw in expanded_majors)

        plan_match = school_name in plan_schools

        school_info = self._school_info(school_name) or {}
        # `description`（院校简介）来自 gaokao.cn 详情源，1572 所有值，可用于专业词匹配。
        # 注：曾有读取院校库「开设专业」键的分支 —— 该键在 school_database 中
        # **0/3046 从未存在**（死读，恒为空串），v3.13.60 移除。
        school_desc = school_info.get("description", "")

        school_match = any(kw in school_desc for kw in expanded_majors)
        name_match = any(kw in school_name for kw in expanded_majors)

        alias_match = False
        if not (text_match or plan_match or school_match or name_match):
            for alias_kw in expanded_majors:
                if alias_kw in major_text:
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

    def search_schools(
        self,
        keyword: str = "",
        province: str = "",
        city: str = "",
        nature: str = "",
        level: str = "",
        f985: bool = False,
        f211: bool = False,
        dual_class: bool = False,
        kzy_tag: str = "",
        limit: int = SCHOOL_SEARCH_LIMIT,
        params: Optional[SearchParams] = None,
    ) -> list:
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

        # 非字符串筛选字段安全转字符串，避免 `in` 子串匹配时 TypeError
        keyword = keyword if isinstance(keyword, str) else ("" if keyword is None else str(keyword))
        city = city if isinstance(city, str) else ("" if city is None else str(city))
        # v3.13.95 加固（E-5）：province/nature/level 是索引键（dict.get 的 key），
        # 传 list/dict 等非哈希类型会抛 unhashable TypeError。防护需与 keyword 对称。
        province = province if isinstance(province, str) else ""
        nature = nature if isinstance(nature, str) else ""
        level = level if isinstance(level, str) else ""

        candidates = self._get_indexed_candidates(province, nature, level)

        results = []
        for s in candidates:
            # v3.13.100 加固（F-9）：s.get(k, default) 只防键缺失、不防值为 null；
            # null → None → `in None` / 迭代 None 抛 TypeError 使整批搜索失败。
            # 统一改 or 归一（与 _extend_sample_data 的 E-2 口径一致）。
            # v3.13.61：keyword 除现名外也匹配**曾用名**（旧名 → 现名）
            # （投档数据横跨多年用旧名，用户按旧名搜索必须也能搜到）
            if keyword and keyword not in (s.get("name") or "") and not any(keyword in a for a in parse_former_names(s)):
                continue
            if city:
                # v3.13.60：`city` 与 `city_name` 双读，任一包含即命中
                if city not in (s.get("city") or "") and city not in (s.get("city_name") or ""):
                    continue
            if f985 and not _is_flag(s.get("f985")):
                continue
            if f211 and not _is_flag(s.get("f211")):
                continue
            if dual_class and not _is_flag(s.get("dual_class")):
                continue
            if kzy_tag and kzy_tag not in (s.get("kzy_tags") or []):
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
        others = [{id(s) for s in lst} for lst in candidates_list[1:]]
        return [s for s in smallest if all(id(s) in oset for oset in others)]

    @property
    def school_name_map(self) -> dict[str, dict]:
        """院校**现名**→信息字典的只读映射。"""
        return self._school_name_map

    @property
    def school_alias_map(self) -> dict[str, dict]:
        """院校**曾用名**→信息字典的只读映射（v3.13.61）。

        用于按旧名展示/统计（如投档数据横跨多年、旧名占相当比例）。
        """
        return self._school_alias_map

    def get_school_info(self, name: str) -> Optional[dict]:
        """按院校名查询院校信息 —— 现名优先，其次曾用名。"""
        return self._school_info(name)

    def get_school_history(self, school_name: str, province: str, category: str = "") -> dict:
        """按院校名聚合指定省份的**历年投档最低分/位次**（院校对比面板用）。

        v3.13.60 新增。此前院校对比面板的「历年分数/位次对比」读的是
        ``school_database`` 里的 ``scores`` / ``ranks`` —— 这两个键在院校库中
        **0/3046 从未存在**，两段恒空。真实数据在录取区（``toudang_groups`` /
        ``major_toudang``，由 ``_get_admission_data`` 聚合），这里改读它。

        category 为空时遍历该省全部科类；同一年取**校最低投档分**及其对应位次
        （分与位次取自**同一条记录**，保证口径自洽）。

        Returns:
            {"scores": {年: 分}, "ranks": {年: 位次}, "categories": [科类]}
        """
        out: dict = {"scores": {}, "ranks": {}, "categories": []}
        if not school_name or not province:
            return out
        prov = normalize_province(province)
        if not prov:
            return out
        if category:
            cats = [category]
        else:
            cfg = self.provinces.get(prov, {}) if isinstance(self.provinces, dict) else {}
            cats = list(cfg.get("categories") or []) or ["物理类", "历史类"]

        for cat in cats:
            for rec in self._get_admission_data(prov, cat):
                if rec.get("name") != school_name:
                    continue
                if cat not in out["categories"]:
                    out["categories"].append(cat)
                scores = rec.get("scores") or {}
                ranks = rec.get("ranks") or {}
                for y, sc in scores.items():
                    try:
                        sc_i = int(sc)
                    except (TypeError, ValueError):
                        continue
                    if sc_i <= 0:
                        continue
                    cur = out["scores"].get(y)
                    if cur is None or sc_i < cur:
                        out["scores"][y] = sc_i
                        out["ranks"][y] = ranks.get(y)
        return out

    def get_school_stats(self) -> dict:
        """统计院校数据库总数及各标签数量。"""
        all_schools = self.school_database.get(SCHOOL_DB_KEY, [])
        f985 = f211 = dual = has_kzy_code = has_kzy_rank = 0
        has_gaokao_id = 0
        has_founded_year = has_city = has_kzy_tags = has_rank = 0
        has_former_names = military_count = 0
        provinces = set()
        kzy_tag_counts = {}
        status_counts = {}
        for s in all_schools:
            if _is_flag(s.get("f985")):
                f985 += 1
            if _is_flag(s.get("f211")):
                f211 += 1
            if _is_flag(s.get("dual_class")):
                dual += 1
            if s.get("kzy_code"):
                has_kzy_code += 1
            if s.get("kzy_rank"):
                has_kzy_rank += 1
            # v3.13.60 新增：详情类字段覆盖（供数据管理面板如实报数）
            if s.get("founded_year"):
                has_founded_year += 1
            if s.get("city"):
                has_city += 1
            if s.get("kzy_tags"):
                has_kzy_tags += 1
            # v3.13.61：排名口径扩到**五套体系**（软科/校友会/QS/USNews/教育在线）。
            # 旧口径只看软科+校友会 → 高职院校几乎全无排名；加入 ``rank_eol`` 后
            # 高职/职业本科也能报出排名，覆盖率由 45.9% 提升到 ~93%。
            #
            # ⚠️ 必须走 ``primary_rank``（内部 ``_pos_int``），**不可**用真值判断：
            #    软科/校友会/QS/USNews 对「无排名」存的是**字符串 ``"0"``**，
            #    而 ``"0"`` 在 Python 里为真 → 真值判断会把 80 所无排名院校
            #    算成有排名（v3.13.61 实测虚高：2928 vs 真实 2848）。
            #    与 `city_key` 那类「读永远为假的值」同族，方向相反。
            if primary_rank(s)[1]:
                has_rank += 1
            if parse_former_names(s):
                has_former_names += 1
            if s.get("school_category"):
                military_count += 1
            # 院校库主键 gaokao_school_id（v3.13.55 已校正回填）：无此字段者无法按校查询
            if s.get("gaokao_school_id"):
                has_gaokao_id += 1
            if s.get("province"):
                provinces.add(s["province"])
            # v3.13.58：状态分级（已停办/已更名/无数据/活校·待拆分）
            st = s.get("school_status")
            if st:
                status_counts[st] = status_counts.get(st, 0) + 1
            # v3.13.100 加固（F-9 同族）：kzy_tags 为显式 null 时迭代 None 抛 TypeError
            for t in (s.get("kzy_tags") or []):
                kzy_tag_counts[t] = kzy_tag_counts.get(t, 0) + 1
        return {
            "total": len(all_schools),
            "f985": f985,
            "f211": f211,
            "dual_class": dual,
            "provinces": len(provinces),
            "has_kzy_code": has_kzy_code,
            "has_kzy_rank": has_kzy_rank,
            "has_kzy_tags": has_kzy_tags,
            "has_founded_year": has_founded_year,
            "has_city": has_city,
            "has_rank": has_rank,
            "has_former_names": has_former_names,
            "school_category_count": military_count,
            "has_gaokao_id": has_gaokao_id,
            "no_gaokao_id": len(all_schools) - has_gaokao_id,
            "status_counts": status_counts,
            # 「非正常」计数：只算四型异常（已停办/已更名/无数据/活校·待拆分），
            # **不含** SCHOOL_STATUS_NO_SOURCE_ID（活跃·源无ID —— 那是活校，
            # 拿它当「异常」会把源侧收录不全的锅算到院校头上）。
            "abnormal_count": sum(v for k, v in status_counts.items() if k in SCHOOL_STATUS_LABELS),
            "kzy_tag_counts": kzy_tag_counts,
        }

    # ────────────── 选科查询 ──────────────

    def query_subject_major(self, subjects: list) -> dict:
        """查询选科组合对应的专业覆盖率与可报/受限专业。

        v3.13.74 边界加固：入参非列表/元组（None / 数字 / 单个字符串以外的对象）
        时返回「未选择科目」错误，而不是让 ``permutations(int)`` 抛
        ``TypeError: 'int' object is not iterable``。字符串也算非法：它会被
        逐字拆成单字锰amięci rozpo，导致查出一个假的选科组合。
        """
        if isinstance(subjects, str):
            subjects = [subjects]
        if not isinstance(subjects, (list, tuple)):
            return {"subjects": [], "error": "选科参数格式不正确（需为科目列表）"}
        subjects = [s for s in subjects if isinstance(s, str)]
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
        mt_root = self.builtin_data.get("major_toudang", {})
        mt_data = mt_root.get(province, {}) if isinstance(mt_root, dict) else {}
        if not isinstance(mt_data, dict):
            return {}

        major_info = {}
        for year in mt_data:
            year_data = mt_data.get(year)
            if not isinstance(year_data, dict):
                continue
            for cat in year_data:
                items = year_data.get(cat)
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    if major_name in (item.get("major_name") or "") or (item.get("major_name") or "") in major_name:
                        school_name = item.get("name", "")
                        if school_name not in major_info:
                            major_info[school_name] = {"years": {}, "categories": set()}
                        # v3.13.100 加固（F-10 同源）：文理兼招专业在物理/历史
                        # 各有一条记录，直接按年覆盖会让后遍历科类抹掉先前的，
                        # 与 categories 集合口径不一致。多科类时并列保留首条并
                        # 标记另一科类，避免静默覆盖。
                        year_slot = major_info[school_name]["years"]
                        rec = {"min": item.get("min", 0), "min_section": item.get("min_section", 0), "category": cat}
                        if year in year_slot and year_slot[year].get("category") != cat:
                            rec["also_category"] = year_slot[year].get("category")
                        year_slot[year] = rec
                        major_info[school_name]["categories"].add(cat)
        return major_info

    def query_major_catalog(self, level: str = "本科", category: str = "", keyword: str = "") -> list:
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
                    results.append(
                        {
                            "name": major.get("name", ""),
                            "code": major.get("code", ""),
                            "category": cat.get("category_name", ""),
                            "category_code": cat.get("category_code", ""),
                            "class_name": cls.get("class_name", ""),
                            "class_code": cls.get("class_code", ""),
                            "level": level,
                        }
                    )
        return results

    # ────────────── 数据导入 ──────────────

    def import_data(self, file_path: str) -> dict:
        """导入外部 JSON 数据：支持 list 与 dict 两种格式，安全合并不覆盖。"""
        if not file_path:
            return {"success": False, "count": 0, "message": "文件路径为空"}
        try:
            with open(file_path, "r", encoding="utf-8-sig") as f:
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
                    self.user_data.setdefault("admission", {}).setdefault(province, {}).setdefault(category, []).append(item)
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
                # v3.13.100 修复（F-15）：旧写法按顶层 value 计数——嵌套 dict
                # 结构（如 {"admission": {...}}）只计 1，提示"成功导入 1 条"
                # 严重失真。dict 值按"省份→科类→记录列表"的用户数据结构递归
                # 统计（count_user_records 期望 admission 内层结构），list 直接
                # 计长度，其余标量计 1。
                count = sum(
                    count_user_records(v) if isinstance(v, dict)
                    else (len(v) if isinstance(v, list) else 1)
                    for v in data.values()
                )
            else:
                return {"success": False, "count": 0, "message": "数据格式不支持（需为 list 或 dict）"}

            if count > 0:
                save_user_data(self.user_data)
                # v3.13.100 修复（F-4）：导入数据落盘后必须清录取数据缓存。
                # set_admission_max_years / reload_data / __init__ 三条路径
                # 都会清缓存，唯独导入路径遗漏——缓存命中后聚合被短路，
                # 导入的数据静默不生效（直到重启）。补齐第四条失效路径。
                self._admission_cache.clear()
                logger.info("导入 %s 条数据，录取数据缓存已清空", count)
            return {"success": True, "count": count, "message": f"成功导入 {count} 条数据"}
        except Exception as e:
            logger.exception("导入数据失败（数据处理）")
            return {"success": False, "count": 0, "message": f"导入失败: {e}"}

    def _extract_manual_fields(self, params, province, year, category, school_name, major_name, min_score, min_section, batch) -> dict:
        """从 params（可选 dataclass）与位置参数合并出最终字段字典。

        params 中的非空字段会覆盖位置参数；min_score/min_section 允许 0，
        因此用 `is not None` 判定是否使用 params 值。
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
        return {
            "province": province,
            "year": year,
            "category": category,
            "school_name": school_name,
            "major_name": major_name,
            "min_score": min_score,
            "min_section": min_section,
            "batch": batch,
        }

    def _validate_manual_fields(self, fields) -> tuple[bool, str]:
        """校验手动录入字段，返回 (是否通过, 消息)。

        依次校验：院校名、专业名、年份、科类非空；分数须为 0-750 的整数；
        位次须为非负整数。通过校验后将 min_score/min_section 就地转为 int
        写回字段字典。
        """
        # 用 .get 取值：字段缺失时返回“不能为空/格式错误”而非抛 KeyError
        school_name = fields.get("school_name") or ""
        if not str(school_name).strip():
            return False, "院校名称不能为空"
        major_name = fields.get("major_name") or ""
        if not str(major_name).strip():
            return False, "专业名称不能为空"
        year = fields.get("year") or ""
        if not str(year).strip():
            return False, "年份不能为空"
        category = fields.get("category") or ""
        if not str(category).strip():
            return False, "科类不能为空"
        try:
            min_score = int(fields.get("min_score"))
            if not (0 <= min_score <= 750):
                return False, f"分数 {min_score} 不在有效范围(0-750)"
        except (KeyError, ValueError, TypeError):
            return False, "分数格式错误，须为整数"
        try:
            min_section = int(fields.get("min_section"))
            if min_section < 0:
                return False, "位次不能为负数"
        except (KeyError, ValueError, TypeError):
            return False, "位次格式错误，须为整数"
        fields["min_score"] = min_score
        fields["min_section"] = min_section
        return True, ""

    def add_manual_toudang_record(
        self,
        province: str = DEFAULT_PROVINCE,
        year: str = "",
        category: str = "",
        school_name: str = "",
        major_name: str = "",
        min_score: int = 0,
        min_section: int = 0,
        batch: str = "本科批",
        params: Optional[ManualRecordParams] = None,
    ) -> dict:
        """手动添加一条院校专业录取记录到 builtin_data.json。

        支持两种调用方式：
          - 位置参数（向后兼容）
          - dataclass入参: add_manual_toudang_record(params=ManualRecordParams(...))
        """
        fields = self._extract_manual_fields(params, province, year, category, school_name, major_name, min_score, min_section, batch)
        ok, message = self._validate_manual_fields(fields)
        if not ok:
            return {"success": False, "message": message}
        try:
            user_data_file = USER_DATA_DIR / "builtin_data.json"
            data_path = user_data_file if user_data_file.exists() else DATA_FILE

            # 优先 orjson 快速解析大文件；utf-8-sig / BOM 兼容手编 JSON
            try:
                import orjson

                with open(data_path, "rb") as f:
                    raw = f.read()
                if raw.startswith(b"\xef\xbb\xbf"):
                    raw = raw[3:]
                data = orjson.loads(raw)
            except ImportError:
                with open(data_path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)

            province = fields["province"]
            year = fields["year"]
            category = fields["category"]
            mt = data.setdefault("major_toudang", {}).setdefault(province, {})
            year_data = mt.setdefault(str(year), {})
            cat_list = year_data.setdefault(category, [])

            new_record = {
                "name": fields["school_name"],
                "major_name": fields["major_name"],
                "min": fields["min_score"],
                "min_section": fields["min_section"],
                "batch": fields["batch"],
                "year": str(year),
                "category": category,
                "source": "manual",
            }

            cat_list.append(new_record)

            save_builtin_data(data)

            self.reload_data()

            logger.info("手动添加录取记录: %s %s %s %s", fields["school_name"], fields["major_name"], year, category)
            return {"success": True, "message": f"已添加 {fields['school_name']} - {fields['major_name']} ({year}年{category})"}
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
                            results.append(
                                {
                                    "year": year,
                                    "category": category,
                                    "name": item.get("name", ""),
                                    "major_name": item.get("major_name", ""),
                                    "min": item.get("min"),
                                    "min_section": item.get("min_section"),
                                    "batch": item.get("batch", ""),
                                }
                            )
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

        v3.13.74 边界加固：``text`` 非字符串（None / 数字）时按"无违规"处理，
        不再抛 ``TypeError: argument of type 'NoneType' is not iterable`` ——
        这是一个**自检**函数，自身崩溃会让整个生成流程失去合规兜底。
        """
        text = text if isinstance(text, str) else ""
        hits = []
        for word in PROMISE_BLACKLIST:
            if word and word in text:
                hits.append(word)
        return {
            "passed": len(hits) == 0,
            "hits": hits,
            "suggestion": ("未发现承诺性违规词汇" if not hits else f'检测到 {len(hits)} 个承诺性词汇：{", ".join(hits)}；建议改为"AI 辅助生成 + 综合判断"口径'),
        }

    # ────────────── k 值位次比冲稳保算法（v1.24 新增，作为 IQR 补充方法）──────────────

    def classify_by_k_ratio(self, user_rank: int, school_rank: int, loss_tolerance: str = "适中") -> dict:
        """用 k = R_school / R_user 判定冲稳保档位。

        user_rank: 考生一分一段位次（数字越小越靠前）
        school_rank: 目标专业组/专业近年录取位次（建议取近 3 年加权中位）
        loss_tolerance: '保守' | '适中' | '激进'，调节冲档下界

        返回：{"tier": "chong/wen/bao/too_chong", "k": float, "desc": str, "uncertainty_note": str}

        v3.13.74 边界加固：位次入参可能是 None / 字符串 / 浮点 NaN（GUI 未填、
        数据缺失时的常见形态）。原实现 ``user_rank <= 0`` 直接拿 None 比较会抛
        ``TypeError: '<=' not supported between 'NoneType' and 'int'``，
        该异常会穿透到方案生成主链路 —— 统一走 ``_as_finite_number`` 判数值。
        ``loss_tolerance`` 非字符串时回退到默认档（它用作 dict 的键，不可哈希会炸）。
        """
        u_rank = _as_finite_number(user_rank)
        s_rank = _as_finite_number(school_rank)
        if u_rank is None or s_rank is None or u_rank <= 0 or s_rank <= 0:
            return {"tier": "invalid", "k": 0.0, "desc": "位次无效", "uncertainty_note": ""}

        if not isinstance(loss_tolerance, str):
            loss_tolerance = "适中"

        k = safe_div(s_rank, u_rank, default=0.0)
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
        uncertainty = "基于近 2-3 年数据的参考判断，非录取保证。大小年波动、招生计划变动、位次不等于分数比对、专业组位次与院校位次的区别均会影响实际结果。"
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

        v3.13.74 边界加固：非字符串入参按空文本处理（同 compliance_check）。
        """
        text = text if isinstance(text, str) else ""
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


# ────────────── 模块级辅助函数（纯函数，便于单测）──────────────
# 注：_coerce_int 已移至 utils.py，统一复用


def _is_private(record: dict) -> bool:
    """判断记录是否为民办院校（兼容 nature_name / nature 两种字段名）。

    支持 "民办"/"私立"/"独立学院" 多种民办标识，适配不同数据源的命名习惯。
    """
    if not isinstance(record, dict):
        return False
    nature = str(record.get("nature_name") or record.get("nature") or "").strip()
    return nature in ("民办", "私立", "独立学院") or "民办" in nature


def _merge_range_params(params: Optional[ScoreRangeParams], province, score, category, upper_offset, lower_offset, include_private, preferences):
    """合并 ScoreRangeParams 与位置参数：dataclass 中的非空字段优先。

    若 params 提供了 validate() 方法则自动调用，确保字段已清理和合法。

    v3.13.100 修复（F-2）：validate() 会把空 category 就地填成默认值"物理类"，
    若合并判断直接看 validate 后的值，"params 未指定科类"这个信息已丢失，
    位置参数（如"历史类"）永远无法回退生效。故在 validate 之前快照原始值，
    以原始值判断"是否由调用方显式指定"。
    """
    if params is None:
        return (province, score, category, upper_offset, lower_offset, include_private, preferences)
    # 快照 validate 前的原始科类：空值才允许回退到位置参数
    raw_category = params.category
    # 主动触发清理和规范化，后续逻辑可直接依赖字段有效性
    try:
        params.validate()
    except Exception:  # noqa: BLE001  -  validate 中任何意外不应影响入口
        logger.warning("ScoreRangeParams.validate() 异常，将继续使用原始字段", exc_info=True)
    return (
        params.province or province,
        params.score if params.score is not None else score,
        raw_category or category,
        params.upper_offset if params.upper_offset is not None else upper_offset,
        params.lower_offset if params.lower_offset is not None else lower_offset,
        params.include_private if params.include_private is not None else include_private,
        params.preferences if params.preferences is not None else preferences,
    )


def _merge_plan_params(params: Optional[PlanParams], province, score, category, rank, include_private, preferences, compare_years):
    """合并 PlanParams 与位置参数：dataclass 中的非空字段优先。

    若 params 提供了 validate() 方法则自动调用，确保字段已清理和合法。

    v3.13.100 修复（F-2）：与 _merge_range_params 同理——validate() 会把
    空 category 就地填成"物理类"，合并判断必须用 validate 前的原始值，
    否则历史类考生传入未填科类的 params 会被静默按物理类查询。
    """
    if params is None:
        return (province, score, category, rank, include_private, preferences, compare_years)
    # 快照 validate 前的原始科类：空值才允许回退到位置参数
    raw_category = params.category
    try:
        params.validate()
    except Exception:  # noqa: BLE001
        logger.warning("PlanParams.validate() 异常，将继续使用原始字段", exc_info=True)
    # dataclass 中的非空字段优先；字符串字段空值("")视为未指定，回退到位置参数；
    # 数字字段用 is not None 判断，避免 score=0 被误判为未指定。
    return (
        params.province if params.province else province,
        params.score if params.score is not None else score,
        raw_category if raw_category else category,
        params.rank if params.rank is not None else rank,
        params.include_private if params.include_private is not None else include_private,
        params.preferences if params.preferences is not None else preferences,
        params.compare_years if params.compare_years is not None else compare_years,
    )




# CJK 字符范围缓存，避免每次调用重新构造区间常量
_CJK_RANGES = (
    (0x4E00, 0x9FFF),  # CJK Unified Ideographs
    (0x3400, 0x4DBF),  # CJK Unified Ideographs Extension A
    (0xF900, 0xFAFF),  # CJK Compatibility Ideographs
    (0x20000, 0x2A6DF),  # CJK Extension B（少量院校含生僻字）
)


def _in_cjk_ranges(cp: int) -> bool:
    """判断码位是否属于任一 CJK 汉字区间（早停短路）。"""
    for lo, hi in _CJK_RANGES:
        if lo <= cp <= hi:
            return True
    return False


def _is_valid_school_name(name: str) -> bool:
    """检查院校名是否有效：至少包含 2 个 CJK 汉字，无控制字符/私用区字符。

    先扫描整串检查非法字符并累计 CJK 计数，末尾统一判断；
    不再做 CJK 早停，避免「前面合法、末尾含控制字符」被误判通过。
    """
    if not name or not isinstance(name, str) or len(name) < 2:
        return False
    cjk_count = 0
    for c in name:
        co = ord(c)
        # TAB(9)/LF(10)/CR(13) 以外的 ASCII 控制字符
        if co < 32 and c not in "\t\n\r":
            return False
        # Unicode 私用区 (BMP)
        if 0xE000 <= co <= 0xF8FF:
            return False
        if _in_cjk_ranges(co):
            cjk_count += 1
    return cjk_count >= 2


def _is_flag(value) -> bool:
    """将 985/211 标识字段转为布尔值：1/True/'1'/'是' 为 True，其余为 False。

    委托 :func:`gaokao_app.utils.is_flag`，确保全项目只有一处判定口径。
    注意 ``'2'``（权威源的「否」）必须为 False —— 裸 truthy 判断会把它当成 True。
    """
    return is_flag(value)
