---
name: codearts-container-deploy
description: 容器化部署技能骨架：Dockerfile/docker-compose/K8s 清单生成、镜像构建与编排。用于将应用容器化并完成编排式部署。
version: 1.0.0
---

# codearts-container-deploy 容器化部署技能

## 触发词
Docker、容器、K8s、Kubernetes、编排、部署、镜像、compose、编排文件、健康检查

## 何时使用
- 需要为 Python/Node/Go 应用生成 Dockerfile
- 需要编写 docker-compose 实现多服务编排
- 需要生成 Kubernetes Deployment/Service 清单
- 需要镜像多阶段构建与健康检查配置

## 快速开始（Python API）

```python
from codearts_container_deploy.skill import ContainerDeploySkill

skill = ContainerDeploySkill()
print(skill.health_check())
df = skill.generate_dockerfile("python:3.13-slim", 8080, "python app.py")
print(df)
```

## 文件约定
- `core/skill.py`: 技能主入口，暴露 `ContainerDeploySkill`
- 所有生成产物仅写入 G:/F: 盘，不向 C 盘写入