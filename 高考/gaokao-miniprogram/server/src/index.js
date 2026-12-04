// src/index.js - 后端服务入口
const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const compression = require('compression');
const rateLimit = require('express-rate-limit');
const bodyParser = require('body-parser');
const path = require('path');
require('dotenv').config();

const logger = require('./utils/logger');
const errorHandler = require('./middleware/errorHandler');

// 导入路由
const rankRoutes = require('./routes/rank');
const recommendRoutes = require('./routes/recommend');
const universityRoutes = require('./routes/university');
const volunteerRoutes = require('./routes/volunteer');

const app = express();
const PORT = process.env.PORT || 3000;

// ============================================
// 中间件配置
// ============================================

// 安全头部
app.use(helmet());

// CORS配置
app.use(cors({
  origin: process.env.CORS_ORIGINS?.split(',') || ['*'],
  credentials: true
}));

// 压缩响应
app.use(compression());

// JSON解析
app.use(bodyParser.json({ limit: '10mb' }));
app.use(bodyParser.urlencoded({ extended: true }));

// 限流
const limiter = rateLimit({
  windowMs: 15 * 60 * 1000, // 15分钟
  max: 100, // 每个IP最多100个请求
  message: {
    success: false,
    message: '请求过于频繁，请稍后再试'
  }
});
app.use('/api/', limiter);

// ============================================
// 路由配置
// ============================================

// 健康检查
app.get('/health', (req, res) => {
  res.json({
    success: true,
    message: '高考志愿填报系统API服务运行正常',
    timestamp: new Date().toISOString(),
    version: '1.0.0'
  });
});

// API路由
app.use('/api/rank', rankRoutes);
app.use('/api/recommend', recommendRoutes);
app.use('/api/universities', universityRoutes);
app.use('/api/volunteer', volunteerRoutes);

// 静态文件服务（小程序前端）
app.use(express.static(path.join(__dirname, '../miniprogram')));

// 404处理
app.use((req, res) => {
  res.status(404).json({
    success: false,
    message: '接口不存在'
  });
});

// 错误处理
app.use(errorHandler);

// ============================================
// 启动服务
// ============================================

app.listen(PORT, () => {
  logger.info(`🚀 高考志愿填报系统API服务已启动`);
  logger.info(`📍 服务地址: http://localhost:${PORT}`);
  logger.info(`📖 API文档: http://localhost:${PORT}/health`);
  logger.info(`环境: ${process.env.NODE_ENV || 'development'}`);
});

// 优雅关闭
process.on('SIGTERM', () => {
  logger.info('收到SIGTERM信号，正在关闭服务...');
  process.exit(0);
});

process.on('SIGINT', () => {
  logger.info('收到SIGINT信号，正在关闭服务...');
  process.exit(0);
});

module.exports = app;
