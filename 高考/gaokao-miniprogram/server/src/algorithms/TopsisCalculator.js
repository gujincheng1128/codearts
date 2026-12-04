// src/algorithms/TopsisCalculator.js - TOPSIS多属性决策算法

/**
 * TOPSIS算法实现
 * (Technique for Order Preference by Similarity to an Ideal Solution)
 * 用于多属性决策排序
 */
class TopsisCalculator {
  constructor() {
    // 属性权重（可配置）
    this.weights = {
      probability: 0.30,    // 录取概率权重
      rankGap: 0.25,        // 位次差距权重
      trendScore: 0.15,     // 趋势得分权重
      levelScore: 0.15,     // 院校层次权重
      cityScore: 0.15       // 城市偏好权重
    };
  }

  /**
   * 对备选方案进行排序
   * @param {Array} alternatives - 备选方案数组，每个方案包含attributes属性
   * @returns {Array} 排序后的方案数组
   */
  rankAlternatives(alternatives) {
    if (alternatives.length === 0) return [];

    // 1. 构建决策矩阵
    const decisionMatrix = alternatives.map(alt => {
      return [
        alt.attributes.probability,
        alt.attributes.rankGap,
        alt.attributes.trendScore,
        alt.attributes.levelScore,
        alt.attributes.cityScore
      ];
    });

    // 2. 标准化决策矩阵（向量归一化）
    const normalizedMatrix = this.normalizeMatrix(decisionMatrix);

    // 3. 加权标准化矩阵
    const weightedMatrix = this.applyWeights(normalizedMatrix);

    // 4. 确定正理想解和负理想解
    const { idealBest, idealWorst } = this.getIdealSolutions(weightedMatrix);

    // 5. 计算每个方案到理想解的距离
    alternatives.forEach((alt, index) => {
      const row = weightedMatrix[index];
      
      // 到正理想解的距离
      const distToBest = this.euclideanDistance(row, idealBest);
      
      // 到负理想解的距离
      const distToWorst = this.euclideanDistance(row, idealWorst);
      
      // 相对贴近度（TOPSIS得分）
      alt.topsis_score = distToWorst / (distToBest + distToWorst);
    });

    // 6. 按TOPSIS得分降序排序
    return alternatives.sort((a, b) => b.topsis_score - a.topsis_score);
  }

  /**
   * 向量归一化
   */
  normalizeMatrix(matrix) {
    const rows = matrix.length;
    const cols = matrix[0].length;
    
    // 计算每列的平方和
    const colSums = new Array(cols).fill(0);
    for (let j = 0; j < cols; j++) {
      for (let i = 0; i < rows; i++) {
        colSums[j] += matrix[i][j] ** 2;
      }
      colSums[j] = Math.sqrt(colSums[j]);
    }

    // 归一化
    const normalized = [];
    for (let i = 0; i < rows; i++) {
      normalized[i] = [];
      for (let j = 0; j < cols; j++) {
        normalized[i][j] = colSums[j] > 0 ? matrix[i][j] / colSums[j] : 0;
      }
    }

    return normalized;
  }

  /**
   * 应用权重
   */
  applyWeights(matrix) {
    const weightArray = [
      this.weights.probability,
      this.weights.rankGap,
      this.weights.trendScore,
      this.weights.levelScore,
      this.weights.cityScore
    ];

    return matrix.map(row => {
      return row.map((value, index) => value * weightArray[index]);
    });
  }

  /**
   * 获取理想解
   */
  getIdealSolutions(matrix) {
    const cols = matrix[0].length;
    const idealBest = [];
    const idealWorst = [];

    for (let j = 0; j < cols; j++) {
      const column = matrix.map(row => row[j]);
      
      // 所有属性都是越大越好
      idealBest[j] = Math.max(...column);
      idealWorst[j] = Math.min(...column);
    }

    return { idealBest, idealWorst };
  }

  /**
   * 欧氏距离
   */
  euclideanDistance(vec1, vec2) {
    let sum = 0;
    for (let i = 0; i < vec1.length; i++) {
      sum += (vec1[i] - vec2[i]) ** 2;
    }
    return Math.sqrt(sum);
  }

  /**
   * 设置权重
   */
  setWeights(newWeights) {
    this.weights = { ...this.weights, ...newWeights };
  }
}

module.exports = TopsisCalculator;
