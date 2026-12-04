"""
高考志愿填报助手 - 分数与位次配置
"""

from __future__ import annotations

__all__ = [
    "SCORE_MIN",
    "SCORE_MAX",
    "SCORE_HIGH_WARN",
    "SCORE_LOW_WARN",
    "RANK_HIGH_WARN",
    "RANK_LOW_WARN",
    "RANK_MAX",
    "RANK_RATIO_LOOSE_MIN",
    "RANK_RATIO_LOOSE_MAX",
    "RANK_RATIO_LOOSE_DATA_THRESHOLD",
    "RANK_RATIO_TIER_RUSH_HARD",
    "RANK_RATIO_TIER_RUSH_MID",
    "RANK_RATIO_TIER_RUSH_SOFT",
    "RANK_RATIO_TIER_STABLE_MID",
    "RANK_RATIO_TIER_STABLE_SOFT",
    "RANK_RATIO_TIER_SAFE_MID",
    "RANK_RATIO_TIER_SAFE_SOFT",
    "DEFAULT_RATIO",
    "RATIO_OPTIONS",
    "SUBJECT_LIST",
    "SUBJECT_ABBREV",
    "DEFAULT_CATEGORIES",
    "DEFAULT_312_HISTORY",
    "DEFAULT_312_PHYSICS",
    "DEFAULT_33_SUBJECTS",
    "SCHOOL_SEARCH_LIMIT",
    "SCHOOL_SEARCH_DISPLAY_LIMIT",
    "PLAN_TIER_LIMIT_SCORE",
    "PLAN_TIER_LIMIT_RANK",
    "PLAN_TOTAL_LIMIT",
    "SAFE_UPPER_OFFSET",
    "QUALITY_985",
    "QUALITY_211",
    "QUALITY_LOCAL_CITY",
    "PREF_REGION_WEIGHT",
    "PREF_MAJOR_WEIGHT",
    "PREF_MAJOR_ALIAS_WEIGHT",
    "REGION_CITY_GROUPS",
    "RANK_RUSH_RATIO",
    "RANK_STABLE_RATIO",
    "SCHOOL_DB_KEY",
    "RANK_RATIO_MIN",
    "RANK_RATIO_MAX",
    "RUSH_MAX_COUNT",
    "STABLE_MIN_COUNT",
    "SAFE_MIN_COUNT",
    "SAFE_MIN_RATIO",
    "DATA_SPARSE_THRESHOLD",
    "DEFAULT_SCORE_THRESHOLDS",
]

SCORE_MIN = 0
SCORE_MAX = 750

SCORE_HIGH_WARN = 650
SCORE_LOW_WARN = 300
RANK_HIGH_WARN = 10000
RANK_LOW_WARN = 50000
RANK_MAX = 300000

RANK_RATIO_LOOSE_MIN = 0.05
RANK_RATIO_LOOSE_MAX = 5.0
RANK_RATIO_LOOSE_DATA_THRESHOLD = 100

RANK_RATIO_TIER_RUSH_HARD = 0.70
RANK_RATIO_TIER_RUSH_MID = 0.85
RANK_RATIO_TIER_RUSH_SOFT = 0.95
RANK_RATIO_TIER_STABLE_MID = 1.05
RANK_RATIO_TIER_STABLE_SOFT = 1.20
RANK_RATIO_TIER_SAFE_MID = 1.50
RANK_RATIO_TIER_SAFE_SOFT = 2.50

DEFAULT_RATIO = "3:4:3"
RATIO_OPTIONS = ["3:4:3", "4:3:3", "2:5:3", "3:5:2"]

SUBJECT_LIST = ["物理", "化学", "生物", "历史", "地理", "政治"]

SUBJECT_ABBREV = {
    "物理": "物",
    "化学": "化",
    "生物": "生",
    "历史": "史",
    "地理": "地",
    "政治": "政",
}

DEFAULT_CATEGORIES = ["物理类", "历史类", "艺术类", "体育类", "理科", "文科", "综合"]

DEFAULT_312_HISTORY = ["历史", "政治", "地理"]
DEFAULT_312_PHYSICS = ["物理", "化学", "生物"]
DEFAULT_33_SUBJECTS = ["物理", "化学", "生物"]

SCHOOL_SEARCH_LIMIT = 50
SCHOOL_SEARCH_DISPLAY_LIMIT = 100

PLAN_TIER_LIMIT_SCORE = 50
PLAN_TIER_LIMIT_RANK = 40
PLAN_TOTAL_LIMIT = 40

SAFE_UPPER_OFFSET = 15

QUALITY_985 = 100
QUALITY_211 = 50
QUALITY_LOCAL_CITY = 10

# ── 默认冲稳保分档阈值（与 builtin_data.json score_thresholds 一致） ──
# 仅 3 个波动档位，小且稳定，宜从 235MB 数据文件中独立出来便于审核与版本控制。
# 优先级：用户配置文件(config_thresholds.json) > 此处默认值 > builtin_data.json 中的值
DEFAULT_SCORE_THRESHOLDS = {
    "稳定": {"rush": 15, "stable_range": 10, "safe": -10},
    "中等": {"rush": 25, "stable_range": 20, "safe": -25},
    "高波动": {"rush": 35, "stable_range": 25, "safe": -35},
}

PREF_REGION_WEIGHT = 80
PREF_MAJOR_WEIGHT = 50
PREF_MAJOR_ALIAS_WEIGHT = 35

REGION_CITY_GROUPS = {
    "东北": ["哈尔滨", "长春", "沈阳", "大连", "吉林", "齐齐哈尔", "大庆", "鞍山", "抚顺"],
    "京津冀": ["北京", "天津", "石家庄", "保定", "唐山", "秦皇岛", "廊坊", "承德", "张家口"],
    "长三角": ["上海", "南京", "杭州", "苏州", "无锡", "宁波", "合肥", "常州", "南通", "扬州", "镇江", "嘉兴"],
    "珠三角": ["广州", "深圳", "珠海", "东莞", "佛山", "中山", "惠州", "汕头"],
    "华中": ["武汉", "长沙", "郑州", "南昌", "洛阳", "株洲", "湘潭"],
    "西南": ["成都", "重庆", "昆明", "贵阳", "绵阳", "泸州"],
    "西北": ["西安", "兰州", "乌鲁木齐", "银川", "西宁"],
    "华东沿海": ["济南", "青岛", "福州", "厦门", "烟台", "威海", "泉州"],
    "华北": ["太原", "呼和浩特", "大同", "包头"],
    "华南": ["南宁", "海口", "桂林", "柳州"],
}

RANK_RUSH_RATIO = 0.85
RANK_STABLE_RATIO = 1.1

SCHOOL_DB_KEY = "all"

RANK_RATIO_MIN = 0.3
RANK_RATIO_MAX = 3.0

RUSH_MAX_COUNT = 4
STABLE_MIN_COUNT = 3
SAFE_MIN_COUNT = 2
SAFE_MIN_RATIO = 0.2
DATA_SPARSE_THRESHOLD = 500
