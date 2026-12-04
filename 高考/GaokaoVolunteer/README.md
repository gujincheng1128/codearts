# 高考志愿填报系统 - WPF 桌面版

> **归档规则**: 所有 GaokaoVolunteer 相关条目归入本项目目录，项目完成后自动归档。

## 项目概述
基于微服务架构设计，融合多个参考系统的优点，打造一款功能完整、界面美观的 Windows 桌面应用程序。

## 当前进度 (~65%)

| 模块 | 状态 | 完成度 |
|------|------|--------|
| WPF前端框架 | ✅ | 100% |
| XAML绑定修复 | ✅ 20+处已修 | 95% |
| Python后端API | ✅ | 90% |
| Excel导入 | ✅ | 100% |
| PDF解析 v5 | ✅ 物理类7787条 | 70% |
| 数据库设计 | ✅ 973院校/2790专业组 | 100% |
| MaterialDesign | ✅ Dashboard已做 | 40% |
| 推荐算法 | 🔄 冲稳保分组 | 50% |
| 数据可视化 | 🔄 LiveCharts2 | 40% |

### 待完成 (P0)
- [ ] 实际启动测试（人工验证各页面）
- [ ] 完整历史类PDF（228页）解析入库
- [ ] 安装 Poppler
- [ ] WPF启动运行验证

### 待完成 (P1)
- [ ] VisualizationView 图表美化
- [ ] 导入投档线后优化推荐算法（精确概率）
- [ ] 志愿方案导出 Excel/PDF
- [ ] 移动端适配

### 进度日志
| 日期 | 文件 | 内容 |
|------|------|------|
| 04-21 04:55 | `_progress_20260421.md` | PDF解析v5开发 |
| 04-21 06:10 | `_progress_20260421_0610.md` | 全量解析启动 |
| 04-21 07:35 | `_progress_20260421_0735.md` | 物理类7787条完成 |
| 04-21 10:25 | `_progress_20260421_1025.md` | WPF前端集成 |
| 04-22 14:10 | `_progress_20260422_1410_wpf_binding_fix.md` | XAML绑定修复20+处 |

## 核心功能模块

### 1. 智能志愿推荐引擎
- 输入分数、位次、选科，自动匹配历年数据
- 冲稳保三档智能推荐
- 录取概率测算

### 2. 数据管理中心
- 一分一段表导入与查询
- 投档线数据管理
- 招生计划书解析（PDF/Excel）

### 3. 数据可视化
- 分数分布图表
- 历年趋势分析
- 专业热度排行

### 4. 用户系统
- 考生档案管理
- 志愿方案保存/导出
- 操作日志审计

## 技术栈
- **前端**: WPF (.NET 8) + MVVM
- **后端**: Python FastAPI (本地服务)
- **数据库**: SQLite (本地嵌入)
- **图表**: LiveCharts2
- **PDF解析**: Python + pdfplumber

## 项目结构
```
GaokaoVolunteer/
├── GaokaoVolunteer.WPF/          # WPF主程序
├── GaokaoVolunteer.Core/         # 核心业务逻辑
├── GaokaoVolunteer.Data/         # 数据访问层
├── GaokaoVolunteer.Models/       # 数据模型
├── GaokaoVolunteer.Services/     # 服务层
├── PythonBackend/                # Python后端服务
│   ├── api_service.py
│   ├── pdf_parser.py
│   ├── data_import.py
│   └── requirements.txt
└── Database/                     # 数据库文件
    └── gaokao.db
```

## 开发计划
1. 创建项目结构和基础框架
2. 实现数据库模型和初始化
3. 开发Python后端API
4. 实现WPF界面和ViewModel
5. 集成图表和数据可视化
6. 测试和打包
