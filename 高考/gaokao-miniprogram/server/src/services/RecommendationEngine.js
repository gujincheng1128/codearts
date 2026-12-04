// src/services/RecommendationEngine.js - 核心推荐算法引擎
const DatabaseService = require('./DatabaseService');
const TopsisCalculator = require('../algorithms/TopsisCalculator');
const EwmaAnalyzer = require('../algorithms/EwmaAnalyzer');
const logger = require('../utils/logger');

/**
 * 高考志愿智能推荐引擎
 * 
 * 算法组合：
 * 1. 位次映射：刚性位次模型 + 密度加权插值
 * 2. 历史趋势：EWMA指数加权移动平均
 * 3. 录取概率：加权TOPSIS多属性决策
 * 4. 冲稳保分层：自适应概率区间动态划分
 */
class RecommendationEngine {
  constructor() {
    this.db = new DatabaseService();
    this.topsis = new TopsisCalculator();
    this.ewma = new EwmaAnalyzer();
    
    // 配置参数
    this.config = {
      totalCount: 25,        // 总推荐数
      rushCount: 6,          // 冲刺数量
      stableCount: 14,       // 稳妥数量
      safeCount: 5,          // 保底数量
      
      // 概率区间
      rushProbability: [30, 50],
      stableProbability: [50, 80],
      safeProbability: [80, 95]
    };
  }

  /**
   * 生成推荐方案
   */
  async generateRecommendations(params) {
    const { score, rank, subject, province, planType } = params;

    logger.info('开始生成推荐方案', { score, rank, subject, province, planType });

    // 1. 位次转换（如果没有提供）
    let studentRank = rank;
    let sameScoreCount = 0;
    let densityWeight = 1.0;

    if (!studentRank) {
      const rankResult = await this.db.queryRankByScore(score, subject, province, 2024);
      studentRank = rankResult.rank;
      sameScoreCount = rankResult.sameScoreCount;
      densityWeight = this.calculateDensityWeight(sameScoreCount);
    }

    // 2. 获取候选院校
    const candidates = await this.getCandidateUniversities(studentRank, subject, province);
    logger.info(`找到${candidates.length}个候选院校`);

    // 3. 计算每个院校的评分
    const scoredCandidates = await Promise.all(
      candidates.map(uni => this.scoreUniversity(uni, {
        score,
        rank: studentRank,
        subject,
        province,
        densityWeight
      }))
    );

    // 4. TOPSIS排序
    const rankedCandidates = this.topsis.rankAlternatives(scoredCandidates);

    // 5. 动态分层（冲/稳/保）
    const classified = this.classifyUniversities(rankedCandidates, planType);

    // 6. 选择推荐
    const recommendations = this.selectRecommendations(classified, planType);

    logger.info(`生成${recommendations.length}个推荐`);

    return recommendations.map(uni => ({
      universityCode: uni.university_code,
      universityName: uni.university_name,
      province: uni.province,
      city: uni.city,
      featuredMajors: uni.featured_majors,
      lastYearRank: uni.min_rank,
      lastYearScore: uni.min_score,
      probability: uni.probability,
      level: uni.level,
      topsisScore: uni.topsis_score,
      trend: uni.trend
    }));
  }

  /**
   * 获取候选院校
   */
  async getCandidateUniversities(rank, subject, province) {
    // 位次浮动范围：前20%到后50%
    const minRank = Math.floor(rank * 0.5);
    const maxRank = Math.floor(rank * 1.5);

    // 从数据库查询
    const universities = await this.db.queryUniversitiesByRankRange(
      minRank,
      maxRank,
      subject,
      province,
      2024
    );

    return universities;
  }

  /**
   * 评分单个院校
   */
  async scoreUniversity(university, context) {
    const { score, rank, subject, province, densityWeight } = context;

    // 1. 获取历史数据
    const history = await this.db.getUniversityHistory(
      university.university_code,
      subject,
      province
    );

    // 2. EWMA趋势分析
    const trend = this.ewma.analyze(history);

    // 3. 计算录取概率
    const probability = this.calculateProbability(university, rank, densityWeight, trend);

    // 4. 计算TOPSIS属性
    const attributes = {
      // 录取概率（越高越好）
      probability: probability,
      
      // 位次差距（越小越好，转为越大越好）
      rankGap: 1 / Math.abs(rank - university.min_rank + 1),
      
      // 趋势得分（上升越好）
      trendScore: trend.score,
      
      // 院校层次（985/211/双一流）
      levelScore: this.getUniversityLevelScore(university),
      
      // 城市偏好（省会/一线城市）
      cityScore: this.getCityScore(university.city)
    };

    return {
      ...university,
      probability,
      trend,
      attributes
    };
  }

  /**
   * 计算录取概率
   */
  calculateProbability(university, rank, densityWeight, trend) {
    // 基于位次差的概率计算
    const rankGap = rank - university.min_rank;
    let baseProbability = 50;

    if (rankGap < 0) {
      // 考生位次更靠前，概率降低（冲刺）
      baseProbability = 50 - Math.min(30, Math.abs(rankGap) / university.min_rank * 100);
    } else if (rankGap > 0) {
      // 考生位次更靠后，概率提高（稳妥/保底）
      baseProbability = 50 + Math.min(40, rankGap / university.min_rank * 100);
    }

    // 密度权重调整
    baseProbability *= densityWeight;

    // 趋势调整
    if (trend.direction === 'up') {
      baseProbability -= 5; // 分数线上升，概率降低
    } else if (trend.direction === 'down') {
      baseProbability += 5; // 分数线下降，概率提高
    }

    // 限制在合理范围
    return Math.max(20, Math.min(95, Math.round(baseProbability)));
  }

  /**
   * 计算密度权重
   */
  calculateDensityWeight(sameScoreCount) {
    if (sameScoreCount > 100) return 1.2;
    if (sameScoreCount > 50) return 1.0;
    return 0.8;
  }

  /**
   * 获取院校层次得分
   */
  getUniversityLevelScore(university) {
    let score = 50; // 基础分
    
    if (university.is_985) score += 30;
    if (university.is_211) score += 20;
    if (university.is_double_first) score += 15;
    
    return Math.min(100, score);
  }

  /**
   * 获取城市得分
   */
  getCityScore(city) {
    const topCities = ['北京', '上海', '广州', '深圳', '杭州', '南京', '武汉', '成都'];
    const goodCities = ['哈尔滨', '长春', '沈阳', '大连', '济南', '青岛', '西安', '天津'];
    
    if (topCities.includes(city)) return 90;
    if (goodCities.includes(city)) return 70;
    return 50;
  }

  /**
   * 动态分层（冲/稳/保）
   */
  classifyUniversities(candidates, planType) {
    const rush = [];
    const stable = [];
    const safe = [];

    candidates.forEach(uni => {
      const prob = uni.probability;

      if (prob >= this.config.rushProbability[0] && prob < this.config.rushProbability[1]) {
        uni.level = '冲刺';
        rush.push(uni);
      } else if (prob >= this.config.stableProbability[0] && prob < this.config.stableProbability[1]) {
        uni.level = '稳妥';
        stable.push(uni);
      } else if (prob >= this.config.safeProbability[0]) {
        uni.level = '保底';
        safe.push(uni);
      }
    });

    return { rush, stable, safe };
  }

  /**
   * 选择推荐院校
   */
  selectRecommendations(classified, planType) {
    const config = planType === '进取型' 
      ? { rush: 10, stable: 10, safe: 5 }
      : { rush: 6, stable: 14, safe: 5 };

    const result = [
      ...classified.rush.slice(0, config.rush),
      ...classified.stable.slice(0, config.stable),
      ...classified.safe.slice(0, config.safe)
    ];

    return result;
  }
}

module.exports = RecommendationEngine;
