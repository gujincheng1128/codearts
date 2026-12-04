"""
MIRAGE-SE V2: YAML技能管理系统
融合 WinClaw MIRAGE-SE skill_manager.py 最佳实践

Layer 3: 技能配置层
核心职责：技能加载、注册、匹配、执行
"""

import os
import yaml
import json
import time
import re
from pathlib import Path
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class SkillParameter:
    """技能参数"""
    name: str
    type: str  # string, integer, float, boolean, list, dict
    required: bool = True
    default: Any = None
    description: str = ""
    choices: List[str] = field(default_factory=list)


@dataclass
class Skill:
    """技能定义"""
    id: str
    name: str
    domain: str  # coding, site_ops, content
    scenario_type: str  # code_debug, website_ops, content_creation
    description: str
    version: str = "1.0"
    
    # 参数
    parameters: List[SkillParameter] = field(default_factory=list)
    
    # 执行配置
    executor: str = ""  # python, shell, api, custom
    script_path: str = ""
    command: str = ""
    api_endpoint: str = ""
    
    # 匹配规则
    keywords: List[str] = field(default_factory=list)
    patterns: List[str] = field(default_factory=list)
    
    # 元数据
    author: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    usage_count: int = 0
    success_rate: float = 0.0
    
    # 扩展
    metadata: Dict = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'id': self.id,
            'name': self.name,
            'domain': self.domain,
            'scenario_type': self.scenario_type,
            'description': self.description,
            'version': self.version,
            'parameters': [
                {
                    'name': p.name,
                    'type': p.type,
                    'required': p.required,
                    'default': p.default,
                    'description': p.description,
                    'choices': p.choices
                } for p in self.parameters
            ],
            'executor': self.executor,
            'script_path': self.script_path,
            'command': self.command,
            'api_endpoint': self.api_endpoint,
            'keywords': self.keywords,
            'patterns': self.patterns,
            'author': self.author,
            'created_at': self.created_at,
            'updated_at': self.updated_at,
            'usage_count': self.usage_count,
            'success_rate': self.success_rate,
            'metadata': self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Skill':
        """从字典创建"""
        parameters = [SkillParameter(**p) for p in data.get('parameters', [])]
        return cls(
            id=data['id'],
            name=data['name'],
            domain=data['domain'],
            scenario_type=data.get('scenario_type', ''),
            description=data['description'],
            version=data.get('version', '1.0'),
            parameters=parameters,
            executor=data.get('executor', ''),
            script_path=data.get('script_path', ''),
            command=data.get('command', ''),
            api_endpoint=data.get('api_endpoint', ''),
            keywords=data.get('keywords', []),
            patterns=data.get('patterns', []),
            author=data.get('author', ''),
            created_at=data.get('created_at', time.time()),
            updated_at=data.get('updated_at', time.time()),
            usage_count=data.get('usage_count', 0),
            success_rate=data.get('success_rate', 0.0),
            metadata=data.get('metadata', {})
        )
    
    def to_yaml(self) -> str:
        """转换为 YAML"""
        return yaml.dump(self.to_dict(), allow_unicode=True, sort_keys=False)
    
    @classmethod
    def from_yaml(cls, yaml_str: str) -> 'Skill':
        """从 YAML 创建"""
        data = yaml.safe_load(yaml_str)
        return cls.from_dict(data)


class SkillManager:
    """
    技能管理器
    
    功能:
    - 加载技能 (YAML格式)
    - 注册技能
    - 智能匹配 (关键词+正则+成功率)
    - 执行技能
    - 统计技能
    """
    
    def __init__(self, skills_dir: str = "./skills"):
        self.skills_dir = Path(skills_dir)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        
        self.skills: Dict[str, Skill] = {}
        self.domain_index: Dict[str, List[str]] = {}  # domain -> skill_ids
        self.keyword_index: Dict[str, List[str]] = {}  # keyword -> skill_ids
        
        self._load_skills()
    
    def _load_skills(self):
        """加载所有技能"""
        if not self.skills_dir.exists():
            self._init_default_skills()
            return
        
        for skill_file in self.skills_dir.glob("**/*.yaml"):
            try:
                skill = self._load_skill_file(skill_file)
                if skill:
                    self.register_skill(skill)
            except Exception as e:
                print(f"加载技能失败 {skill_file}: {e}")
        
        for skill_file in self.skills_dir.glob("**/*.yml"):
            try:
                skill = self._load_skill_file(skill_file)
                if skill:
                    self.register_skill(skill)
            except Exception as e:
                print(f"加载技能失败 {skill_file}: {e}")
        
        # 如果没有技能，创建默认技能
        if not self.skills:
            self._init_default_skills()
        
        print(f"✅ 已加载 {len(self.skills)} 个技能")
    
    def _init_default_skills(self):
        """初始化默认技能"""
        default_skills = [
            # 代码调试技能
            Skill(
                id="debug_python_syntax",
                name="Python 语法错误调试",
                domain="coding",
                scenario_type="code_debug",
                description="分析和修复 Python 语法错误",
                executor="python",
                keywords=['SyntaxError', '语法错误', 'invalid syntax', 'IndentationError', '缩进错误', 'NameError', 'TypeError'],
                patterns=[r'syntaxerror', r'indentationerror', r'nameerror', r'typeerror'],
                metadata={
                    'supported_errors': ['SyntaxError', 'IndentationError', 'NameError', 'TypeError', 'AttributeError'],
                    'tools': ['ast', 'py_compile', 'traceback']
                }
            ),
            # 网站运营技能
            Skill(
                id="monitor_server_health",
                name="服务器健康检查",
                domain="site_ops",
                scenario_type="website_ops",
                description="检查服务器CPU、内存、磁盘、服务状态",
                executor="shell",
                keywords=['健康检查', '服务器', 'health', 'CPU', '内存', '监控'],
                patterns=[r'health.check', r'server.*status', r'cpu.*memory'],
                metadata={
                    'checks': ['cpu', 'memory', 'disk', 'services', 'ports']
                }
            ),
            # 文章撰写技能
            Skill(
                id="write_tech_article",
                name="技术文章撰写",
                domain="content",
                scenario_type="content_creation",
                description="撰写技术博客、教程、评测文章",
                executor="custom",
                keywords=['写文章', '技术博客', '教程', 'article', 'blog', 'SEO'],
                patterns=[r'write.*article', r'tutorial', r'step.by.step'],
                metadata={
                    'styles': ['tutorial', 'review', 'opinion', 'news']
                }
            )
        ]
        
        for skill in default_skills:
            self.register_skill(skill)
    
    def _load_skill_file(self, filepath: Path) -> Optional[Skill]:
        """加载单个技能文件"""
        try:
            content = filepath.read_text(encoding='utf-8')
            skill = Skill.from_yaml(content)
            skill.metadata['source_file'] = str(filepath)
            return skill
        except Exception as e:
            print(f"解析技能文件失败 {filepath}: {e}")
            return None
    
    def register_skill(self, skill: Skill):
        """注册技能"""
        self.skills[skill.id] = skill
        
        # 更新域索引
        if skill.domain not in self.domain_index:
            self.domain_index[skill.domain] = []
        if skill.id not in self.domain_index[skill.domain]:
            self.domain_index[skill.domain].append(skill.id)
        
        # 更新关键词索引
        for keyword in skill.keywords:
            keyword_lower = keyword.lower()
            if keyword_lower not in self.keyword_index:
                self.keyword_index[keyword_lower] = []
            if skill.id not in self.keyword_index[keyword_lower]:
                self.keyword_index[keyword_lower].append(skill.id)
        
        # 保存技能
        self._save_skill(skill)
    
    def _save_skill(self, skill: Skill):
        """保存技能到文件"""
        skill_dir = self.skills_dir / skill.domain
        skill_dir.mkdir(parents=True, exist_ok=True)
        
        filename = f"{skill.id}.yaml"
        filepath = skill_dir / filename
        filepath.write_text(skill.to_yaml(), encoding='utf-8')
    
    def unregister_skill(self, skill_id: str):
        """注销技能"""
        if skill_id not in self.skills:
            return
        
        skill = self.skills[skill_id]
        
        # 从索引中移除
        if skill.domain in self.domain_index:
            if skill_id in self.domain_index[skill.domain]:
                self.domain_index[skill.domain].remove(skill_id)
        
        for keyword in skill.keywords:
            keyword_lower = keyword.lower()
            if keyword_lower in self.keyword_index:
                if skill_id in self.keyword_index[keyword_lower]:
                    self.keyword_index[keyword_lower].remove(skill_id)
        
        # 删除技能
        del self.skills[skill_id]
    
    def match_skill(self, query: str, domain: str = None, 
                   scenario_type: str = None) -> Optional[Skill]:
        """
        智能匹配技能
        
        融合 WinClaw 评分机制:
        - 关键词匹配: +2分
        - 正则匹配: +3分
        - 场景类型匹配: +1分
        - 成功率加权: * (0.5 + success_rate * 0.5)
        """
        query_lower = query.lower()
        candidates = []
        
        # 1. 按域筛选
        if domain:
            domain_skills = self.domain_index.get(domain, [])
        else:
            domain_skills = list(self.skills.keys())
        
        # 2. 关键词/正则匹配
        for skill_id in domain_skills:
            skill = self.skills[skill_id]
            score = 0
            
            # 关键词匹配 (+2分)
            for keyword in skill.keywords:
                if keyword.lower() in query_lower:
                    score += 2
            
            # 正则匹配 (+3分)
            for pattern in skill.patterns:
                if re.search(pattern, query_lower, re.IGNORECASE):
                    score += 3
            
            # 场景类型匹配 (+1分)
            if scenario_type and skill.scenario_type == scenario_type:
                score += 1
            
            # 成功率加权
            if score > 0:
                weighted_score = score * (0.5 + skill.success_rate * 0.5)
                candidates.append((weighted_score, skill))
        
        # 3. 按分数排序
        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            return candidates[0][1]
        
        return None
    
    def get_skills_by_domain(self, domain: str) -> List[Skill]:
        """按域获取技能"""
        skill_ids = self.domain_index.get(domain, [])
        return [self.skills[skill_id] for skill_id in skill_ids if skill_id in self.skills]
    
    def get_all_skills(self) -> List[Skill]:
        """获取所有技能"""
        return list(self.skills.values())
    
    def create_skill(self, name: str, domain: str, scenario_type: str,
                    description: str, executor: str = "python",
                    parameters: List[Dict] = None,
                    keywords: List[str] = None,
                    patterns: List[str] = None) -> Skill:
        """创建新技能"""
        import hashlib
        skill_id = f"{domain}_{re.sub(r'[^\w]', '_', name.lower())}_{hashlib.md5(str(time.time()).encode()).hexdigest()[:6]}"
        
        skill = Skill(
            id=skill_id,
            name=name,
            domain=domain,
            scenario_type=scenario_type,
            description=description,
            executor=executor,
            parameters=[SkillParameter(**p) for p in (parameters or [])],
            keywords=keywords or [],
            patterns=patterns or []
        )
        
        self.register_skill(skill)
        return skill
    
    def update_skill(self, skill_id: str, **kwargs):
        """更新技能"""
        if skill_id not in self.skills:
            return
        
        skill = self.skills[skill_id]
        
        for key, value in kwargs.items():
            if hasattr(skill, key):
                setattr(skill, key, value)
        
        skill.updated_at = time.time()
        self._save_skill(skill)
    
    def record_usage(self, skill_id: str, success: bool):
        """记录使用 - 更新成功率"""
        if skill_id not in self.skills:
            return
        
        skill = self.skills[skill_id]
        skill.usage_count += 1
        
        # 平滑更新成功率
        if skill.usage_count == 1:
            skill.success_rate = 1.0 if success else 0.0
        else:
            skill.success_rate = (skill.success_rate * (skill.usage_count - 1) + 
                                 (1.0 if success else 0.0)) / skill.usage_count
        
        self._save_skill(skill)
    
    def get_stats(self) -> Dict:
        """获取统计"""
        by_domain = {}
        for domain, skill_ids in self.domain_index.items():
            by_domain[domain] = {
                'count': len(skill_ids),
                'skills': [self.skills[sid].name for sid in skill_ids if sid in self.skills]
            }
        
        total_usage = sum(s.usage_count for s in self.skills.values())
        avg_success_rate = sum(s.success_rate for s in self.skills.values()) / len(self.skills) if self.skills else 0
        
        return {
            'total_skills': len(self.skills),
            'by_domain': by_domain,
            'total_usage': total_usage,
            'avg_success_rate': avg_success_rate
        }


# ========== 导出 ==========
__all__ = ["SkillManager", "Skill", "SkillParameter"]
