"""数据库 ORM 技能骨架：模型定义、迁移生成、查询构建、事务管理。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Migration:
    name: str
    up_sql: str
    down_sql: str


class DatabaseORMSkill:
    """数据库 ORM 技能。

    触发词：ORM、数据库、模型、迁移、SQL、查询、事务、持久层、实体、字段。
    """

    name = "codearts-database-orm"
    version = "1.0.0"
    trigger_keywords: List[str] = [
        "ORM", "数据库", "模型", "迁移", "SQL", "查询",
        "事务", "持久层", "实体", "字段",
    ]

    def health_check(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "deps": [],
        }

    def generate_model(
        self,
        table: str,
        fields: Optional[Dict[str, str]] = None,
        style: str = "sqlalchemy",
    ) -> str:
        """生成 ORM 模型类代码（默认 SQLAlchemy 风格）。"""
        fields = fields or {"id": "Integer, primary_key=True", "name": "String(100)"}
        cls_name = "".join(part.capitalize() for part in table.split("_"))
        lines: List[str] = []
        if style == "sqlalchemy":
            lines.append("from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey")
            lines.append("from sqlalchemy.orm import declarative_base")
            lines.append("from datetime import datetime")
            lines.append("")
            lines.append("Base = declarative_base()")
            lines.append("")
            lines.append(f"class {cls_name}(Base):")
            lines.append(f"    __tablename__ = '{table}'")
            for col, dtype in fields.items():
                lines.append(f"    {col} = Column({dtype})")
            lines.append("    created_at = Column(DateTime, default=datetime.utcnow)")
            lines.append("    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)")
        else:
            lines.append(f"class {cls_name}:")
            lines.append(f"    table = '{table}'")
            for col, dtype in fields.items():
                lines.append(f"    {col}: {dtype}")
        return "\n".join(lines) + "\n"

    def generate_migration(
        self,
        name: str,
        operations: Optional[List[str]] = None,
    ) -> Migration:
        """生成一对 up/down 迁移 SQL。"""
        operations = operations or []
        up = "\n".join(f"    {op};" for op in operations) or "    -- no operations"
        down_ops = [
            op.replace("CREATE TABLE", "DROP TABLE").replace("ADD COLUMN", "DROP COLUMN")
            for op in reversed(operations)
        ]
        down = "\n".join(f"    {op};" for op in down_ops) or "    -- no operations"
        return Migration(
            name=name,
            up_sql=f"-- Migration: {name}\nBEGIN;\n{up}\nCOMMIT;\n",
            down_sql=f"-- Rollback: {name}\nBEGIN;\n{down}\nCOMMIT;\n",
        )

    def query_builder_example(self, table: str, filters: Optional[Dict[str, Any]] = None) -> str:
        """生成类型安全查询构建器示例代码。"""
        filters = filters or {}
        where = " AND ".join(f"{k} = :{k}" for k in filters) or "1=1"
        params = ", ".join(f"{k}={v!r}" for k, v in filters.items()) or "{}"
        return f"""from sqlalchemy import select, Table, MetaData, create_engine

metadata = MetaData()
{table} = Table("{table}", metadata, autoload_with=engine)

stmt = select({table}).where({where})
result = conn.execute(stmt, {params})
for row in result:
    print(row)
"""

    def run(self, task: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """技能主入口：根据任务描述返回建议动作与产物。"""
        context = context or {}
        task_lower = task.lower()
        result: Dict[str, Any] = {
            "skill": self.name,
            "task": task,
            "actions": [],
            "files": {},
            "notes": [],
        }
        if "模型" in task_lower or "model" in task_lower:
            result["actions"].append("generate_model")
            result["files"]["models.py"] = self.generate_model("entity", {"id": "Integer, primary_key=True"})
        if "迁移" in task_lower or "migration" in task_lower:
            result["actions"].append("generate_migration")
            mig = self.generate_migration("create_entity_table", ["CREATE TABLE entity (id INTEGER PRIMARY KEY)"])
            result["files"]["migration.sql"] = mig.up_sql
        if "查询" in task_lower or "query" in task_lower:
            result["actions"].append("query_builder")
            result["files"]["query.py"] = self.query_builder_example("entity")
        if not result["actions"]:
            result["actions"].append("health_check")
            result["health"] = self.health_check()
        result["notes"].append("所有产物仅写入 G:/F: 盘，禁止向 C 盘写入")
        return result


__all__ = ["DatabaseORMSkill", "Migration"]