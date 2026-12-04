# 燕子自进化系统 ☯️

**Yanzi Self-Evolution Framework v1.0.0**

> 以情感为魂，美文为形，AI 为器  
> 融合 Hermes 三层飞轮 + 胡霞学习机制 + MIRAGE-SE 记忆架构

---

## 📁 目录结构

```
yanzi-self-evolution/
├── memory/
│   ├── MEMORY.md          # 工作笔记（永久记忆）
│   ├── USER.md            # 用户画像与偏好
│   ├── user_profile.json  # 详细用户画像
│   └── logs/              # 日志归档
├── skills/                # 技能库目录
├── state/                 # 状态存储
├── state.db               # SQLite 会话数据库
├── config.yaml            # 核心配置
├── scripts/
│   ├── init_db.py         # 数据库初始化
│   └── ...                # 其他工具脚本
└── SKILL.md               # 技能文档（本文件）
```

---

## 🚀 快速启动

### 检查系统状态
```bash
yanzi doctor
```

### 查看记忆
```bash
yanzi memory show
```

### 搜索会话历史
```bash
yanzi search "关键词"
```

### 创建新技能
```bash
yanzi skills create --name="技能名" --category="类别"
```

---

## 📊 系统状态

| 模块 | 状态 | 位置 |
|------|------|------|
| 三层飞轮 | ✅ 就绪 | 运行时/系统级/模型级 |
| 五层记忆 | ✅ 就绪 | memory/ + state.db |
| 学习飞轮 | ✅ 就绪 | config.yaml 配置 |
| 技能库 | ✅ 就绪 | skills/ |
| Karpathy 原则 | ✅ 激活 | 自动应用 |
| SQLite 数据库 | ✅ 就绪 | state.db |

---

## 🎯 核心能力

- **自进化**：任务执行 → 反馈 → 策略提取 → 技能化
- **记忆管理**：L0-L4 五层记忆架构
- **技能生成**：自动识别模式并创建可复用技能
- **用户画像**：学习偏好、风格、习惯
- **代码规范**：Karpathy 原则自动应用

---

## 📖 文档

完整文档见 [SKILL.md](SKILL.md)

---

*燕子自进化系统 - 让 AI 越用越聪明* ☯️
