// src/routes/recommend.js - 智能推荐路由
const express = require('express');
const router = express.Router();
const RecommendationEngine = require('../services/RecommendationEngine');
const logger = require('../utils/logger');

const engine = new RecommendationEngine();

/**
 * POST /api/recommend/generate
 * 生成智能推荐方案
 */
router.post('/generate', async (req, res) => {
  try {
    const { score, rank, subject, province, planType } = req.body;

    // 参数验证
    if (!score || score < 0 || score > 750) {
      return res.status(400).json({
        success: false,
        message: '分数参数错误，应在0-750之间'
      });
    }

    logger.info(`生成推荐请求: 分数=${score}, 位次=${rank}, 科类=${subject}, 省份=${province}`);

    // 调用推荐引擎
    const recommendations = await engine.generateRecommendations({
      score: parseInt(score),
      rank: rank ? parseInt(rank) : null,
      subject: subject || '物理类',
      province: province || '黑龙江省',
      planType: planType || '稳妥型'
    });

    res.json({
      success: true,
      data: recommendations,
      meta: {
        score,
        rank: recommendations.rank,
        subject,
        province,
        planType,
        timestamp: new Date().toISOString()
      }
    });
  } catch (error) {
    logger.error('生成推荐失败:', error);
    res.status(500).json({
      success: false,
      message: '生成推荐失败，请稍后重试',
      error: process.env.NODE_ENV === 'development' ? error.message : undefined
    });
  }
});

/**
 * GET /api/recommend/history
 * 获取推荐历史
 */
router.get('/history', async (req, res) => {
  try {
    const { userId, limit = 10 } = req.query;

    // TODO: 从数据库查询历史记录
    const history = [];

    res.json({
      success: true,
      data: history
    });
  } catch (error) {
    logger.error('获取推荐历史失败:', error);
    res.status(500).json({
      success: false,
      message: '获取推荐历史失败'
    });
  }
});

module.exports = router;
