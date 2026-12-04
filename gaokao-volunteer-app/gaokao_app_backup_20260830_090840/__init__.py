from __future__ import annotations

from .config import (__version__, __app_name__, NEIGHBOR_PROVINCES,
                     ZXF_RECOMMEND, ZXF_AVOID, ZXF_INDUSTRY_GAP, ZXF_DECISION_MATRIX,
                     ADMISSION_POLICIES, VOLUNTEER_POLICIES, UNIVERSITY_ANALYSIS, EXAM_PREP_TIPS,
                     PROVINCE_EXAM_AUTHORITY, LEGAL_DISCLAIMERS, PROMISE_BLACKLIST,
                     CHONG_WEN_BAO_K_PARAMS, GROUP_CLEANNESS_RULES, FIVE_STAGE_WORKFLOW,
                     THREE_PIERCING_ANALYSIS, DATA_SOURCE_STANDARDS,
                     SOURCE_TRUST_LEVELS, CROSS_VERIFICATION_RULES, WARM_TONE_GUIDELINES,
                     CONSULTATION_TEMPLATES, ZHANGXUEFENG_QUOTES, ZHANGXUEFENG_STYLE_DNA,
                     render_disclaimer, get_province_full_name)
from .data_loader import load_builtin_data, load_user_data
from .engine import GaokaoEngine
from .gui import GaokaoApp
from .utils import (
    classify_tier, normalize_province, fuzzy_get, fuzzy_match_key,
    get_latest_score, get_latest_rank, dedup_admission, compute_quality_score,
    build_school_tags, build_school_tag_symbol,
    format_subject_result, format_tier, count_user_records, count_plan_records,
)
from .exporter import export_plan_to_docx
from .models import SearchParams, PlanParams, ScoreRangeParams, ManualRecordParams
from .models import GaokaoError, ValidationError, DataNotFoundError
