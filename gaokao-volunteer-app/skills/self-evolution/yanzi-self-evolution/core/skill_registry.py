"""
燕子技能注册表 - 技能发现、注册、匹配、调度
融合 Hermes + MIRAGE-SE 渐进式加载 + 胡霞技能系统

核心功能:
- 技能发现: 扫描技能目录, 解析 SKILL.md
- 技能注册: 注册/更新/注销技能
- 智能匹配: 关键词/模式/语义匹配
- 渐进加载: Tier 0-3 分级加载
- 依赖管理: 技能间依赖检测与排序
- 版本管理: 技能版本控制与回滚
"""

import json
import re
import hashlib
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict


# ==================== 数据类 ====================

@dataclass
class SkillTrigger:
    """技能触发条件"""
    type: str              # keyword, pattern, semantic, event
    value: str             # 触发值
    confidence: float = 0.8  # 触发置信度
    priority: int = 0       # 优先级 (越高越先执行)


@dataclass
class SkillDependency:
    """技能依赖"""
    skill_name: str
    type: str = "hard"       # hard(必须) / soft(推荐)
    reason: str = ""


@dataclass
class SkillManifest:
    """技能清单"""
    name: str
    version: str
    description: str
    author: str = "yanzi"
    platforms: List[str] = field(default_factory=lambda: ["windows", "linux", "macos"])
    tier: int = 0            # 0=always, 1=session, 2=event, 3=on-demand
    
    triggers: List[SkillTrigger] = field(default_factory=list)
    dependencies: List[SkillDependency] = field(default_factory=list)
    required_env: List[str] = field(default_factory=list)
    required_files: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # 内容
    skill_content: str = ""    # SKILL.md 原始内容
    skill_dir: str = ""        # 技能目录路径
    last_updated: str = ""
    is_valid: bool = True
    error_message: str = ""


@dataclass
class SkillMatchResult:
    """技能匹配结果"""
    skill: SkillManifest
    match_type: str            # keyword, pattern, semantic, tier
    confidence: float
    reason: str = ""


# ==================== 技能注册表 ====================

class SkillRegistry:
    """
    技能注册中心
    
    核心职责:
    1. 扫描并解析技能目录, 构建技能索引
    2. 维护技能注册表 (CRUD)
    3. 智能匹配: 根据用户请求找到最佳技能
    4. 渐进加载: Tier 分级加载策略
    5. 依赖解析: 检测并解决技能依赖
    6. 版本管理: 版本控制与回滚
    """
    
    # Tier 分级常量
    TIER_ALWAYS = 0    # 常驻加载 (如 yanzi-self-evolution)
    TIER_SESSION = 1   # 会话级加载
    TIER_EVENT = 2     # 事件触发加载
    TIER_ONDEMAND = 3  # 按需加载
    
    # 匹配权重
    KEYWORD_WEIGHT = 0.6
    PATTERN_WEIGHT = 0.4
    
    def __init__(
        self,
        skills_dir: str = None,
        config: Dict = None
    ):
        """
        初始化技能注册表
        
        Args:
            skills_dir: 技能目录路径
            config: 配置参数
        """
        self.skills_dir = Path(skills_dir) if skills_dir else Path(__file__).parent.parent / "skills"
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        
        self.config = config or {}
        
        # 技能注册表: name -> SkillManifest
        self._registry: Dict[str, SkillManifest] = {}
        
        # 技能索引: name -> 路径 + 元数据
        self._index: Dict[str, Dict[str, Any]] = {}
        
        # 匹配索引: keyword -> [skill_names]
        self._keyword_index: Dict[str, List[str]] = defaultdict(list)
        
        # 版本历史: name -> {version -> manifest}
        self._version_history: Dict[str, Dict[str, SkillManifest]] = defaultdict(dict)
        
        # 加载状态
        self._loaded_tiers: set = set()
        self._auto_discover()
    
    def _auto_discover(self):
        """自动发现并注册技能"""
        if not self.skills_dir.exists():
            return
        
        for skill_dir in self.skills_dir.iterdir():
            if skill_dir.is_dir() and not skill_dir.name.startswith('.'):
                manifest = self._parse_skill_dir(skill_dir)
                if manifest and manifest.is_valid:
                    self._registry[manifest.name] = manifest
                    self._index[manifest.name] = {
                        "path": str(skill_dir),
                        "tier": manifest.tier,
                        "version": manifest.version,
                        "last_updated": manifest.last_updated
                    }
                    
                    # 构建关键词索引
                    for trigger in manifest.triggers:
                        if trigger.type == "keyword":
                            self._keyword_index[trigger.value].append(manifest.name)
    
    def _parse_skill_dir(self, skill_dir: Path) -> Optional[SkillManifest]:
        """
        解析技能目录, 提取清单
        
        Args:
            skill_dir: 技能目录路径
            
        Returns:
            SkillManifest 或 None
        """
        manifest = SkillManifest(
            name=skill_dir.name,
            version="1.0.0",
            description="",
            author="unknown",
            skill_dir=str(skill_dir),
            last_updated=datetime.now().isoformat()
        )
        
        # 读取 SKILL.md
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            manifest.is_valid = False
            manifest.error_message = "No SKILL.md found"
            return manifest
        
        try:
            with open(skill_md, 'r', encoding='utf-8') as f:
                content = f.read()
                manifest.skill_content = content
                
                # 解析 YAML frontmatter
                yaml_match = re.match(r'^---\n(.*?)\n---\n(.*)$', content, re.DOTALL)
                if yaml_match:
                    yaml_content = yaml_match.group(1)
                    body = yaml_match.group(2)
                    
                    # 解析 frontmatter 字段
                    for line in yaml_content.split('\n'):
                        line = line.strip()
                        if ':' in line:
                            key, value = line.split(':', 1)
                            key = key.strip()
                            value = value.strip()
                            
                            if key == 'name':
                                manifest.name = value
                            elif key == 'version':
                                manifest.version = value
                            elif key == 'description':
                                manifest.description = value
                            elif key == 'author':
                                manifest.author = value
                            elif key == 'platforms':
                                # 解析 [windows, linux, macos]
                                platforms = re.findall(r'"([^"]+)"', value)
                                if not platforms:
                                    platforms = re.findall(r'\[([^\]]+)\]', value)
                                    platforms = [p.strip() for p in platforms[0].split(',')] if platforms else []
                                manifest.platforms = platforms
                            elif key == 'tier':
                                try:
                                    manifest.tier = int(value)
                                except ValueError:
                                    manifest.tier = 2
                            elif key == 'yanzi':
                                # 解析 yanzi 元数据
                                tags = re.findall(r'tags:\s*\[([^\]]+)\]', yaml_content)
                                if tags:
                                    manifest.metadata['tags'] = [t.strip() for t in tags[0].split(',')]
                                trigger_words = re.findall(r'trigger_words:\s*\[([^\]]+)\]', yaml_content)
                                if trigger_words:
                                    manifest.metadata['trigger_words'] = [t.strip() for t in trigger_words[0].split(',')]
                    
                    manifest.description = manifest.description or "No description"
                    
                    # 提取触发条件
                    trigger_sections = re.findall(r'## (?:触发条件|Trigger)', body, re.IGNORECASE)
                    trigger_content = re.findall(r'### .*?\n(.*?)(?=###|\Z)', body, re.DOTALL)
                    
                    if trigger_content:
                        for section in trigger_content:
                            # 解析 YAML 触发器
                            yaml_triggers = re.findall(r'- "(.*?)"', section)
                            for trigger_text in yaml_triggers:
                                manifest.triggers.append(SkillTrigger(
                                    type="keyword",
                                    value=trigger_text,
                                    confidence=0.8
                                ))
                    
                    # 检测 Tier
                    manifest.tier = self._detect_tier(manifest)
                    
        except Exception as e:
            manifest.is_valid = False
            manifest.error_message = str(e)
        
        return manifest
    
    def _detect_tier(self, manifest: SkillManifest) -> int:
        """
        自动检测 Tier 级别
        
        规则:
        - Tier 0: 自进化核心、系统级技能
        - Tier 1: 会话级、高频使用
        - Tier 2: 事件触发、中等频率
        - Tier 3: 按需、低频
        """
        name = manifest.name.lower()
        description = manifest.description.lower()
        
        # Tier 0: 自进化核心
        tier0_keywords = [
            'self-evolution', 'evolution', 'core', 'system',
            'yanzi', 'hermes', 'agent'
        ]
        for kw in tier0_keywords:
            if kw in name or kw in description:
                return 0
        
        # Tier 1: 高频使用
        tier1_keywords = [
            'memory', 'chat', 'conversation', 'daily',
            'coding', 'debug', 'review', 'deploy'
        ]
        for kw in tier1_keywords:
            if kw in name or kw in description:
                return 1
        
        # Tier 2: 事件触发
        tier2_keywords = [
            'research', 'analysis', 'report', 'audit',
            'search', 'browser', 'monitor'
        ]
        for kw in tier2_keywords:
            if kw in name or kw in description:
                return 2
        
        # 默认 Tier 3
        return 3
    
    # ==================== CRUD 操作 ====================

    def register(self, manifest: SkillManifest) -> bool:
        """
        注册技能
        
        Args:
            manifest: 技能清单
            
        Returns:
            是否成功
        """
        # 版本管理
        if manifest.name in self._version_history:
            history = self._version_history[manifest.name]
            if manifest.version in history:
                # 更新现有版本
                history[manifest.version] = manifest
            else:
                # 新版本的旧版本标记为废弃
                history[manifest.version] = manifest
                # 找到当前最新版本
                current_version = max(
                    [v for v in history if 'deprecated' not in history[v].metadata],
                    key=lambda v: self._parse_version(v)
                )
                history[current_version].metadata['deprecated'] = True
        
        self._registry[manifest.name] = manifest
        
        # 更新索引
        self._index[manifest.name] = {
            "path": manifest.skill_dir,
            "tier": manifest.tier,
            "version": manifest.version,
            "last_updated": manifest.last_updated
        }
        
        # 更新关键词索引
        for trigger in manifest.triggers:
            if trigger.type == "keyword":
                if manifest.name not in self._keyword_index[trigger.value]:
                    self._keyword_index[trigger.value].append(manifest.name)
        
        # 保存清单
        self._save_manifest(manifest)
        
        return True
    
    def unregister(self, skill_name: str) -> bool:
        """注销技能"""
        if skill_name in self._registry:
            del self._registry[skill_name]
            if skill_name in self._index:
                del self._index[skill_name]
            # 删除清单文件
            manifest_file = Path(self.skills_dir) / skill_name / "manifest.json"
            if manifest_file.exists():
                manifest_file.unlink()
            return True
        return False
    
    def get_skill(self, skill_name: str) -> Optional[SkillManifest]:
        """获取技能清单"""
        return self._registry.get(skill_name)
    
    def list_skills(
        self,
        tier: int = None,
        category: str = None,
        search: str = None
    ) -> List[SkillManifest]:
        """
        列出技能
        
        Args:
            tier: 按 Tier 过滤
            category: 按类别过滤
            search: 按关键词搜索
            
        Returns:
            技能列表
        """
        skills = list(self._registry.values())
        
        if tier is not None:
            skills = [s for s in skills if s.tier == tier]
        
        if category:
            skills = [
                s for s in skills
                if category.lower() in s.description.lower()
                or category.lower() in s.name.lower()
            ]
        
        if search:
            skills = [
                s for s in skills
                if search.lower() in s.description.lower()
                or search.lower() in s.name.lower()
                or any(search.lower() in t.value.lower() for t in s.triggers)
            ]
        
        return skills
    
    def get_tier_skills(self, tier: int) -> List[SkillManifest]:
        """获取指定 Tier 的所有技能"""
        return [s for s in self._registry.values() if s.tier == tier]
    
    # ==================== 匹配引擎 ====================

    def match_skill(
        self,
        query: str,
        match_type: str = "best",
        min_confidence: float = 0.5
    ) -> Optional[SkillMatchResult]:
        """
        智能匹配技能
        
        Args:
            query: 用户查询
            match_type: 匹配类型 (best/keyword/pattern/semantic/tier)
            min_confidence: 最低置信度
            
        Returns:
            匹配结果或 None
        """
        if match_type == "best":
            # 尝试所有匹配方式, 取最高分
            best = None
            best_score = 0.0
            
            for mtype in ["keyword", "pattern", "semantic"]:
                result = self.match_skill(query, mtype, min_confidence)
                if result and result.confidence > best_score:
                    best = result
                    best_score = result.confidence
            
            return best
        
        elif match_type == "keyword":
            return self._keyword_match(query)
        
        elif match_type == "pattern":
            return self._pattern_match(query)
        
        elif match_type == "semantic":
            return self._semantic_match(query)
        
        elif match_type == "tier":
            return self._tier_match(query, min_confidence)
        
        return None
    
    def _keyword_match(self, query: str) -> Optional[SkillMatchResult]:
        """关键词匹配"""
        query_lower = query.lower()
        best_match = None
        best_score = 0.0
        
        # 直接关键词匹配
        if query_lower in self._keyword_index:
            for skill_name in self._keyword_index[query_lower]:
                skill = self._registry.get(skill_name)
                if skill:
                    score = 0.6 + (0.2 if skill.tier <= 1 else 0)
                    if score > best_score:
                        best_score = score
                        best_match = SkillMatchResult(
                            skill=skill,
                            match_type="keyword",
                            confidence=score,
                            reason=f"关键词匹配: {query_lower}"
                        )
        
        # 模糊匹配
        for skill_name, info in self._index.items():
            if query_lower in skill_name.lower():
                skill = self._registry.get(skill_name)
                if skill:
                    score = 0.5 + (0.1 if skill.tier <= 1 else 0)
                    if score > best_score:
                        best_score = score
                        best_match = SkillMatchResult(
                            skill=skill,
                            match_type="keyword",
                            confidence=score,
                            reason=f"模糊匹配: {skill_name}"
                        )
        
        return best_match if best_score >= 0.5 else None
    
    def _pattern_match(self, query: str) -> Optional[SkillMatchResult]:
        """模式匹配 (支持正则)"""
        try:
            pattern = re.compile(query, re.IGNORECASE)
            best_match = None
            best_score = 0.0
            
            for skill_name, skill in self._registry.items():
                # 匹配描述
                if pattern.search(skill.description):
                    score = 0.7 + (0.1 if skill.tier <= 1 else 0)
                    if score > best_score:
                        best_score = score
                        best_match = SkillMatchResult(
                            skill=skill,
                            match_type="pattern",
                            confidence=score,
                            reason=f"描述匹配: {skill.description[:50]}"
                        )
                
                # 匹配触发条件
                for trigger in skill.triggers:
                    if pattern.search(trigger.value):
                        score = 0.6 + (0.1 if skill.tier <= 1 else 0)
                        if score > best_score:
                            best_score = score
                            best_match = SkillMatchResult(
                                skill=skill,
                                match_type="pattern",
                                confidence=score,
                                reason=f"触发条件匹配: {trigger.value}"
                            )
            
            return best_match if best_score >= 0.5 else None
        
        except re.error:
            return None
    
    def _semantic_match(self, query: str) -> Optional[SkillMatchResult]:
        """语义匹配 (TF-IDF + 关键词重叠)"""
        best_match = None
        best_score = 0.0
        
        # 简单语义匹配: 关键词重叠度
        query_tokens = set(re.findall(r'[a-zA-Z\u4e00-\u9fff]+', query.lower()))
        
        for skill_name, skill in self._registry.items():
            # 技能描述分词
            skill_tokens = set(re.findall(r'[a-zA-Z\u4e00-\u9fff]+', skill.description.lower()))
            
            # Jaccard 相似度
            if query_tokens and skill_tokens:
                intersection = query_tokens & skill_tokens
                union = query_tokens | skill_tokens
                similarity = len(intersection) / len(union) if union else 0
                
                # 考虑 Tier 权重
                tier_weight = {0: 1.5, 1: 1.2, 2: 1.0, 3: 0.8}
                score = similarity * tier_weight.get(skill.tier, 1.0)
                
                if score > best_score:
                    best_score = score
                    best_match = SkillMatchResult(
                        skill=skill,
                        match_type="semantic",
                        confidence=score,
                        reason=f"语义相似度: {similarity:.2f}"
                    )
        
        return best_match if best_score >= 0.3 else None
    
    def _tier_match(self, query: str, min_confidence: float) -> Optional[SkillMatchResult]:
        """Tier 回退匹配"""
        # 如果没有其他匹配, 返回最高 Tier 的技能
        for tier in [0, 1, 2, 3]:
            tier_skills = self.get_tier_skills(tier)
            if tier_skills:
                # 选择第一个匹配的技能
                for skill in tier_skills:
                    if query.lower() in skill.description.lower() or query.lower() in skill.name.lower():
                        return SkillMatchResult(
                            skill=skill,
                            match_type="tier",
                            confidence=min_confidence,
                            reason=f"Tier {tier} 回退匹配"
                        )
        return None
    
    def match_skills(
        self,
        query: str,
        limit: int = 5,
        exclude_tier: int = None
    ) -> List[SkillMatchResult]:
        """
        匹配所有相关技能
        
        Args:
            query: 查询文本
            limit: 最大返回数量
            exclude_tier: 排除的 Tier
            
        Returns:
            匹配结果列表
        """
        results = []
        seen = set()
        
        for match_type in ["keyword", "pattern", "semantic", "tier"]:
            result = self.match_skill(query, match_type)
            if result and result.skill.name not in seen:
                if exclude_tier is None or result.skill.tier != exclude_tier:
                    results.append(result)
                    seen.add(result.skill.name)
                if len(results) >= limit:
                    break
        
        return results[:limit]
    
    # ==================== 依赖管理 ====================

    def check_dependencies(self, skill_name: str) -> Dict[str, Any]:
        """
        检查技能依赖
        
        Args:
            skill_name: 技能名称
            
        Returns:
            {
                "missing": [],
                "soft_missing": [],
                "available": [],
                "satisfied": bool
            }
        """
        skill = self._registry.get(skill_name)
        if not skill:
            return {"error": "Skill not found"}
        
        result = {
            "missing": [],
            "soft_missing": [],
            "available": [],
            "satisfied": True
        }
        
        for dep in skill.dependencies:
            if dep.skill_name in self._registry:
                result["available"].append(dep.skill_name)
            elif dep.type == "hard":
                result["missing"].append(dep.skill_name)
                result["satisfied"] = False
            else:
                result["soft_missing"].append(dep.skill_name)
        
        return result
    
    def resolve_dependencies(self, skill_name: str) -> List[str]:
        """
        解析并返回依赖排序后的技能列表
        
        Args:
            skill_name: 技能名称
            
        Returns:
            技能名称列表 (依赖优先)
        """
        skill = self._registry.get(skill_name)
        if not skill:
            return []
        
        # BFS 解析依赖
        queue = [skill_name]
        visited = set()
        result = []
        
        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            
            current_skill = self._registry.get(current)
            if not current_skill:
                continue
            
            for dep in current_skill.dependencies:
                if dep.type == "hard" and dep.skill_name in self._registry:
                    queue.append(dep.skill_name)
            
            result.append(current)
        
        return result
    
    # ==================== 加载管理 ====================

    def is_tier_loaded(self, tier: int) -> bool:
        """检查 Tier 是否已加载"""
        return tier in self._loaded_tiers
    
    def load_tier(self, tier: int) -> List[SkillManifest]:
        """
        加载指定 Tier 的技能
        
        Args:
            tier: Tier 级别
            
        Returns:
            已加载的技能列表
        """
        skills = self.get_tier_skills(tier)
        self._loaded_tiers.add(tier)
        return skills
    
    def load_all_tiers(self) -> List[SkillManifest]:
        """加载所有 Tier 的技能"""
        all_skills = []
        for tier in range(4):
            skills = self.load_tier(tier)
            all_skills.extend(skills)
        return all_skills
    
    def unload_tier(self, tier: int):
        """卸载 Tier (标记为非活跃, 不删除)"""
        self._loaded_tiers.discard(tier)
    
    # ==================== 版本管理 ====================

    def get_version_history(self, skill_name: str) -> Dict[str, SkillManifest]:
        """获取技能版本历史"""
        return self._version_history.get(skill_name, {})
    
    def rollback_to_version(self, skill_name: str, version: str) -> bool:
        """
        回滚到指定版本
        
        Args:
            skill_name: 技能名称
            version: 版本号
            
        Returns:
            是否成功
        """
        if skill_name not in self._version_history:
            return False
        
        history = self._version_history[skill_name]
        if version not in history:
            return False
        
        # 恢复该版本
        manifest = history[version]
        self._registry[skill_name] = manifest
        
        # 标记其他版本为废弃
        for v, m in history.items():
            if v != version:
                m.metadata['deprecated'] = True
        
        return True
    
    def _parse_version(self, version: str) -> Tuple:
        """解析版本号"""
        try:
            return tuple(map(int, version.split('.')))
        except ValueError:
            return (0, 0, 0)
    
    # ==================== 辅助方法 ====================

    def _save_manifest(self, manifest: SkillManifest):
        """保存清单到文件"""
        skill_dir = Path(manifest.skill_dir)
        manifest_file = skill_dir / "manifest.json"
        
        with open(manifest_file, 'w', encoding='utf-8') as f:
            json.dump({
                'name': manifest.name,
                'version': manifest.version,
                'description': manifest.description,
                'author': manifest.author,
                'platforms': manifest.platforms,
                'tier': manifest.tier,
                'triggers': [
                    {
                        'type': t.type,
                        'value': t.value,
                        'confidence': t.confidence,
                        'priority': t.priority
                    }
                    for t in manifest.triggers
                ],
                'dependencies': [
                    {
                        'skill_name': d.skill_name,
                        'type': d.type,
                        'reason': d.reason
                    }
                    for d in manifest.dependencies
                ],
                'required_env': manifest.required_env,
                'required_files': manifest.required_files,
                'metadata': manifest.metadata,
                'last_updated': manifest.last_updated,
                'is_valid': manifest.is_valid,
                'error_message': manifest.error_message
            }, f, ensure_ascii=False, indent=2)
    
    def get_stats(self) -> Dict:
        """获取注册表统计"""
        stats = {
            "total_skills": len(self._registry),
            "total_indexed": len(self._index),
            "loaded_tiers": list(self._loaded_tiers),
            "by_tier": {},
            "by_triggers": len(self._keyword_index)
        }
        
        for tier in range(4):
            skills = self.get_tier_skills(tier)
            stats["by_tier"][f"tier_{tier}"] = len(skills)
        
        return stats
    
    def __repr__(self):
        return f"SkillRegistry(skills={len(self._registry)}, tiers={len(self._loaded_tiers)})"
