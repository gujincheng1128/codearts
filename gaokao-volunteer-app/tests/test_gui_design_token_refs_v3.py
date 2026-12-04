# -*- coding: utf-8 -*-
"""守卫：GUI 中引用的所有 T.<设计常量> 必须在 design_tokens 真实存在（v3.13.94）。

真缺陷背景：数据管理 Tab 的三个查询按钮用了 ``T.COLOR_SECONDARY`` /
``T.COLOR_SECONDARY_LIGHT``，但 design_tokens 根本没有这两个常量。由于该 Tab
是**懒构建**的，普通实例化冒烟测不到；只有用户真正点开「数据管理」才崩溃 ——
而 _build_tab 旧写法又先标记"已构建"再构建，导致故障被永久掩盖。

同类事故已发生两次（COLOR_SURFACE_VARIANT / COLOR_SECONDARY），故用 AST
静态扫描全部 T.X 引用，一次性兜住整个 gui 包，不再依赖运行时是否走到该分支。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "gaokao_app"


def _tokens():
    from gaokao_app import design_tokens as T
    return {n for n in dir(T) if not n.startswith("_")}


@pytest.mark.parametrize(
    "path",
    sorted(APP.glob("gui*.py")),
    ids=lambda p: p.name,
)
def test_all_design_token_refs_exist(path):
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    valid = _tokens()
    bad: set[str] = set()
    for node in ast.walk(tree):
        # 匹配 T.XXX 形式的属性访问（T 为 design_tokens 导入别名）
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "T"
            and node.attr not in valid
        ):
            bad.add(node.attr)
    assert not bad, f"{path.name} 引用了不存在的设计常量: {sorted(bad)}"
