-- 高考志愿填报系统数据库设计
-- Database: gaokao_volunteer
-- Version: 1.0
-- Date: 2026-06-11

-- ============================================
-- 1. 院校信息表
-- ============================================
CREATE TABLE IF NOT EXISTS universities (
    university_code TEXT PRIMARY KEY,      -- 院校代码
    university_name TEXT NOT NULL,         -- 院校名称
    province TEXT NOT NULL,                -- 所在省份
    city TEXT,                             -- 所在城市
    university_type TEXT,                  -- 院校类型（综合、理工、师范、医学等）
    is_985 INTEGER DEFAULT 0,              -- 是否985
    is_211 INTEGER DEFAULT 0,              -- 是否211
    is_double_first INTEGER DEFAULT 0,     -- 是否双一流
    featured_majors TEXT,                  -- 特色专业（JSON数组）
    website TEXT,                          -- 官网
    description TEXT,                      -- 院校简介
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_universities_province ON universities(province);
CREATE INDEX idx_universities_city ON universities(city);
CREATE INDEX idx_universities_type ON universities(university_type);

-- ============================================
-- 2. 专业信息表
-- ============================================
CREATE TABLE IF NOT EXISTS majors (
    major_code TEXT PRIMARY KEY,           -- 专业代码
    major_name TEXT NOT NULL,              -- 专业名称
    major_category TEXT,                   -- 专业大类
    major_type TEXT,                       -- 学科类型（理学、工学、文学等）
    degree_type TEXT,                      -- 学位类型（学士、硕士等）
    description TEXT,                      -- 专业简介
    employment_direction TEXT,             -- 就业方向
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_majors_category ON majors(major_category);
CREATE INDEX idx_majors_type ON majors(major_type);

-- ============================================
-- 3. 招生计划表
-- ============================================
CREATE TABLE IF NOT EXISTS admission_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    university_code TEXT NOT NULL,         -- 院校代码
    major_code TEXT,                       -- 专业代码
    year INTEGER NOT NULL,                 -- 年份
    province TEXT NOT NULL,                -- 招生省份
    subject_type TEXT NOT NULL,            -- 科类（物理类/历史类）
    batch TEXT,                            -- 批次（本科批、专科批等）
    plan_count INTEGER,                    -- 计划招生人数
    tuition REAL,                          -- 学费
    remarks TEXT,                          -- 备注
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (university_code) REFERENCES universities(university_code),
    FOREIGN KEY (major_code) REFERENCES majors(major_code)
);

CREATE INDEX idx_admission_plans_university ON admission_plans(university_code);
CREATE INDEX idx_admission_plans_year ON admission_plans(year);
CREATE INDEX idx_admission_plans_province ON admission_plans(province);
CREATE INDEX idx_admission_plans_subject ON admission_plans(subject_type);

-- ============================================
-- 4. 历史分数线表（核心数据）
-- ============================================
CREATE TABLE IF NOT EXISTS admission_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    university_code TEXT NOT NULL,         -- 院校代码
    major_code TEXT,                       -- 专业代码（为空表示院校最低分）
    major_name TEXT,                       -- 专业名称
    year INTEGER NOT NULL,                 -- 年份
    province TEXT NOT NULL,                -- 省份
    subject_type TEXT NOT NULL,            -- 科类（物理类/历史类）
    batch TEXT,                            -- 批次
    min_score INTEGER,                     -- 最低分
    min_rank INTEGER,                      -- 最低位次
    avg_score REAL,                        -- 平均分
    max_score INTEGER,                     -- 最高分
    control_line INTEGER,                  -- 省控线
    line_gap INTEGER,                      -- 线差（最低分-省控线）
    same_score_count INTEGER,              -- 同分人数
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (university_code) REFERENCES universities(university_code)
);

CREATE INDEX idx_admission_scores_university ON admission_scores(university_code);
CREATE INDEX idx_admission_scores_year ON admission_scores(year);
CREATE INDEX idx_admission_scores_province ON admission_scores(province);
CREATE INDEX idx_admission_scores_subject ON admission_scores(subject_type);
CREATE INDEX idx_admission_scores_score ON admission_scores(min_score);
CREATE INDEX idx_admission_scores_rank ON admission_scores(min_rank);

-- ============================================
-- 5. 一分一段表
-- ============================================
CREATE TABLE IF NOT EXISTS score_rank_table (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,                 -- 年份
    province TEXT NOT NULL,                -- 省份
    subject_type TEXT NOT NULL,            -- 科类
    score INTEGER NOT NULL,                -- 分数
    same_score_count INTEGER,              -- 同分人数
    cum_count INTEGER,                     -- 累计人数
    rank INTEGER,                          -- 位次
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_score_rank_year ON score_rank_table(year);
CREATE INDEX idx_score_rank_province ON score_rank_table(province);
CREATE INDEX idx_score_rank_subject ON score_rank_table(subject_type);
CREATE INDEX idx_score_rank_score ON score_rank_table(score);
CREATE UNIQUE INDEX idx_score_rank_unique ON score_rank_table(year, province, subject_type, score);

-- ============================================
-- 6. 省控线表
-- ============================================
CREATE TABLE IF NOT EXISTS control_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,                 -- 年份
    province TEXT NOT NULL,                -- 省份
    subject_type TEXT NOT NULL,            -- 科类
    batch TEXT NOT NULL,                   -- 批次
    score INTEGER NOT NULL,                -- 分数线
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX idx_control_lines_unique ON control_lines(year, province, subject_type, batch);

-- ============================================
-- 7. 推荐结果缓存表
-- ============================================
CREATE TABLE IF NOT EXISTS recommendation_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,                          -- 用户ID
    score INTEGER NOT NULL,                -- 分数
    rank INTEGER,                          -- 位次
    subject_type TEXT NOT NULL,            -- 科类
    province TEXT NOT NULL,                -- 省份
    plan_type TEXT,                        -- 方案类型
    recommendation_result TEXT,            -- 推荐结果（JSON）
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    expired_at DATETIME                    -- 过期时间
);

CREATE INDEX idx_recommendation_user ON recommendation_cache(user_id);
CREATE INDEX idx_recommendation_expired ON recommendation_cache(expired_at);

-- ============================================
-- 8. 用户志愿表
-- ============================================
CREATE TABLE IF NOT EXISTS user_volunteers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,                 -- 用户ID
    university_code TEXT NOT NULL,         -- 院校代码
    major_code TEXT,                       -- 专业代码
    order_index INTEGER,                   -- 志愿顺序
    level TEXT,                            -- 层次（冲刺/稳妥/保底）
    probability REAL,                      -- 录取概率
    status TEXT DEFAULT 'draft',           -- 状态（draft/submitted）
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (university_code) REFERENCES universities(university_code)
);

CREATE INDEX idx_user_volunteers_user ON user_volunteers(user_id);
CREATE INDEX idx_user_volunteers_status ON user_volunteers(status);

-- ============================================
-- 9. 系统配置表
-- ============================================
CREATE TABLE IF NOT EXISTS system_config (
    key TEXT PRIMARY KEY,
    value TEXT,
    description TEXT,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 初始化系统配置
INSERT INTO system_config (key, value, description) VALUES
('current_year', '2026', '当前高考年份'),
('total_volunteer_slots', '40', '志愿填报总名额'),
('default_province', '黑龙江省', '默认省份'),
('recommendation_ttl_hours', '24', '推荐结果缓存时长（小时）');

-- ============================================
-- 10. 数据库版本控制表
-- ============================================
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    description TEXT
);

INSERT INTO schema_version (version, description) VALUES (1, '初始数据库结构');
