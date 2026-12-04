# -*- coding: utf-8 -*-
"""
知识蒸馏模块 - KnowledgeDistiller
参考 dual-agent-evolution 实现，适配 huxia-core 架构

功能:
- 从对话/交互中提取结构化知识
- 知识分类（fact/method/insight/pattern/anti-pattern）
- 质量评分（新颖度/可信度/通用性）
- 生成蒸馏报告

Author: WinClaw
Version: 1.0
Date: 2026-04-20
"""

import json
import re
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from collections import defaultdict


# ============================================================
# 数据结构
# ============================================================

@dataclass
class DistilledKnowledge:
    """单条蒸馏出的知识"""
    id: str = ""                       # 唯一 ID
    content: str = ""                  # 知识正文
    category: str = "fact"             # fact | method | insight | pattern | anti-pattern
    source: str = ""                   # 来源标识
    novelty_score: float = 0.0         # 新颖度 0-1
    confidence_score: float = 0.0      # 可信度 0-1
    applicability_score: float = 0.0   # 通用性/可迁移性 0-1
    tags: List[str] = field(default_factory=list)
    related_concepts: List[str] = field(default_factory=list)
    verification_status: str = "unverified"  # unverified | partially_verified | confirmed
    created_at: str = ""
    raw_quote: str = ""                # 原始引用（用于溯源）

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = datetime.now().isoformat()
        if not self.raw_quote and self.content:
            self.raw_quote = self.content[:200]

    @property
    def composite_score(self) -> float:
        """综合质量分 (0-100)"""
        return (
            self.novelty_score * 30 +
            self.confidence_score * 35 +
            self.applicability_score * 35
        )

    def to_dict(self) -> dict:
        return asdict(self)

    def to_markdown(self) -> str:
        """转为 Markdown 格式"""
        emoji_map = {
            "fact": "📌", "method": "🔧", "insight": "💡",
            "pattern": "🔄", "anti-pattern": "⚠️",
        }
        emoji = emoji_map.get(self.category, "📝")

        status_icon = {
            "unverified": "⏳", "partially_verified": "🔶",
            "confirmed": "✅", "rejected": "❌",
        }.get(self.verification_status, "?")

        lines = [
            f"{emoji} **{self.category.upper()}** {status_icon}",
            f"",
            f"{self.content}",
            f"",
            f"| 属性 | 值 |",
            f"|------|-----|",
            f"| 来源 | {self.source} |",
            f"| 新颖度 | {self.novelty_score:.2f} |",
            f"| 可信度 | {self.confidence_score:.2f} |",
            f"| 通用性 | {self.applicability_score:.2f} |",
            f"| 综合分 | **{self.composite_score:.1f}/100** |",
            f"| 标签 | {' '.join(f'`{t}`' for t in self.tags)} |",
        ]
        if self.related_concepts:
            lines.append(f"| 关联 | {' → '.join(self.related_concepts)} |")

        lines.append(f"| 创建 | {self.created_at[:16]} |")
        lines.append("")
        return "\n".join(lines)


@dataclass
class DistillationReport:
    """蒸馏报告"""
    id: str = ""
    distilled_at: str = ""
    total_messages_analyzed: int = 0
    knowledge_items: List[DistilledKnowledge] = field(default_factory=list)

    # 统计
    by_category: Dict[str, int] = field(default_factory=dict)
    by_source: Dict[str, int] = field(default_factory=dict)
    avg_novelty: float = 0.0
    avg_confidence: float = 0.0
    high_value_items: int = 0  # 综合分 > 70 的条目

    # 摘要
    key_findings: List[str] = field(default_factory=list)
    suggested_skills: List[str] = field(default_factory=list)
    action_items: List[str] = field(default_factory=list)

    # 质量评分
    quality_scores: Dict[str, float] = field(default_factory=dict)
    overall_quality: float = 0.0
    quality_grade: str = ""
    quality_feedback: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())
        if not self.distilled_at:
            self.distilled_at = datetime.now().isoformat()

    def to_markdown(self) -> str:
        """生成完整的蒸馏报告 Markdown"""
        lines = [
            f"# 🧪 知识蒸馏报告",
            f"",
            f"**会话**: `{self.id[:24]}...`",
            f"**时间**: {self.distilled_at[:16]}",
            f"**分析消息数**: {self.total_messages_analyzed}",
            f"**产出知识条目**: {len(self.knowledge_items)} 条",
            f"**高价值条目**: {self.high_value_items} 条 (≥70 分)",
            f"",
        ]

        # 质量评分展示
        if self.quality_scores:
            grade_icon = {"S": "🏆", "A": "⭐", "B": "✅", "C": "🔶", "D": "❌", "": "?"}
            lines.append(f"---")
            lines.append(f"## ⭐ 质量评分：**{self.overall_quality:.1f}/100** {grade_icon.get(self.quality_grade, '?')} ({self.quality_grade})")
            lines.append(f"")
            lines.append(f"| 评分维度 | 分数 | 权重 | 加权分 |")
            lines.append(f"|:---------|:----:|:----:|:------:|")

            dim_weights = {
                "depth_score": ("对话深度", 0.20),
                "breadth_score": ("知识广度", 0.15),
                "novelty_avg": ("新颖性", 0.15),
                "confidence_avg": ("可信度", 0.15),
                "applicability_avg": ("可迁移性", 0.10),
                "density_score": ("知识密度", 0.10),
                "diversity_score": ("多样性", 0.05),
                "actionability_score": ("可行动性", 0.10),
            }

            for key, (label, weight) in dim_weights.items():
                val = self.quality_scores.get(key, 0)
                weighted = val * weight
                bar = "█" * int(val / 5) + "░" * (20 - int(val / 5))
                lines.append(f"| {label} | {val:.1f} | {weight*100:.0f}% | {weighted:.1f} | {bar} |")

            lines.append(f"")
            if self.quality_feedback:
                lines.append(f"**改进建议**: {'; '.join(self.quality_feedback[:3])}")
                lines.append(f"")

        lines.append(f"---")
        lines.append(f"")

        # 分类统计
        lines.append("## 📊 知识分布")
        lines.append("")
        for cat, count in self.by_category.items():
            emoji = {"fact": "📌", "method": "🔧", "insight": "💡",
                     "pattern": "🔄", "anti-pattern": "⚠️"}.get(cat, "📝")
            lines.append(f"- {emoji} **{cat}**: {count} 条")
        lines.append("")

        # 高价值发现
        if self.key_findings:
            lines.append("## 🔑 关键发现")
            lines.append("")
            for i, finding in enumerate(self.key_findings, 1):
                lines.append(f"{i}. {finding}")
            lines.append("")

        # 建议的 Skill
        if self.suggested_skills:
            lines.append("## 🛠 建议生成 Skill")
            lines.append("")
            for skill in self.suggested_skills:
                lines.append(f"- `[待创建]` {skill}")
            lines.append("")

        # 行动项
        if self.action_items:
            lines.append("## ✅ 行动项")
            lines.append("")
            for item in self.action_items:
                lines.append(f"- [ ] {item}")
            lines.append("")

        # 详细知识列表（按分数排序）
        sorted_items = sorted(self.knowledge_items, key=lambda x: x.composite_score, reverse=True)
        lines.append("## 📚 知识详情")
        lines.append("")
        for item in sorted_items:
            lines.append(item.to_markdown())
            lines.append("---")
            lines.append("")

        return "\n".join(lines)

    def save(self, output_path: str = None):
        """保存报告到文件"""
        if not output_path:
            output_path = f"./distillation_reports/report_{self.id[:8]}.md"

        content = self.to_markdown()
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return output_path


# ============================================================
# 蒸馏器核心
# ============================================================

class KnowledgeDistiller:
    """
    知识蒸馏器

    用法:
        distiller = KnowledgeDistiller(output_dir="./data/distillation")
        report = distiller.distill_from_messages(messages)
        print(report.to_markdown())
    """

    # 各类别的关键词特征
    CATEGORY_PATTERNS = {
        "method": [
            r"(方法 | 步骤 | 流程 | 做法 | 实现 | 如何 | 怎么 | 步骤 | 流程 | 方案)",
            r"(首先 | 然后 | 接下来 | 最后 | 第一步 | 第二步 | 第\d+ 步)",
            r"(设计 | 实现 | 架构 | 框架 | 模式 | pattern)",
        ],
        "insight": [
            r"(原来 | 发现 | 意识到 | 洞察 | 关键 | 本质 | 核心 | 有趣的是 | 值得注意的是)",
            r"(其实 | 本质上 | 归根结底 | 深层原因)",
            r"(颠覆 | 打破常规 | 反直觉 | 出人意料)",
        ],
        "pattern": [
            r"(规律 | 模式 | 总是 | 通常 | 一般来说 | 常见 | 典型 | 惯例)",
            r"(每当.*就 | 一旦.*则 | 当.*时.*应该)",
        ],
        "anti-pattern": [
            r"(不要 | 避免 | 不应该 | 错误 | 坑 | 陷阱 | 反例 | 反面教材 | 教训)",
            r"(踩过.*坑 | 吃过.*亏 | 失败经验)",
        ],
        "fact": [
            r"(是 | 属于 | 定义为 | 指的是 | 即)",
        ],
    }

    # 质量评估关键词
    QUALITY_BOOSTERS = [
        "具体", "详细", "实际", "案例", "例子", "数据",
        "验证过", "测试过", "生产环境", "实战", "经验",
    ]

    NOVELTY_INDICATORS = [
        "新", "独特", "不同", "创新", "首次", "原创",
        "很少见", "非主流", "另类", "别具一格",
    ]

    def __init__(self, output_dir: str = "./data"):
        self.output_dir = Path(output_dir) / "distillation"
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def distill_from_messages(self, messages: List[Dict], source: str = "dialogue") -> DistillationReport:
        """
        从消息列表中提取知识

        Args:
            messages: 消息列表，每个消息包含 role 和 content
            source: 来源标识

        Returns:
            DistillationReport 完整报告
        """
        report = DistillationReport(
            total_messages_analyzed=len(messages),
        )

        all_knowledge = []

        # 遍历所有消息，提取知识
        for i, msg in enumerate(messages):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")

            if len(content) < 50:  # 跳过太短的消息
                continue

            items = self._extract_from_message(content, source, i)
            all_knowledge.extend(items)

        # 去重
        all_knowledge = self._deduplicate_knowledge(all_knowledge)

        report.knowledge_items = all_knowledge

        # 计算统计
        self._calculate_stats(report)

        # 质量评分
        self._evaluate_quality(report, messages)

        # 提取关键发现
        self._extract_key_findings(report)

        return report

    def distill_text(self, text: str, source: str = "text") -> DistillationReport:
        """
        从单段文本中提取知识

        Args:
            text: 输入文本
            source: 来源标识

        Returns:
            DistillationReport
        """
        messages = [{"role": "user", "content": text}]
        return self.distill_from_messages(messages, source)

    def _extract_from_message(self, content: str, source: str, index: int) -> List[DistilledKnowledge]:
        """从单条消息中提取知识"""
        items = []

        # 分割成句子（支持中英文标点）
        sentences = re.split(r'[.!?。！？\n]+', content)

        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 10:  # 跳过太短的句子
                continue

            # 分类
            category = self._classify_sentence(sentence)

            # 评分
            novelty = self._assess_novelty(sentence)
            confidence = self._assess_confidence(sentence)
            applicability = self._assess_applicability(sentence)

            # 提取标签
            tags = self._extract_tags(sentence)

            # 创建知识条目
            item = DistilledKnowledge(
                content=sentence,
                category=category,
                source=f"{source}_{index}",
                novelty_score=novelty,
                confidence_score=confidence,
                applicability_score=applicability,
                tags=tags,
                raw_quote=sentence,
            )

            items.append(item)

        return items

    def _classify_sentence(self, sentence: str) -> str:
        """分类句子"""
        # 按优先级匹配（method > insight > pattern > anti-pattern > fact）
        
        # Method: 包含步骤、方法关键词
        method_keywords = ["首先", "然后", "接下来", "最后", "第一步", "第二步",
                          "方法", "步骤", "流程", "做法", "实现", "如何", "怎么",
                          "设计", "架构", "模式"]
        if any(kw in sentence for kw in method_keywords):
            return "method"
        
        # Insight: 包含洞察、发现关键词
        insight_keywords = ["原来", "发现", "意识到", "洞察", "关键", "本质",
                           "核心", "有趣的是", "值得注意的是", "其实", "本质上",
                           "归根结底", "深层原因", "颠覆", "打破常规", "反直觉"]
        if any(kw in sentence for kw in insight_keywords):
            return "insight"
        
        # Anti-pattern: 包含警告、避免关键词
        anti_pattern_keywords = ["不要", "避免", "不应该", "错误", "坑", "陷阱",
                                 "反例", "教训", "踩过", "吃过亏", "失败"]
        if any(kw in sentence for kw in anti_pattern_keywords):
            return "anti-pattern"
        
        # Pattern: 包含规律、通常关键词
        pattern_keywords = ["规律", "总是", "通常", "一般来说", "常见", "典型",
                           "惯例", "每当", "一旦", "当"]
        if any(kw in sentence for kw in pattern_keywords):
            return "pattern"
        
        # Fact: 默认
        return "fact"

    def _assess_novelty(self, text: str) -> float:
        """评估新颖度"""
        text_lower = text.lower()
        count = sum(1 for indicator in self.NOVELTY_INDICATORS if indicator in text_lower)
        return min(1.0, count * 0.2 + 0.3)  # 基础分 0.3

    def _assess_confidence(self, text: str) -> float:
        """评估可信度"""
        text_lower = text.lower()
        count = sum(1 for booster in self.QUALITY_BOOSTERS if booster in text_lower)
        return min(1.0, count * 0.15 + 0.5)  # 基础分 0.5

    def _assess_applicability(self, text: str) -> float:
        """评估通用性"""
        # 通用性关键词
        general_terms = ["通常", "一般", "普遍", "大多数", "常见", "广泛"]
        specific_terms = ["特定", "某个", "这个", "那个", "仅", "只"]

        text_lower = text.lower()
        general_count = sum(1 for t in general_terms if t in text_lower)
        specific_count = sum(1 for t in specific_terms if t in text_lower)

        if general_count > specific_count:
            return 0.7 + (general_count - specific_count) * 0.1
        elif specific_count > general_count:
            return 0.3 + (general_count - specific_count) * 0.1
        else:
            return 0.5  # 中等

    def _extract_tags(self, text: str) -> List[str]:
        """提取标签"""
        tags = []

        # 技术术语
        tech_terms = ["python", "api", "database", "cache", "docker", "kubernetes",
                     "ml", "ai", "llm", "agent", "memory", "vector"]

        text_lower = text.lower()
        for term in tech_terms:
            if term in text_lower:
                tags.append(term)

        # 领域关键词
        domain_keywords = {
            "debug": ["错误", "bug", "异常", "修复"],
            "performance": ["性能", "速度", "优化", "慢"],
            "security": ["安全", "漏洞", "加密", "权限"],
            "design": ["设计", "架构", "模式", "结构"],
        }

        for domain, keywords in domain_keywords.items():
            if any(k in text_lower for k in keywords):
                tags.append(domain)

        return list(set(tags))[:5]  # 最多 5 个标签

    def _deduplicate_knowledge(self, items: List[DistilledKnowledge]) -> List[DistilledKnowledge]:
        """去重"""
        if not items:
            return []

        # 按内容相似度分组
        seen = {}
        unique = []

        for item in items:
            # 简单去重：前 50 个字符相同视为重复
            key = item.content[:50]
            if key not in seen:
                seen[key] = item
                unique.append(item)

        return unique

    def _calculate_stats(self, report: DistillationReport):
        """计算统计信息"""
        if not report.knowledge_items:
            return

        # 分类统计
        by_category = defaultdict(int)
        by_source = defaultdict(int)
        novelty_sum = 0
        confidence_sum = 0
        high_value = 0

        for item in report.knowledge_items:
            by_category[item.category] += 1
            by_source[item.source] += 1
            novelty_sum += item.novelty_score
            confidence_sum += item.confidence_score
            if item.composite_score >= 70:
                high_value += 1

        report.by_category = dict(by_category)
        report.by_source = dict(by_source)
        report.avg_novelty = novelty_sum / len(report.knowledge_items)
        report.avg_confidence = confidence_sum / len(report.knowledge_items)
        report.high_value_items = high_value

    def _evaluate_quality(self, report: DistillationReport, messages: List[Dict]):
        """质量评分"""
        if not report.knowledge_items:
            report.quality_scores = {}
            report.overall_quality = 0
            report.quality_grade = "D"
            return

        # 各维度评分
        depth_score = min(100, len(report.knowledge_items) * 10)  # 知识数量
        breadth_score = min(100, len(report.by_category) * 20)    # 类别多样性
        novelty_avg = report.avg_novelty * 100
        confidence_avg = report.avg_confidence * 100
        applicability_avg = sum(i.applicability_score for i in report.knowledge_items) / len(report.knowledge_items) * 100
        density_score = min(100, (len(report.knowledge_items) / max(1, report.total_messages_analyzed)) * 200)
        diversity_score = min(100, len(set(i.category for i in report.knowledge_items)) * 20)
        actionability_score = min(100, report.by_category.get("method", 0) * 20 + report.by_category.get("pattern", 0) * 15)

        report.quality_scores = {
            "depth_score": depth_score,
            "breadth_score": breadth_score,
            "novelty_avg": novelty_avg,
            "confidence_avg": confidence_avg,
            "applicability_avg": applicability_avg,
            "density_score": density_score,
            "diversity_score": diversity_score,
            "actionability_score": actionability_score,
        }

        # 综合评分
        weights = {
            "depth_score": 0.20,
            "breadth_score": 0.15,
            "novelty_avg": 0.15,
            "confidence_avg": 0.15,
            "applicability_avg": 0.10,
            "density_score": 0.10,
            "diversity_score": 0.05,
            "actionability_score": 0.10,
        }

        overall = sum(
            report.quality_scores.get(k, 0) * w
            for k, w in weights.items()
        )
        report.overall_quality = overall

        # 等级
        if overall >= 90:
            report.quality_grade = "S"
        elif overall >= 80:
            report.quality_grade = "A"
        elif overall >= 70:
            report.quality_grade = "B"
        elif overall >= 60:
            report.quality_grade = "C"
        else:
            report.quality_grade = "D"

        # 改进建议
        if depth_score < 50:
            report.quality_feedback.append("知识数量不足，建议深入讨论")
        if breadth_score < 50:
            report.quality_feedback.append("知识类型单一，建议拓展话题")
        if novelty_avg < 50:
            report.quality_feedback.append("新颖性较低，建议探讨创新点")

    def _extract_key_findings(self, report: DistillationReport):
        """提取关键发现"""
        # 高价值条目
        high_value_items = [i for i in report.knowledge_items if i.composite_score >= 70]
        if high_value_items:
            for item in high_value_items[:3]:
                report.key_findings.append(f"[{item.category.upper()}] {item.content[:100]}")

        # 建议的 Skill
        if report.by_category.get("method", 0) >= 3:
            report.suggested_skills.append("方法类知识可封装为 Skill")

        if report.by_category.get("pattern", 0) >= 2:
            report.suggested_skills.append("模式类知识可形成最佳实践")

        # 行动项
        anti_patterns = [i for i in report.knowledge_items if i.category == "anti-pattern"]
        if anti_patterns:
            report.action_items.append(f"审查 {len(anti_patterns)} 条反模式，避免重复错误")


# ============================================================
# 便捷函数
# ============================================================

def create_distiller(output_dir: str = "./data") -> KnowledgeDistiller:
    """创建知识蒸馏器实例"""
    return KnowledgeDistiller(output_dir)


def distill_text(text: str, output_dir: str = "./data") -> DistillationReport:
    """从文本中提取知识"""
    distiller = KnowledgeDistiller(output_dir)
    return distiller.distill_text(text)


def distill_messages(messages: List[Dict], output_dir: str = "./data") -> DistillationReport:
    """从消息列表中提取知识"""
    distiller = KnowledgeDistiller(output_dir)
    return distiller.distill_from_messages(messages)
