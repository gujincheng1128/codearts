// src/routes/rank.js - 位次转换路由
const express = require('express');
const router = express.Router();
const DatabaseService = require('../services/DatabaseService');
const logger = require('../utils/logger');

const db = new DatabaseService();

/**
 * POST /api/rank/convert
 * 分数转位次
 */
router.post('/convert', async (req, res) => {
  try {
    const { score, subject, province, year } = req.body;

    // 参数验证
    if (!score || score < 0 || score > 750) {
      return res.status(400).json({
        success: false,
        message: '分数参数错误'
      });
    }

    const subjectType = subject || '物理类';
    const provinceName = province || '黑龙江省';
    const targetYear = year || 2024;

    logger.info(`位次转换请求: 分数=${score}, 科类=${subjectType}, 省份=${provinceName}`);

    // 查询位次
    const result = await db.queryRankByScore(score, subjectType, provinceName, targetYear);

    // 计算位次密度权重
    const densityWeight = calculateDensityWeight(result.sameScoreCount);

    // 计算参考位次区间
    const minRank = Math.max(1, Math.floor(result.rank * 0.95));
    const maxRank = Math.floor(result.rank * 1.05);

    res.json({
      success: true,
      data: {
        rank: result.rank,
        sameScoreCount: result.sameScoreCount,
        densityWeight: densityWeight.toFixed(1),
        minRank,
        maxRank,
        score,
        subject: subjectType,
        province: provinceName,
        year: targetYear
      }
    });
  } catch (error) {
    logger.error('位次转换失败:', error);
    res.status(500).json({
      success: false,
      message: '位次转换失败'
    });
  }
});

/**
 * 计算密度权重
 */
function calculateDensityWeight(sameScoreCount) {
  if (sameScoreCount > 100) return 1.2;
  if (sameScoreCount > 50) return 1.0;
  return 0.8;
}

module.exports = router;
