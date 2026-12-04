"""高考志愿填报助手 - 包公共接口。

本模块仅做 re-export，集中声明对外暴露的符号，便于调用方
`from gaokao_app import GaokaoEngine`。
"""
from __future__ import annotations

from .config import (
    ADMISSION_POLICIES,
    CHONG_WEN_BAO_K_PARAMS,
    CONSULTATION_TEMPLATES,
    CROSS_VERIFICATION_RULES,
    DATA_SOURCE_STANDARDS,
    EXAM_PREP_TIPS,
    FIVE_STAGE_WORKFLOW,
    GROUP_CLEANNESS_RULES,
    LEGAL_DISCLAIMERS,
    NEIGHBOR_PROVINCES,
    PROMISE_BLACKLIST,
    PROVINCE_EXAM_AUTHORITY,
    SOURCE_TRUST_LEVELS,
    THREE_PIERCING_ANALYSIS,
    UNIVERSITY_ANALYSIS,
    VOLUNTEER_POLICIES,
    WARM_TONE_GUIDELINES,
    ZHANGXUEFENG_QUOTES,
    ZHANGXUEFENG_STYLE_DNA,
    ZXF_AVOID,
    ZXF_DECISION_MATRIX,
    ZXF_INDUSTRY_GAP,
    ZXF_RECOMMEND,
    __app_name__,
    __version__,
    get_province_full_name,
    render_disclaimer,
)
from .data_loader import load_builtin_data, load_user_data
from .engine import GaokaoEngine

# GUI 模块依赖 customtkinter（非标准库），若缺失不应导致整个 gaokao_app 包不可加载。
# 数据层与引擎层可独立于 GUI 使用；GUI 依赖方请自行确保 customtkinter 已安装。
try:
    from .gui import GaokaoApp
except ImportError:  # customtkinter 未安装或 GUI 依赖缺失
    GaokaoApp = None  # type: ignore[misc]

from .exporter import export_plan_to_docx
from .models import (
    DataNotFoundError,
    DataSourceError,
    ExportError,
    GaokaoError,
    ManualRecordParams,
    PlanParams,
    ScoreRangeParams,
    SearchParams,
    ValidationError,
)
from .utils import (
    ALL_SCHOOL_STATUSES,
    RANK_SYSTEMS,
    SCHOOL_CATEGORY_MILITARY,
    SCHOOL_STATUS_LABELS,
    SCHOOL_STATUS_NO_SOURCE_ID,
    build_honor_tags,
    build_school_facts,
    build_school_tag_symbol,
    build_school_tags,
    city_key,
    classify_tier,
    compute_quality_score,
    count_plan_records,
    count_user_records,
    dedup_admission,
    format_diff,
    format_subject_result,
    format_tier,
    fuzzy_get,
    fuzzy_match_key,
    get_latest_rank,
    get_latest_score,
    is_flag,
    normalize_province,
    parse_former_names,
    primary_rank,
)

__all__ = [
    # 版本与应用名
    "__version__", "__app_name__",
    # 引擎与界面
    "GaokaoEngine", "GaokaoApp",
    # 数据加载
    "load_builtin_data", "load_user_data",
    # 参数模型
    "SearchParams", "PlanParams", "ScoreRangeParams", "ManualRecordParams",
    # 异常
    "GaokaoError", "ValidationError", "DataNotFoundError",
    "DataSourceError", "ExportError",
    # 工具函数
    "classify_tier", "normalize_province", "fuzzy_get", "fuzzy_match_key",
    "get_latest_score", "get_latest_rank", "dedup_admission", "compute_quality_score",
    "build_school_tags", "build_school_tag_symbol", "build_school_facts", "build_honor_tags",
    "city_key", "is_flag", "parse_former_names", "SCHOOL_STATUS_LABELS",
    "SCHOOL_CATEGORY_MILITARY", "RANK_SYSTEMS", "primary_rank",
    "SCHOOL_STATUS_NO_SOURCE_ID", "ALL_SCHOOL_STATUSES",
    "format_subject_result", "format_tier", "format_diff", "count_user_records", "count_plan_records",
    # 导出
    "export_plan_to_docx",
    # 配置常量
    "NEIGHBOR_PROVINCES", "ZXF_RECOMMEND", "ZXF_AVOID", "ZXF_INDUSTRY_GAP",
    "ZXF_DECISION_MATRIX", "ADMISSION_POLICIES", "VOLUNTEER_POLICIES",
    "UNIVERSITY_ANALYSIS", "EXAM_PREP_TIPS", "PROVINCE_EXAM_AUTHORITY",
    "LEGAL_DISCLAIMERS", "PROMISE_BLACKLIST", "CHONG_WEN_BAO_K_PARAMS",
    "GROUP_CLEANNESS_RULES", "FIVE_STAGE_WORKFLOW", "THREE_PIERCING_ANALYSIS",
    "DATA_SOURCE_STANDARDS", "SOURCE_TRUST_LEVELS", "CROSS_VERIFICATION_RULES",
    "WARM_TONE_GUIDELINES", "CONSULTATION_TEMPLATES", "ZHANGXUEFENG_QUOTES",
    "ZHANGXUEFENG_STYLE_DNA", "render_disclaimer", "get_province_full_name",
]
