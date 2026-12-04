"""
高考志愿填报助手 - Word 文档导出模块

将冲稳保方案导出为格式化的 .docx 文件，包含：
  - 法务声明、考生信息、阈值参数
  - 冲/稳/保三档院校表格
  - 院校详情（专业历年分数/位次趋势分析）
  - 综合建议与免责声明

python-docx 采用延迟导入，避免未安装时导致整个应用启动崩溃。
趋势分析逻辑与 gui_renderers.py 共用 _analyze_yearly_trend 方法。
"""
from __future__ import annotations


import logging
from datetime import datetime as _datetime
from types import SimpleNamespace
from typing import Optional

from .config import LEGAL_DISCLAIMERS, render_disclaimer
from .utils import analyze_trend

logger = logging.getLogger(__name__)

_DOCX_AVAILABLE: Optional[bool] = None


def is_docx_available() -> bool:
    """检查 python-docx 是否可用"""
    global _DOCX_AVAILABLE
    if _DOCX_AVAILABLE is None:
        try:
            import docx  # noqa: F401
            _DOCX_AVAILABLE = True
        except ImportError:
            _DOCX_AVAILABLE = False
            logger.warning("python-docx 未安装，Word导出功能不可用")
    return _DOCX_AVAILABLE


def export_plan_to_docx(plan: dict, output_path: str, include_detail: bool = True):
    """导出志愿方案为 Word 文档。

    plan          : 引擎生成的方案字典
    output_path   : 输出 .docx 文件路径
    include_detail: 是否包含院校详情章节
    """
    if not is_docx_available():
        raise RuntimeError("python-docx 未安装，无法导出Word文档。请运行: pip install python-docx")
    if not isinstance(plan, dict):
        raise ValueError("plan 参数必须为字典")
    if not plan:
        raise ValueError("plan 参数不能为空字典")
    required_keys = {"province", "category", "rush", "stable", "safe"}
    missing = required_keys - set(plan.keys())
    if missing:
        raise ValueError(f"plan 缺少必要字段: {', '.join(sorted(missing))}")
    if not output_path:
        raise ValueError("output_path 不能为空")

    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn

    D = SimpleNamespace(
        Document=Document, Pt=Pt, Cm=Cm, RGBColor=RGBColor,
        WD_TABLE_ALIGNMENT=WD_TABLE_ALIGNMENT,
        WD_ALIGN_PARAGRAPH=WD_ALIGN_PARAGRAPH, qn=qn,
    )

    try:
        doc = D.Document()
        _setup_styles(doc, D)
        _add_title(doc, D)
        _add_legal_disclaimer(doc, plan, D)
        _add_student_info(doc, plan, D)
        _add_thresholds(doc, plan, D)
        _add_tier_tables(doc, plan, D)
        if include_detail:
            _add_school_details(doc, plan, D)
        _add_suggestions(doc, plan, D)
        _add_final_disclaimer(doc, plan, D)
        doc.save(output_path)
    except Exception as e:
        logger.exception("导出Word文档失败")
        raise RuntimeError(f"导出Word文档失败: {e}") from e


# ────────────── 内部格式化函数 ──────────────

def _fmt_diff(val) -> str:
    """安全格式化分差：支持 int/float/字符串，异常时返回 '-'。"""
    try:
        if isinstance(val, int):
            return f"{val:+d}"
        elif isinstance(val, float):
            return f"{val:.2f}"
        else:
            n = int(val)
            return f"{n:+d}"
    except (TypeError, ValueError):
        return "-"


def _str_or_empty(val) -> str:
    """安全转字符串，None 返回空串。"""
    return "" if val is None else str(val)

def _setup_styles(doc, D):
    style = doc.styles["Normal"]
    style.font.name = "微软雅黑"
    style.font.size = D.Pt(10.5)
    style.element.rPr.rFonts.set(D.qn("w:eastAsia"), "微软雅黑")


def _add_title(doc, D):
    title = doc.add_heading("星空有你人生规划师 · 高考志愿填报分析报告", level=0)
    title.alignment = D.WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.color.rgb = D.RGBColor(0x1A, 0x56, 0xDB)

    sub = doc.add_paragraph()
    sub.alignment = D.WD_ALIGN_PARAGRAPH.CENTER
    run = sub.add_run(f"生成时间：{_datetime.now().strftime('%Y-%m-%d %H:%M')}")
    run.font.size = D.Pt(9)
    run.font.color.rgb = D.RGBColor(0x88, 0x88, 0x88)
    doc.add_paragraph()


def _add_legal_disclaimer(doc, plan, D):
    """首屏法务声明 C（来自 gaokao-zhiyuan-assistant，逐字使用，按省份渲染）。"""

    province = plan.get("province", "") if isinstance(plan, dict) else ""
    text = render_disclaimer(LEGAL_DISCLAIMERS["C_volunteer_disclaimer"], province)
    box = doc.add_paragraph()
    run = box.add_run(text)
    run.font.size = D.Pt(9)
    run.font.color.rgb = D.RGBColor(0xC0, 0x39, 0x2B)
    run.bold = True
    doc.add_paragraph()


def _build_eq_text(plan: dict) -> str:
    """构建同比等分文本"""
    eq_scores = plan.get("_eq_scores")
    if eq_scores:
        return "  ".join(f"{y}年={s}分" for y, s in sorted(eq_scores.items(), reverse=True))
    engine = plan.get("_engine")
    if not engine or not plan.get("_rank"):
        return ""
    try:
        eq_scores = engine.get_equivalent_scores(
            plan.get("province", ""), plan.get("category", ""),
            int(plan.get("_score", 0)), "2026"
        )
        if eq_scores:
            return "  ".join(f"{y}年={s}分" for y, s in sorted(eq_scores.items(), reverse=True))
    except (ValueError, TypeError, AttributeError):
        pass
    return ""


def _add_student_info(doc, plan, D):
    h = doc.add_heading("一、考生信息", level=1)
    _style_heading(h, D)

    eq_text = _build_eq_text(plan)
    compare_years = plan.get("_compare_years", [])
    compare_years_text = "、".join(compare_years) if compare_years else ""
    region_text = plan.get("_region_prefs", "")
    major_text = plan.get("_major_prefs", "")

    extra = 0
    if compare_years_text:
        extra += 1
    if eq_text:
        extra += 1
    if region_text:
        extra += 1
    if major_text:
        extra += 1
    info = doc.add_table(rows=5 + extra, cols=2, style="Light Shading Accent 1")
    info.columns[0].width = D.Cm(3.5)
    info.columns[1].width = D.Cm(10)

    fields = [("省份", "province"), ("科类", "category"), ("分数", "_score"),
              ("位次", "_rank"), ("评估模式", "mode")]
    for i, (label, key) in enumerate(fields):
        info.rows[i].cells[0].text = label
        info.rows[i].cells[1].text = str(plan.get(key, ""))

    row_idx = 5
    if compare_years_text:
        info.rows[row_idx].cells[0].text = "对比年份"
        info.rows[row_idx].cells[1].text = compare_years_text
        row_idx += 1
    if eq_text:
        info.rows[row_idx].cells[0].text = "对比年折算分"
        info.rows[row_idx].cells[1].text = eq_text
        row_idx += 1
    if region_text:
        info.rows[row_idx].cells[0].text = "地域偏好"
        info.rows[row_idx].cells[1].text = region_text
        row_idx += 1
    if major_text:
        info.rows[row_idx].cells[0].text = "专业偏好"
        info.rows[row_idx].cells[1].text = major_text

    doc.add_paragraph()


def _add_thresholds(doc, plan, D):
    h = doc.add_heading("二、自适应阈值参数", level=1)
    _style_heading(h, D)

    t = plan.get("thresholds", {})
    th = doc.add_table(rows=5, cols=2, style="Light Shading Accent 1")
    th.columns[0].width = D.Cm(5)
    th.columns[1].width = D.Cm(8.5)

    for i, (label, key, fmt) in enumerate([
        ("波动性等级", "volatility", "{}"),
        ("冲刺区间", "rush", "分数 > 去年线 +{}分"),
        ("稳妥区间", "stable_range", "分数在去年线 ±{}分"),
        ("保底区间", "safe", "分数 < 去年线 {}分"),
        ("通胀校正", "inflation_adj", "+{}分"),
    ]):
        th.rows[i].cells[0].text = label
        th.rows[i].cells[1].text = fmt.format(t.get(key, ""))

    doc.add_paragraph()


def _add_tier_tables(doc, plan, D):
    h = doc.add_heading("三、志愿填报方案", level=1)
    _style_heading(h, D)

    for tier_title, tier_key in [
        ("冲刺志愿（录取概率 40-60%）", "rush"),
        ("稳妥志愿（录取概率 70-85%）", "stable"),
        ("保底志愿（录取概率 90%+）", "safe"),
    ]:
        items = plan.get(tier_key, [])
        if not isinstance(items, list):
            items = []
        if not items:
            p = doc.add_paragraph()
            run = p.add_run(f"{tier_title}：无")
            run.font.color.rgb = D.RGBColor(0x99, 0x99, 0x99)
            continue

        p = doc.add_paragraph()
        run = p.add_run(f"{tier_title}（共 {len(items)} 所）")
        run.bold = True
        run.font.size = D.Pt(11)

        display_items = items[:20]
        table = doc.add_table(rows=1 + len(display_items), cols=6, style="Light Grid Accent 1")
        table.alignment = D.WD_TABLE_ALIGNMENT.CENTER

        headers = ["序号", "院校代码", "院校名称", "批次", "分差", "录取概率"]
        for j, h_text in enumerate(headers):
            table.rows[0].cells[j].text = h_text
        _set_row_font(table, 0, D, bold=True, size=9)

        for i, s in enumerate(display_items, 1):
            tag = "★" if s.get("f985") else ("◆" if s.get("f211") else " ")
            name = f"{tag} {s.get('school', '未知')}"
            if s.get("group"):
                name += f"\n  └ {s['group']}"
            _fill_table_row(table, i, [
                str(i), _str_or_empty(s.get("school_code")), name,
                _str_or_empty(s.get("batch", "本科"))[:6], _fmt_diff(s.get("diff")),
                _str_or_empty(s.get("probability")),
            ])
            _set_row_font(table, i, D, size=9)

        doc.add_paragraph()


def _analyze_yearly_trend(doc, D, sorted_years, value_map, label, is_rank=False):
    """通用趋势分析：同比变化 + 3年/5年趋势，写入文档段落。

    sorted_years: 年份列表（降序）
    value_map: {year: value} 字典
    label: '分数' 或 '位次'
    is_rank: 位次模式下升降图标反转
    """
    if not sorted_years or not isinstance(value_map, dict):
        return

    if len(sorted_years) >= 2:
        this_year = sorted_years[0]
        last_year = sorted_years[1]
        try:
            this_val = int(value_map.get(this_year, 0))
            last_val = int(value_map.get(last_year, 0))
            diff = this_val - last_val
            if is_rank:
                icon = "↓" if diff > 0 else "↑" if diff < 0 else "→"
            else:
                icon = "↑" if diff > 0 else "↓" if diff < 0 else "→"
            unit = label[:-1]
            text = f"同比变化（{last_year}→{this_year}）：{icon} {abs(diff)}{unit}"
            if last_val > 0:
                rate = diff / last_val * 100
                text += f" ({rate:+.1f}%)"
            doc.add_paragraph(text)
        except (ValueError, TypeError, KeyError):
            pass

    for count in (3, 5):
        if len(sorted_years) >= count:
            try:
                recent = sorted_years[:count]
                values = [int(value_map.get(y, 0)) for y in recent]
                trend = analyze_trend(recent, values, label)
                doc.add_paragraph(f"{count}年趋势：{trend}")
            except (ValueError, TypeError):
                pass


def _add_school_details(doc, plan, D):
    h = doc.add_heading("四、院校详情", level=1)
    _style_heading(h, D)

    all_items = []
    for key in ("rush", "stable", "safe"):
        chunk = plan.get(key, [])
        if isinstance(chunk, list):
            all_items.extend(chunk)
    all_items = all_items[:20]
    if not all_items:
        return

    engine = plan.get("_engine")
    school_name_map = getattr(engine, '_school_name_map', {}) if engine else {}
    builtin = getattr(engine, 'builtin_data', None) if engine else None
    mt_data = builtin.get("major_toudang", {}).get(plan.get("province", "黑龙江"), {}) if isinstance(builtin, dict) else {}

    for i, s in enumerate(all_items, 1):
        if not isinstance(s, dict):
            continue
        school_name = s.get('school', '') or ''
        tags = "/".join(t for t in ["985" if s.get("f985") else "",
                                     "211" if s.get("f211") else ""] if t) or "普通"
        nature_tag = "（公办）" if s.get("nature") == "公办" else "（民办）" if s.get("nature") == "民办" else ""
        
        p = doc.add_paragraph()
        run = p.add_run(f"{i}. {school_name}{nature_tag}")
        run.bold = True
        run.font.size = D.Pt(11)
        
        basic_info = []
        if s.get('school_code'):
            basic_info.append(f"代码：{s['school_code']}")
        if s.get('city'):
            basic_info.append(f"所在地：{s['city']}")
        if s.get('nature'):
            basic_info.append(f"性质：{s['nature']}")
        if tags:
            basic_info.append(f"标签：{tags}")
        if s.get('batch'):
            basic_info.append(f"批次：{s['batch']}")
        if s.get('diff') is not None:
            basic_info.append(f"分差：{_fmt_diff(s['diff'])}")
        if s.get('probability'):
            basic_info.append(f"概率：{s['probability']}")
        
        if basic_info:
            p = doc.add_paragraph("    " + "  |  ".join(basic_info))
        
        school_info = school_name_map.get(school_name, {})
        if not isinstance(school_info, dict):
            school_info = {}
        if school_info.get("website"):
            p = doc.add_paragraph(f"    招生官网：{school_info['website']}")
        if school_info.get("phone"):
            p = doc.add_paragraph(f"    招生电话：{school_info['phone']}")
        
        if s.get("group"):
            p = doc.add_paragraph(f"    专业组：{s['group']}")
        if s.get("subject_req"):
            p = doc.add_paragraph(f"    选科要求：{s['subject_req']}")
        if s.get("special"):
            p = doc.add_paragraph(f"    特殊类型：{s['special']}")
        
        major_data = {}
        if isinstance(mt_data, dict):
            from .utils import extract_major_data
            major_data = extract_major_data(school_name, mt_data)
        
        if major_data:
            p = doc.add_paragraph("    开设专业及历年分数：")
            sorted_majors = sorted(major_data.keys())[:5]
            for major_name in sorted_majors:
                md = major_data[major_name]
                md_years = md.get("years", {}) if isinstance(md, dict) else {}
                if not md_years:
                    continue
                sorted_years = sorted(md_years.keys(), reverse=True)
                year_info = []
                for y in sorted_years[:3]:
                    yd = md_years.get(y, {})
                    year_info.append(f"{y}年:{yd.get('min', '?')}分({yd.get('min_section', '?')}位)")
                p = doc.add_paragraph(f"      - {major_name}：{' | '.join(year_info)}")
                
                if len(sorted_years) >= 2:
                    year_val_map = {y: md_years.get(y, {}).get("min", 0) for y in sorted_years}
                    _analyze_yearly_trend(doc, D, sorted_years, year_val_map, "分数")
            
            if len(major_data) > 5:
                p = doc.add_paragraph(f"      - ...等{len(major_data)}个专业")
        
        campus_info = school_info.get("campus_info", {})
        if not isinstance(campus_info, dict):
            campus_info = {}
        if campus_info.get("has_campus"):
            campuses = campus_info.get("campuses", [])
            if isinstance(campuses, list):
                p = doc.add_paragraph(f"    校区数量：{len(campuses)}个")
                for campus in campuses[:3]:
                    if not isinstance(campus, dict):
                        continue
                    address = campus.get("address", "") or ""
                    trunc = address[:50] + ("..." if len(address) > 50 else "")
                    p = doc.add_paragraph(f"    - {campus.get('name', '')}：{trunc}")
                if len(campuses) > 3:
                    p = doc.add_paragraph(f"    - ...等{len(campuses)}个校区")
        elif campus_info.get("campuses"):
            campuses = campus_info["campuses"]
            if isinstance(campuses, list) and campuses:
                campus = campuses[0]
                if isinstance(campus, dict):
                    address = campus.get("address", "") or ""
                    trunc = address[:50] + ("..." if len(address) > 50 else "")
                    p = doc.add_paragraph(f"    校区：{campus.get('name', '')} - {trunc}")
        
        scores_dict = s.get("scores", {})
        ranks_dict = s.get("ranks", {})
        
        if isinstance(scores_dict, dict) and scores_dict:
            sorted_years = sorted(scores_dict.keys(), reverse=True)
            year_parts = [f"{y}年:{scores_dict[y]}分" for y in sorted_years]
            p = doc.add_paragraph(f"    历年分数：{' | '.join(year_parts[:5])}")
            _analyze_yearly_trend(doc, D, sorted_years, scores_dict, "分数")
        
        if isinstance(ranks_dict, dict) and ranks_dict:
            sorted_years = sorted(ranks_dict.keys(), reverse=True)
            rank_parts = [f"{y}年:{ranks_dict[y]}" for y in sorted_years]
            p = doc.add_paragraph(f"    历年位次：{' | '.join(rank_parts[:5])}")
            _analyze_yearly_trend(doc, D, sorted_years, ranks_dict, "位次", is_rank=True)
        
        doc.add_paragraph()


def _add_suggestions(doc, plan, D):
    h = doc.add_heading("五、综合建议", level=1)
    _style_heading(h, D)

    for text in [
        "建议把可填志愿位全部用满，梯度按20%位次差拉开",
        "保底志愿是兜底安全垫，不可省略",
        "服从专业调剂可降低退档风险",
        "查阅目标院校最新招生章程（专业级差/单科要求）",
        "最终以省考试院官方系统为准",
    ]:
        p = doc.add_paragraph(text, style="List Bullet")
        for run in p.runs:
            run.font.size = D.Pt(10.5)

    doc.add_paragraph()
    source = doc.add_paragraph()
    run = source.add_run("数据来源：内置院校数据(2991所) + lzk.hl.cn投档线 + 用户导入数据")
    run.font.size = D.Pt(9)
    run.font.color.rgb = D.RGBColor(0x88, 0x88, 0x88)
    run = source.add_run("\n标注：★=985  ◆=211  分差=考生分数-院校线（正=高于院校线）")
    run.font.size = D.Pt(9)
    run.font.color.rgb = D.RGBColor(0x88, 0x88, 0x88)


def _add_final_disclaimer(doc, plan, D):
    """文末最终结论性法务声明（逐字使用）。"""

    doc.add_paragraph()
    h = doc.add_heading("六、免责声明", level=1)
    _style_heading(h, D)
    p = doc.add_paragraph()
    run = p.add_run(LEGAL_DISCLAIMERS["final_conclusion"])
    run.font.size = D.Pt(10)
    run.bold = True
    run.font.color.rgb = D.RGBColor(0xC0, 0x39, 0x2B)


# ────────────── 通用表格工具 ──────────────

def _style_heading(heading, D):
    for run in heading.runs:
        run.font.color.rgb = D.RGBColor(0x33, 0x33, 0x33)


def _fill_table_row(table, row_idx, values):
    row = table.rows[row_idx]
    for j, val in enumerate(values):
        row.cells[j].text = str(val)


def _set_row_font(table, row_idx, D, bold=False, size=9):
    for cell in table.rows[row_idx].cells:
        _set_cell_font(cell, D, bold, size)


def _set_cell_font(cell, D, bold=False, size=9):
    for paragraph in cell.paragraphs:
        for run in paragraph.runs:
            run.bold = bold
            run.font.size = D.Pt(size)
