"""
Huxia-Core Memory 模块
融合 mirage-se-v2 MemoryLake 记忆衰减机制

核心能力:
- 四层记忆系统：L1 提示 → L2 会话检索 → L3 技能库 → L4 用户画像
- 记忆衰减：基于访问频率和成功率的自动优化
- 策略图谱：积累可复用的策略节点
"""

import json
import sqlite3
import uuid
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict


class MemoryLayer:
    """四层记忆层级"""
    L1_PROMPT = "l1_prompt"      # 提示记忆 - 始终在线
    L2_SESSION = "l2_session"    # 会话搜索 - 按需检索
    L3_SKILL = "l3_skill"        # 技能库 - 按需加载
    L4_PROFILE = "l4_profile"    # 用户画像 - 被动构建


class Domain:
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
    
    核心功能:
    - 分层存储：L1/L2/L3/L4 四层记忆
    - 记忆衰减：基于访问频率和成功率的自动优化
    - 策略图谱：积累可复用的策略节点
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
        
        # 初始化 L2 SQLite FTS5
        self._init_l2_db()
        
        # 加载策略图谱
        self.strategy_graph = self._load_strategy_graph()
    
    def _init_storage(self):
        """初始化存储结构"""
        self.l1_path.mkdir(exist_ok=True)
        self.l3_path.mkdir(parents=True, exist_ok=True)
        self.l4_path.mkdir(parents=True, exist_ok=True)
    
    def _init_l2_db(self):
        """初始化 L2 会话搜索数据库"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS session_memories (
                id TEXT PRIMARY KEY,
                domain TEXT,
                content TEXT,
                metadata TEXT,
                created_at TEXT,
                accessed_at TEXT,
                access_count INTEGER DEFAULT 0,
                success_rate REAL DEFAULT 0.0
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
        """加载 L1 提示记忆 - 始终在线"""
        memory_file = self.l1_path / "memory.md"
        if memory_file.exists():
            with open(memory_file, 'r', encoding='utf-8') as f:
                return f.read()
        return self._default_l1_prompt(domain)
    
    def _default_l1_prompt(self, domain: str = None) -> str:
        """默认 L1 提示"""
        base = """你是一个 Huxia-Core 自我进化 Agent。
核心能力：
- 四层记忆系统：L1 提示 → L2 会话检索 → L3 技能库 → L4 用户画像
- 三阶反思：结果校验 → 路径归因 → 因果反事实
- 策略图谱：积累可复用的策略节点与边
- 宪法验证：安全对齐与合规过滤"""
        
        domain_prompts = {
            "coding": """
【代码调试场景】
- 错误诊断 → 根因定位 → 自动修复 → 回归测试
- 错误模式库自动积累
- 禁止直推 main，CI 全通过才可合并""",
            "site_ops": """
【网站运营场景】
- 健康检查 → 性能监控 → 安全巡检 → 内容更新
- 默认只读，写操作需 Dry-Run+ 审批
- 操作审计记录""",
            "content": """
【文章撰写场景】
- 选题策划 → 结构写作 → SEO 优化 → 多平台适配
- 事实强校验，版权过滤
- 发布前终审"""
        }
        
        return base + (domain_prompts.get(domain, "") if domain else "")
    
    def save_l1_prompt(self, content: str):
        """保存 L1 提示记忆"""
        memory_file = self.l1_path / "memory.md"
        with open(memory_file, 'w', encoding='utf-8') as f:
            f.write(content)
    
    # ========== L2: 会话搜索 ==========
    
    def store_l2(self, content: str, domain: str, metadata: Dict = None) -> str:
        """存储 L2 会话记忆"""
        entry_id = str(uuid.uuid4())[:8]
        
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO session_memories (id, domain, content, metadata, created_at, accessed_at, access_count, success_rate)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (entry_id, domain, content, json.dumps(metadata or {}), 
              datetime.now().isoformat(), datetime.now().isoformat(), 0, 0.0))
        
        cursor.execute("""
            INSERT INTO session_fts (rowid, content)
            VALUES ((SELECT rowid FROM session_memories WHERE id = ?), ?)
        """, (entry_id, content))
        
        conn.commit()
        conn.close()
        
        return entry_id
    
    def retrieve_l2(self, query: str, domain: str = None, top_k: int = 5) -> List[Dict]:
        """检索 L2 会话记忆 - 使用 LIKE 查询（兼容中文）"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        # 使用 LIKE 查询（兼容中文）
        sql = """
            SELECT id, domain, content, metadata, created_at, accessed_at,
                   access_count, success_rate
            FROM session_memories
            WHERE content LIKE ?
        """
        params = [f"%{query}%"]
        
        if domain:
            sql += " AND domain = ?"
            params.append(domain)
        
        sql += " ORDER BY access_count DESC, success_rate DESC LIMIT ?"
        params.append(top_k)
        
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            # 更新访问计数
            self._update_access(row[0])
            results.append({
                'id': row[0],
                'domain': row[1],
                'content': row[2],
                'metadata': json.loads(row[3]),
                'created_at': row[4],
                'accessed_at': row[5],
                'access_count': row[6],
                'success_rate': row[7]
            })
        
        return results
    
    def _update_access(self, entry_id: str):
        """更新访问计数"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE session_memories 
            SET accessed_at = ?, access_count = access_count + 1
            WHERE id = ?
        """, (datetime.now().isoformat(), entry_id))
        conn.commit()
        conn.close()
    
    def update_success_rate(self, entry_id: str, success: bool):
        """更新成功率（用于记忆衰减评估）"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        # 获取当前数据
        cursor.execute("SELECT access_count, success_rate FROM session_memories WHERE id = ?", (entry_id,))
        row = cursor.fetchone()
        
        if row:
            access_count = row[0]
            current_rate = row[1]
            
            # 增量更新成功率
            new_rate = current_rate + (1.0 if success else 0.0) / (access_count + 1)
            
            cursor.execute("""
                UPDATE session_memories 
                SET success_rate = ?
                WHERE id = ?
            """, (new_rate, entry_id))
        
        conn.commit()
        conn.close()
    
    # ========== 记忆衰减机制 ==========
    
    def decay_memory(self, days_threshold: int = 30, min_access: int = 2, min_success_rate: float = 0.5) -> Dict[str, int]:
        """
        记忆衰减 - 清理低价值记忆
        
        衰减策略（融合 Mem0 + Agent Memory Survey）:
        1. 时间衰减：超过阈值天数未访问
        2. 频率衰减：访问次数低于阈值
        3. 质量衰减：成功率低于阈值
        
        Args:
            days_threshold: 天数阈值（默认 30 天）
            min_access: 最小访问次数
            min_success_rate: 最小成功率
        
        Returns:
            衰减统计信息
        """
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        # 计算截止日期
        cutoff_date = (datetime.now() - timedelta(days=days_threshold)).isoformat()
        
        # 查找待衰减的记忆
        cursor.execute("""
            SELECT id, content, metadata, access_count, success_rate
            FROM session_memories
            WHERE accessed_at < ? 
               OR access_count < ? 
               OR success_rate < ?
        """, (cutoff_date, min_access, min_success_rate))
        
        decay_entries = cursor.fetchall()
        decay_count = len(decay_entries)
        
        # 执行衰减（软删除：标记为低优先级）
        for entry in decay_entries:
            entry_id, content, metadata, access_count, success_rate = entry
            metadata = json.loads(metadata) if metadata else {}
            metadata['decayed'] = True
            metadata['decay_reason'] = self._get_decay_reason(entry, cutoff_date, min_access, min_success_rate)
            
            cursor.execute("""
                UPDATE session_memories 
                SET metadata = ?
                WHERE id = ?
            """, (json.dumps(metadata), entry_id))
        
        conn.commit()
        conn.close()
        
        return {
            'decayed_count': decay_count,
            'days_threshold': days_threshold,
            'min_access': min_access,
            'min_success_rate': min_success_rate
        }
    
    def _get_decay_reason(self, entry: tuple, cutoff_date: str, min_access: int, min_success_rate: float) -> str:
        """获取衰减原因"""
        entry_id, content, metadata_str, access_count, success_rate = entry
        
        # 解析 metadata
        try:
            metadata = json.loads(metadata_str) if metadata_str else {}
        except:
            metadata = {}
        
        if metadata.get('accessed_at', '') < cutoff_date:
            return "长期未访问"
        elif access_count < min_access:
            return f"访问频率过低 (仅{access_count}次)"
        elif success_rate < min_success_rate:
            return f"成功率过低 ({success_rate:.2%})"
        else:
            return "综合评估低价值"
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """获取记忆统计信息"""
        conn = sqlite3.connect(str(self.l2_path))
        cursor = conn.cursor()
        
        # 总数
        cursor.execute("SELECT COUNT(*) FROM session_memories")
        total = cursor.fetchone()[0]
        
        # 已衰减数量
        cursor.execute("SELECT COUNT(*) FROM session_memories WHERE metadata LIKE '%\"decayed\":true%'")
        decayed = cursor.fetchone()[0]
        
        # 按域统计
        cursor.execute("""
            SELECT domain, COUNT(*), AVG(access_count), AVG(success_rate)
            FROM session_memories
            GROUP BY domain
        """)
        by_domain = {row[0]: {'count': row[1], 'avg_access': row[2], 'avg_success': row[3]} 
                     for row in cursor.fetchall()}
        
        # 最近 10 条
        cursor.execute("""
            SELECT id, domain, content, created_at, access_count, success_rate
            FROM session_memories
            ORDER BY created_at DESC
            LIMIT 10
        """)
        recent = [{'id': row[0], 'domain': row[1], 'content': row[2][:50] + '...', 
                   'created_at': row[3], 'access_count': row[4], 'success_rate': row[5]}
                  for row in cursor.fetchall()]
        
        conn.close()
        
        return {
            'total': total,
            'decayed': decayed,
            'active': total - decayed,
            'by_domain': by_domain,
            'recent': recent
        }
    
    # ========== 策略图谱 ==========
    
    def add_strategy_node(self, domain: str, action: str, preconditions: List[str], 
                          postconditions: List[str], success_rate: float, avg_duration: float) -> str:
        """添加策略节点"""
        node_id = f"{domain}_{action}_{str(uuid.uuid4())[:4]}"
        
        node = StrategyNode(
            node_id=node_id,
            domain=domain,
            action=action,
            preconditions=preconditions,
            postconditions=postconditions,
            success_rate=success_rate,
            avg_duration=avg_duration
        )
        
        self.strategy_graph['nodes'][node_id] = asdict(node)
        self._save_strategy_graph()
        
        return node_id
    
    def add_strategy_edge(self, from_node: str, to_node: str, transition_type: str, 
                          condition: str = None, weight: float = 1.0) -> str:
        """添加策略边"""
        edge_id = f"{from_node}_{to_node}_{str(uuid.uuid4())[:4]}"
        
        edge = StrategyEdge(
            edge_id=edge_id,
            from_node=from_node,
            to_node=to_node,
            transition_type=transition_type,
            condition=condition,
            weight=weight
        )
        
        self.strategy_graph['edges'].append(asdict(edge))
        self._save_strategy_graph()
        
        return edge_id
    
    def get_strategy_path(self, start_node: str, end_node: str) -> List[str]:
        """获取策略路径（BFS）"""
        if start_node not in self.strategy_graph['nodes']:
            return []
        
        # 构建邻接表
        adj = {}
        for edge in self.strategy_graph['edges']:
            if edge['from_node'] not in adj:
                adj[edge['from_node']] = []
            adj[edge['from_node']].append(edge['to_node'])
        
        # BFS 搜索
        from collections import deque
        queue = deque([(start_node, [start_node])])
        visited = {start_node}
        
        while queue:
            current, path = queue.popleft()
            
            if current == end_node:
                return path
            
            for neighbor in adj.get(current, []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))
        
        return []  # 未找到路径


# ========== 工具函数 ==========

def create_memory_lake(base_path: str = None) -> MemoryLake:
    """创建记忆湖实例"""
    if base_path is None:
        base_path = str(Path(__file__).parent.parent / "data" / "memory")
    return MemoryLake(base_path)
