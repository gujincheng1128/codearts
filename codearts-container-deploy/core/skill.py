"""容器化部署技能骨架：Dockerfile/docker-compose/K8s 清单生成、镜像构建与编排。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class BuildPlan:
    dockerfile: str = ""
    compose: str = ""
    k8s: List[str] = field(default_factory=list)
    commands: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


class ContainerDeploySkill:
    """容器化部署技能。

    触发词：Docker、容器、K8s、Kubernetes、编排、部署、镜像、compose、健康检查。
    """

    name = "codearts-container-deploy"
    version = "1.0.0"
    trigger_keywords: List[str] = [
        "Docker", "容器", "K8s", "Kubernetes", "编排", "部署",
        "镜像", "compose", "健康检查", "编排文件",
    ]

    def health_check(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "deps": [],
        }

    def generate_dockerfile(
        self,
        base_image: str = "python:3.13-slim",
        port: int = 8080,
        entrypoint: str = "python app.py",
        workdir: str = "/app",
    ) -> str:
        """生成多阶段 Dockerfile（构建 + 运行分离，减小镜像体积）。"""
        return f"""# syntax=docker/dockerfile:1
FROM {base_image} AS builder
WORKDIR {workdir}
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM {base_image} AS runner
WORKDIR {workdir}
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY . .
EXPOSE {port}
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \\
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:{port}/health')" || exit 1
ENTRYPOINT ["sh", "-c", "{entrypoint}"]
"""

    def generate_compose(
        self,
        services: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> str:
        """生成 docker-compose.yml 模板。"""
        services = services or {
            "app": {
                "build": ".",
                "ports": ["8080:8080"],
                "environment": ["ENV=production"],
                "restart": "unless-stopped",
            }
        }
        lines = ["version: '3.8'", "services:"]
        for svc, cfg in services.items():
            lines.append(f"  {svc}:")
            for k, v in cfg.items():
                if isinstance(v, list):
                    lines.append(f"    {k}:")
                    for item in v:
                        lines.append(f"      - {item}")
                else:
                    lines.append(f"    {k}: {v}")
        return "\n".join(lines) + "\n"

    def generate_k8s_deployment(
        self,
        name: str = "app",
        image: str = "app:latest",
        port: int = 8080,
        replicas: int = 2,
    ) -> str:
        """生成 Kubernetes Deployment 清单。"""
        return f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
spec:
  replicas: {replicas}
  selector:
    matchLabels:
      app: {name}
  template:
    metadata:
      labels:
        app: {name}
    spec:
      containers:
      - name: {name}
        image: {image}
        ports:
        - containerPort: {port}
        livenessProbe:
          httpGet:
            path: /health
            port: {port}
          initialDelaySeconds: 10
          periodSeconds: 30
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
        if "dockerfile" in task_lower or "docker" in task_lower:
            df = self.generate_dockerfile()
            result["actions"].append("generate_dockerfile")
            result["files"]["Dockerfile"] = df
        if "compose" in task_lower:
            result["actions"].append("generate_compose")
            result["files"]["docker-compose.yml"] = self.generate_compose()
        if "k8s" in task_lower or "kubernetes" in task_lower or "部署" in task_lower:
            result["actions"].append("generate_k8s")
            result["files"]["deployment.yaml"] = self.generate_k8s_deployment()
        if not result["actions"]:
            result["actions"].append("health_check")
            result["health"] = self.health_check()
        result["notes"].append("所有产物仅写入 G:/F: 盘，禁止向 C 盘写入")
        return result


__all__ = ["ContainerDeploySkill", "BuildPlan"]