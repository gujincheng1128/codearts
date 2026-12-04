# 高考志愿填报系统 - WPF桌面版

## 📋 项目概述

本项目是一个融合多个参考系统优点的高考志愿填报辅助工具，采用WPF (.NET 8) + Python FastAPI的混合架构，提供完整的志愿填报解决方案。

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                    前端展示层 (WPF)                          │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐          │
│  │ 首页    │ │分数查询 │ │智能推荐 │ │数据管理 │          │
│  │Dashboard│ │Score    │ │Recommend│ │Data     │          │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘          │
│  ┌─────────┐ ┌─────────┐                                    │
│  │数据分析 │ │系统设置 │                                    │
│  │Visual   │ │Settings │                                    │
│  └─────────┘ └─────────┘                                    │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    服务层 (C#)                               │
│  ┌─────────────┐ ┌─────────────┐ ┌─────────────┐          │
│  │IRecommendation│ │IDataImport  │ │IPdfParser   │          │
│  │Service      │ │Service      │ │Service      │          │
│  └─────────────┘ └─────────────┘ └─────────────┘          │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐
│   SQLite数据库   │ │  Python API     │ │   文件系统      │
│   (本地嵌入)     │ │  (FastAPI)      │ │  (PDF/Excel)   │
└─────────────────┘ └─────────────────┘ └─────────────────┘
```

## 🎯 核心功能

### 1. 智能志愿推荐引擎
- **冲稳保三档推荐**：基于历年投档线数据，智能划分冲刺、稳妥、保底院校
- **录取概率测算**：结合招生计划变化、历年位次，计算录取概率
- **位次换算**：根据一分一段表，自动计算等效位次

### 2. 数据管理中心
- **一分一段表导入**：支持Excel格式批量导入
- **投档线管理**：历年投档线数据查询与维护
- **招生计划解析**：PDF招生计划书自动解析（Python后端）

### 3. 数据可视化
- 分数分布直方图
- 历年分数线趋势图
- 专业报考热度分析

### 4. 用户系统
- 考生档案管理
- 志愿方案保存/导出
- 操作日志审计

## 🛠️ 技术栈

| 层级 | 技术 | 说明 |
|-----|------|-----|
| 前端UI | WPF (.NET 8) | 现代化桌面应用框架 |
| UI组件 | MaterialDesign | 美观的Material Design风格 |
| 图表 | LiveCharts2 | 高性能数据可视化 |
| 后端API | Python FastAPI | 高性能异步API框架 |
| 数据库 | SQLite | 轻量级本地数据库 |
| PDF解析 | pdfplumber | Python PDF表格提取 |
| Excel处理 | pandas/openpyxl | 数据处理与导入 |

## 📁 项目结构

```
GaokaoVolunteer/
├── GaokaoVolunteer.WPF/          # WPF主程序
│   ├── ViewModels/               # MVVM视图模型
│   ├── Views/                    # XAML视图
│   ├── Converters/               # 值转换器
│   └── Resources/                # 资源文件
├── GaokaoVolunteer.Core/         # 核心业务逻辑
│   └── Repositories/             # 仓储模式
├── GaokaoVolunteer.Models/       # 数据模型
├── GaokaoVolunteer.Services/     # 服务层
│   ├── DatabaseInitializer.cs    # 数据库初始化
│   ├── RecommendationService.cs  # 推荐服务
│   └── ...
├── PythonBackend/                # Python后端
│   ├── api_service.py            # FastAPI主服务
│   └── requirements.txt          # Python依赖
├── Database/                     # 数据库文件
│   └── gaokao.db
├── build.bat                     # 构建脚本
├── start.bat                     # 启动脚本
└── README.md
```

## 🚀 快速开始

### 环境要求
- Windows 10/11
- .NET 8.0 SDK
- Python 3.9+ (可选，用于PDF解析)

### 构建步骤

1. **克隆项目**
```bash
cd GaokaoVolunteer
```

2. **构建应用程序**
```bash
build.bat
```

3. **运行应用程序**
```bash
cd publish
start.bat
```

### 开发模式运行

```bash
# 启动Python后端
cd PythonBackend
pip install -r requirements.txt
python api_service.py

# 启动WPF应用程序 (在VS中或命令行)
dotnet run --project GaokaoVolunteer.WPF
```

## 📊 数据库结构

### 核心表

| 表名 | 说明 |
|-----|------|
| ScoreSegments | 一分一段表 |
| AdmissionLines | 投档线数据 |
| AdmissionPlans | 招生计划 |
| Universities | 院校信息 |
| Users | 用户信息 |
| StudentProfiles | 考生档案 |
| VolunteerSchemes | 志愿方案 |
| VolunteerItems | 志愿条目 |

## 🔧 配置说明

### 默认账号
- 用户名: `admin`
- 密码: `123456`

### 配置文件
应用配置存储在本地SQLite数据库中，首次运行自动初始化。

## 📝 使用流程

1. **导入基础数据**
   - 导入一分一段表（Excel）
   - 导入投档线数据
   - 解析招生计划PDF

2. **考生信息录入**
   - 输入高考分数
   - 系统自动计算位次

3. **生成志愿推荐**
   - 选择省份、科类
   - 点击"生成推荐"
   - 查看冲稳保三档结果

4. **保存志愿方案**
   - 调整志愿顺序
   - 保存方案
   - 导出Excel/PDF

## 🔒 安全与合规

- 数据本地存储，不上传云端
- 敏感信息加密存储
- 符合《个人信息保护法》要求
- 所有数据仅供参考，以官方公布为准

## 📈 后续规划

- [ ] 机器学习概率模型
- [ ] 更多省份数据适配
- [ ] 小程序/移动端适配
- [ ] 云端数据同步（可选）

## 📄 许可证

MIT License

## 👥 致谢

本项目参考了以下系统的优秀设计：
- 豆包高考志愿填报系统
- 知分选大学系统
- 湖南省高考志愿填报参考表

---

**注意**：本系统仅供学习参考使用，志愿填报请以各省教育考试院官方信息为准。
