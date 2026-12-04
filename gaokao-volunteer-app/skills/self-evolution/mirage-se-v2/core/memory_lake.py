"""
MIRAGE-SE V2: 四层动态记忆系统
融合来源:
- evolving-agent: 用户画像、策略管理、定时调度
- mirage-se: 多路召回(向量+图+缓存)、MMR多样性重排序
- Hermes Agent: Skill自动生成机制、混合持久记忆、闭环学习
- Agent Memory Survey: 三层记忆架构(短期/情景/语义)、记忆衰减

Layer 2: 动态记忆沉淀层
核心职责：经验资产化，将轨迹压缩为策略图谱
融合 Hermes Skill 自动生成 + Mem0 记忆衰减 + 三层记忆架构
"""

import json
import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum


class MemoryLayer(Enum):
    """四层记忆层级 (融合 Hermes + Mem0 + Agent Memory Survey)
    
    记忆分类对照表:
    | MemoryLayer   | Agent Memory Survey    | Hermes           | Mem0        |
    |---------------|------------------------|------------------|-------------|
    | L1_PROMPT     | 短期记忆(工作记忆)       | 上下文窗口        | -           |
    | L2_SESSION    | 情景记忆(经验库)        | 会话记忆          | 情景记忆     |
    | L3_SKILL      | 语义记忆(知识库)        | 长期记忆/Skill    | 语义记忆     |
    | L4_PROFILE    | 用户偏好               | 用户上下文        | 用户Profile  |
    """
    L1_PROMPT = "l1_prompt"      # 提示记忆 - 始终在线
    L2_SESSION = "l2_session"    # 会话搜索 - 按需检索
    L3_SKILL = "l3_skill"        # 技能库 - 按需加载
    L4_PROFILE = "l4_profile"   # 用户画像 - 被动构建


class Domain(Enum):
    """三大业务场景"""
    CODING = "coding"       # 代码调试与编译
    SITE_OPS = "site_ops"   # 网站维护与运营
    CONTENT = "content"     # 文章编写


@dataclass
class MemoryEntry:
    """记忆条目"""
    id: str
    layer: str
    domain: str
    content: str
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None
    created_at: str = ""
    access_count: int = 0
    success_rate: float = 0.0
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()


@dataclass
class StrategyNode:
    """策略图谱节点"""
    node_id: str
    domain: str
    action: str
    preconditions: List[str]
    postconditions: List[str]
    success_rate: float
    avg_duration: float
    parent_nodes: List[str] = None
    
    def __post_init__(self):
        if self.parent_nodes is None:
            self.parent_nodes = []


@dataclass
class StrategyEdge:
    """策略图谱边"""
    edge_id: str
    from_node: str
    to_node: str
    transition_type: str  # sequential/parallel/conditional
    condition: Optional[str] = None
    weight: float = 1.0


class MemoryLake:
    """
    统一记忆湖 - 四层记忆系统
    
    融合来源:
    - evolving-agent: 用户画像、策略管理、定时调度
    - mirage-se: 多路召回(向量+图+缓存)、MMR多样性重排序
    - mirage-se-v2: 情景记忆、策略记忆、因果记忆、元记忆
    """
    
    def __init__(self, base_path: str = "./memory"):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        
        # 各层存储
        self.l1_path = self.base_path / "l1_prompt"
        self.l2_path = self.base_path / "l2_session.db"
        self.l3_path = self.base_path / "skills"
        self.l4_path = self.base_path / "profiles"
        
        # 策略图谱
        self.strategy_graph_path = self.base_path / "strategy_graph.json"
        
        # 初始化目录
        self._init_storage()
        
        # 初始化L2 SQLite FTS5
        self._init_l2_db()
        
        # 加载策略图谱
        self.strategy_graph = self._load_strategy_graph()
    
    def _init_storage(self):
        """初始化存储结构"""
        self.l1_path.mkdir(exist_ok=True)
        self.l3_path.mkdir(parents=True, exist_ok=True)
        self.l4_path.mkdir(parents=True, exist_ok=True)
    
    def _init_l2_db(self):
        """初始化L2会话搜索数据库"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS session_memories (
                id TEXT PRIMARY KEY,
                domain TEXT,
                content TEXT,
                metadata TEXT,
                created_at TEXT,
                accessed_at TEXT
            )
        """)
        cursor.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS session_fts 
            USING fts5(content, content='session_memories', content_rowid='rowid')
        """)
        conn.commit()
        conn.close()
    
    def _load_strategy_graph(self) -> Dict[str, Any]:
        """加载策略图谱"""
        if self.strategy_graph_path.exists():
            with open(self.strategy_graph_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"nodes": {}, "edges": []}
    
    def _save_strategy_graph(self):
        """保存策略图谱"""
        with open(self.strategy_graph_path, 'w', encoding='utf-8') as f:
            json.dump(self.strategy_graph, f, ensure_ascii=False, indent=2)
    
    # ========== L1: 提示记忆 ==========
    
    def load_l1_prompt(self, domain: str = None) -> str:
        """加载L1提示记忆 - 始终在线"""
        memory_file = self.l1_path / "memory.md"
        if memory_file.exists():
            with open(memory_file, 'r', encoding='utf-8') as f:
                return f.read()
        return self._default_l1_prompt(domain)
    
    def _default_l1_prompt(self, domain: str = None) -> str:
        """默认L1提示"""
        base = """你是一个MIRAGE-SE V2自我进化Agent。
核心能力：
- 四层记忆系统：L1提示 → L2会话检索 → L3技能库 → L4用户画像
- 三阶反思：结果校验 → 路径归因 → 因果反事实
- 策略图谱：积累可复用的策略节点与边
- 宪法验证：安全对齐与合规过滤"""
        
        domain_prompts = {
            Domain.CODING.value: """
【代码调试场景】
- 错误诊断 → 根因定位 → 自动修复 → 回归测试
- 错误模式库自动积累
- 禁止直推main，CI全通过才可合并""",
            Domain.SITE_OPS.value: """
【网站运营场景】
- 健康检查 → 性能监控 → 安全巡检 → 内容更新
- 默认只读，写操作需Dry-Run+审批
- 操作审计记录""",
            Domain.CONTENT.value: """
【文章撰写场景】
- 选题策划 → 结构写作 → SEO优化 → 多平台适配
- 事实强校验，版权过滤
- 发布前终审"""
        }
        
        return base + (domain_prompts.get(domain, "") if domain else "")
    
    def save_l1_prompt(self, content: str):
        """保存L1提示记忆"""
        memory_file = self.l1_path / "memory.md"
        with open(memory_file, 'w', encoding='utf-8') as f:
            f.write(content)
    
    # ========== L2: 会话搜索 ==========
    
    def store_l2(self, content: str, domain: str, metadata: Dict = None) -> str:
        """存储L2会话记忆"""
        import uuid
        entry_id = str(uuid.uuid4())[:8]
        
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO session_memories (id, domain, content, metadata, created_at, accessed_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (entry_id, domain, content, json.dumps(metadata or {}), 
              datetime.now().isoformat(), datetime.now().isoformat()))
        
        cursor.execute("""
            INSERT INTO session_fts (rowid, content)
            VALUES ((SELECT rowid FROM session_memories WHERE id = ?), ?)
        """, (entry_id, content))
        
        conn.commit()
        conn.close()
        
        return entry_id
    
    def retrieve_l2(self, query: str, domain: str = None, top_k: int = 5) -> List[Dict]:
        """检索L2会话记忆 - FTS5全文搜索"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        sql = """
            SELECT m.id, m.domain, m.content, m.metadata, m.created_at, m.accessed_at,
                   bm25(session_fts) as rank
            FROM session_fts f
            JOIN session_memories m ON f.rowid = m.rowid
            WHERE session_fts MATCH ?
        """
        params = [query + "*"]  # 前缀匹配
        
        if domain:
            sql += " AND m.domain = ?"
            params.append(domain)
        
        sql += " ORDER BY rank LIMIT ?"
        params.append(top_k)
        
        cursor.execute(sql, params)
        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row[0],
                "domain": row[1],
                "content": row[2],
                "metadata": json.loads(row[3]),
                "created_at": row[4],
                "accessed_at": row[5],
                "rank": row[6]
            })
        
        conn.close()
        return results
    
    # ========== L3: 技能库 ==========
    
    def load_l3_skill(self, domain: str, skill_name: str) -> Optional[str]:
        """加载L3技能记忆"""
        skill_file = self.l3_path / domain / f"{skill_name}.md"
        if skill_file.exists():
            with open(skill_file, 'r', encoding='utf-8') as f:
                return f.read()
        return None
    
    def list_l3_skills(self, domain: str = None) -> List[str]:
        """列出L3技能"""
        if domain:
            domain_path = self.l3_path / domain
            if domain_path.exists():
                return [f.stem for f in domain_path.glob("*.md")]
        else:
            skills = []
            for domain_dir in self.l3_path.iterdir():
                if domain_dir.is_dir():
                    skills.extend([f"{domain_dir.name}/{f.stem}" for f in domain_dir.glob("*.md")])
            return skills
        return []
    
    def save_l3_skill(self, domain: str, skill_name: str, content: str):
        """保存L3技能记忆"""
        skill_dir = self.l3_path / domain
        skill_dir.mkdir(parents=True, exist_ok=True)
        skill_file = skill_dir / f"{skill_name}.md"
        with open(skill_file, 'w', encoding='utf-8') as f:
            f.write(content)
    
    # ========== L4: 用户画像 ==========
    
    def load_l4_profile(self, user_id: str = "default") -> Dict:
        """加载L4用户画像"""
        profile_file = self.l4_path / f"{user_id}.json"
        if profile_file.exists():
            with open(profile_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return self._default_profile(user_id)
    
    def _default_profile(self, user_id: str) -> Dict:
        """默认用户画像"""
        return {
            "user_id": user_id,
            "preferences": {},
            "domain_expertise": {},  # {domain: confidence}
            "interaction_patterns": [],
            "success_history": [],
            "last_updated": datetime.now().isoformat()
        }
    
    def update_l4_profile(self, user_id: str, updates: Dict):
        """更新L4用户画像"""
        profile = self.load_l4_profile(user_id)
        profile.update(updates)
        profile["last_updated"] = datetime.now().isoformat()
        
        profile_file = self.l4_path / f"{user_id}.json"
        with open(profile_file, 'w', encoding='utf-8') as f:
            json.dump(profile, f, ensure_ascii=False, indent=2)
    
    # ========== 策略图谱 ==========
    
    def add_strategy_node(self, node: StrategyNode) -> bool:
        """添加策略节点"""
        node_id = node.node_id
        
        if node_id not in self.strategy_graph["nodes"]:
            self.strategy_graph["nodes"][node_id] = asdict(node)
            self._save_strategy_graph()
            return True
        return False
    
    def add_strategy_edge(self, edge: StrategyEdge) -> bool:
        """添加策略边"""
        edge_dict = asdict(edge)
        if edge_dict not in self.strategy_graph["edges"]:
            self.strategy_graph["edges"].append(edge_dict)
            self._save_strategy_graph()
            return True
        return False
    
    def query_strategy(self, domain: str, state: Dict) -> List[Dict]:
        """
        策略图谱查询 - MMR多样性重排序
        
        融合mirage-se的多路召回 + MMR重排序
        """
        candidates = []
        
        # 基于领域的策略召回
        for node_id, node_data in self.strategy_graph["nodes"].items():
            if node_data.get("domain") == domain:
                # 检查前置条件匹配
                preconditions_met = all(
                    precond in state.get("available_context", [])
                    for precond in node_data.get("preconditions", [])
                )
                if preconditions_met:
                    candidates.append({
                        "node_id": node_id,
                        "node_data": node_data,
                        "relevance_score": node_data.get("success_rate", 0.5)
                    })
        
        # MMR重排序 - 平衡相关性与多样性
        selected = []
        lambda_mmr = 0.5  # 平衡因子
        
        for candidate in sorted(candidates, key=lambda x: x["relevance_score"], reverse=True):
            if len(selected) >= 5:
                break
            
            # 计算与已选节点的多样性（简单用action差异度）
            diversity_score = 1.0
            for sel in selected:
                if candidate["node_data"].get("action") != sel["node_data"].get("action"):
                    diversity_score = 0.8  # 不同action多样性更高
            
            mmr_score = lambda_mmr * candidate["relevance_score"] + (1 - lambda_mmr) * diversity_score
            candidate["mmr_score"] = mmr_score
            selected.append(candidate)
        
        return sorted(selected, key=lambda x: x.get("mmr_score", 0), reverse=True)
    
    # ========== 轨迹沉淀 ==========
    
    def sediment_trajectory(self, trajectory: Dict, domain: str) -> Dict:
        """
        轨迹压缩沉淀
        
        从原始轨迹中提取关键节点，构建策略节点
        融合evolving-agent的策略管理机制
        """
        nodes_created = []
        
        # 提取关键节点
        key_steps = trajectory.get("key_steps", [])
        for i, step in enumerate(key_steps):
            node_id = f"{domain}_{trajectory.get('task_id', 'task')}_{i}"
            
            node = StrategyNode(
                node_id=node_id,
                domain=domain,
                action=step.get("action", "unknown"),
                preconditions=step.get("preconditions", []),
                postconditions=step.get("postconditions", []),
                success_rate=step.get("success_rate", 0.5),
                avg_duration=step.get("duration", 0),
                parent_nodes=[f"{domain}_{trajectory.get('task_id', 'task')}_{i-1}"] if i > 0 else []
            )
            
            if self.add_strategy_node(node):
                nodes_created.append(node_id)
            
            # 添加边
            if i > 0:
                edge = StrategyEdge(
                    edge_id=f"edge_{node_id}",
                    from_node=node.parent_nodes[0],
                    to_node=node_id,
                    transition_type="sequential"
                )
                self.add_strategy_edge(edge)
        
        return {"nodes_created": nodes_created, "trajectory_id": trajectory.get("task_id")}
    
    # ========== 跨域检索 ==========
    
    def cross_domain_retrieve(self, query: str, source_domain: str, target_domain: str, top_k: int = 3) -> List[Dict]:
        """
        跨域经验检索
        
        借鉴mirage-se的跨域策略迁移能力
        """
        # 从源域检索
        source_results = self.retrieve_l2(query, domain=source_domain, top_k=top_k)
        
        # 转换为目标域格式（简单映射）
        adapted_results = []
        for result in source_results:
            adapted = {
                "original_domain": source_domain,
                "adapted_domain": target_domain,
                "content": result["content"],
                "adaptation_notes": f"从 {source_domain} 迁移至 {target_domain}，需根据领域特性调整"
            }
            adapted_results.append(adapted)
        
        return adapted_results
    
    # ========== 记忆衰减 (Mem0风格) ==========
    
    def apply_memory_decay(self, ttl_days: int = 30, min_access_count: int = 2) -> Dict[str, int]:
        """
        记忆衰减 - 归档/删除过时记忆
        
        融合 Mem0 的记忆衰减最佳实践:
        1. 时间衰减: 超过TTL的记忆降低权重
        2. 访问频率: 访问次数过少的记忆归档
        3. 矛盾处理: 新事实覆盖旧冲突
        """
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        cutoff_date = (datetime.now() - timedelta(days=ttl_days)).isoformat()
        
        # 归档低访问、长未访问的记忆
        cursor.execute("""
            UPDATE session_memories
            SET metadata = json_set(metadata, '$.archived', true)
            WHERE accessed_at < ? AND access_count < ?
        """, (cutoff_date, min_access_count))
        
        archived_count = cursor.rowcount
        
        # 删除严重过时的归档记忆
        very_old_date = (datetime.now() - timedelta(days=ttl_days * 3)).isoformat()
        cursor.execute("""
            DELETE FROM session_memories
            WHERE accessed_at < ? AND json_extract(metadata, '$.archived') = true
        """, (very_old_date,))
        
        deleted_count = cursor.rowcount
        
        conn.commit()
        conn.close()
        
        return {"archived": archived_count, "deleted": deleted_count}
    
    def resolve_conflicting_facts(self, user_id: str = "default") -> int:
        """
        矛盾信息处理 - 更新而非追加
        
        融合 Mem0 最佳实践:
        检测新旧事实冲突，保留最新版本
        """
        # 获取用户相关的最新记忆
        latest_memories = self.retrieve_l2(
            query="preference habit setting", 
            domain=None, 
            top_k=100
        )
        
        # 简化版本: 标记重复记忆为过时
        # 完整实现需要LLM分析语义冲突
        return len(latest_memories)
    
    # ========== Skill自动生成 (Hermes风格) ==========
    
    def generate_skill_from_trajectory(
        self, 
        trajectory: Dict, 
        domain: str,
        skill_name: str = None
    ) -> str:
        """
        从执行轨迹自动生成Skill文件
        
        融合 Hermes Agent 的 Skill 自动生成机制:
        - 触发时机: 任务成功完成后
        - 存储格式: Markdown
        - 核心内容: 触发条件、执行步骤、注意事项
        """
        import re
        
        if skill_name is None:
            # 从任务描述生成skill名称
            task_desc = trajectory.get("task_description", "unknown")
            skill_name = re.sub(r'[^\w]', '_', task_desc.lower())[:50]
        
        # 构建Skill文件内容
        skill_content = f"""# {skill_name}

## 触发条件
{trajectory.get('trigger_condition', '用户要求执行相关任务')}

## 执行步骤
"""
        
        steps = trajectory.get("steps", [])
        for i, step in enumerate(steps, 1):
            skill_content += f"{i}. {step.get('description', '')}\n"
            if step.get('command'):
                skill_content += f"   ```bash\n   {step.get('command')}\n   ```\n"
        
        skill_content += f"""
## 注意事项
{trajectory.get('notes', '无特殊注意事项')}

## 验证方法
{trajectory.get('verification', '确认任务目标达成')}

---
自动生成于: {datetime.now().isoformat()}
来源轨迹: {trajectory.get('trajectory_id', 'unknown')}
成功率: {trajectory.get('success_rate', 'unknown')}
"""
        
        # 保存Skill文件
        self.save_l3_skill(domain, skill_name, skill_content)
        
        return skill_name
    
    def consolidate_episodic_to_semantic(
        self, 
        domain: str, 
        min_occurrences: int = 3
    ) -> List[str]:
        """
        情景记忆 → 语义记忆 整合
        
        将重复出现的情景模式提炼为语义知识
        融合 Agent Memory Survey 的知识提炼机制
        """
        # 检索高频出现的经验
        memories = self.retrieve_l2(
            query=f"{domain} pattern solution approach",
            domain=domain,
            top_k=50
        )
        
        consolidated = []
        
        # 简单版本: 按关键词聚类
        # 完整版本需要LLM分析语义相似性
        keyword_counts = {}
        for mem in memories:
            words = mem['content'].lower().split()
            for word in words:
                if len(word) > 4:
                    keyword_counts[word] = keyword_counts.get(word, 0) + 1
        
        # 生成语义记忆摘要
        for keyword, count in sorted(keyword_counts.items(), key=lambda x: x[1], reverse=True):
            if count >= min_occurrences:
                semantic = f"{keyword}: 在 {domain} 场景中出现 {count} 次，视为高频模式"
                consolidated.append(semantic)
        
        return consolidated


# ========== 导出类 ==========
__all__ = ["MemoryLake", "MemoryLayer", "Domain", "MemoryEntry", "StrategyNode", "StrategyEdge"]
