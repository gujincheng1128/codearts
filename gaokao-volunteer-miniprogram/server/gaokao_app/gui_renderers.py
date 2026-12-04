"""
高考志愿填报助手 - GUI 文本渲染工具

提供纯函数，将录取数据渲染为可展示的文本格式。
与 GaokaoApp 实例解耦，供详情Tab、对比Tab、导出模块共同调用。
"""
from __future__ import annotations

from .config import __app_name__, __version__
from .utils import analyze_trend, extract_major_data

SEPARATOR = "═" * 60
SECTION_DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"


def render_trend_lines(years: list, values: dict, data_type: str) -> str:
    """渲染趋势分析文本（分数/位次同比变化 + 3年/5年趋势）。

    years: 年份列表（无序）
    values: {year: value} 字典
    data_type: "分数" 或 "位次"
    """
    text = ""
    sorted_years = sorted(years, reverse=True)
    if len(sorted_years) >= 2:
        this_year, last_year = sorted_years[0], sorted_years[1]
        this_val = values.get(this_year)
        last_val = values.get(last_year)
        if isinstance(this_val, (int, float)) and isinstance(last_val, (int, float)):
            diff = this_val - last_val
            if data_type == "位次":
                icon = "↓" if diff > 0 else "↑" if diff < 0 else "→"
            else:
                icon = "↑" if diff > 0 else "↓" if diff < 0 else "→"
            unit = "位" if data_type == "位次" else "分"
            text += f"    同比变化（{last_year}→{this_year}）：{icon} {abs(diff)}{unit}"
            if last_val > 0:
                text += f" ({diff / last_val * 100:+.1f}%)"
            text += "\n"
    if len(sorted_years) >= 3:
        recent = sorted_years[:3]
        trend_vals = [values.get(y, 0) for y in recent]
        text += f"    3年趋势：{analyze_trend(recent, trend_vals, data_type)}\n"
    if len(sorted_years) >= 5:
        recent = sorted_years[:5]
        trend_vals = [values.get(y, 0) for y in recent]
        text += f"    5年趋势：{analyze_trend(recent, trend_vals, data_type)}\n"
    return text


def render_school_detail_text(s: dict, school_name_map: dict, mt_data: dict) -> str:
    """渲染单所院校详情文本，供详情Tab和对比Tab共用。

    s: 方案条目（含 school/city/nature/scores/ranks 等字段）
    school_name_map: 院校名称→院校信息映射
    mt_data: major_toudang 数据（黑龙江）
    """
    from .utils import build_school_facts, build_school_tags

    school_name = s.get('school', '')
    tags = build_school_tags(s)
    diff_val = s.get('diff', 0)
    rank_ratio = s.get('rank_ratio')
    if rank_ratio:
        diff_str = f"位次比{rank_ratio:.2f}"
    else:
        diff_str = f"{diff_val:+d}" if isinstance(diff_val, int) else f"{diff_val:.2f}"
    text = (f"    代码：{s.get('school_code', '')}  |  所在地：{s.get('city', '未知')}  |  "
            f"性质：{s.get('nature', '未知')}  |  标签：{tags}\n"
            f"    批次：{s.get('batch', '未知')}  |  分差：{diff_str}  |  概率：{s.get('probability', '')}\n")

    school_info = school_name_map.get(school_name, {})
    # v3.13.58：已停办/已更名/无数据院校给出显式警示，防止误填
    if school_info.get("status_note"):
        text += f"    ⚠️ {school_info['status_note']}\n"
    # v3.13.60：建校年份 / 掌上志愿码与排名 / 学科规模 / 社会排名 / 占地 / 邮编邮箱
    # 统一走 utils.build_school_facts（无数据不出条目）。
    # 同时移除 `campus_info` 渲染 —— 该键在 school_database 中 0/3046 从未存在（死读）。
    for label, value in build_school_facts(school_info):
        text += f"    {label}：{value}\n"
    if school_info.get("website"):
        text += f"    招生官网：{school_info['website']}\n"
    if school_info.get("phone"):
        text += f"    招生电话：{school_info['phone']}\n"
    if s.get("group"):
        text += f"    专业组：{s['group']}\n"
    if s.get("subject_req"):
        text += f"    选科要求：{s['subject_req']}\n"
    if s.get("special"):
        text += f"    特殊类型：{s['special']}\n"

    major_data = extract_major_data(school_name, mt_data)
    if major_data:
        text += "    开设专业及历年分数：\n"
        sorted_majors = sorted(major_data.keys())[:8]
        for major_name in sorted_majors:
            md = major_data[major_name]
            sorted_years = sorted(md["years"].keys(), reverse=True)
            year_info = [f"{y}年:{md['years'][y]['min']}分({md['years'][y]['min_section']}位)"
                         for y in sorted_years[:3]]
            text += f"      - {major_name}：{' | '.join(year_info)}\n"
            score_vals = {y: md["years"][y]["min"] for y in sorted_years}
            text += render_trend_lines(sorted_years, score_vals, "分数")
        if len(major_data) > 8:
            text += f"      - ...等{len(major_data)}个专业\n"

    scores_dict = s.get("scores", {})
    ranks_dict = s.get("ranks", {})
    if scores_dict:
        sorted_years = sorted(scores_dict.keys(), reverse=True)
        year_parts = [f"{y}年:{scores_dict[y]}分" for y in sorted_years]
        text += f"    历年分数：{' | '.join(year_parts[:5])}\n"
        text += render_trend_lines(sorted_years, scores_dict, "分数")
    if ranks_dict:
        sorted_years = sorted(ranks_dict.keys(), reverse=True)
        rank_parts = [f"{y}年:{ranks_dict[y]}" for y in sorted_years]
        text += f"    历年位次：{' | '.join(rank_parts[:5])}\n"
        text += render_trend_lines(sorted_years, ranks_dict, "位次")

    return text


def render_section_text(title: str, sections: list[tuple[str, str]]) -> str:
    """通用政策/指南面板文本渲染器。

    title: 面板标题
    sections: [(小标题, 内容)] 列表
    """
    text = f"{SEPARATOR}\n  {title}\n{SEPARATOR}\n\n"
    for subtitle, content in sections:
        text += f"━━━ {subtitle} ━━━\n\n{content}\n\n"
    text += SEPARATOR + "\n"
    return text


def render_welcome_text() -> str:
    """渲染欢迎页文本（含版本信息和更新日志摘要）。"""
    return f"""
{SEPARATOR}
    {__app_name__} v{__version__}
    位次法 · IQR自适应阈值 · 线差分析 · 风险校验
{SEPARATOR}

使用步骤：
  1. 选择省份 → 自动适配高考模式和科类选项
  2. 输入分数和位次 → 位次比分数更准确
  3. 选择科类和选科 → 自动匹配可用专业
  4. 设置偏好 → 民办/公办、冲稳保比例
  5. 生成方案 → 一键出冲稳保志愿表 + 风险校验

核心方法论：
  ● 位次法：看排名比看分数更重要，位次跨年稳定
  ● IQR自适应阈值：根据省份波动性自动调整冲稳保参数
  ● 通胀校正：高通胀省份（如黑龙江+66分）自动补偿
  ● 线差分析：直观展示考生分数与批次控制线差距
  ● 风险校验：自动检测方案结构风险（保底不足/冲刺过多）
  ● 降级策略：无数据省份自动借用相邻省阈值

数据说明：
  ● 内置31省高考模式配置 + IQR阈值参数
  ● 黑龙江省2020-2025年投档线（专业组+院校级）
  ● 黑龙江省2020-2026年一分一段表
  ● 院校数据库：2991所院校基础信息（来源：gaokao.cn）
  ● 支持导入外部数据、联网补全数据
  ● 内置12种选科组合的专业覆盖率参考
  ● 张雪峰专业推荐（22个专业 + 7个天坑 + 行业缺口）
  ● 招生政策大全 + 志愿填报指南 + 院校深度分析
  ● 高考备考与心理健康调节指南
  ● 31省教育考试院官网映射（免责声明按省份动态渲染）
  ● 法务声明文案集（B/C/D + 最终结论，逐字使用）
  ● k值位次比冲稳保算法（IQR 的补充方法）
  ● 承诺性词汇黑名单合规自检

⚠️ 重要提醒：
  ● 所有推荐基于往年数据，今年可能波动
  ● 建议最终以省考试院官方系统为准
  ● 请查阅目标院校最新招生章程
"""



def _render_campus_info(campus_info: dict) -> str:
    """【已停用 v3.13.60】渲染校区信息文本。

    保留函数体仅为兼容历史调用方；`school_database.all[].campus_info`
    实测覆盖 **0/3046**（从未写入过），因此该渲染路径实际从不产出内容。
    新的院校信息展示统一走 `utils.build_school_facts()`。
    """
    if not isinstance(campus_info, dict):
        return ""
    text = ""
    if campus_info.get("has_campus"):
        campuses = campus_info.get("campuses", [])
        text += f"    校区数量：{len(campuses)}个\n"
        for campus in campuses[:3]:
            if not isinstance(campus, dict):
                continue
            addr = campus.get('address', '')
            trunc = addr[:50] + ('...' if len(addr) > 50 else '')
            text += f"    - {campus.get('name', '')}：{trunc}\n"
        if len(campuses) > 3:
            text += f"    - ...等{len(campuses)}个校区\n"
    elif campus_info.get("campuses"):
        campuses = campus_info["campuses"]
        if isinstance(campuses, list) and campuses:
            campus = campuses[0]
            if isinstance(campus, dict):
                addr = campus.get('address', '')
                trunc = addr[:50] + ('...' if len(addr) > 50 else '')
                text += f"    校区：{campus.get('name', '')} - {trunc}\n"
    return text