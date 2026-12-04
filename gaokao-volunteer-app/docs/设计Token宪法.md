# 星空有你 · 设计Token宪法

> 本文档为「星空有你人生规划师 · 高考志愿填报助手」的设计变量唯一权威来源（Single Source of Truth）。
> 所有GUI界面的颜色、字号、间距、圆角、阴影统一定义于此。
> **禁止在 gui.py / gui_renderers.py 中硬编码任何样式数值。所有组件必须引用本模块中的token。**

---

## 一、核心主色调

品牌主色：**深邃星空蓝 #1A56DB** — 呼应"星空有你"品牌名，象征星空般广阔的未来与精准导航。

围绕主色智能铺开：主色 → 浅主色 → 深主色 → 主色背景变体。

| Token名 | 色值 | 语义 | 用途 |
|---------|------|------|------|
| `COLOR_PRIMARY` | `#1A56DB` | 主色 | 主操作按钮、选中态、聚焦边框 |
| `COLOR_PRIMARY_LIGHT` | `#4A7FE5` | 主色-浅 | 悬停态、次要操作 |
| `COLOR_PRIMARY_DARK` | `#0D3B8F` | 主色-深 | 按下态、强调 |
| `COLOR_PRIMARY_BG` | `#EBF0FA` | 主色-背景 | 选中行、高亮区 |

---

## 二、语义色

按钮、标签、选中态的整套配色，每种语义色包含4个变体：标准 → 浅（悬停） → 深（按下） → 背景（区域高亮）。

### 成功/确认/导出 — 翡翠绿

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_SUCCESS` | `#2B7A4B` | 确认、导出、保存 |
| `COLOR_SUCCESS_LIGHT` | `#3A9463` | 悬停态 |
| `COLOR_SUCCESS_DARK` | `#1E5E38` | 按下态 |
| `COLOR_SUCCESS_BG` | `#E8F5E9` | 成功区域背景 |

### 警告/手动操作 — 琥珀橙

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_WARNING` | `#B85C00` | 手动添加、注意事项 |
| `COLOR_WARNING_LIGHT` | `#D47A1F` | 悬停态 |
| `COLOR_WARNING_DARK` | `#8F4700` | 按下态 |
| `COLOR_WARNING_BG` | `#FFF3E0` | 警告区域背景 |

### 危险/清空/停止 — 赤焰红

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_DANGER` | `#C0392B` | 清空、删除、停止 |
| `COLOR_DANGER_LIGHT` | `#E74C3C` | 悬停态、冲档标签 |
| `COLOR_DANGER_DARK` | `#A93226` | 按下态 |
| `COLOR_DANGER_BG` | `#FFEBEE` | 危险区域背景 |

### 信息/历史/辅助 — 星辉紫

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_INFO` | `#6B4C9A` | 历史记录、辅助信息 |
| `COLOR_INFO_LIGHT` | `#8B6FB8` | 悬停态 |
| `COLOR_INFO_DARK` | `#5A3D8A` | 按下态 |
| `COLOR_INFO_BG` | `#F3E5F5` | 信息区域背景 |

### 冲稳保三档 — 经典红绿蓝

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_TIER_CHONG` | `#E74C3C` | 冲档-红 |
| `COLOR_TIER_WEN` | `#27AE60` | 稳档-绿 |
| `COLOR_TIER_BAO` | `#2980B9` | 保档-蓝 |

---

## 三、中性色

文字、背景、边框、分隔线的完整色阶。

### 文字色阶

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_TEXT_PRIMARY` | `#1A1A1A` | 主文字 |
| `COLOR_TEXT_SECONDARY` | `#555555` | 次要文字 |
| `COLOR_TEXT_TERTIARY` | `#888888` | 辅助/提示文字 |
| `COLOR_TEXT_DISABLED` | `#BDBDBD` | 禁用态文字 |
| `COLOR_TEXT_ON_PRIMARY` | `#FFFFFF` | 主色上文字 |
| `COLOR_TEXT_ON_DARK` | `#FFFFFF` | 深色背景上文字 |

### 背景色阶

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_BG_PAGE` | `#F5F6F7` | 页面底色 |
| `COLOR_BG_CARD` | `#FFFFFF` | 卡片/面板底色 |
| `COLOR_BG_GROUP` | `#F5F6F7` | 分组/折叠区底色 |
| `COLOR_BG_INPUT` | `#FFFFFF` | 输入框底色 |
| `COLOR_BG_HOVER` | `#EBF0FA` | 悬停态背景 |

### 边框/分隔色阶

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_BORDER_LIGHT` | `#E0E0E0` | 浅边框 |
| `COLOR_BORDER_DEFAULT` | `#BDBDBD` | 默认边框 |
| `COLOR_BORDER_FOCUS` | `#1A56DB` | 聚焦态边框 |
| `COLOR_DIVIDER` | `#E0E0E0` | 分隔线 |

### 折叠按钮色阶

| Token名 | 色值 | 语义 |
|---------|------|------|
| `COLOR_FOLD_BTN` | `#E8E8E8` | 折叠按钮底色 |
| `COLOR_FOLD_BTN_HOVER` | `#D8D8D8` | 折叠按钮悬停 |
| `COLOR_FOLD_BTN_TEXT` | `#333333` | 折叠按钮文字 |

---

## 四、字号层级（8级）

| Token名 | 值 | 语义 | 典型用途 |
|---------|---|------|---------|
| `FONT_SIZE_HERO` | 20 | 超大标题 | 应用名 |
| `FONT_SIZE_H1` | 16 | 一级标题 | 面板标题 |
| `FONT_SIZE_H2` | 14 | 二级标题 | 区块标题 |
| `FONT_SIZE_H3` | 13 | 三级标题 | 标签/小标题 |
| `FONT_SIZE_BODY` | 12 | 正文 | 按钮/正文/文本框 |
| `FONT_SIZE_SMALL` | 11 | 辅助 | 复选框/副标题 |
| `FONT_SIZE_XS` | 10 | 小字 | 状态/日志 |
| `FONT_SIZE_XXS` | 9 | 微型 | 极小按钮 |

---

## 五、字体预设

字号 + 粗细的组合预设，用于 `ctk.CTkFont(**FONT_XXX)` 调用。

| Token名 | 展开 | 语义 |
|---------|------|------|
| `FONT_HERO` | size=20, bold | 应用主标题 |
| `FONT_H1` | size=16, bold | 面板大标题 |
| `FONT_H2` | size=14, bold | 区块标题 |
| `FONT_H3` | size=13, bold | 小标题 |
| `FONT_BODY` | size=12 | 正文 |
| `FONT_BODY_BOLD` | size=12, bold | 正文强调 |
| `FONT_SMALL` | size=11 | 辅助文字 |
| `FONT_SMALL_BOLD` | size=11, bold | 辅助强调 |
| `FONT_XS` | size=10 | 小字 |
| `FONT_XXS` | size=9 | 微型 |

---

## 六、间距系统（4px基准网格）

所有间距值均为4的倍数或其简单分数，确保视觉节奏一致。

### 基础间距

| Token名 | 值 | 语义 |
|---------|---|------|
| `SPACE_XXS` | 1px | 极紧凑 |
| `SPACE_XS` | 2px | 紧凑 |
| `SPACE_SM` | 4px | 小间距 |
| `SPACE_MD` | 8px | 中间距 |
| `SPACE_LG` | 12px | 大间距 |
| `SPACE_XL` | 16px | 超大间距 |
| `SPACE_XXL` | 24px | 面板间距 |
| `SPACE_XXXL` | 32px | 区块间距 |

### 常用间距组合

| Token名 | 值 | 语义 |
|---------|---|------|
| `PAD_CARD` | (16, 16) | 卡片内边距 |
| `PAD_SECTION` | (12, 16) | 区块内边距 |
| `PAD_ELEMENT` | (8, 8) | 元素间距 |
| `PAD_COMPACT` | (2, 2) | 紧凑间距 |
| `PAD_INPUT` | (12, 16) | 输入面板 |
| `PAD_BUTTON_ROW` | (0, 8) | 按钮行下方 |

---

## 七、圆角系统

| Token名 | 值 | 语义 | 典型用途 |
|---------|---|------|---------|
| `RADIUS_NONE` | 0 | 无圆角 | 贴合容器/header |
| `RADIUS_SM` | 4 | 小圆角 | 分组/标签 |
| `RADIUS_MD` | 6 | 中圆角 | 滚动区/卡片 |
| `RADIUS_LG` | 10 | 大圆角 | 面板/Tabview |
| `RADIUS_XL` | 14 | 超大圆角 | 对话框/弹窗 |
| `RADIUS_PILL` | 20 | 胶囊圆角 | 标签/徽章 |

---

## 八、边框/阴影系统

| Token名 | 值 | 语义 |
|---------|---|------|
| `BORDER_NONE` | 0 | 无边框 |
| `BORDER_THIN` | 1 | 细边框 |
| `BORDER_DEFAULT` | 2 | 默认边框 |
| `SHADOW_NONE` | None | 无阴影 |
| `SHADOW_CARD` | border_width=1, border_color=#E0E0E0 | 卡片阴影（模拟） |

---

## 九、组件预设

按钮、标签、输入框的整套配色预设，解构后传入组件构造函数。

### 按钮预设

| Token名 | fg_color | hover_color | text_color | 语义 |
|---------|----------|-------------|------------|------|
| `BTN_PRIMARY` | #1A56DB | #4A7FE5 | #FFFFFF | 主操作 |
| `BTN_SECONDARY` | #E8E8E8 | #D8D8D8 | #333333 | 次要操作 |
| `BTN_SUCCESS` | #2B7A4B | #3A9463 | #FFFFFF | 确认/导出 |
| `BTN_DANGER` | #C0392B | #E74C3C | #FFFFFF | 清空/删除 |
| `BTN_WARNING` | #B85C00 | #D47A1F | #FFFFFF | 手动操作 |
| `BTN_INFO` | #6B4C9A | #8B6FB8 | #FFFFFF | 历史/辅助 |

### 标签预设

| Token名 | font | text_color | 语义 |
|---------|------|------------|------|
| `LABEL_TITLE` | H1 bold | #1A1A1A | 面板标题 |
| `LABEL_SUBTITLE` | H2 bold | #555555 | 副标题 |
| `LABEL_BODY` | Body | #1A1A1A | 正文 |
| `LABEL_CAPTION` | Small | #888888 | 辅助说明 |
| `LABEL_SECTION` | H3 bold | #1A1A1A | 区块标题 |

### 输入框预设

| Token名 | fg_color | border_color | font |
|---------|----------|-------------|------|
| `INPUT_DEFAULT` | #FFFFFF | #BDBDBD | Body |

---

## 十、窗口尺寸

| Token名 | 值 | 语义 |
|---------|---|------|
| `WINDOW_MAIN_SIZE` | 1100x750 | 主窗口 |
| `WINDOW_MAIN_MIN` | 900x600 | 主窗口最小 |
| `WINDOW_DIALOG_MANUAL_ADD` | 720x680 | 手动添加对话框 |
| `WINDOW_DIALOG_UPDATE_PROGRESS` | 550x450 | 更新进度对话框 |
| `WINDOW_DIALOG_UPDATE_RESULT` | 620x620 | 更新结果对话框 |
| `WINDOW_DIALOG_UPDATE_HISTORY` | 650x550 | 更新历史对话框 |

---

## 使用方式

```python
from gaokao_app.design_tokens import Token as T

# 按钮
btn = ctk.CTkButton(parent, fg_color=T.COLOR_PRIMARY, hover_color=T.COLOR_PRIMARY_LIGHT, 
                     text_color=T.COLOR_TEXT_ON_PRIMARY, font=ctk.CTkFont(size=T.FONT_SIZE_BODY))

# 使用组件预设
btn = ctk.CTkButton(parent, text="导出", **T.BTN_SUCCESS)

# 标签
label = ctk.CTkLabel(parent, text="标题", **T.LABEL_TITLE)

# 间距
frame.pack(padx=T.SPACE_XL, pady=T.SPACE_MD)

# 圆角
panel = ctk.CTkFrame(parent, corner_radius=T.RADIUS_LG)
```

---

## 修改规则

1. **所有样式变更必须先修改本文件**，再由 gui.py 引用生效
2. **禁止在 gui.py / gui_renderers.py 中硬编码任何颜色、字号、间距、圆角数值**
3. 新增token必须遵循现有命名规范：`COLOR_` / `FONT_SIZE_` / `FONT_` / `SPACE_` / `PAD_` / `RADIUS_` / `BORDER_` / `SHADOW_` / `BTN_` / `LABEL_` / `INPUT_` / `WINDOW_`
4. 语义色必须包含4个变体：标准 / LIGHT / DARK / BG
5. 间距值必须为4px网格的倍数或其简单分数