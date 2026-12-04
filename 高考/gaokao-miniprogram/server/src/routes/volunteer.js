// src/routes/volunteer.js - 志愿表路由
const express = require('express');
const router = express.Router();

/**
 * GET /api/volunteer/list
 * 获取用户志愿表
 */
router.get('/list', async (req, res) => {
  try {
    const { userId } = req.query;

    // TODO: 从数据库查询
    res.json({
      success: true,
      data: []
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      message: '获取志愿表失败'
    });
  }
});

/**
 * POST /api/volunteer/save
 * 保存志愿表
 */
router.post('/save', async (req, res) => {
  try {
    const { userId, volunteers } = req.body;

    // TODO: 保存到数据库

    res.json({
      success: true,
      message: '保存成功'
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      message: '保存失败'
    });
  }
});

/**
 * POST /api/volunteer/submit
 * 提交志愿表
 */
router.post('/submit', async (req, res) => {
  try {
    const { userId, volunteers } = req.body;

    // TODO: 提交逻辑

    res.json({
      success: true,
      message: '提交成功'
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      message: '提交失败'
    });
  }
});

module.exports = router;
