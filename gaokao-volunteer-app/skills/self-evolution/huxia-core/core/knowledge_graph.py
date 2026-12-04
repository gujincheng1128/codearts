# -*- coding: utf-8 -*-
"""
知识图谱模块 - KnowledgeGraph
构建和管理知识之间的关联关系，支持图谱查询和可视化

功能:
- 知识图谱节点和关系管理
- 自动关联提取（基于标签、分类、内容相似度）
- 图谱查询（邻居、路径、子图）
- 图谱可视化导出
- 社区发现（聚类分析）

Author: WinClaw
Version: 1.0
Date: 2026-04-20
"""

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any, Set, Tuple
from collections import defaultdict
import hashlib


# ============================================================
# 枚举定义
# ============================================================

class RelationshipType:
    """关系类型"""
    ASSOCIATES = "associates"        # 关联（通用）
    REFERENCES = "references"        # 引用
    CAUSES = "causes"                # 因果
    IS_A = "is_a"                    # 分类（是一种）
    PART_OF = "part_of"              # 组成（属于）
    SIMILAR_TO = "similar_to"        # 相似
    CONTRADICTS = "contradicts"      # 矛盾
    EXTENDS = "extends"              # 扩展
    DEPENDS_ON = "depends_on"        # 依赖
    TAGGED_WITH = "tagged_with"      # 标签关联


# ============================================================
# 数据结构
# ============================================================

@dataclass
class GraphNode:
    """图谱节点"""
    node_id: str = ""                    # 节点 ID
    node_type: str = "knowledge"         # 节点类型：knowledge/concept/tag/category
    content: str = ""                    # 节点内容（知识内容/概念名/标签名）
    source_id: str = ""                  # 来源 ID（知识 ID/概念 ID）
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据
    created_at: str = ""                 # 创建时间
    weight: float = 1.0                  # 节点权重

    def __post_init__(self):
        if not self.node_id:
            self.node_id = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class GraphEdge:
    """图谱边（关系）"""
    edge_id: str = ""                    # 边 ID
    source_id: str = ""                  # 源节点 ID
    target_id: str = ""                  # 目标节点 ID
    relationship: str = ""               # 关系类型
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据
    created_at: str = ""                 # 创建时间
    weight: float = 1.0                  # 关系权重
    confidence: float = 1.0              # 置信度

    def __post_init__(self):
        if not self.edge_id:
            self.edge_id = str(uuid.uuid4())
        if not self.created_at:
            self.created_at = datetime.now().isoformat()

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class GraphPath:
    """图谱路径"""
    path_id: str = ""                    # 路径 ID
    nodes: List[GraphNode] = field(default_factory=list)  # 节点列表
    edges: List[GraphEdge] = field(default_factory=list)  # 边列表
    path_type: str = ""                  # 路径类型
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if not self.path_id:
            self.path_id = str(uuid.uuid4())

    def to_dict(self) -> dict:
        return {
            "path_id": self.path_id,
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "path_type": self.path_type,
            "metadata": self.metadata,
            "length": len(self.nodes) - 1
        }


# ============================================================
# 知识图谱
# ============================================================

class KnowledgeGraph:
    """
    知识图谱管理器

    用法:
        graph = KnowledgeGraph()
        
        # 添加知识节点
        graph.add_knowledge_node(
            knowledge_id="k1",
            content="使用索引可以提升查询性能",
            tags=["database", "performance"]
        )
        
        # 自动构建关联
        graph.build_associations()
        
        # 查询邻居
        neighbors = graph.get_neighbors(knowledge_id="k1", max_depth=2)
        
        # 查询路径
        paths = graph.find_paths(start_id="k1", end_id="k2", max_depth=3)
        
        # 导出可视化
        graph.export_graphviz("graph.dot")
    """

    def __init__(self, data_dir: str = "./data"):
        self.data_dir = Path(data_dir) / "knowledge_graph"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # 节点和边
        self._nodes: Dict[str, GraphNode] = {}
        self._edges: Dict[str, GraphEdge] = {}

        # 索引
        self._adjacency: Dict[str, Set[str]] = defaultdict(set)  # 邻接表
        self._reverse_adjacency: Dict[str, Set[str]] = defaultdict(set)
        self._knowledge_index: Dict[str, str] = {}  # knowledge_id -> node_id
        self._tag_index: Dict[str, Set[str]] = defaultdict(set)  # tag -> node_ids
        self._category_index: Dict[str, Set[str]] = defaultdict(set)  # category -> node_ids

        # 加载现有数据
        self._load_data()

    def _load_data(self):
        """加载现有数据"""
        nodes_file = self.data_dir / "nodes.json"
        if nodes_file.exists():
            try:
                with open(nodes_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for item in data:
                        node = GraphNode(**item)
                        self._nodes[node.node_id] = node
                        self._rebuild_index(node)
            except Exception as e:
                print(f"[Warning] 加载节点失败：{e}")

        edges_file = self.data_dir / "edges.json"
        if edges_file.exists():
            try:
                with open(edges_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for item in data:
                        edge = GraphEdge(**item)
                        self._edges[edge.edge_id] = edge
                        self._rebuild_edge_index(edge)
            except Exception as e:
                print(f"[Warning] 加载边失败：{e}")

    def _save_data(self):
        """保存数据"""
        # 保存节点
        nodes_file = self.data_dir / "nodes.json"
        with open(nodes_file, 'w', encoding='utf-8') as f:
            json.dump([n.to_dict() for n in self._nodes.values()], f, ensure_ascii=False, indent=2)

        # 保存边
        edges_file = self.data_dir / "edges.json"
        with open(edges_file, 'w', encoding='utf-8') as f:
            json.dump([e.to_dict() for e in self._edges.values()], f, ensure_ascii=False, indent=2)

    def _rebuild_index(self, node: GraphNode):
        """重建节点索引"""
        if node.node_type == "knowledge":
            self._knowledge_index[node.source_id] = node.node_id
        elif node.node_type == "tag":
            self._tag_index[node.content].add(node.node_id)
        elif node.node_type == "category":
            self._category_index[node.content].add(node.node_id)

    def _rebuild_edge_index(self, edge: GraphEdge):
        """重建边索引"""
        self._adjacency[edge.source_id].add(edge.target_id)
        self._reverse_adjacency[edge.target_id].add(edge.source_id)

    def _clear_indexes(self):
        """清空索引并重建"""
        self._adjacency.clear()
        self._reverse_adjacency.clear()
        self._knowledge_index.clear()
        self._tag_index.clear()
        self._category_index.clear()

        for node in self._nodes.values():
            self._rebuild_index(node)

        for edge in self._edges.values():
            self._rebuild_edge_index(edge)

    # ============================================================
    # 节点管理
    # ============================================================

    def add_knowledge_node(
        self,
        knowledge_id: str,
        content: str,
        tags: List[str] = None,
        category: str = "fact",
        metadata: Dict[str, Any] = None
    ) -> GraphNode:
        """
        添加知识节点

        Args:
            knowledge_id: 知识 ID
            content: 知识内容
            tags: 标签列表
            category: 分类
            metadata: 元数据

        Returns:
            GraphNode 知识节点
        """
        # 创建知识节点
        node = GraphNode(
            node_type="knowledge",
            content=content,
            source_id=knowledge_id,
            metadata=metadata or {},
            weight=1.0
        )

        self._nodes[node.node_id] = node
        self._knowledge_index[knowledge_id] = node.node_id
        self._rebuild_index(node)

        # 添加标签节点和关联
        if tags:
            for tag in tags:
                self._add_tag_association(node.node_id, tag)

        # 添加分类节点和关联
        if category:
            self._add_category_association(node.node_id, category)

        self._save_data()
        return node

    def add_concept_node(self, concept_name: str, metadata: Dict[str, Any] = None) -> GraphNode:
        """添加概念节点"""
        node = GraphNode(
            node_type="concept",
            content=concept_name,
            source_id=f"concept_{concept_name}",
            metadata=metadata or {}
        )

        self._nodes[node.node_id] = node
        self._rebuild_index(node)
        self._save_data()
        return node

    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """获取节点"""
        return self._nodes.get(node_id)

    def get_knowledge_node(self, knowledge_id: str) -> Optional[GraphNode]:
        """根据知识 ID 获取节点"""
        node_id = self._knowledge_index.get(knowledge_id)
        if node_id:
            return self._nodes.get(node_id)
        return None

    # ============================================================
    # 关系管理
    # ============================================================

    def add_relationship(
        self,
        source_id: str,
        target_id: str,
        relationship: str,
        confidence: float = 1.0,
        weight: float = 1.0,
        metadata: Dict[str, Any] = None
    ) -> GraphEdge:
        """
        添加关系

        Args:
            source_id: 源节点 ID
            target_id: 目标节点 ID
            relationship: 关系类型
            confidence: 置信度
            weight: 权重
            metadata: 元数据

        Returns:
            GraphEdge 关系边
        """
        # 检查节点是否存在
        if source_id not in self._nodes:
            raise ValueError(f"源节点不存在：{source_id}")
        if target_id not in self._nodes:
            raise ValueError(f"目标节点不存在：{target_id}")

        # 创建边
        edge = GraphEdge(
            source_id=source_id,
            target_id=target_id,
            relationship=relationship,
            confidence=confidence,
            weight=weight,
            metadata=metadata or {}
        )

        self._edges[edge.edge_id] = edge
        self._rebuild_edge_index(edge)
        self._save_data()
        return edge

    def remove_relationship(self, edge_id: str):
        """删除关系"""
        if edge_id not in self._edges:
            return

        edge = self._edges[edge_id]
        self._adjacency[edge.source_id].discard(edge.target_id)
        self._reverse_adjacency[edge.target_id].discard(edge.source_id)
        del self._edges[edge_id]
        self._save_data()

    def get_relationship(self, source_id: str, target_id: str) -> Optional[GraphEdge]:
        """获取两个节点之间的关系"""
        for edge in self._edges.values():
            if edge.source_id == source_id and edge.target_id == target_id:
                return edge
        return None

    # ============================================================
    # 自动关联构建
    # ============================================================

    def build_associations(self, min_similarity: float = 0.3):
        """
        自动构建知识关联

        策略:
        1. 标签相同 -> associates 关系
        2. 分类相同 -> associates 关系
        3. 内容相似 -> similar_to 关系
        4. 一个知识引用另一个（通过 ID 引用）-> references 关系

        Args:
            min_similarity: 最小相似度阈值
        """
        knowledge_nodes = [
            n for n in self._nodes.values()
            if n.node_type == "knowledge"
        ]

        # 1. 基于标签的关联
        self._build_tag_associations(knowledge_nodes)

        # 2. 基于分类的关联
        self._build_category_associations(knowledge_nodes)

        # 3. 基于内容相似度的关联
        self._build_similarity_associations(knowledge_nodes, min_similarity)

        # 4. 基于引用的关联
        self._build_reference_associations(knowledge_nodes)

        self._save_data()

    def _build_tag_associations(self, nodes: List[GraphNode]):
        """基于标签构建关联"""
        for tag, node_ids in self._tag_index.items():
            node_list = list(node_ids)
            for i in range(len(node_list)):
                for j in range(i + 1, len(node_list)):
                    source_id = node_list[i]
                    target_id = node_list[j]

                    # 检查是否已存在关联
                    if self.get_relationship(source_id, target_id):
                        continue

                    self.add_relationship(
                        source_id=source_id,
                        target_id=target_id,
                        relationship=RelationshipType.TAGGED_WITH,
                        confidence=0.8,
                        weight=0.8,
                        metadata={"shared_tag": tag}
                    )

    def _build_category_associations(self, nodes: List[GraphNode]):
        """基于分类构建关联"""
        for category, node_ids in self._category_index.items():
            node_list = list(node_ids)
            for i in range(len(node_list)):
                for j in range(i + 1, len(node_list)):
                    source_id = node_list[i]
                    target_id = node_list[j]

                    if self.get_relationship(source_id, target_id):
                        continue

                    self.add_relationship(
                        source_id=source_id,
                        target_id=target_id,
                        relationship=RelationshipType.ASSOCIATES,
                        confidence=0.6,
                        weight=0.6,
                        metadata={"shared_category": category}
                    )

    def _build_similarity_associations(self, nodes: List[GraphNode], min_similarity: float):
        """基于内容相似度构建关联"""
        # 简单实现：基于 Jaccard 相似度
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                node1 = nodes[i]
                node2 = nodes[j]

                similarity = self._calculate_jaccard_similarity(
                    node1.content, node2.content
                )

                if similarity >= min_similarity:
                    # 检查是否已存在关联
                    if self.get_relationship(node1.node_id, node2.node_id):
                        continue

                    self.add_relationship(
                        source_id=node1.node_id,
                        target_id=node2.node_id,
                        relationship=RelationshipType.SIMILAR_TO,
                        confidence=similarity,
                        weight=similarity,
                        metadata={"similarity": similarity}
                    )

    def _build_reference_associations(self, nodes: List[GraphNode]):
        """基于引用构建关联"""
        # TODO: 实现引用检测（检测内容中是否包含其他知识的 ID 或标题）
        pass

    def _calculate_jaccard_similarity(self, text1: str, text2: str) -> float:
        """计算 Jaccard 相似度"""
        set1 = set(text1.split())
        set2 = set(text2.split())

        if not set1 or not set2:
            return 0.0

        intersection = set1 & set2
        union = set1 | set2

        return len(intersection) / len(union) if union else 0.0

    def _add_tag_association(self, knowledge_node_id: str, tag: str):
        """添加标签关联"""
        # 查找或创建标签节点
        tag_node_id = None
        for node_id, node in self._nodes.items():
            if node.node_type == "tag" and node.content == tag:
                tag_node_id = node_id
                break

        if not tag_node_id:
            tag_node = self.add_concept_node(tag)
            tag_node.node_type = "tag"
            tag_node.content = tag
            self._nodes[tag_node.node_id] = tag_node
            tag_node_id = tag_node.node_id
            self._tag_index[tag].add(tag_node_id)

        # 添加关系
        self.add_relationship(
            source_id=knowledge_node_id,
            target_id=tag_node_id,
            relationship=RelationshipType.TAGGED_WITH,
            confidence=1.0,
            weight=1.0
        )

    def _add_category_association(self, knowledge_node_id: str, category: str):
        """添加分类关联"""
        # 查找或创建分类节点
        category_node_id = None
        for node_id, node in self._nodes.items():
            if node.node_type == "category" and node.content == category:
                category_node_id = node_id
                break

        if not category_node_id:
            category_node = self.add_concept_node(category)
            category_node.node_type = "category"
            category_node.content = category
            self._nodes[category_node.node_id] = category_node
            self._category_index[category].add(category_node_id)
            category_node_id = category_node.node_id

        # 添加关系
        self.add_relationship(
            source_id=knowledge_node_id,
            target_id=category_node_id,
            relationship=RelationshipType.IS_A,
            confidence=1.0,
            weight=1.0
        )

    # ============================================================
    # 图谱查询
    # ============================================================

    def get_neighbors(
        self,
        node_id: str,
        max_depth: int = 1,
        relationship_filter: List[str] = None
    ) -> Dict[str, Any]:
        """
        获取邻居节点

        Args:
            node_id: 节点 ID
            max_depth: 最大深度
            relationship_filter: 关系类型过滤

        Returns:
            Dict 邻居信息
        """
        if node_id not in self._nodes:
            return {"nodes": [], "edges": [], "depth": 0}

        visited = {node_id}
        current_level = {node_id}
        all_nodes = {node_id}
        all_edges = set()

        for depth in range(max_depth):
            next_level = set()
            for nid in current_level:
                # 获取出边
                for target_id in self._adjacency.get(nid, set()):
                    if target_id not in visited:
                        visited.add(target_id)
                        next_level.add(target_id)
                        all_nodes.add(target_id)

                        # 添加边
                        edge = self.get_relationship(nid, target_id)
                        if edge and (not relationship_filter or edge.relationship in relationship_filter):
                            all_edges.add(edge.edge_id)

                # 获取入边
                for source_id in self._reverse_adjacency.get(nid, set()):
                    if source_id not in visited:
                        visited.add(source_id)
                        next_level.add(source_id)
                        all_nodes.add(source_id)

                        edge = self.get_relationship(source_id, nid)
                        if edge and (not relationship_filter or edge.relationship in relationship_filter):
                            all_edges.add(edge.edge_id)

            current_level = next_level
            if not current_level:
                break

        return {
            "nodes": [self._nodes[nid].to_dict() for nid in all_nodes],
            "edges": [self._edges[eid].to_dict() for eid in all_edges],
            "depth": len(all_nodes) - 1
        }

    def find_paths(
        self,
        start_id: str,
        end_id: str,
        max_depth: int = 3,
        relationship_filter: List[str] = None
    ) -> List[GraphPath]:
        """
        查找路径

        Args:
            start_id: 起始节点 ID
            end_id: 目标节点 ID
            max_depth: 最大深度
            relationship_filter: 关系类型过滤

        Returns:
            List[GraphPath] 路径列表
        """
        if start_id not in self._nodes or end_id not in self._nodes:
            return []

        paths = []
        queue = [(start_id, [start_id], [])]  # (当前节点，节点路径，边路径)
        visited_paths = set()

        while queue:
            current, node_path, edge_path = queue.pop(0)

            if len(node_path) > max_depth + 1:
                continue

            if current == end_id:
                path_key = tuple(node_path)
                if path_key not in visited_paths:
                    visited_paths.add(path_key)
                    path = self._create_path(node_path, edge_path)
                    paths.append(path)
                continue

            # 探索邻居
            for neighbor_id in self._adjacency.get(current, set()):
                if neighbor_id not in node_path:  # 避免循环
                    edge = self.get_relationship(current, neighbor_id)
                    if edge and (not relationship_filter or edge.relationship in relationship_filter):
                        new_node_path = node_path + [neighbor_id]
                        new_edge_path = edge_path + [edge.edge_id]
                        queue.append((neighbor_id, new_node_path, new_edge_path))

        return paths

    def _create_path(self, node_ids: List[str], edge_ids: List[str]) -> GraphPath:
        """创建路径对象"""
        nodes = [self._nodes[nid] for nid in node_ids if nid in self._nodes]
        edges = [self._edges[eid] for eid in edge_ids if eid in self._edges]

        return GraphPath(
            nodes=nodes,
            edges=edges,
            path_type="connection"
        )

    def get_subgraph(
        self,
        node_ids: List[str]
    ) -> 'KnowledgeGraph':
        """
        提取子图

        Args:
            node_ids: 节点 ID 列表

        Returns:
            KnowledgeGraph 子图
        """
        subgraph = KnowledgeGraph()

        # 复制节点
        for node_id in node_ids:
            if node_id in self._nodes:
                node = self._nodes[node_id]
                subgraph._nodes[node_id] = GraphNode(**node.to_dict())

        # 复制边（只复制两端都在子图中的边）
        for edge in self._edges.values():
            if edge.source_id in node_ids and edge.target_id in node_ids:
                subgraph._edges[edge.edge_id] = GraphEdge(**edge.to_dict())

        return subgraph

    # ============================================================
    # 图谱分析
    # ============================================================

    def get_graph_stats(self) -> Dict[str, Any]:
        """获取图谱统计"""
        node_types = defaultdict(int)
        relationship_types = defaultdict(int)

        for node in self._nodes.values():
            node_types[node.node_type] += 1

        for edge in self._edges.values():
            relationship_types[edge.relationship] += 1

        return {
            "total_nodes": len(self._nodes),
            "total_edges": len(self._edges),
            "node_types": dict(node_types),
            "relationship_types": dict(relationship_types),
            "avg_degree": len(self._edges) / max(1, len(self._nodes)) * 2
        }

    def find_communities(self, min_size: int = 2) -> List[List[str]]:
        """
        发现社区（聚类）

        基于标签和分类的共享关系进行简单聚类

        Args:
            min_size: 最小社区大小

        Returns:
            List[List[str]] 社区列表（每个社区是节点 ID 列表）
        """
        communities = []

        # 基于标签聚类
        for tag, node_ids in self._tag_index.items():
            if len(node_ids) >= min_size:
                communities.append(list(node_ids))

        # 基于分类聚类
        for category, node_ids in self._category_index.items():
            if len(node_ids) >= min_size:
                communities.append(list(node_ids))

        return communities

    # ============================================================
    # 可视化导出
    # ============================================================

    def export_graphviz(self, output_path: str):
        """
        导出为 Graphviz DOT 格式

        Args:
            output_path: 输出文件路径
        """
        dot_lines = ["digraph KnowledgeGraph {"]
        dot_lines.append("    rankdir=LR;")
        dot_lines.append("    node [shape=box, style=filled];")

        # 节点样式
        for node in self._nodes.values():
            color = "#FFFFFF"
            if node.node_type == "knowledge":
                color = "#90EE90"  # 浅绿
            elif node.node_type == "tag":
                color = "#FFB6C1"  # 浅红
            elif node.node_type == "category":
                color = "#87CEEB"  # 浅蓝
            elif node.node_type == "concept":
                color = "#FFD700"  # 金色

            content = node.content.replace("\n", "\\n").replace('"', '\\"')
            dot_lines.append(
                f'    "{node.node_id}" [label="{content}", fillcolor="{color}"];'
            )

        # 边
        for edge in self._edges.values():
            label = edge.relationship
            style = "solid"
            if edge.confidence < 0.5:
                style = "dashed"

            dot_lines.append(
                f'    "{edge.source_id}" -> "{edge.target_id}" [label="{label}", style={style}];'
            )

        dot_lines.append("}")

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(dot_lines))

    def export_json(self, output_path: str):
        """导出为 JSON 格式"""
        data = {
            "nodes": [n.to_dict() for n in self._nodes.values()],
            "edges": [e.to_dict() for e in self._edges.values()],
            "stats": self.get_graph_stats()
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def import_from_knowledge_manager(self, manager):
        """
        从 KnowledgeVersionManager 导入知识

        Args:
            manager: KnowledgeVersionManager 实例
        """
        knowledge_list = manager.list_knowledge(limit=1000)

        for entry in knowledge_list:
            version = manager.get_current_version(entry.id)
            if version:
                self.add_knowledge_node(
                    knowledge_id=entry.id,
                    content=version.content,
                    tags=entry.tags,
                    category=entry.category,
                    metadata={
                        "status": entry.status,
                        "confidence": entry.confidence_score,
                        "verification": entry.verification_score
                    }
                )

        # 自动构建关联
        self.build_associations()


# ============================================================
# 便捷函数
# ============================================================

def create_knowledge_graph(data_dir: str = "./data") -> KnowledgeGraph:
    """创建知识图谱实例"""
    return KnowledgeGraph(data_dir)


def build_graph_from_manager(manager, data_dir: str = "./data") -> KnowledgeGraph:
    """从 KnowledgeVersionManager 构建图谱"""
    graph = KnowledgeGraph(data_dir)
    graph.import_from_knowledge_manager(manager)
    return graph
