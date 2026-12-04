# -*- coding: utf-8 -*-
"""守卫：gaokao_app 下每个模块都必须可被 import（v3.13.94）。

真缺陷背景：data_sync.py 函数注解用了 ``Dict`` 却没从 typing 导入。
语法编译（py_compile）能通过，但 ``import gaokao_app.data_sync`` 直接抛
NameError —— 这类"模块级名字未定义"只有真正 import 才暴露，纯语法检查
和只导入部分的冒烟测试都漏得掉。

用 importlib 逐模块导入， proving 每个模块在真实解释器下可加载。
"""
from __future__ import annotations

import importlib
import socket
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _restore_socket_for_import(request):
    """conftest 的离线保护把 socket.socket 换成函数，PySocks 在 import 时
    执行 ``class _BaseSocket(socket.socket)`` 继承它会抛 TypeError。
    本测试只验证模块可加载、不发任何网络请求，故导入期间临时还原真实 socket。

    显式依赖 conftest 的 autouse fixture，确保在其**之后**执行（否则会被覆盖）。
    """
    request.getfixturevalue("_offline_block_network")
    from _socket import socket as true_socket
    saved = socket.socket
    socket.socket = true_socket
    try:
        yield
    finally:
        socket.socket = saved


def _module_names() -> list[str]:
    app = ROOT / "gaokao_app"
    return sorted(
        p.stem for p in app.glob("*.py")
        if p.stem not in ("__init__",) and not p.stem.startswith("test_")
    )


@pytest.mark.parametrize("name", _module_names(), ids=lambda n: f"gaokao_app.{n}")
def test_module_imports(name):
    importlib.import_module(f"gaokao_app.{name}")
