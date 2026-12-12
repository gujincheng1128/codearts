"""前端/移动端技能骨架：Vue/React 组件脚手架、跨端适配、构建打包。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ScaffoldResult:
    files: Dict[str, str] = field(default_factory=dict)
    commands: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


class FrontendMobileSkill:
    """前端/移动端开发技能。

    触发词：前端、移动端、Vue、React、H5、小程序、组件、构建、适配、跨端、UI。
    """

    name = "codearts-frontend-mobile"
    version = "1.0.0"
    trigger_keywords: List[str] = [
        "前端", "移动端", "Vue", "React", "H5", "小程序",
        "组件", "构建", "适配", "跨端", "UI", "页面",
    ]

    def health_check(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": "ready",
            "deps": [],
        }

    def scaffold_vue_component(self, name: str, props: Optional[Dict[str, str]] = None) -> ScaffoldResult:
        """生成 Vue 3 单文件组件模板（<script setup> + scoped 样式）。"""
        props = props or {}
        props_block = "\n".join(f"        {k}: {v}" for k, v in props.items()) or "        // 无 props"
        component = f"""<template>
  <div class="{name}">
    <slot />
  </div>
</template>

<script setup>
defineProps({{{props_block}}})
</script>

<style scoped>
.{name} {{
  box-sizing: border-box;
  width: 100%;
}}
</style>
"""
        return ScaffoldResult(
            files={f"src/components/{name}.vue": component},
            commands=["npm install", "npm run build"],
            notes=[
                "使用 scoped 样式避免样式污染",
                "移动端建议使用 rem/vw 单位进行适配",
                "组件名建议采用 PascalCase",
            ],
        )

    def mobile_adapt_tips(self) -> List[str]:
        """返回移动端适配建议清单。"""
        return [
            "使用 rem/vw 单位替代 px，随视口缩放",
            "添加 viewport meta 标签：width=device-width, initial-scale=1.0",
            "处理 iPhone 安全区（safe-area-inset-bottom）",
            "触控目标最小 44x44 点，避免误触",
            "首屏关键资源内联，首屏时间控制在 1.5s 以内",
        ]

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
        if "vue" in task_lower or "组件" in task_lower:
            comp = self.scaffold_vue_component("AutoComponent")
            result["actions"].append("scaffold_vue_component")
            result["files"].update(comp.files)
            result["notes"].extend(comp.notes)
        if "构建" in task_lower or "build" in task_lower:
            result["actions"].append("run_build")
            result["notes"].append("建议运行 npm install && npm run build")
        if "适配" in task_lower or "移动端" in task_lower:
            result["actions"].append("mobile_adapt")
            result["notes"].extend(self.mobile_adapt_tips())
        if not result["actions"]:
            result["actions"].append("health_check")
            result["health"] = self.health_check()
        return result


__all__ = ["FrontendMobileSkill", "ScaffoldResult"]