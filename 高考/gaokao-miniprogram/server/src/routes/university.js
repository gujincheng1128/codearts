// src/routes/university.js - 院校查询路由
const express = require('express');
const router = express.Router();
const DatabaseService = require('../services/DatabaseService');
const logger = require('../utils/logger');

const db = new DatabaseService();

/**
 * GET /api/universities/list
 * 获取院校列表
 */
router.get('/list', async (req, res) => {
  try {
    const { subject, level, province, keyword } = req.query;

    const filters = {};
    if (level) filters.level = level;
    if (province) filters.province = province;

    let universities;
    if (keyword) {
      universities = await db.searchUniversities(keyword, filters);
    } else {
      // 默认查询热门院校
      universities = await db.searchUniversities('', filters);
    }

    // 为每个院校添加历史数据
    const universitiesWithHistory = await Promise.all(
      universities.slice(0, 20).map(async (uni) => {
        const history = await db.getUniversityHistory(
          uni.university_code,
          subject || '物理类',
          province || '黑龙江省'
        );
        
        return {
          ...uni,
          historyScores: history
        };
      })
    );

    res.json({
      success: true,
      data: universitiesWithHistory
    });
  } catch (error) {
    logger.error('获取院校列表失败:', error);
    res.status(500).json({
      success: false,
      message: '获取院校列表失败'
    });
  }
});

/**
 * GET /api/universities/:code
 * 获取院校详情
 */
router.get('/:code', async (req, res) => {
  try {
    const { code } = req.params;
    const { subject, province } = req.query;

    // TODO: 实现院校详情查询
    res.json({
      success: true,
      data: {
        code,
        name: '示例院校',
        province: '黑龙江',
        city: '哈尔滨'
      }
    });
  } catch (error) {
    logger.error('获取院校详情失败:', error);
    res.status(500).json({
      success: false,
      message: '获取院校详情失败'
    });
  }
});

module.exports = router;
