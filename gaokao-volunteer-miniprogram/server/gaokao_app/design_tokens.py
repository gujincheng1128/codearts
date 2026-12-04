"""
高考志愿填报助手 - 设计Token（设计宪法）

所有GUI界面的颜色、字号、间距、圆角、阴影统一定义于此。
禁止在gui.py/gui_renderers.py中硬编码任何样式数值。
所有组件必须引用本模块中的token。

使用方式：
    from gaokao_app.design_tokens import Token as T
    button = ctk.CTkButton(parent, fg_color=T.COLOR_PRIMARY, font=T.FONT_BODY)
"""
from __future__ import annotations

# ═══════════════════════════════════════════════════════════════
# 一、核心主色调
# 主色：深邃星空蓝 #1A56DB — 呼应"星空有你"品牌名
# 围绕主色智能铺开：主色→浅主色→深主色→主色透明度变体
# ═══════════════════════════════════════════════════════════════

COLOR_PRIMARY = "#1A56DB"          # 主色-深邃星空蓝
COLOR_PRIMARY_LIGHT = "#4A7FE5"    # 主色-浅（悬停态/次要操作）
COLOR_PRIMARY_DARK = "#0D3B8F"     # 主色-深（按下态/强调）
COLOR_PRIMARY_BG = "#EBF0FA"       # 主色-背景（选中行/高亮区）

# ═══════════════════════════════════════════════════════════════
# 二、语义色（按钮、标签、选中态整套配色）
# ═══════════════════════════════════════════════════════════════

# 成功/确认/导出 — 翡翠绿
COLOR_SUCCESS = "#2B7A4B"
COLOR_SUCCESS_LIGHT = "#3A9463"
COLOR_SUCCESS_DARK = "#1E5E38"
COLOR_SUCCESS_BG = "#E8F5E9"

# 警告/手动操作 — 琥珀橙
COLOR_WARNING = "#B85C00"
COLOR_WARNING_LIGHT = "#D47A1F"
COLOR_WARNING_DARK = "#8F4700"
COLOR_WARNING_BG = "#FFF3E0"

# 危险/清空/停止 — 赤焰红
COLOR_DANGER = "#C0392B"
COLOR_DANGER_LIGHT = "#E74C3C"
COLOR_DANGER_DARK = "#A93226"
COLOR_DANGER_BG = "#FFEBEE"

# 信息/历史/辅助 — 星辉紫
COLOR_INFO = "#6B4C9A"
COLOR_INFO_LIGHT = "#8B6FB8"
COLOR_INFO_DARK = "#5A3D8A"
COLOR_INFO_BG = "#F3E5F5"

# 冲稳保三档 — 经典红绿蓝
COLOR_TIER_CHONG = "#E74C3C"       # 冲档-红
COLOR_TIER_WEN = "#27AE60"         # 稳档-绿
COLOR_TIER_BAO = "#2980B9"         # 保档-蓝

# ═══════════════════════════════════════════════════════════════
# 三、中性色（文字、背景、边框、分隔线）
# ═══════════════════════════════════════════════════════════════

COLOR_TEXT_PRIMARY = "#1A1A1A"      # 主文字
COLOR_TEXT_SECONDARY = "#555555"    # 次要文字
COLOR_TEXT_TERTIARY = "#888888"     # 辅助/提示文字
COLOR_TEXT_DISABLED = "#BDBDBD"     # 禁用态文字
COLOR_TEXT_ON_PRIMARY = "#FFFFFF"   # 主色上文字
COLOR_TEXT_ON_DARK = "#FFFFFF"      # 深色背景上文字

COLOR_BG_PAGE = "#F5F6F7"          # 页面底色
COLOR_BG_CARD = "#FFFFFF"           # 卡片/面板底色
COLOR_BG_GROUP = "#F5F6F7"         # 分组/折叠区底色
COLOR_BG_INPUT = "#FFFFFF"          # 输入框底色
COLOR_BG_HOVER = "#EBF0FA"         # 悬停态背景

COLOR_BORDER_LIGHT = "#E0E0E0"     # 浅边框
COLOR_BORDER_DEFAULT = "#BDBDBD"    # 默认边框
COLOR_BORDER_FOCUS = "#1A56DB"      # 聚焦态边框

COLOR_DIVIDER = "#E0E0E0"          # 分隔线

COLOR_FOLD_BTN = "#E8E8E8"         # 折叠按钮底色
COLOR_FOLD_BTN_HOVER = "#D8D8D8"   # 折叠按钮悬停
COLOR_FOLD_BTN_TEXT = "#333333"     # 折叠按钮文字

# ═══════════════════════════════════════════════════════════════
# 四、字号层级（8级）
# ═══════════════════════════════════════════════════════════════

FONT_SIZE_HERO = 20                # 超大标题（应用名）
FONT_SIZE_H1 = 16                  # 一级标题（面板标题）
FONT_SIZE_H2 = 14                  # 二级标题（区块标题）
FONT_SIZE_H3 = 13                  # 三级标题（标签/小标题）
FONT_SIZE_BODY = 12                 # 正文/按钮
FONT_SIZE_SMALL = 11                # 辅助标签/复选框
FONT_SIZE_XS = 10                   # 状态/日志/小字
FONT_SIZE_XXS = 9                   # 微型按钮

# ═══════════════════════════════════════════════════════════════
# 五、字体预设（字号+粗细组合）
# ═══════════════════════════════════════════════════════════════

# 使用时: ctk.CTkFont(**FONT_HERO)
FONT_HERO = {"size": FONT_SIZE_HERO, "weight": "bold"}
FONT_H1 = {"size": FONT_SIZE_H1, "weight": "bold"}
FONT_H2 = {"size": FONT_SIZE_H2, "weight": "bold"}
FONT_H3 = {"size": FONT_SIZE_H3, "weight": "bold"}
FONT_BODY = {"size": FONT_SIZE_BODY}
FONT_BODY_BOLD = {"size": FONT_SIZE_BODY, "weight": "bold"}
FONT_SMALL = {"size": FONT_SIZE_SMALL}
FONT_SMALL_BOLD = {"size": FONT_SIZE_SMALL, "weight": "bold"}
FONT_XS = {"size": FONT_SIZE_XS}
FONT_XXS = {"size": FONT_SIZE_XXS}

# ═══════════════════════════════════════════════════════════════
# 六、间距系统（4px基准网格）
# ═══════════════════════════════════════════════════════════════

SPACE_XXS = 1                      # 1px - 极紧凑
SPACE_XS = 2                       # 2px - 紧凑
SPACE_SM = 4                       # 4px - 小间距
SPACE_MD = 8                       # 8px - 中间距
SPACE_LG = 12                      # 12px - 大间距
SPACE_XL = 16                      # 16px - 超大间距
SPACE_XXL = 24                     # 24px - 面板间距
SPACE_XXXL = 32                    # 32px - 区块间距

# 常用组合
PAD_CARD = (SPACE_XL, SPACE_XL)            # 卡片内边距 (16, 16)
PAD_SECTION = (SPACE_LG, SPACE_XL)         # 区块内边距 (12, 16)
PAD_ELEMENT = (SPACE_MD, SPACE_MD)          # 元素间距 (8, 8)
PAD_COMPACT = (SPACE_XS, SPACE_XS)         # 紧凑间距 (2, 2)
PAD_INPUT = (SPACE_LG, SPACE_XL)           # 输入面板 (12, 16)
PAD_BUTTON_ROW = (0, SPACE_MD)             # 按钮行下方 (0, 8)

# ═══════════════════════════════════════════════════════════════
# 七、圆角系统
# ═══════════════════════════════════════════════════════════════

RADIUS_NONE = 0                    # 无圆角（贴合容器）
RADIUS_SM = 4                      # 小圆角（分组/标签）
RADIUS_MD = 6                      # 中圆角（滚动区/卡片）
RADIUS_LG = 10                     # 大圆角（面板/Tabview）
RADIUS_XL = 14                     # 超大圆角（对话框/弹窗）
RADIUS_PILL = 20                   # 胶囊圆角（标签/徽章）

# ═══════════════════════════════════════════════════════════════
# 八、阴影/边框系统
# ═══════════════════════════════════════════════════════════════

BORDER_NONE = 0                    # 无边框
BORDER_THIN = 1                    # 细边框
BORDER_DEFAULT = 2                 # 默认边框

SHADOW_NONE = None                 # 无阴影（Tkinter无原生阴影）
SHADOW_CARD = {"border_width": BORDER_THIN, "border_color": COLOR_BORDER_LIGHT}

# ═══════════════════════════════════════════════════════════════
# 九、组件预设（按钮/标签/输入框整套配色）
# ═══════════════════════════════════════════════════════════════

# 主操作按钮
BTN_PRIMARY = {
    "fg_color": COLOR_PRIMARY,
    "hover_color": COLOR_PRIMARY_LIGHT,
    "text_color": COLOR_TEXT_ON_PRIMARY,
    "font": FONT_BODY,
}

# 次要操作按钮
BTN_SECONDARY = {
    "fg_color": COLOR_FOLD_BTN,
    "hover_color": COLOR_FOLD_BTN_HOVER,
    "text_color": COLOR_FOLD_BTN_TEXT,
    "font": FONT_BODY,
}

# 成功/确认按钮
BTN_SUCCESS = {
    "fg_color": COLOR_SUCCESS,
    "hover_color": COLOR_SUCCESS_LIGHT,
    "text_color": COLOR_TEXT_ON_PRIMARY,
    "font": FONT_BODY,
}

# 危险/清空按钮
BTN_DANGER = {
    "fg_color": COLOR_DANGER,
    "hover_color": COLOR_DANGER_LIGHT,
    "text_color": COLOR_TEXT_ON_PRIMARY,
    "font": FONT_BODY,
}

# 警告按钮
BTN_WARNING = {
    "fg_color": COLOR_WARNING,
    "hover_color": COLOR_WARNING_LIGHT,
    "text_color": COLOR_TEXT_ON_PRIMARY,
    "font": FONT_BODY,
}

# 信息按钮
BTN_INFO = {
    "fg_color": COLOR_INFO,
    "hover_color": COLOR_INFO_LIGHT,
    "text_color": COLOR_TEXT_ON_PRIMARY,
    "font": FONT_BODY,
}

# 标签预设
LABEL_TITLE = {"font": FONT_H1, "text_color": COLOR_TEXT_PRIMARY}
LABEL_SUBTITLE = {"font": FONT_H2, "text_color": COLOR_TEXT_SECONDARY}
LABEL_BODY = {"font": FONT_BODY, "text_color": COLOR_TEXT_PRIMARY}
LABEL_CAPTION = {"font": FONT_SMALL, "text_color": COLOR_TEXT_TERTIARY}
LABEL_SECTION = {"font": FONT_H3, "text_color": COLOR_TEXT_PRIMARY}

# 输入框预设
INPUT_DEFAULT = {
    "fg_color": COLOR_BG_INPUT,
    "border_color": COLOR_BORDER_DEFAULT,
    "font": FONT_BODY,
}

# ═══════════════════════════════════════════════════════════════
# 十、窗口尺寸
# ═══════════════════════════════════════════════════════════════

WINDOW_MAIN_SIZE = "1100x750"
WINDOW_MAIN_MIN = "900x600"
WINDOW_DIALOG_MANUAL_ADD = "720x680"
WINDOW_DIALOG_UPDATE_PROGRESS = "550x450"
WINDOW_DIALOG_UPDATE_RESULT = "620x620"
WINDOW_DIALOG_UPDATE_HISTORY = "650x550"


class _TokenMeta(type):
    """Token元类：类属性访问时动态代理到模块级常量。"""
    def __getattr__(cls, name):
        import sys
        module = sys.modules[__name__]
        try:
            return getattr(module, name)
        except AttributeError as err:
            raise AttributeError(f"Token 无属性 '{name}'") from err


class Token(metaclass=_TokenMeta):
    """设计Token快捷访问类 — 动态代理模块级常量，零重复代码。

    使用方式:
        from gaokao_app.design_tokens import Token as T
        ctk.CTkButton(parent, fg_color=T.COLOR_PRIMARY, **T.BTN_PRIMARY)
    """