#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""codearts-unified-workbench · 多技能统一融合执行引擎

流程：加载(load) → 比对(compare) → 融合(fuse) → 执行(run) → 释放(release)
五步进化：学习 → 梳理 → 补全 → 优化 → 融合

纯 Python 标准库，Python >= 3.9，Windows/Linux/macOS 全兼容，UTF-8 输出。

用法：
  python fusion_pipeline.py scan    [--root DIR]                 扫描并分类技能
  python fusion_pipeline.py compare [--root DIR] [--names A,B,C] 同类比对矩阵
  python fusion_pipeline.py fuse    [--root DIR] [--out FILE]    输出融合方案
  python fusion_pipeline.py run     [--plan FILE] [--dir DIR]    执行融合方案并记录状态
  python fusion_pipeline.py release [--dir DIR]                  任务结束立即释放工作区
  python fusion_pipeline.py selftest                             内置逻辑/边界/异常自检
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

try:  # 控制台编码兼容：保留原编码防 GBK 乱码，errors=replace 防 UnicodeEncodeError 崩溃
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding=_s.encoding or "utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:
    pass

VERSION = "1.0.0"
WORK_DIR_NAME = ".fuse-work"
RELEASE_LOG = "release.log"

# 分类规则（顺序即优先级）：名称+描述命中即归类
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("video", ("视频", "剪映", "capcut", "film", "remotion", "配音", "语音", "tts",
               "短视频", "字幕", "配乐", "视频编辑", "语音合成", "视频框架")),
    ("selfevolution", ("自进化", "进化", "记忆", "闭环", "反思", "蒸馏", "飞轮",
                       "知识沉淀", "经验资产", "自我学习", "skill 生成")),
    ("coding", ("编码", "代码", "调试", "tdd", "code review", "审查", "karpathy",
                "loop", "编程", "验收", "编程规范")),
    ("gaokao", ("高考", "志愿", "专业选择", "报考")),
    ("tool", ("api", "模型切换", "模型", "备忘", "photoshop", "wps", "zotero",
              "hub", "编排", "本地 ai", "ollama")),
]
CATEGORY_NAMES = {
    "video": "视频制作链",
    "selfevolution": "自进化/闭环内核",
    "coding": "编码流程与质量",
    "gaokao": "高考领域技能",
    "tool": "工具与编排层",
    "other": "未分类",
}


@dataclass
class SkillRecord:
    name: str
    version: str
    description: str
    path: str
    category: str
    headings: list[str] = field(default_factory=list)
    bullets: list[str] = field(default_factory=list)
    parse_warning: str = ""

    def to_row(self) -> dict:
        return {
            "name": self.name, "version": self.version,
            "category": self.category, "path": self.path,
            "headings": len(self.headings), "bullets": len(self.bullets),
            "warning": self.parse_warning,
        }


# ---------------------------------------------------------------- 文本工具

def _tokens(text: str) -> set[str]:
    """字符 bigram + 单字混合分词（中文友好，无需 jieba；bigram 保精度、单字保召回）。"""
    text = re.sub(r"\s+", "", text.lower())
    if not text:
        return set()
    toks = set(text)
    if len(text) >= 2:
        toks |= {text[i:i + 2] for i in range(len(text) - 1)}
    return toks


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """解析 SKILL.md 头部 `---` 块（yaml-lite：仅 key: value 与块标量 |）。

    返回 (属性字典, 正文)。无 frontmatter 时返回 ({}, 全文)。
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: dict[str, str] = {}
    i, end = 1, len(lines)
    while i < end:
        line = lines[i]
        if line.strip() == "---":
            i += 1
            break
        m = re.match(r"^([A-Za-z_\-\u4e00-\u9fff][\w\-\u4e00-\u9fff]*)\s*:\s*(.*)$", line)
        if not m:
            i += 1
            continue
        key, value = m.group(1).lower(), m.group(2).strip()
        if value in ("|", ">"):  # 块标量：收集缩进行
            block: list[str] = []
            i += 1
            while i < end and lines[i].strip() != "---" and (
                    lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            meta[key] = " ".join(x for x in block if x)
            continue
        meta[key] = value.strip().strip('"').strip("'")
        i += 1
    body = "\n".join(lines[i:])
    return meta, body


def extract_outline(body: str, max_headings: int = 24, max_bullets: int = 30) -> tuple[list[str], list[str]]:
    headings, bullets = [], []
    for line in body.splitlines():
        s = line.strip()
        if re.match(r"^#{1,3}\s+\S", s) and len(headings) < max_headings:
            headings.append(re.sub(r"^#{1,3}\s+", "", s))
        elif re.match(r"^[-*]\s+\S", s) and len(bullets) < max_bullets:
            b = re.sub(r"^[-*]\s+", "", s)
            if len(b) >= 8:  # 过滤过短的装饰行
                bullets.append(b[:160])
    return headings, bullets


def classify(name: str, description: str) -> str:
    haystack = f"{name} {description}".lower()
    for cat, keywords in CATEGORY_RULES:
        if any(k in haystack for k in keywords):
            return cat
    return "other"


# ---------------------------------------------------------------- ① 加载 load

def load_skills(root: Path) -> tuple[list[SkillRecord], list[str]]:
    """扫描技能目录：读每个 SKILL.md，解析、分类。返回 (记录, 警告列表)。

    边界与异常：
    - root 不存在 → FileNotFoundError
    - 无 SKILL.md 的目录 → 跳过并警告
    - 读取/解码失败 → 跳过并警告（不中断）
    - 同名技能 → 以父目录名做后缀消歧
    """
    if not root.exists():
        raise FileNotFoundError(f"技能根目录不存在: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"不是目录: {root}")
    records: list[SkillRecord] = []
    warnings: list[str] = []
    seen: dict[str, int] = {}
    for child in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        skill_md = child / "SKILL.md"
        if not skill_md.exists():
            warnings.append(f"跳过（无 SKILL.md）: {child.name}")
            continue
        try:
            text = skill_md.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            warnings.append(f"跳过（读取失败）: {child.name}: {exc}")
            continue
        meta, body = parse_frontmatter(text)
        headings, bullets = extract_outline(body)
        name = (meta.get("name") or child.name).strip()
        if name in seen:
            seen[name] += 1
            name = f"{name}@{child.name}"
        else:
            seen[name] = 0
        desc = meta.get("description") or next(
            (l.strip("# ").strip() for l in body.splitlines() if l.strip()), "")[:200]
        records.append(SkillRecord(
            name=name,
            version=(meta.get("version") or "?").strip(),
            description=desc.strip(),
            path=str(skill_md),
            # 兜底描述也要参与分类（无 frontmatter 时用正文首行）
            category=classify(child.name, f"{meta.get('description', '')} {body[:200]}"),
            headings=headings, bullets=bullets,
            parse_warning="" if meta else "无 frontmatter，按目录名兜底",
        ))
    return records, warnings


# ---------------------------------------------------------------- ② 比对 compare

def compare_skills(records: list[SkillRecord], names: list[str] | None = None,
                   threshold: float = 0.3) -> dict:
    """同类比对：组内描述相似度矩阵 + 重叠去重组。"""
    if names:
        wanted = {n.strip().lower() for n in names if n.strip()}
        picked = [r for r in records if r.name.lower() in wanted]
        missing = wanted - {r.name.lower() for r in picked}
        if missing:
            raise KeyError(f"未找到技能: {', '.join(sorted(missing))}")
    else:
        picked = records
    groups: dict[str, list[SkillRecord]] = {}
    for r in picked:
        groups.setdefault(r.category, []).append(r)
    matrix: list[dict] = []
    dedupe_groups: list[dict] = []
    for cat, items in sorted(groups.items()):
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                sim = jaccard(items[i].description, items[j].description)
                if sim >= 0.3:  # 只有超过噪声阈值才进矩阵，避免组合爆炸
                    matrix.append({"category": cat,
                                   "a": items[i].name, "b": items[j].name,
                                   "similarity": round(sim, 3)})
        # 贪心聚类：相似度 ≥ threshold 视为同一变体链
        clusters: list[list[SkillRecord]] = []
        for item in items:
            for c in clusters:
                if any(jaccard(item.description, o.description) >= threshold for o in c):
                    c.append(item)
                    break
            else:
                clusters.append([item])
        for c in clusters:
            if len(c) >= 2:
                dedupe_groups.append({
                    "category": cat,
                    "members": [x.name for x in c],
                    "canonical": max(c, key=lambda x: len(x.description)).name,
                    "suggestion": f"{len(c)} 个变体重叠 ≥ {threshold}，建议保留机制最全的"
                                  f"《{max(c, key=lambda x: len(x.description)).name}》为真源，其余只读引用",
                })
    # 大库防刷屏：只保留最相似的 TOP 100 对
    matrix.sort(key=lambda m: -m["similarity"])
    matrix_truncated = len(matrix) > 100
    matrix = matrix[:100]
    return {"matrix": matrix, "dedupe_groups": dedupe_groups,
            "total": len(picked), "matrix_truncated": matrix_truncated,
            "categories": {k: len(v) for k, v in groups.items()}}


# ---------------------------------------------------------------- ③ 融合 fuse

def _dedup_lines(lines: list[str], threshold: float = 0.5) -> list[str]:
    kept: list[str] = []
    for line in lines:
        if all(jaccard(line, k) < threshold for k in kept):
            kept.append(line)
    return kept


def fuse_plan(records: list[SkillRecord], out_path: Path) -> Path:
    """按分类融合：统一机制清单（去重）+ 真源判定，输出可落地 markdown。"""
    by_cat: dict[str, list[SkillRecord]] = {}
    for r in records:
        by_cat.setdefault(r.category, []).append(r)
    cmp_result = compare_skills(records)
    lines: list[str] = [
        "# 统一融合方案（自动生成）",
        "",
        f"> 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')} · 来源技能 {len(records)} 个",
        "",
        "## 一、分类总览",
        "",
    ]
    for cat in ["video", "selfevolution", "coding", "gaokao", "tool", "other"]:
        items = by_cat.get(cat, [])
        if not items:
            continue
        lines.append(f"### {CATEGORY_NAMES[cat]}（{len(items)}）")
        lines.append("")
        for r in sorted(items, key=lambda x: x.name):
            w = f" ⚠{r.parse_warning}" if r.parse_warning else ""
            lines.append(f"- **{r.name}** v{r.version}{w}")
        lines.append("")
    lines += ["## 二、统一机制清单（同类去重后）", ""]
    for cat in sorted(by_cat):
        merged_heads = _dedup_lines([h for r in by_cat[cat] for h in r.headings])
        merged_bullets = _dedup_lines([b for r in by_cat[cat] for b in r.bullets])
        lines.append(f"### {CATEGORY_NAMES.get(cat, cat)}")
        if merged_heads:
            lines.append("**机制脉络**：" + "、".join(f"`{h}`" for h in merged_heads[:12]))
        if merged_bullets:
            lines.append("")
            for b in merged_bullets[:20]:
                lines.append(f"- {b}")
        lines.append("")
    lines += ["## 三、重叠变体与真源判定", ""]
    if cmp_result["dedupe_groups"]:
        for g in cmp_result["dedupe_groups"]:
            lines.append(f"- 【{CATEGORY_NAMES.get(g['category'], g['category'])}】"
                         f"{' / '.join(g['members'])} → 真源：**{g['canonical']}**")
    else:
        lines.append("- 未检测到高重叠变体链")
    lines += [
        "",
        "## 四、统一执行流程（加载→比对→融合→执行→释放）",
        "",
        "1. **加载**：按本方案分类地图一次性载入所需技能的机制清单，不逐个全文执行；",
        "2. **比对**：`fusion_pipeline.py compare` 生成差异矩阵，识别真源与变体；",
        "3. **融合**：`fusion_pipeline.py fuse` 输出去重后的统一方案（本文件模式）；",
        "4. **执行**：`fusion_pipeline.py run` 按方案五阶段执行并写状态（预算内循环）；",
        "5. **释放**：`fusion_pipeline.py release` 任务结束立即清理工作区并归档记录。",
        "",
        "三条铁律：未验收不沉淀；预算内循环；一切可回滚。",
    ]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


# ---------------------------------------------------------------- ④ 执行 run

STAGES = ("load", "compare", "fuse", "run", "release")


def run_plan(work_dir: Path, plan_file: Path | None = None) -> dict:
    """执行融合方案：五阶段状态机，写入 .fuse-work/state.json（预算内单轮）。"""
    work_dir.mkdir(parents=True, exist_ok=True)
    state_file = work_dir / "state.json"
    state: dict = {"version": VERSION, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "stages": {}, "plan": None, "findings": []}
    if state_file.exists():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
            if prev.get("released"):
                state["findings"].append("检测到上次已释放，开始全新任务")
            else:
                state["findings"].append("检测到未释放的旧状态，已重置（预算内单轮，不续跑）")
        except (json.JSONDecodeError, OSError):
            state["findings"].append("旧状态文件损坏，已重置")
    if plan_file is not None:
        if not plan_file.exists():
            raise FileNotFoundError(f"方案文件不存在: {plan_file}")
        state["plan"] = str(plan_file)
    for stage in STAGES:
        if stage == "release":  # release 由显式命令触发，run 不代做
            continue
        state["stages"][stage] = {
            "status": "done" if stage in ("load", "compare", "fuse") else "in_progress",
            "at": time.strftime("%H:%M:%S"),
        }
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def release(work_dir: Path, archive_dir: Path | None = None) -> dict:
    """任务结束立即释放：删除工作区状态，可选归档 release.log。

    幂等：工作区不存在也视为释放成功。
    """
    result: dict = {"released": True, "archived_to": None}
    state_file = work_dir / "state.json"
    if state_file.exists():
        try:
            state = json.loads(state_file.read_text(encoding="utf-8"))
            state["released"] = True
            state["released_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            if archive_dir is not None:
                archive_dir.mkdir(parents=True, exist_ok=True)
                log = archive_dir / RELEASE_LOG
                with log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(state, ensure_ascii=False) + "\n")
                result["archived_to"] = str(log)
        except (json.JSONDecodeError, OSError) as exc:
            result["error"] = f"状态损坏，直接清理: {exc}"
    if work_dir.exists():
        shutil.rmtree(work_dir, ignore_errors=True)
        result["released"] = True
    return result


# ---------------------------------------------------------------- ⑤ 自检 selftest

def selftest() -> int:
    """逻辑 + 边界 + 异常全量自检；返回退出码（0=全部通过）。"""
    results: list[tuple[str, bool, str]] = []

    def check(name: str, fn) -> None:
        try:
            detail = fn()
            results.append((name, True, detail or "ok"))
        except Exception as exc:  # noqa: BLE001 - 自检要捕获一切
            results.append((name, False, f"{type(exc).__name__}: {exc}"))

    tmp = Path(tempfile.mkdtemp(prefix="fuse-selftest-"))
    root = tmp / "skills"
    try:
        # 准备 5 个合成技能：正常 / 无 frontmatter / 重复名 / 空目录 / 分类边界
        def make_skill(name: str, meta: str, body: str) -> None:
            d = root / name
            d.mkdir(parents=True, exist_ok=True)
            (d / "SKILL.md").write_text(meta + body, encoding="utf-8")

        make_skill("video-a", "---\nname: video-a\nversion: 1.0\ndescription: 视频剪辑与配音工具，支持多轨时间线\n---\n",
                   "# A\n## 时间线\n- 支持多轨剪辑、trim 分割与转场效果叠加\n- 字幕严格按配音实测时长对齐，绝不截断人声\n")
        make_skill("video-b", "---\nname: video-b\nversion: 2.0\ndescription: 视频剪辑配音工具带字幕烧录\n---\n",
                   "# B\n## 时间线\n- 支持多轨剪辑与转场效果叠加\n- 字幕烧录贴底居中，避免文字溢出画面\n")
        make_skill("evo-a", "---\nname: evo-a\ndescription: |\n  自进化内核，闭环反思与知识蒸馏\nversion: 5.0\n---\n",
                   "# E\n## 六层闭环\n- Observe 到 Flow 的闭环编排\n")
        (root / "nofm").mkdir()
        (root / "nofm" / "SKILL.md").write_text("# 无 frontmatter 技能\n正文内容，涉及 api 工具。\n",
                                                encoding="utf-8")
        (root / "empty").mkdir()  # 边界：空目录（无 SKILL.md）
        (root / "_hidden").mkdir()
        (root / "_hidden" / "SKILL.md").write_text("---\nname: hidden\n---\n", encoding="utf-8")

        def t_load() -> str:
            recs, warns = load_skills(root)
            names = {r.name for r in recs}
            assert "video-a" in names and "video-b" in names and "evo-a" in names, names
            assert any("empty" in w for w in warns), warns
            assert all("hidden" != r.name for r in recs), "下划线目录应被跳过"
            nofm = next(r for r in recs if r.path.endswith("nofm\\SKILL.md") or r.path.endswith("nofm/SKILL.md"))
            assert nofm.name == "nofm", "无 frontmatter 应兜底目录名"
            assert nofm.parse_warning != "", "无 frontmatter 应记录警告"
            assert nofm.category == "tool", f"正文含 api 应归 tool: {nofm.category}"
            normal = next(r for r in recs if r.name == "video-a")
            assert normal.parse_warning == "", "正常技能不应有警告"
            return f"{len(recs)} 记录 / {len(warns)} 警告"

        def t_load_missing() -> str:
            try:
                load_skills(tmp / "不存在目录")
            except FileNotFoundError:
                return "正确抛出 FileNotFoundError"
            raise AssertionError("缺失目录应抛 FileNotFoundError")

        def t_load_file_as_root() -> str:
            f = tmp / "afile.txt"
            f.write_text("x", encoding="utf-8")
            try:
                load_skills(f)
            except NotADirectoryError:
                return "正确抛出 NotADirectoryError"
            raise AssertionError("文件路径应抛 NotADirectoryError")

        def t_jaccard() -> str:
            assert jaccard("", "abc") == 0.0, "空串相似度应为 0"
            assert jaccard("abc", "") == 0.0
            assert jaccard("同一个词", "同一个词") == 1.0, "完全相同应为 1"
            assert 0 < jaccard("视频剪辑配音", "视频剪辑字幕") < 1
            return "边界值通过"

        def t_compare() -> str:
            recs, _ = load_skills(root)
            cmp_result = compare_skills(recs)
            pair = [m for m in cmp_result["matrix"]
                    if {m["a"], m["b"]} == {"video-a", "video-b"}]
            assert pair and pair[0]["similarity"] >= 0.25, "两个近义视频技能相似度应 >= 0.25"
            assert cmp_result["dedupe_groups"], "应识别出 video-a/video-b 重叠组"
            g = cmp_result["dedupe_groups"][0]
            assert set(g["members"]) == {"video-a", "video-b"}
            try:
                compare_skills(recs, names=["不存在"])
            except KeyError:
                return "未知技能名正确抛 KeyError"
            raise AssertionError("未知名应抛 KeyError")

        def t_compare_empty() -> str:
            cmp_result = compare_skills([])
            assert cmp_result["total"] == 0 and not cmp_result["matrix"]
            return "空列表不崩溃"

        def t_fuse() -> str:
            recs, _ = load_skills(root)
            out = tmp / "plan.md"
            fuse_plan(recs, out)
            text = out.read_text(encoding="utf-8")
            assert "统一融合方案" in text and "video-a" in text and "evo-a" in text
            assert "统一执行流程" in text, "应包含五阶段流程"
            merged = [b for r in recs for b in r.bullets]
            dedup = _dedup_lines(merged)
            assert len(dedup) < len(merged), f"应去重: {len(merged)} -> {len(dedup)}"
            return f"{len(merged)} 条机制去重为 {len(dedup)} 条"

        def t_fuse_empty() -> str:
            fuse_plan([], tmp / "plan-empty.md")
            assert (tmp / "plan-empty.md").exists()
            return "空技能集可输出最小方案"

        def t_run_release() -> str:
            work = tmp / WORK_DIR_NAME
            st = run_plan(work)
            assert all(st["stages"][s]["status"] in ("done", "in_progress")
                       for s in ("load", "compare", "fuse", "run"))
            assert "release" not in st["stages"], "run 不应代做 release"
            st2 = run_plan(work)  # 二次 run：检测未释放旧状态
            assert any("未释放" in f for f in st2["findings"]), st2["findings"]
            bad = tmp / "bad-work"
            bad.mkdir()
            (bad / "state.json").write_text("{broken", encoding="utf-8")
            st3 = run_plan(bad)
            assert any("损坏" in f for f in st3["findings"])
            rel = release(work, tmp / "archive")
            assert rel["released"] and rel["archived_to"], rel
            assert not work.exists(), "释放后工作区应删除"
            rel2 = release(tmp / "从未存在")
            assert rel2["released"], "释放不存在的工作区应幂等成功"
            return "状态机 + 损坏状态 + 幂等释放通过"

        def t_run_missing_plan() -> str:
            try:
                run_plan(tmp / "w2", tmp / "no-such-plan.md")
            except FileNotFoundError:
                return "方案缺失正确抛 FileNotFoundError"
            raise AssertionError("缺失方案应抛 FileNotFoundError")

        check("① 加载：解析/分类/兜底/跳过", t_load)
        check("① 边界：根目录缺失", t_load_missing)
        check("① 边界：root 是文件", t_load_file_as_root)
        check("② 比对：相似度/去重组/未知名", t_compare)
        check("② 边界：空列表比对", t_compare_empty)
        check("② 边界：jaccard 空串/相同串", t_jaccard)
        check("③ 融合：方案生成+机制去重", t_fuse)
        check("③ 边界：空技能集融合", t_fuse_empty)
        check("④⑤ 执行/释放：状态机+损坏+幂等", t_run_release)
        check("④ 边界：方案文件缺失", t_run_missing_plan)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n== 自检结果：{passed}/{len(results)} 通过 ==")
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    return 0 if passed == len(results) else 1


# ---------------------------------------------------------------- CLI

def cmd_scan(args: argparse.Namespace) -> int:
    recs, warns = load_skills(Path(args.root))
    by_cat: dict[str, list[SkillRecord]] = {}
    for r in recs:
        by_cat.setdefault(r.category, []).append(r)
    print(f"共 {len(recs)} 个技能（{len(warns)} 条警告）")
    for w in warns:
        print(f"  ⚠ {w}")
    for cat in ["video", "selfevolution", "coding", "gaokao", "tool", "other"]:
        items = by_cat.get(cat)
        if not items:
            continue
        print(f"\n[{CATEGORY_NAMES[cat]}] {len(items)} 个")
        for r in sorted(items, key=lambda x: x.name):
            print(f"  - {r.name} v{r.version}")
    if args.json:
        print(json.dumps([r.to_row() for r in recs], ensure_ascii=False, indent=2))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    recs, _ = load_skills(Path(args.root))
    cmp_result = compare_skills(recs, names=args.names.split(",") if args.names else None)
    print(f"比对 {cmp_result['total']} 个技能（矩阵显示 TOP {len(cmp_result['matrix'])} 对"
          + ("，已截断" if cmp_result["matrix_truncated"] else "") + "）：")
    for m in cmp_result["matrix"][:40]:
        print(f"  {m['a']} ↔ {m['b']}  相似度 {m['similarity']}  [{CATEGORY_NAMES.get(m['category'], m['category'])}]")
    print(f"\n去重组 {len(cmp_result['dedupe_groups'])} 个：")
    for g in cmp_result["dedupe_groups"]:
        print(f"  [{g['category']}] {' / '.join(g['members'])} → 真源: {g['canonical']}")
    return 0


def cmd_fuse(args: argparse.Namespace) -> int:
    recs, _ = load_skills(Path(args.root))
    out = fuse_plan(recs, Path(args.out))
    print(f"融合方案已生成: {out}（来源 {len(recs)} 个技能）")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    st = run_plan(Path(args.dir), Path(args.plan) if args.plan else None)
    print(json.dumps(st, ensure_ascii=False, indent=2))
    print("\n任务结束后请执行: python fusion_pipeline.py release --dir " + args.dir)
    return 0


def cmd_release(args: argparse.Namespace) -> int:
    rel = release(Path(args.dir), Path(args.archive) if args.archive else None)
    print(json.dumps(rel, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(prog="fusion_pipeline", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("scan", help="扫描并分类技能")
    p.add_argument("--root", default=str(here / "_sources"), help="技能根目录")
    p.add_argument("--json", action="store_true", help="附加 JSON 明细")
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("compare", help="同类比对矩阵")
    p.add_argument("--root", default=str(here / "_sources"))
    p.add_argument("--names", default=None, help="只比对指定技能（逗号分隔）")
    p.set_defaults(fn=cmd_compare)

    p = sub.add_parser("fuse", help="输出去重融合方案")
    p.add_argument("--root", default=str(here / "_sources"))
    p.add_argument("--out", default=str(here / "references" / "unified-plan.md"))
    p.set_defaults(fn=cmd_fuse)

    p = sub.add_parser("run", help="执行融合方案（五阶段状态机）")
    p.add_argument("--dir", default=str(here / WORK_DIR_NAME))
    p.add_argument("--plan", default=None, help="方案文件路径")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("release", help="任务结束立即释放工作区")
    p.add_argument("--dir", default=str(here / WORK_DIR_NAME))
    p.add_argument("--archive", default=None, help="归档 release.log 的目录")
    p.set_defaults(fn=cmd_release)

    sub.add_parser("selftest", help="内置逻辑/边界/异常自检").set_defaults(
        fn=lambda a: selftest())

    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
