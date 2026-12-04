# 高考志愿填报智能推荐系统 - 微信小程序版

## 项目简介

基于原有 WPF 桌面应用程序的智能推荐算法，开发的微信小程序版本，支持考生随时随地查询院校信息、生成智能推荐方案、管理志愿表。

## 核心功能

### 1. 分数位次转换
- 输入高考分数自动换算全省位次
- 显示同分人数和位次密度权重
- 提供参考位次区间

### 2. 智能推荐
- **TOPSIS多属性决策算法**：综合录取概率、位次差距、院校层次、城市偏好等多维度评分
- **EWMA趋势分析**：识别分数线大小年现象，预测录取趋势
- **动态分层**：自适应概率区间划分冲刺/稳妥/保底院校
- **两种方案**：进取型（冲刺为主）和稳妥型（稳健优先）

### 3. 历史数据可视化
- 历年录取分数线趋势图表
- 院校筛选（985/211/双一流）
- 省份、科类筛选
- 详细数据表格展示

### 4. 志愿表管理
- 志愿添加、删除、排序
- 风险评估和提示
- 志愿导出和分享
- 智能排序功能

## 技术架构

### 前端（小程序）
- **框架**：微信小程序原生框架
- **UI组件**：Vant Weapp
- **图表**：Canvas 2D API
- **状态管理**：小程序 globalData + Storage

### 后端（API服务）
- **运行环境**：Node.js 18+
- **框架**：Express.js
- **数据库**：SQLite (better-sqlite3)
- **算法**：TOPSIS + EWMA + 密度加权插值

### 数据库设计
- universities（院校信息）
- admission_scores（历史分数线）
- score_rank_table（一分一段表）
- majors（专业信息）
- control_lines（省控线）

## 目录结构

```
gaokao-miniprogram/
├── miniprogram/              # 小程序前端代码
│   ├── app.js                # 应用入口
│   ├── app.json              # 应用配置
│   ├── app.wxss              # 全局样式
│   ├── pages/                # 页面
│   │   ├── index/            # 首页
│   │   ├── recommend/        # 智能推荐
│   │   ├── history/          # 历史数据
│   │   ├── volunteer/        # 志愿表
│   │   └── result/           # 院校详情
│   └── assets/               # 静态资源
│
├── server/                   # 后端API服务
│   ├── src/
│   │   ├── index.js          # 服务入口
│   │   ├── routes/           # 路由
│   │   ├── services/         # 业务逻辑
│   │   ├── algorithms/       # 算法实现
│   │   └── utils/            # 工具函数
│   ├── database/
│   │   ├── schema.sql        # 数据库结构
│   │   └── gaokao.db         # 数据库文件
│   └── package.json
│
└── README.md                 # 本文档
```

## 快速开始

### 1. 安装依赖

```bash
# 安装后端依赖
cd server
npm install

# 初始化数据库
npm run init-db
```

### 2. 启动后端服务

```bash
# 开发模式（带热重载）
npm run dev

# 生产模式
npm start
```

服务默认运行在 http://localhost:3000

### 3. 导入小程序项目

1. 打开微信开发者工具
2. 导入项目：选择 `miniprogram` 目录
3. AppID：`wxff1959dbec7125ca`
4. 修改 `app.js` 中的 `apiBaseUrl` 为实际后端地址

### 4. 构建npm（如使用Vant组件）

```bash
cd miniprogram
npm install
# 微信开发者工具 -> 工具 -> 构建npm
```

## 数据迁移

### 从原WPF应用迁移数据

原应用使用 SQLite 数据库，位于 `D:\opencode\gz\高考\publish-20260611-0523\Database\`

```bash
# 复制数据库文件到server/database/
cp "D:\opencode\gz\高考\publish-20260611-0523\Database\*" ./server/database/

# 或使用数据迁移脚本
npm run migrate
```

### 数据结构映射

| 原表名 | 新表名 | 说明 |
|--------|--------|------|
| Universities | universities | 院校信息 |
| AdmissionData | admission_scores | 录取数据 |
| ScoreRankTable | score_rank_table | 一分一段 |

## API文档

### 分数转位次

```http
POST /api/rank/convert
Content-Type: application/json

{
  "score": 550,
  "subject": "物理类",
  "province": "黑龙江省",
  "year": 2024
}
```

**响应**

```json
{
  "success": true,
  "data": {
    "rank": 15000,
    "sameScoreCount": 85,
    "densityWeight": "1.0",
    "minRank": 14250,
    "maxRank": 15750
  }
}
```

### 生成智能推荐

```http
POST /api/recommend/generate
Content-Type: application/json

{
  "score": 550,
  "rank": 15000,
  "subject": "物理类",
  "province": "黑龙江省",
  "planType": "稳妥型"
}
```

**响应**

```json
{
  "success": true,
  "data": [
    {
      "universityCode": "10001",
      "universityName": "哈尔滨工业大学",
      "province": "黑龙江",
      "city": "哈尔滨",
      "featuredMajors": "计算机、机械工程",
      "lastYearRank": 12000,
      "lastYearScore": 560,
      "probability": 45,
      "level": "冲刺",
      "topsisScore": 0.85
    }
  ]
}
```

### 查询院校列表

```http
GET /api/universities/list?subject=物理类&level=985&province=黑龙江
```

## 算法说明

### TOPSIS多属性决策

用于综合评估院校的多个属性，计算每个方案的相对贴近度：

1. **属性定义**：
   - 录取概率（30%）
   - 位次差距（25%）
   - 趋势得分（15%）
   - 院校层次（15%）
   - 城市偏好（15%）

2. **计算步骤**：
   - 构建决策矩阵
   - 向量归一化
   - 加权标准化
   - 确定理想解
   - 计算距离和贴近度

### EWMA趋势分析

指数加权移动平均，用于识别分数线趋势：

- α = 0.3（平滑系数）
- 识别上升/下降/稳定趋势
- 计算波动率（大小年现象）
- 预测下一年分数线区间

### 位次密度加权

根据同分人数调整位次可信度：

- 同分人数 > 100：权重 1.2（密集区）
- 同分人数 50-100：权重 1.0（正常）
- 同分人数 < 50：权重 0.8（稀疏区）

## 部署指南

### 本地开发

```bash
# 1. 启动后端
cd server
npm run dev

# 2. 启动小程序
# 微信开发者工具导入 miniprogram 目录
```

### 生产部署

#### 后端部署（服务器）

```bash
# 安装PM2
npm install -g pm2

# 启动服务
pm2 start server/src/index.js --name gaokao-api

# 配置Nginx反向代理
# /etc/nginx/sites-available/gaokao.conf
server {
    listen 80;
    server_name api.example.com;
    
    location / {
        proxy_pass http://localhost:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

#### 小程序发布

1. 修改 `app.js` 中的 API 地址为生产环境地址
2. 微信开发者工具 -> 上传代码
3. 微信公众平台 -> 提交审核
4. 审核通过 -> 发布上线

## 环境变量

创建 `server/.env` 文件：

```env
# 服务配置
PORT=3000
NODE_ENV=development

# 数据库
DB_PATH=./database/gaokao.db

# 安全
CORS_ORIGINS=https://your-domain.com

# 日志
LOG_LEVEL=info
```

## 性能优化

### 数据库
- 启用 WAL 模式
- 创建索引（province, subject_type, min_rank）
- 预加载缓存

### API
- 启用响应压缩（gzip）
- 限流保护（100请求/15分钟）
- 结果缓存（推荐结果缓存24小时）

### 小程序
- 分页加载院校列表
- 图片懒加载
- 数据缓存到本地Storage

## 常见问题

### Q: 数据从哪里来？
A: 数据来源于原有WPF应用的SQLite数据库，包含近5年的录取数据。

### Q: 推荐算法准确吗？
A: 基于TOPSIS多属性决策和EWMA趋势分析，综合多个维度评估，准确率较高。但仅供参考，最终决策需考生和家长综合判断。

### Q: 支持其他省份吗？
A: 数据库设计支持多省份，但目前仅导入黑龙江省数据。可导入其他省份数据后使用。

## 许可证

MIT License

## 联系方式

- 项目地址：`D:\opencode\gz\高考\gaokao-miniprogram`
- 原应用地址：`D:\opencode\gz\高考\GaokaoVolunteer`

---

**开发时间**：2026-06-11  
**开发工具**：DuMate AI  
**版本**：1.0.0
