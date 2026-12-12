---
name: codearts-database-orm
description: 数据库 ORM 技能骨架：模型定义、迁移生成、查询构建、事务管理。用于快速构建与数据库交互的持久层代码。
version: 1.0.0
---

# codearts-database-orm 数据库 ORM 技能

## 触发词
ORM、数据库、模型、迁移、SQL、查询、事务、持久层、实体、字段

## 何时使用
- 需要生成数据库模型类（SQLAlchemy/Django/Peewee 风格）
- 需要生成数据库迁移脚本
- 需要构建类型安全的查询构建器代码
- 需要事务管理与连接池配置建议

## 快速开始（Python API）

```python
from codearts_database_orm.skill import DatabaseORMSkill

skill = DatabaseORMSkill()
print(skill.health_check())
model = skill.generate_model("User", {"id": "IntPK", "name": "String(100)", "email": "String(255)Unique"})
print(model)
```

## 文件约定
- `core/skill.py`: 技能主入口，暴露 `DatabaseORMSkill`
- 所有生成产物仅写入 G:/F: 盘，不向 C 盘写入