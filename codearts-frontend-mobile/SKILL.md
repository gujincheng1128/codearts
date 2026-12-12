---
name: codearts-frontend-mobile
description: 前端/移动端开发技能骨架：Vue/React 组件脚手架、跨端适配、构建打包、性能检查。用于 H5/小程序/PC 端前端与移动端页面生成。
version: 1.0.0
---

# codearts-frontend-mobile 前端/移动端技能

## 触发词
前端、移动端、Vue、React、H5、小程序、组件、构建、适配、跨端、UI、页面

## 何时使用
- 需要生成 Vue/React 单文件组件或 JSX 组件
- 需要移动端 rem/vw 适配与安全区处理
- 需要前端构建命令与打包优化建议
- 需要前端性能与可访问性快速检查

## 快速开始（Python API）

```python
from codearts_frontend_mobile.skill import FrontendMobileSkill

skill = FrontendMobileSkill()
print(skill.health_check())
scaffold = skill.scaffold_vue_component("UserCard", {"title": "String", "size": "String"})
print(scaffold.files["src/components/UserCard.vue"])
```

## 文件约定
- `core/skill.py`: 技能主入口，暴露 `FrontendMobileSkill`
- 所有生成产物仅写入 G:/F: 盘，不向 C 盘写入