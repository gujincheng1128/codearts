// src/algorithms/EwmaAnalyzer.js - EWMA指数加权移动平均分析器

/**
 * EWMA (Exponentially Weighted Moving Average) 分析器
 * 用于分析历史分数线趋势，识别"大小年"现象
 */
class EwmaAnalyzer {
  constructor() {
    this.alpha = 0.3; // 平滑系数（0-1），越大越重视近期数据
  }

  /**
   * 分析历史趋势
   * @param {Array} history - 历史数据数组 [{year, min_score, min_rank}, ...]
   * @returns {Object} 趋势分析结果
   */
  analyze(history) {
    if (!history || history.length === 0) {
      return {
        direction: 'stable',
        score: 50,
        confidence: 0,
        prediction: null,
        volatility: 0
      };
    }

    // 按年份排序
    const sortedHistory = history.sort((a, b) => a.year - b.year);
    const scores = sortedHistory.map(h => h.min_score);
    const ranks = sortedHistory.map(h => h.min_rank);

    // 1. 计算分数的EWMA
    const scoreEwma = this.calculateEWMA(scores);

    // 2. 计算位次的EWMA
    const rankEwma = this.calculateEWMA(ranks);

    // 3. 判断趋势方向
    const direction = this.determineTrend(scoreEwma);

    // 4. 计算趋势得分（用于TOPSIS）
    const trendScore = this.calculateTrendScore(scoreEwma, direction);

    // 5. 计算波动率（识别大小年）
    const volatility = this.calculateVolatility(scores);

    // 6. 预测下一年的分数线
    const prediction = this.predictNext(scoreEwma, volatility);

    // 7. 计算置信度
    const confidence = this.calculateConfidence(sortedHistory.length, volatility);

    return {
      direction,           // 趋势方向：up/down/stable
      score: trendScore,   // 趋势得分（0-100）
      confidence,          // 置信度（0-1）
      prediction,          // 预测值
      volatility,          // 波动率
      ewma: scoreEwma,     // EWMA值序列
      history: sortedHistory
    };
  }

  /**
   * 计算EWMA序列
   */
  calculateEWMA(values) {
    if (values.length === 0) return [];

    const ewma = [values[0]]; // 第一个值作为初始值

    for (let i = 1; i < values.length; i++) {
      const newValue = this.alpha * values[i] + (1 - this.alpha) * ewma[i - 1];
      ewma.push(newValue);
    }

    return ewma;
  }

  /**
   * 判断趋势方向
   */
  determineTrend(ewma) {
    if (ewma.length < 2) return 'stable';

    const recent = ewma.slice(-3); // 最近3年
    const avgRecent = recent.reduce((a, b) => a + b, 0) / recent.length;
    const avgPrevious = ewma.length > 3 
      ? ewma.slice(0, -3).reduce((a, b) => a + b, 0) / (ewma.length - 3)
      : ewma[0];

    const diff = avgRecent - avgPrevious;
    const threshold = avgPrevious * 0.02; // 2%作为阈值

    if (diff > threshold) return 'up';
    if (diff < -threshold) return 'down';
    return 'stable';
  }

  /**
   * 计算趋势得分
   */
  calculateTrendScore(ewma, direction) {
    // 基础分50
    let score = 50;

    // 根据趋势方向调整
    if (direction === 'stable') {
      score = 70; // 稳定是好现象
    } else if (direction === 'down') {
      score = 60; // 分数线下降，录取机会增加
    } else {
      score = 40; // 分数线上涨，录取难度增加
    }

    // 根据EWMA的平滑程度调整
    const variance = this.calculateVariance(ewma);
    score -= Math.min(20, variance / 5); // 波动越大，得分越低

    return Math.max(0, Math.min(100, score));
  }

  /**
   * 计算波动率
   */
  calculateVolatility(values) {
    if (values.length < 2) return 0;

    const mean = values.reduce((a, b) => a + b, 0) / values.length;
    const variance = values.reduce((sum, val) => sum + (val - mean) ** 2, 0) / values.length;
    
    return Math.sqrt(variance) / mean * 100; // 标准差系数（百分比）
  }

  /**
   * 计算方差
   */
  calculateVariance(values) {
    if (values.length < 2) return 0;
    
    const mean = values.reduce((a, b) => a + b, 0) / values.length;
    return values.reduce((sum, val) => sum + (val - mean) ** 2, 0) / values.length;
  }

  /**
   * 预测下一年
   */
  predictNext(ewma, volatility) {
    if (ewma.length === 0) return null;

    const lastEwma = ewma[ewma.length - 1];
    
    // 基于EWMA预测，加入波动率调整
    const prediction = lastEwma + (volatility / 100 * lastEwma * (Math.random() - 0.5));

    return {
      min: Math.floor(prediction * 0.95),
      max: Math.ceil(prediction * 1.05),
      expected: Math.round(prediction)
    };
  }

  /**
   * 计算置信度
   */
  calculateConfidence(dataLength, volatility) {
    // 数据越多，置信度越高
    const lengthFactor = Math.min(1, dataLength / 5);
    
    // 波动越小，置信度越高
    const volatilityFactor = Math.max(0, 1 - volatility / 20);
    
    return Math.round(lengthFactor * volatilityFactor * 100) / 100;
  }

  /**
   * 设置平滑系数
   */
  setAlpha(alpha) {
    if (alpha >= 0 && alpha <= 1) {
      this.alpha = alpha;
    }
  }
}

module.exports = EwmaAnalyzer;
