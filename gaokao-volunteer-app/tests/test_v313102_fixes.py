# -*- coding: utf-8 -*-
"""v3.13.102 缺陷修复防回归测试。

缺陷背景（v3.13.101 发布版真实运行时崩溃）：v3.13.101 线程化改造时，
Edit 替换边界误吞了 ``_on_generate_read_inputs`` 的 ``def`` 行——其函数体
被并入 ``_on_generate_done`` 尾部、方法本身消失。语法/静态检查（compileall
只查语法、ruff 不查方法存在性）与既有静态守卫测试均未覆盖「方法存在性」，
缺陷随 v3.13.101 发布，运行时点击生成抛
``'_tkinter.tkapp' object has no attribute '_on_generate_read_inputs'``
（tkinter Misc.__getattr__ 兜底把缺失方法名透传给 tkapp）。

本文件锁定两条防线：
  1. 生成链路全部方法必须在真实导入的 GaokaoApp 类上存在（类级 hasattr，
     不构造实例——规避 mock/真实 Tk 交叉问题）；
  2. ``_on_generate_done`` 的 AST 中不得出现输入校验语句（防止函数体
     再次被错误并入其他方法）。
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "gaokao_app"


class TestGeneratePipelineIntegrity:
    """生成方案链路方法存在性（类级检查，真实导入，不构造实例）。"""

    def _gaokao_app_class(self):
        from gaokao_app.gui import GaokaoApp
        return GaokaoApp

    def test_generate_pipeline_methods_exist(self):
        """生成链路的全部方法必须在类上存在（缺失即 v3.13.101 型回归）。"""
        cls = self._gaokao_app_class()
        pipeline = [
            "_on_generate",            # 按钮回调：校验输入并派发后台线程
            "_on_generate_read_inputs",  # 读取并校验输入（v3.13.101 被误吞的方法）
            "_generate_worker",        # 后台线程：仅执行引擎生成
            "_on_generate_done",       # 主线程回填：渲染 + 恢复按钮
            "_on_generate_attach_metadata",  # 方案元数据挂载
            "_on_generate_report_status",    # 状态栏报告
            "_set_generating",         # 按钮状态切换
            "_set_status",             # 状态栏统一入口
        ]
        missing = [name for name in pipeline if not hasattr(cls, name)]
        assert not missing, f"生成链路方法缺失（Edit 吞 def 行型回归）: {missing}"

    def test_worker_thread_entry_importable(self):
        """_generate_worker 必须可被 threading.Thread(target=...) 引用（可调用）。"""
        cls = self._gaokao_app_class()
        assert callable(getattr(cls, "_generate_worker"))
        assert callable(getattr(cls, "_on_generate_read_inputs"))


class TestNoBodyMerging:
    """防止函数体被并入其他方法（本缺陷的形态学特征）。"""

    def test_generate_done_has_no_input_validation_statements(self):
        """_on_generate_done 的 AST 中不得出现输入校验业务语句。

        缺陷形态：_on_generate_read_inputs 的函数体（含 normalize_province /
        validate_input 调用）被并入 _on_generate_done 尾部。若再次发生，
        本测试在 _on_generate_done 的 AST 中检出这些特征调用即报错。
        """
        src = (APP / "gui.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "_on_generate_done")
        feature_calls = {"normalize_province", "validate_input"}
        bad = []
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                    and node.func.id in feature_calls:
                bad.append((node.lineno, node.func.id))
        assert not bad, f"_on_generate_done 中混入了输入校验语句（函数体串位回归）: {bad}"

    def test_generate_done_body_length_bounded(self):
        """_on_generate_done 方法体行数应有界（超长暗示外部代码被并入）。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree)
                  if isinstance(n, ast.FunctionDef) and n.name == "_on_generate_done")
        end = getattr(fn, "end_lineno", fn.lineno + 40)
        size = end - fn.lineno
        assert size <= 40, f"_on_generate_done 异常膨胀（{size} 行），疑似外部代码并入"

    def test_read_inputs_not_nested_inside_other_function(self):
        """_on_generate_read_inputs 必须是类方法，不得嵌套在其他函数体内。"""
        src = (APP / "gui.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        found = [n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == "_on_generate_read_inputs"]
        assert len(found) == 1, f"_on_generate_read_inputs 定义数异常: {len(found)}"
        # 其父节点必须是 ClassDef（通过源码缩进判定：4 空格缩进 = 类方法级）
        lines = src.splitlines()
        def_line = lines[found[0].lineno - 1]
        assert def_line.startswith("    def "), \
            "_on_generate_read_inputs 未定义在类方法层级（缩进异常）"