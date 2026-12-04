# 微信小程序构建说明

## 已完成的工作

✅ **npm依赖已安装**
- 已安装 @vant/weapp 组件库
- 已创建 miniprogram_npm 目录
- 已复制所有组件文件

## 在微信开发者工具中完成构建

如果小程序编译时提示找不到组件，请按以下步骤操作：

### 方法一：使用开发者工具构建（推荐）

1. 打开微信开发者工具
2. 导入项目：`D:\opencode\gz\高考\gaokao-miniprogram\miniprogram`
3. 点击菜单：**工具** → **构建 npm**
4. 等待构建完成
5. 重新编译项目

### 方法二：手动构建（已完成）

如果方法一不行，我已经手动完成了构建：
- 组件文件已复制到 `miniprogram_npm/@vant/weapp/`
- 直接编译即可使用

## 可用的Vant组件

项目中使用的所有组件已安装：

| 组件 | 用途 |
|------|------|
| van-button | 按钮 |
| van-field | 输入框 |
| van-cell | 单元格 |
| van-cell-group | 单元格组 |
| van-picker | 选择器 |
| van-popup | 弹出层 |
| van-tag | 标签 |
| van-progress | 进度条 |
| van-empty | 空状态 |
| van-loading | 加载 |
| van-collapse | 折叠面板 |
| van-collapse-item | 折叠项 |
| van-notice-bar | 通知栏 |
| van-icon | 图标 |

## 项目目录结构

```
miniprogram/
├── pages/              # 页面
│   ├── index/          # 首页
│   ├── recommend/      # 智能推荐
│   ├── history/        # 历史数据
│   ├── volunteer/      # 志愿表
│   └── result/         # 院校详情
├── node_modules/       # npm包（开发依赖）
├── miniprogram_npm/    # 小程序npm（已构建）
├── app.js              # 应用逻辑
├── app.json            # 应用配置
├── app.wxss            # 全局样式
└── package.json        # npm配置
```

## 后端服务

后端API服务需要先启动：

```bash
cd D:\opencode\gz\gaokao-server
node server.js
```

服务地址：http://localhost:3000

## 测试API

```bash
# 健康检查
curl http://localhost:3000/health

# 位次转换
curl -X POST http://localhost:3000/api/rank/convert \
  -H "Content-Type: application/json" \
  -d '{"score":550,"subject":"物理类","province":"黑龙江省","year":2025}'

# 智能推荐
curl -X POST http://localhost:3000/api/recommend/generate \
  -H "Content-Type: application/json" \
  -d '{"score":550,"subject":"物理类","province":"黑龙江省"}'
```

## 常见问题

### Q: 编译提示找不到组件？
A: 在微信开发者工具中点击"工具" → "构建 npm"

### Q: 后端服务连接失败？
A: 确保后端服务已启动：`node server.js`

### Q: 图标不显示？
A: Vant图标需要单独引入，已在app.json中配置

## 项目信息

- **AppID**: wxff1959dbec7125ca
- **项目名称**: 高考志愿填报智能推荐系统
- **版本**: 1.0.0
- **创建时间**: 2026-06-11
