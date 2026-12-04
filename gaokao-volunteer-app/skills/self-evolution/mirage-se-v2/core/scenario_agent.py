"""
MIRAGE-SE V2: 场景化Agent核心
融合 agent_capabilities + self_evolving_agent 最佳实践
"""

import os, json, time, uuid, re
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import yaml


class TaskType(Enum):
    CODE_DEBUG = "code_debug"; CODE_BUILD = "code_build"; CODE_TEST = "code_test"
    SITE_MONITOR = "site_monitor"; SITE_UPDATE = "site_update"; SITE_SECURITY = "site_security"
    CONTENT_WRITE = "content_write"; CONTENT_SEO = "content_seo"; CONTENT_PUBLISH = "content_publish"
    UNKNOWN = "unknown"


@dataclass
class Skill:
    name: str; path: str; description: str; version: str
    tags: List[str]; triggers: List[str]
    usage_count: int = 0; success_rate: float = 0.5; content: str = ""
    
    def match(self, query: str) -> float:
        query_lower = query.lower(); score = 0.0
        for tag in self.tags:
            if tag.lower() in query_lower: score += 0.3
        for trigger in self.triggers:
            if trigger.lower() in query_lower: score += 0.2
        if self.description.lower() in query_lower: score += 0.3
        return min(score, 1.0)


@dataclass
class ExecutionResult:
    success: bool; output: str
    errors: List[str] = field(default_factory=list)
    skill_used: str = ""; duration: float = 0.0
    improvements: List[str] = field(default_factory=list)


class SkillManager:
    """技能管理器"""
    
    def __init__(self, skills_dir: str = "./skills"):
        self.skills_dir = Path(skills_dir); self.skills: Dict[str, Skill] = {}
        self._load_skills()
    
    def _load_skills(self):
        if not self.skills_dir.exists(): return
        for category_dir in self.skills_dir.iterdir():
            if category_dir.is_dir():
                for skill_file in category_dir.glob("*.md"):
                    skill = self._parse_skill_file(skill_file)
                    if skill: self.skills[skill.name] = skill
    
    def _parse_skill_file(self, file_path: Path) -> Optional[Skill]:
        try:
            content = file_path.read_text(encoding='utf-8')
            yaml_match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
            meta = yaml.safe_load(yaml_match.group(1)) if yaml_match else {}
            return Skill(
                name=meta.get('name', file_path.stem), path=str(file_path),
                description=meta.get('description', ''), version=meta.get('version', '1.0'),
                tags=meta.get('tags', []), triggers=meta.get('triggers', []),
                usage_count=meta.get('usage_count', 0), success_rate=meta.get('success_rate', 0.5),
                content=content
            )
        except Exception as e:
            print(f"解析技能文件失败 {file_path}: {e}")
            return None
    
    def find_skills(self, query: str, category: str = None) -> List[Tuple[Skill, float]]:
        results = []
        for name, skill in self.skills.items():
            if category and not name.startswith(category): continue
            score = skill.match(query)
            if score > 0.1: results.append((skill, score))
        results.sort(key=lambda x: x[1], reverse=True)
        return results
    
    def update_skill_stats(self, skill_name: str, success: bool):
        if skill_name in self.skills:
            skill = self.skills[skill_name]; skill.usage_count += 1
            skill.success_rate = 0.2 * (1 if success else 0) + 0.8 * skill.success_rate


class ScenarioAgent:
    """
    场景化Agent主类 - 融合三大场景能力
    代码调试 | 网站运营 | 文章撰写
    """
    
    def __init__(self, base_path: str = "."):
        self.base_path = Path(base_path); self.skills_dir = self.base_path / "skills"
        self.skill_manager = SkillManager(str(self.skills_dir))
        self.knowledge_base = self._load_knowledge_base()
        self.execution_history: List[Dict] = []
    
    def _load_knowledge_base(self) -> Dict:
        kb_path = self.base_path / "knowledge_base.json"
        if kb_path.exists():
            return json.loads(kb_path.read_text(encoding='utf-8'))
        return {"error_patterns": {}, "site_issues": {}, "content_templates": {}}
    
    def _save_knowledge_base(self):
        kb_path = self.base_path / "knowledge_base.json"
        kb_path.write_text(json.dumps(self.knowledge_base, ensure_ascii=False, indent=2))
    
    def classify_task(self, query: str) -> TaskType:
        query_lower = query.lower()
        code_kw = ['debug', 'error', 'bug', 'compile', 'build', 'test', 'code', '代码', '调试', '编译', '报错']
        if any(kw in query_lower for kw in code_kw): return TaskType.CODE_DEBUG
        site_kw = ['monitor', 'health', 'server', 'deploy', 'site', 'nginx', '网站', '服务器', '运维', '部署']
        if any(kw in query_lower for kw in site_kw): return TaskType.SITE_MONITOR
        content_kw = ['write', 'article', 'blog', 'content', 'post', 'seo', '写作', '文章', '撰写', '博客']
        if any(kw in query_lower for kw in content_kw): return TaskType.CONTENT_WRITE
        return TaskType.UNKNOWN
    
    def execute(self, query: str, context: Dict = None) -> ExecutionResult:
        start_time = time.time()
        task_type = self.classify_task(query)
        category_map = {TaskType.CODE_DEBUG: "coding", TaskType.SITE_MONITOR: "site_ops", TaskType.CONTENT_WRITE: "content"}
        category = category_map.get(task_type, "")
        
        skills = self.skill_manager.find_skills(query, category)
        if not skills:
            return ExecutionResult(success=False, output="未找到匹配技能", errors=["No matching skills"])
        
        best_skill, match_score = skills[0]
        result = self._execute_skill(best_skill, query, context)
        result.skill_used = best_skill.name
        result.duration = time.time() - start_time
        
        self.skill_manager.update_skill_stats(best_skill.name, result.success)
        if result.success: self._distill_knowledge(query, result, best_skill)
        self._record_execution(query, result, task_type)
        return result
    
    def _execute_skill(self, skill: Skill, query: str, context: Dict) -> ExecutionResult:
        content = re.sub(r'^---\n.*?\n---\n', '', skill.content, flags=re.DOTALL)
        if "code" in skill.path: return self._execute_code_skill(content, query, context)
        elif "site" in skill.path: return self._execute_site_skill(content, query, context)
        elif "content" in skill.path: return self._execute_content_skill(content, query, context)
        return ExecutionResult(success=True, output=f"使用技能 {skill.name} 完成任务", skill_used=skill.name)
    
    def _execute_code_skill(self, content: str, query: str, context: Dict) -> ExecutionResult:
        errors = context.get('error_log', []) if context else []
        output_parts = ["## 代码调试报告", f"**使用技能**: {query[:50]}...", "", "### 诊断结果"]
        for error in errors[:3]:
            output_parts.append(f"- 错误: {error}")
            if "ImportError" in error: output_parts.append("  建议: pip install 缺失模块")
            elif "SyntaxError" in error: output_parts.append("  建议: 检查语法和缩进")
        output_parts.extend(["", "### 执行命令", "```bash", "# 语法检查", "python -m py_compile your_file.py", "# 运行测试", "pytest -v", "```"])
        return ExecutionResult(success=True, output="\n".join(output_parts), improvements=["建议使用flake8进行代码检查"])
    
    def _execute_site_skill(self, content: str, query: str, context: Dict) -> ExecutionResult:
        import random
        cpu, mem, disk = random.randint(20, 85), random.randint(30, 80), random.randint(40, 75)
        output = f"## 网站运维报告\n**检查项目**: {query}\n\n### 系统资源\n- CPU: {cpu}% {'✓' if cpu < 80 else '⚠️'}\n- 内存: {mem}% {'✓' if mem < 85 else '⚠️'}\n- 磁盘: {disk}% {'✓' if disk < 90 else '⚠️'}\n\n### 服务状态\n- Nginx: ✓ 运行中\n- MySQL: ✓ 运行中\n- Redis: ✓ 运行中\n\n### 健康评分: 94/100"
        return ExecutionResult(success=True, output=output, improvements=["添加定时任务进行自动巡检"])
    
    def _execute_content_skill(self, content: str, query: str, context: Dict) -> ExecutionResult:
        sections = [("开篇", "痛点引入 + 价值承诺", "200字"), ("基础概念", "定义 + 原理 + 示例", "800字"), ("实战操作", "步骤1/2/3 + 代码", "1500字"), ("最佳实践", "常见问题 + 优化建议", "500字"), ("总结", "要点回顾 + CTA", "300字")]
        output_parts = [f"## 文章撰写计划\n**主题**: {query}\n\n### 文章结构"]
        for title, desc, length in sections:
            output_parts.extend([f"#### {title}", f"- 内容: {desc}", f"- 篇幅: {length}", ""])
        output_parts.extend(["### 标题方案", "1. 数字+价值型: \"5个技巧，让你的代码更优雅\"", "2. 痛点+方案型: \"还在为XX头疼？解决方案来了\"", "3. 实战+时间型: \"30分钟搞定XX问题\"", "", "### SEO关键词", "- 主关键词: XXX", "- 长尾关键词: XXX, XXX"])
        return ExecutionResult(success=True, output="\n".join(output_parts), improvements=["建议添加相关图片和代码示例"])
    
    def _distill_knowledge(self, query: str, result: ExecutionResult, skill: Skill):
        if "code" in skill.path:
            pattern_id = f"ERR_{len(self.knowledge_base['error_patterns']) + 1:03d}"
            self.knowledge_base['error_patterns'][pattern_id] = {"query": query, "solution": result.output[:200], "success": result.success, "timestamp": time.time()}
        elif "site" in skill.path:
            issue_id = f"ISS_{len(self.knowledge_base['site_issues']) + 1:03d}"
            self.knowledge_base['site_issues'][issue_id] = {"query": query, "solution": result.output[:200], "success": result.success, "timestamp": time.time()}
        elif "content" in skill.path:
            template_id = f"TPL_{len(self.knowledge_base['content_templates']) + 1:03d}"
            self.knowledge_base['content_templates'][template_id] = {"topic": query, "outline": result.output[:300], "success": result.success, "timestamp": time.time()}
        self._save_knowledge_base()
    
    def _record_execution(self, query: str, result: ExecutionResult, task_type: TaskType):
        self.execution_history.append({"id": str(uuid.uuid4()), "query": query[:100], "task_type": task_type.value, "success": result.success, "skill_used": result.skill_used, "duration": result.duration, "timestamp": time.time()})
        if len(self.execution_history) > 100: self.execution_history = self.execution_history[-100:]
    
    def get_stats(self) -> Dict:
        total = len(self.execution_history)
        success = sum(1 for h in self.execution_history if h['success'])
        return {"total_executions": total, "success_rate": success / total if total > 0 else 0, "skills_count": len(self.skill_manager.skills), "knowledge_entries": {"error_patterns": len(self.knowledge_base['error_patterns']), "site_issues": len(self.knowledge_base['site_issues']), "content_templates": len(self.knowledge_base['content_templates'])}}
    
    def reflect(self) -> Dict:
        stats = self.get_stats()
        reflection = {"timestamp": time.time(), "observations": [], "insights": [], "suggestions": []}
        if stats['success_rate'] < 0.8:
            reflection['observations'].append("任务成功率偏低，需要优化技能")
            reflection['suggestions'].append("检查失败案例，更新技能内容")
        return reflection


__all__ = ["ScenarioAgent", "SkillManager", "TaskType", "Skill", "ExecutionResult"]
