// src/services/DatabaseService.js - 数据库服务
const Database = require('better-sqlite3');
const path = require('path');
const logger = require('../utils/logger');

class DatabaseService {
  constructor() {
    const dbPath = process.env.DB_PATH || path.join(__dirname, '../../database/gaokao.db');
    this.db = new Database(dbPath);
    
    // 启用外键约束
    this.db.pragma('foreign_keys = ON');
    
    // 优化性能
    this.db.pragma('journal_mode = WAL');
    this.db.pragma('synchronous = NORMAL');
    
    logger.info(`数据库已连接: ${dbPath}`);
  }

  /**
   * 查询分数对应的位次
   */
  async queryRankByScore(score, subject, province, year) {
    try {
      const stmt = this.db.prepare(`
        SELECT rank, same_score_count
        FROM score_rank_table
        WHERE year = ? AND province = ? AND subject_type = ? AND score = ?
      `);

      const result = stmt.get(year, province, subject, score);

      if (result) {
        return {
          rank: result.rank,
          sameScoreCount: result.same_score_count || 0
        };
      }

      // 如果精确匹配失败，进行插值计算
      return this.interpolateRank(score, subject, province, year);
    } catch (error) {
      logger.error('查询位次失败:', error);
      throw error;
    }
  }

  /**
   * 插值计算位次
   */
  interpolateRank(score, subject, province, year) {
    const stmt = this.db.prepare(`
      SELECT score, rank, same_score_count
      FROM score_rank_table
      WHERE year = ? AND province = ? AND subject_type = ?
      ORDER BY score DESC
    `);

    const rows = stmt.all(year, province, subject);

    if (rows.length === 0) {
      return { rank: 0, sameScoreCount: 0 };
    }

    // 二分查找插值
    let lower = null;
    let upper = null;

    for (let i = 0; i < rows.length; i++) {
      if (rows[i].score >= score) {
        upper = rows[i];
      } else {
        lower = rows[i];
        break;
      }
    }

    if (upper && !lower) {
      return { rank: upper.rank, sameScoreCount: upper.same_score_count };
    }

    if (!upper && lower) {
      return { rank: lower.rank, sameScoreCount: lower.same_score_count };
    }

    // 线性插值
    if (upper && lower) {
      const scoreDiff = upper.score - lower.score;
      const rankDiff = lower.rank - upper.rank;
      const ratio = (upper.score - score) / scoreDiff;
      const interpolatedRank = Math.round(upper.rank + rankDiff * ratio);

      return {
        rank: interpolatedRank,
        sameScoreCount: Math.round((upper.same_score_count + lower.same_score_count) / 2)
      };
    }

    return { rank: 0, sameScoreCount: 0 };
  }

  /**
   * 查询位次范围内的院校
   */
  async queryUniversitiesByRankRange(minRank, maxRank, subject, province, year) {
    try {
      const stmt = this.db.prepare(`
        SELECT 
          u.university_code,
          u.university_name,
          u.province,
          u.city,
          u.is_985,
          u.is_211,
          u.is_double_first,
          u.featured_majors,
          a.min_score,
          a.min_rank,
          a.control_line,
          a.line_gap
        FROM admission_scores a
        JOIN universities u ON a.university_code = u.university_code
        WHERE a.year = ?
          AND a.subject_type = ?
          AND a.province = ?
          AND a.min_rank BETWEEN ? AND ?
        ORDER BY a.min_rank ASC
      `);

      const rows = stmt.all(year, subject, province, minRank, maxRank);
      return rows;
    } catch (error) {
      logger.error('查询院校失败:', error);
      return [];
    }
  }

  /**
   * 获取院校历史数据
   */
  async getUniversityHistory(universityCode, subject, province) {
    try {
      const stmt = this.db.prepare(`
        SELECT year, min_score, min_rank, avg_score, control_line
        FROM admission_scores
        WHERE university_code = ?
          AND subject_type = ?
          AND province = ?
        ORDER BY year ASC
      `);

      const rows = stmt.all(universityCode, subject, province);
      return rows;
    } catch (error) {
      logger.error('查询历史数据失败:', error);
      return [];
    }
  }

  /**
   * 搜索院校
   */
  async searchUniversities(keyword, filters = {}) {
    try {
      let sql = `
        SELECT 
          university_code,
          university_name,
          province,
          city,
          is_985,
          is_211,
          is_double_first,
          featured_majors
        FROM universities
        WHERE university_name LIKE ?
      `;

      const params = [`%${keyword}%`];

      if (filters.province) {
        sql += ` AND province = ?`;
        params.push(filters.province);
      }

      if (filters.level === '985') {
        sql += ` AND is_985 = 1`;
      } else if (filters.level === '211') {
        sql += ` AND is_211 = 1`;
      } else if (filters.level === '双一流') {
        sql += ` AND is_double_first = 1`;
      }

      sql += ` LIMIT 50`;

      const stmt = this.db.prepare(sql);
      return stmt.all(...params);
    } catch (error) {
      logger.error('搜索院校失败:', error);
      return [];
    }
  }

  /**
   * 获取省控线
   */
  async getControlLine(year, province, subject, batch) {
    try {
      const stmt = this.db.prepare(`
        SELECT score
        FROM control_lines
        WHERE year = ? AND province = ? AND subject_type = ? AND batch = ?
      `);

      const result = stmt.get(year, province, subject, batch);
      return result ? result.score : null;
    } catch (error) {
      logger.error('查询省控线失败:', error);
      return null;
    }
  }

  /**
   * 关闭数据库连接
   */
  close() {
    this.db.close();
    logger.info('数据库连接已关闭');
  }
}

module.exports = DatabaseService;
