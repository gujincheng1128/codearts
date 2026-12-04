"""
roles.py — 四角色协作 (Four-Role Collaboration)

Orchestrator (协调者): Task decomposition, routing decisions
Researcher (研究专家): Search, verify, cross-reference
Builder (工程师): Implement, debug, test
Writer (作家): Narrate, express, structure
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Optional, Callable

logger = logging.getLogger("yun_evolution.roles")


@dataclass
class RoleMessage:
    """Message exchanged between roles."""
    role: str
    content: str
    action: str = "inform"  # inform / request / respond / complete
    context: dict = field(default_factory=dict)


@dataclass
class RoleResult:
    role: str = ""
    completed: bool = False
    output: str = ""
    messages: list = field(default_factory=list)
    duration_ms: float = 0.0


class BaseRole:
    """Base class for all four roles."""

    def __init__(self, name: str, title: str, config: dict):
        self.name = name
        self.title = title
        self.config = config
        self.enabled = config.get("enabled", True)
        self.responsibility = config.get("responsibility", "")
        self.tools = config.get("tools", [])

    def process(self, message: RoleMessage) -> RoleResult:
        raise NotImplementedError

    def get_profile(self) -> dict:
        return {
            "name": self.name,
            "title": self.title,
            "responsibility": self.responsibility,
            "tools": self.tools,
        }


class Orchestrator(BaseRole):
    """Orchestrator role — decompose tasks, route to appropriate roles."""

    def __init__(self, config: dict):
        super().__init__("orchestrator", "协调者", config)

    def process(self, message: RoleMessage) -> RoleResult:
        result = RoleResult(role=self.name)
        if not self.enabled:
            return result

        query = message.content

        # Decide routing based on query characteristics
        routing = self._decide_routing(query)
        result.output = json.dumps(routing, ensure_ascii=False)
        result.completed = True

        return result

    def _decide_routing(self, query: str) -> dict:
        """Decide which roles to involve and in what order."""
        q = query.lower()
        pipeline = ["orchestrator"]
        needs_research = any(kw in q for kw in [
            "搜索", "查询", "找", "search", "find", "lookup",
            "分析", "对比", "analyze", "compare",
        ])
        needs_builder = any(kw in q for kw in [
            "实现", "编写", "构建", "implement", "build",
            "调试", "测试", "debug", "test",
        ])
        needs_writer = any(kw in q for kw in [
            "写", "生成", "总结", "write", "generate", "summarize",
            "报告", "文档", "report", "document",
        ])

        if needs_research:
            pipeline.append("researcher")
        if needs_builder:
            pipeline.append("builder")
        if needs_writer:
            pipeline.append("writer")

        return {
            "pipeline": pipeline,
            "needs_research": needs_research,
            "needs_builder": needs_builder,
            "needs_writer": needs_writer,
            "original_query": query[:100],
        }


class Researcher(BaseRole):
    """Researcher role — search, verify, cross-reference."""

    def __init__(self, config: dict):
        super().__init__("researcher", "研究专家", config)

    def process(self, message: RoleMessage) -> RoleResult:
        result = RoleResult(role=self.name)
        if not self.enabled:
            return result

        result.output = f"Research analysis for: {message.content[:100]}"
        result.completed = True
        return result


class Builder(BaseRole):
    """Builder role — implement, debug, test."""

    def __init__(self, config: dict):
        super().__init__("builder", "工程师", config)

    def process(self, message: RoleMessage) -> RoleResult:
        result = RoleResult(role=self.name)
        if not self.enabled:
            return result

        result.output = f"Implementation plan for: {message.content[:100]}"
        result.completed = True
        return result


class Writer(BaseRole):
    """Writer role — narrate, express, structure."""

    def __init__(self, config: dict):
        super().__init__("writer", "作家", config)

    def process(self, message: RoleMessage) -> RoleResult:
        result = RoleResult(role=self.name)
        if not self.enabled:
            return result

        result.output = f"Structured output for: {message.content[:100]}"
        result.completed = True
        return result


class RoleManager:
    """Manages the four-role collaboration pipeline."""

    def __init__(self, config: dict):
        self.config = config.get("roles", {})
        self.enabled = self.config.get("enabled", True)
        self.roles: dict[str, BaseRole] = {}

        self._init_roles()

    def _init_roles(self):
        """Initialize all roles with their configs."""
        role_classes = {
            "orchestrator": Orchestrator,
            "researcher": Researcher,
            "builder": Builder,
            "writer": Writer,
        }
        for role_key, role_cls in role_classes.items():
            role_cfg = self.config.get(role_key, {})
            try:
                self.roles[role_key] = role_cls(role_cfg)
            except Exception as e:
                logger.warning(f"Failed to init role {role_key}: {e}")

    def run_pipeline(self, query: str, context: dict = None,
                     reuse: Optional[str] = None) -> list[RoleResult]:
        """Execute the full role pipeline for a query.

        Args:
            query: User query string.
            context: Additional context dict.
            reuse: Optional content from memory reuse stage.

        Returns:
            List of RoleResult from each involved role.
        """
        if not self.enabled:
            return []

        results = []

        # Step 1: Orchestrator decides routing
        orchestrator = self.roles.get("orchestrator")
        if not orchestrator:
            return results

        msg = RoleMessage(
            role="orchestrator",
            content=query,
            context=context or {},
        )
        route_result = orchestrator.process(msg)
        results.append(route_result)

        try:
            route = json.loads(route_result.output)
        except (json.JSONDecodeError, KeyError):
            return results

        pipeline = route.get("pipeline", [])
        pipeline_output = query

        # Step 2–4: Run selected roles sequentially
        for role_name in pipeline:
            if role_name == "orchestrator":
                continue
            role = self.roles.get(role_name)
            if not role:
                continue

            msg = RoleMessage(
                role=role_name,
                content=pipeline_output,
                context={"previous_output": pipeline_output, **route},
            )
            role_result = role.process(msg)
            results.append(role_result)

            if role_result.output:
                pipeline_output = role_result.output

        return results

    def get_profile_all(self) -> dict:
        """Get profiles for all roles."""
        return {
            name: role.get_profile()
            for name, role in self.roles.items()
        }
