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
import os
from datetime import datetime as _datetime
from types import SimpleNamespace
from typing import Optional

from .config import DEFAULT_PROVINCE, LEGAL_DISCLAIMERS, render_disclaimer
from .utils import (
    analyze_trend,
    build_school_facts,
    build_school_tag_symbol,
    build_school_tags,
    extract_major_data,
    format_diff,
)

logger = logging.getLogger(__name__)

_DOCX_AVAILABLE: Optional[bool] = None

# 院校详情区最多展示的院校条数与每个院校最多展开的专业数
_MAX_DETAIL_SCHOOLS = 20
_MAX_DETAIL_MAJORS = 5
# 校区地址截断长度，超出部分以省略号收尾
_ADDRESS_TRUNCATE = 50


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


def _validate_export_params(plan, output_path):
    """校验导出参数：依赖可用性、plan 结构、输出路径可写性。

    Raises:
        ExportError:     依赖缺失 / 目录不可写 / 文件被占用
        ValidationError: plan 非字典 / 空字典 / 缺字段 / output_path 非法
    """
    from .models import ExportError, ValidationError

    # ---- 依赖 ----
    if not is_docx_available():
        raise ExportError(
            "python-docx 未安装，无法导出 Word 文档",
            hint="请在命令行运行：pip install python-docx"
        )

    # ---- plan 结构 ----
    if not isinstance(plan, dict):
        raise ValidationError("plan 参数必须为字典", hint="应传入 engine.generate_plan() 返回值")
    if not plan:
        raise ValidationError("plan 参数不能为空字典", hint="请先执行方案生成")
    required_keys = {"province", "category", "rush", "stable", "safe"}
    missing = required_keys - set(plan.keys())
    if missing:
        raise ValidationError(
            f"plan 缺少必要字段: {', '.join(sorted(missing))}",
            hint="字段缺失通常源于方案生成逻辑变更，建议先运行「方案生成」再导出"
        )

    # ---- output_path ----
    if not output_path or not isinstance(output_path, str):
        raise ValidationError("output_path 不能为空且须为字符串路径")

    # ---- 目录可写性预检 ----
    import os as _os
    out_dir = _os.path.dirname(_os.path.abspath(output_path))
    if out_dir:
        try:
            _os.makedirs(out_dir, exist_ok=True)
            if not _os.access(out_dir, _os.W_OK):
                raise ExportError(
                    f"目录无写权限：{out_dir}",
                    hint="请选择有写入权限的目录，或关闭已打开的同名文档"
                )
        except PermissionError as e:
            raise ExportError(
                f"无法创建输出目录：{out_dir}（权限不足）",
                hint="请选择其他目录或以管理员身份运行"
            ) from e
        except OSError as e:
            raise ExportError(
                f"无法创建输出目录：{out_dir}（{e}）",
                hint="请检查磁盘空间或路径是否含非法字符"
            ) from e

    # ---- 文件锁定预检 ----
    # v3.13.95 修复（问题9）：旧预检 open(path, "ab") 对不存在的文件会直接
    # 创建 0 字节文件，且导出失败后无人清理，磁盘上留下打不开的损坏 docx。
    # 改为：探测完成若是本次新建的文件立即删除，保持磁盘干净。
    target_existed = os.path.exists(output_path)
    try:
        with open(output_path, "ab"):  # append binary，不破坏现有内容
            pass
        if not target_existed:
            os.remove(output_path)  # 探测时新建的 0 字节文件，立即移除
    except PermissionError as e:
        raise ExportError(
            "输出文件被其他程序占用，无法写入",
            hint="如果 Word / WPS 已打开该文档，请先关闭后再重新导出"
        ) from e
    except OSError as e:
        raise ExportError(f"无法打开输出文件：{e}") from e


def export_plan_to_docx(plan: dict, output_path: str, include_detail: bool = True):
    """导出志愿方案为 Word 文档。

    plan          : 引擎生成的方案字典
    output_path   : 输出 .docx 文件路径
    include_detail: 是否包含院校详情章节

    防御性：
      - 提前检测 python-docx 是否可用（给出安装建议）
      - 校验 plan / output_path 的合法性与目录可写性
      - 单个子模块异常不中断整体导出，失败章节插入占位提示
    """
    _validate_export_params(plan, output_path)

    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    D = SimpleNamespace(
        Document=Document, Pt=Pt, Cm=Cm, RGBColor=RGBColor,
        WD_TABLE_ALIGNMENT=WD_TABLE_ALIGNMENT,
        WD_ALIGN_PARAGRAPH=WD_ALIGN_PARAGRAPH, qn=qn,
    )

    def _safe_step(name, func, *args, **kwargs):
        """执行单个文档构建步骤；失败时写入占位段落而非中断整体导出。"""
        try:
            func(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            logger.exception("文档构建步骤失败：%s", name)
            try:
                doc.add_paragraph(f"\n[提示] 「{name}」构建失败：{exc!s}")
            except Exception:  # 极端情况（Document 对象异常）：仍不应掩盖真实错误
                pass

    try:
        doc = D.Document()
        _safe_step("全局样式初始化", _setup_styles, doc, D)
        _safe_step("报告标题", _add_title, doc, D)
        _safe_step("法务声明", _add_legal_disclaimer, doc, plan, D)
        _safe_step("考生信息", _add_student_info, doc, plan, D)
        _safe_step("阈值参数", _add_thresholds, doc, plan, D)
        _safe_step("方案三档表格", _add_tier_tables, doc, plan, D)
        if include_detail:
            _safe_step("院校详情", _add_school_details, doc, plan, D)
        _safe_step("综合建议", _add_suggestions, doc, plan, D)
        _safe_step("最终免责声明", _add_final_disclaimer, doc, plan, D)
        # v3.13.95 修复（问题9）：先写同目录临时文件成功后再 os.replace——
        # 旧写法 doc.save 直接覆盖目标，磁盘满/保存途中文件被抢占时会在
        # 目标路径留下半截 docx（用户双击报"内容存在错误"）
        tmp_save_path = output_path + ".tmp.docx"
        doc.save(tmp_save_path)
        os.replace(tmp_save_path, output_path)
    except Exception as e:
        from .models import ExportError
        logger.exception("导出Word文档失败")
        # 清理保存失败的残留临时文件，目标文件保持失败前原状
        try:
            if os.path.exists(output_path + ".tmp.docx"):
                os.remove(output_path + ".tmp.docx")
        except OSError:
            pass
        raise ExportError(f"导出Word文档失败：{e}") from e


# ────────────── 内部格式化函数 ──────────────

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
        # v3.13.95 加固（问题10）：年份键可能 int/str 混合（compare_years
        # 未经 str 化的调用路径），默认排序抛 TypeError 使整个章节降级。
        # 统一按字符串排序消除混类型比较。
        return "  ".join(f"{y}年={s}分" for y, s in sorted(eq_scores.items(), key=lambda kv: str(kv[0]), reverse=True))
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
            tag = build_school_tag_symbol(s)
            name = f"{tag} {s.get('school', '未知')}"
            if s.get("group"):
                name += f"\n  └ {s['group']}"
            _fill_table_row(table, i, [
                str(i), _str_or_empty(s.get("school_code")), name,
                _str_or_empty(s.get("batch", "本科"))[:6], format_diff(s.get("diff")),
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
    """添加院校详情区：按冲→稳→保汇总，逐条输出基本信息、联系方式、专业与历年数据。"""
    h = doc.add_heading("四、院校详情", level=1)
    _style_heading(h, D)

    all_items = _collect_plan_items(plan, _MAX_DETAIL_SCHOOLS)
    if not all_items:
        return

    engine = plan.get("_engine")
    school_name_map = getattr(engine, "_school_name_map", {}) if engine else {}
    if not isinstance(school_name_map, dict):
        school_name_map = {}
    mt_data = _get_major_toudang_data(engine, plan.get("province", DEFAULT_PROVINCE))

    for idx, item in enumerate(all_items, 1):
        school_name = item.get("school", "") or ""
        school_info = school_name_map.get(school_name, {})
        if not isinstance(school_info, dict):
            school_info = {}

        _add_school_headline(doc, item, school_name, idx, D)
        _add_school_basic_info(doc, item)
        _add_school_contact(doc, school_info)
        _add_school_group_info(doc, item)
        if mt_data:
            _add_school_majors(doc, extract_major_data(school_name, mt_data), D)
        _add_school_facts(doc, school_info)
        _add_school_history(doc, item, D)
        doc.add_paragraph()


def _collect_plan_items(plan: dict, limit: int) -> list:
    """按冲→稳→保顺序汇总方案条目，非字典条目直接丢弃，最多返回 limit 条。"""
    items: list = []
    for key in ("rush", "stable", "safe"):
        chunk = plan.get(key, [])
        if not isinstance(chunk, list):
            continue
        items.extend(item for item in chunk if isinstance(item, dict))
        if len(items) >= limit:
            break
    return items[:limit]


def _get_major_toudang_data(engine, province) -> dict:
    """从引擎内置数据中提取指定省份的专业投档数据，缺失时返回空字典。"""
    builtin = getattr(engine, "builtin_data", None) if engine else None
    if not isinstance(builtin, dict):
        return {}
    mt_data = builtin.get("major_toudang", {})
    if not isinstance(mt_data, dict):
        return {}
    return mt_data.get(province, {}) or {}


# 院校基本信息字段映射：(条目键, 展示标签)
_SCHOOL_BASIC_FIELDS = (
    ("school_code", "代码"),
    ("city", "所在地"),
    ("nature", "性质"),
    ("batch", "批次"),
)


def _add_school_headline(doc, item: dict, school_name: str, idx: int, D):
    """输出院校标题行：序号 + 校名 + 办学性质标记。"""
    nature = item.get("nature")
    if nature == "公办":
        nature_tag = "（公办）"
    elif nature == "民办":
        nature_tag = "（民办）"
    else:
        nature_tag = ""

    p = doc.add_paragraph()
    run = p.add_run(f"{idx}. {school_name}{nature_tag}")
    run.bold = True
    run.font.size = D.Pt(11)


def _add_school_basic_info(doc, item: dict):
    """输出一行基本信息：代码/所在地/性质/标签/批次/分差/概率。"""
    parts = [f"{label}：{item[key]}" for key, label in _SCHOOL_BASIC_FIELDS if item.get(key)]

    # 标签统一走 utils.build_school_tags（状态优先 + is_flag 判定），与界面一致
    parts.append(f"标签：{build_school_tags(item)}")

    if item.get("diff") is not None:
        parts.append(f"分差：{format_diff(item.get('diff'))}")
    if item.get("probability"):
        parts.append(f"概率：{item['probability']}")

    doc.add_paragraph("    " + "  |  ".join(parts))


def _add_school_contact(doc, school_info: dict):
    """输出招生官网与招生电话（有值才输出）。"""
    if school_info.get("website"):
        doc.add_paragraph(f"    招生官网：{school_info['website']}")
    if school_info.get("phone"):
        doc.add_paragraph(f"    招生电话：{school_info['phone']}")


def _add_school_group_info(doc, item: dict):
    """输出专业组、选科要求与特殊类型标记。"""
    for label, key in (("专业组", "group"), ("选科要求", "subject_req"), ("特殊类型", "special")):
        value = item.get(key)
        if value:
            doc.add_paragraph(f"    {label}：{value}")


def _add_school_majors(doc, major_data: dict, D):
    """输出专业历年分数（最多 _MAX_DETAIL_MAJORS 个专业，每专业取最近 3 年）。"""
    if not isinstance(major_data, dict) or not major_data:
        return

    doc.add_paragraph("    开设专业及历年分数：")
    for major_name in sorted(major_data.keys())[:_MAX_DETAIL_MAJORS]:
        md = major_data[major_name]
        md_years = md.get("years", {}) if isinstance(md, dict) else {}
        if not md_years:
            continue
        # v3.13.95 加固（问题10）：脏数据防护——年份键 int/str 混合时默认
        # 排序抛 TypeError；年份值为 null/标量时 .get('min') 抛 AttributeError。
        # 两种情况都会让整个"院校详情"章节降级为占位提示。
        sorted_years = sorted(md_years.keys(), key=lambda y: str(y), reverse=True)
        year_info = []
        for year in sorted_years[:3]:
            _yd = md_years.get(year)
            year_data = _yd if isinstance(_yd, dict) else {}
            year_info.append(
                f"{year}年:{year_data.get('min', '?')}分({year_data.get('min_section', '?')}位)"
            )
        doc.add_paragraph(f"      - {major_name}：{' | '.join(year_info)}")

        if len(sorted_years) >= 2:
            year_val_map = {}
            for y in sorted_years:
                _yv = md_years.get(y)
                year_val_map[y] = _yv.get("min", 0) if isinstance(_yv, dict) else 0
            _analyze_yearly_trend(doc, D, sorted_years, year_val_map, "分数")

    if len(major_data) > _MAX_DETAIL_MAJORS:
        doc.add_paragraph(f"      - ...等{len(major_data)}个专业")


def _truncate(text, limit: int = _ADDRESS_TRUNCATE) -> str:
    """超长文本截断并追加省略号；None 视为空串。"""
    text = text or ""
    return text[:limit] + ("..." if len(text) > limit else "")


def _add_school_facts(doc, school_info: dict):
    """【v3.13.60 改造，原名 _add_school_campuses】输出院校事实信息。

    `school_database.all[].campus_info` 实测覆盖 **0/3046**（从未写入），原实现恒不产出。
    改为输出 `utils.build_school_facts()` 的**真实数据**条目：
    建校年份 / 掌上志愿码与排名 / 学科规模 / 社会排名 / 占地面积 / 所在城市 / 邮编邮箱。
    """
    for label, value in build_school_facts(school_info):
        doc.add_paragraph(f"    {label}：{value}")


def _add_school_history(doc, item: dict, D):
    """输出历年分数与位次（最多 5 年），并附加趋势分析。"""
    for label, key, is_rank in (("历年分数", "scores", False), ("历年位次", "ranks", True)):
        data = item.get(key)
        if not isinstance(data, dict) or not data:
            continue
        # v3.13.95 加固（问题10）：年份键 int/str 混合时默认排序抛 TypeError，
        # 统一按字符串排序（4 位年份数字字符串排序与数值排序一致）
        sorted_years = sorted(data.keys(), key=lambda y: str(y), reverse=True)
        parts = [
            f"{year}年:{data[year]}分" if not is_rank else f"{year}年:{data[year]}"
            for year in sorted_years
        ]
        doc.add_paragraph(f"    {label}：{' | '.join(parts[:5])}")
        _analyze_yearly_trend(doc, D, sorted_years, data,
                              "位次" if is_rank else "分数", is_rank=is_rank)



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
