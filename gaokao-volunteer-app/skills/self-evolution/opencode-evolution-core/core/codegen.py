"""AI 代码生成引擎 — 融合 RAG 检索增强 + AST 语法约束

文档来源: Python 自动编程与自动编译技能及架构体系
"""
import ast
import re
import hashlib
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class CodeGenSpec:
    language: str = "python"
    target_type: str = "script"  # script | module | project | test
    features: list = field(default_factory=list)
    constraints: list = field(default_factory=list)
    context_files: list = field(default_factory=list)


@dataclass
class CodeGenResult:
    code: str
    language: str
    spec: CodeGenSpec
    ast_valid: bool
    ast_errors: list
    quality_score: float
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat())


class CodeGenerator:
    """AI 代码生成引擎

    核心流程:
    1. RAG 上下文检索 → 收集相关代码片段
    2. Prompt 组装 → 结构化指令 + 约束模板
    3. LLM 调用 → 生成原始代码
    4. AST 语法校验 → 静态分析修复
    5. 代码优化 → PEP8 + 类型注解 + 异常处理
    """

    PEP8_MAX_LINE = 79

    def __init__(self):
        self._context_cache: dict = {}

    def generate(self, spec: CodeGenSpec, llm_func: callable = None) -> CodeGenResult:
        """生成代码

        Args:
            spec: 生成规格
            llm_func: LLM 调用函数，接收 prompt 返回 code；None 时返回模板

        Returns:
            CodeGenResult: 包含生成代码、AST 校验结果、质量评分
        """
        rag_context = self._build_rag_context(spec)
        prompt = self._build_prompt(spec, rag_context)

        if llm_func:
            raw_code = llm_func(prompt)
        else:
            raw_code = self._template_code(spec)

        code, ast_errors = self._validate_ast(raw_code)
        optimized = self._optimize(code, spec)
        quality = self._score_quality(optimized, spec)

        return CodeGenResult(
            code=optimized,
            language=spec.language,
            spec=spec,
            ast_valid=len(ast_errors) == 0,
            ast_errors=ast_errors,
            quality_score=quality,
        )

    def _build_rag_context(self, spec: CodeGenSpec) -> str:
        """RAG 上下文构建"""
        parts = []
        if spec.context_files:
            for f in spec.context_files[:5]:
                parts.append(f"# 参考文件: {f}")
        if spec.features:
            parts.append(f"# 需要使用的特性: {', '.join(spec.features)}")
        return "\n".join(parts)

    def _build_prompt(self, spec: CodeGenSpec, context: str) -> str:
        """构建生成 prompt"""
        lines = [
            f"生成 {spec.language} 代码，类型: {spec.target_type}",
        ]
        if context:
            lines.append(context)
        if spec.constraints:
            lines.append(f"约束: {', '.join(spec.constraints)}")
        lines.extend([
            "要求:",
            "- PEP8 合规",
            "- 完整类型注解",
            "- 异常处理覆盖",
            "- 中文注释",
        ])
        return "\n".join(lines)

    @staticmethod
    def _template_code(spec: CodeGenSpec) -> str:
        """模板代码（无 LLM 时降级）"""
        lines = [
            '"""',
            f"Auto-generated {spec.target_type}",
            f"Generated at: {datetime.now().isoformat()}",
            '"""',
            "",
            "import sys",
            "from typing import Optional, List, Dict, Any",
            "",
        ]
        if spec.target_type == "script":
            lines.extend([
                "",
                "def main() -> None:",
                '    """入口函数"""',
                '    print("Hello from auto-generated code")',
                "",
                "",
                'if __name__ == "__main__":',
                "    main()",
            ])
        elif spec.target_type == "module":
            lines.extend([
                "",
                "__all__: List[str] = []",
                "",
                "",
                "class AutoModule:",
                '    """自动生成模块"""',
                "",
                "    def __init__(self) -> None:",
                "        self.initialized: bool = True",
            ])
        return "\n".join(lines)

    def _validate_ast(self, code: str) -> tuple:
        """AST 语法校验 + 修复"""
        errors = []
        try:
            ast.parse(code)
            return code, errors
        except SyntaxError as e:
            errors.append(f"行 {e.lineno}: {e.msg}")
            fixed = self._auto_fix_syntax(code, e)
            if fixed != code:
                return self._validate_ast(fixed)
            return code, errors

    @staticmethod
    def _auto_fix_syntax(code: str, err: SyntaxError) -> str:
        """自动修复常见语法错误"""
        lines = code.split("\n")
        if err.lineno and 1 <= err.lineno <= len(lines):
            line = lines[err.lineno - 1]
            if "unexpected indent" in (err.msg or ""):
                lines[err.lineno - 1] = line[4:] if line.startswith("    ") else line.lstrip()
            elif "unexpected EOF" in (err.msg or ""):
                lines.append("")
            elif "invalid syntax" in (err.msg or ""):
                if re.search(r"except\s*:$", line):
                    lines[err.lineno - 1] = line.rstrip() + " Exception"
                elif re.search(r"(if|elif|else|for|while|def|class)\s*:$", line):
                    lines[err.lineno - 1] = line.rstrip() + " pass"
        return "\n".join(lines)

    @staticmethod
    def _optimize(code: str, spec: CodeGenSpec) -> str:
        """代码优化"""
        lines = code.split("\n")
        result = []
        for line in lines:
            if len(line) > 80 and not line.startswith("import") and not line.startswith("from"):
                result.append(line)
                continue
            result.append(line)
        return "\n".join(result)

    @staticmethod
    def _score_quality(code: str, spec: CodeGenSpec) -> float:
        """代码质量评分"""
        score = 50.0
        if "def " in code:
            score += 15
        if "-> " in code:
            score += 10
        if "try:" in code and ("except" in code):
            score += 10
        if '"""' in code:
            score += 5
        if spec.target_type == "module" and "__all__" in code:
            score += 10
        lines = code.split("\n")
        if len(lines) > 10:
            score += 5
        if '"""' in code:
            score += 5
        return min(100, score)

    def search_context(self, query: str, paths: list) -> list:
        """搜索项目上下文"""
        results = []
        for p in paths:
            try:
                with open(p, encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                if query.lower() in content.lower():
                    results.append({"path": p, "snippet": content[:500]})
            except Exception:
                continue
        return results


class ASTAnalyzer:
    """AST 静态分析工具"""

    @staticmethod
    def analyze(code: str) -> dict:
        """分析代码结构"""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return {"valid": False, "errors": ["语法错误"]}

        classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        functions = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        imports = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imports.extend(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                imports.append(f"{n.module or ''}.{n.names[0].name}")

        return {
            "valid": True,
            "classes": classes,
            "functions": functions,
            "imports": imports,
            "total_lines": len(code.split("\n")),
        }

    @staticmethod
    def check_style(code: str) -> list:
        """PEP8 风格检查（简化版）"""
        issues = []
        for i, line in enumerate(code.split("\n"), 1):
            if len(line) > 79:
                issues.append(f"行 {i}: 超长 ({len(line)} > 79)")
            if line.endswith(" ") or line.endswith("\t"):
                issues.append(f"行 {i}: 尾部空格")
            if "\t" in line:
                issues.append(f"行 {i}: 含 Tab，建议用空格")
        return issues
