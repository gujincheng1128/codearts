const CONSTANTS = {
  APP_NAME: '高考志愿智能推荐',
  VERSION: '1.1.0',

  SCORE: {
    MIN: 0,
    MAX: 750,
    DEFAULT_YEAR: 2025
  },

  YEARS: [2025, 2024, 2023, 2022, 2021],

  RANK_QUERY_DEBOUNCE: 400,

  PROVINCES: ['黑龙江省', '湖南省', '浙江省', '山东省'],

  RISK_PREFERENCES: [
    { key: 'conservative', label: '保守型', desc: '求稳为主，保底充足' },
    { key: 'steady', label: '稳妥型', desc: '冲稳结合，均衡分配' },
    { key: 'aggressive', label: '冲刺型', desc: '大胆冲刺，冲击名校' }
  ],

  ALLOCATION: {
    steady: { rush: 5, stable: 25, safe: 10, cushion: 5, total: 45 },
    aggressive: { rush: 15, stable: 15, safe: 10, cushion: 5, total: 45 },
    conservative: { rush: 4, stable: 16, safe: 20, cushion: 5, total: 45 }
  },

  RANK_PERCENT_THRESHOLDS: {
    RUSH_HIGH: 0.50,
    RUSH_LOW: 0.10,
    STABLE_LOW: -0.10,
    SAFE_LOW: -0.20,
    CUSHION_LOW: -0.50
  },

  DEFAULT_CONTROL_LINE: {
    '物理类': 360,
    '历史类': 410
  },

  API_BASE_URL: 'https://api.gaokao.example.com',

  API_TIMEOUT: 15000,

  API_RETRY: {
    MAX_RETRIES: 2,
    DELAY_MS: 1000
  },

  USE_MOCK: true,

  MAJOR_CATEGORIES: [
    { key: '', label: '不限' },
    { key: '理工类', label: '理工类' },
    { key: '医学类', label: '医学类' },
    { key: '师范类', label: '师范类' },
    { key: '财经类', label: '财经类' },
    { key: '农林类', label: '农林类' },
    { key: '文史类', label: '文史类' },
    { key: '法学类', label: '法学类' }
  ],

  CITIES: [
    { key: '', label: '不限' },
    { key: '哈尔滨', label: '哈尔滨' },
    { key: '北京', label: '北京' },
    { key: '上海', label: '上海' },
    { key: '广州', label: '广州' },
    { key: '深圳', label: '深圳' },
    { key: '武汉', label: '武汉' },
    { key: '成都', label: '成都' },
    { key: '西安', label: '西安' },
    { key: '南京', label: '南京' },
    { key: '杭州', label: '杭州' },
    { key: '天津', label: '天津' },
    { key: '重庆', label: '重庆' },
    { key: '大连', label: '大连' },
    { key: '青岛', label: '青岛' }
  ],

  PRECISION: {
    WEIGHT_RANK: 0.40,
    WEIGHT_SCORE: 0.30,
    WEIGHT_TREND: 0.20,
    WEIGHT_PLAN: 0.10,
    RANK_PROB_THRESHOLDS: [
      { max: -0.20, prob: 90 },
      { max: -0.10, prob: 70 },
      { max: 0.10, prob: 50 },
      { max: 0.20, prob: 30 },
      { max: 1.00, prob: 15 }
    ]
  },

  EXPORT: {
    CLIPBOARD_TITLE: '高考志愿推荐方案',
    IMAGE_WIDTH: 750,
    IMAGE_HEIGHT: 1334
  },

  MAX_LOG_LENGTH: 50,

  CACHE_KEY: {
    RECOMMEND_INPUT: 'recommendInput',
    LOGS: 'logs',
    SCORE_SEGMENT: 'scoreSegment',
    ADMISSION_DATA: 'admissionData'
  }
}

module.exports = CONSTANTS
