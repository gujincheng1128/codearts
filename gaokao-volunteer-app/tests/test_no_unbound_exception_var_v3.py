# -*- coding: utf-8 -*-
"""守卫：except 块内不得引用未绑定的异常变量 e（v3.13.94 查漏，v3.13.101 升级块级判定）。

真缺陷背景：机械重构把 ``except Exception as e:`` 的 ``as e`` 剥掉，
却留下 ``str(e)``。异常发生瞬间本要写日志，反而抛 NameError 覆盖原异常，
把网络超时等可恢复故障伪装成代码崩溃。这类分支平时测不到，出事时掩盖真相。

v3.13.101 升级（块级判定）：
  旧实现按**函数级**判重——只要函数内任何一处绑定过 e（哪怕在另一个
  except 块或另一个分支），整个函数的所有 handler 都被跳过。
  典型漏网场景（v3.13.100 实测）：
      except Exception as e:  # 分支 A 绑定
          ...
      except Exception:       # 分支 B 未绑定，却使用 e → 真 NameError
          log(str(e))
  函数级 bound 判定为 True → 整体漏报，chsi 模块 3 处缺陷即因此长期潜伏。

  新判据（PEP 3110 语义：except 块结束后 Python 会 ``del e``，前置的
  ``except ... as e`` 绑定在后续 handler 中**不可用**）：
  对每个无 as 绑定的 except handler，若 body 有 Load 态 Name('e')，且不满足
  以下任一合法来源 → 判定为缺陷：
    1. 被外层 ``except ... as e`` 的块体包含（嵌套 handler 可用外层 e）；
    2. 所在函数（或外层函数/模块）的参数含 e；
    3. handler 位置之前存在**非 except** 的 e 赋值（Name Store / Del）。

判据用 AST（非文本），避免注释/字符串误报。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "gaokao_app"


def _args_of(fn) -> list[str]:
    """取函数/Lambda 的全部参数名（含 vararg/kwarg/posonly）。"""
    a = fn.args
    names = [x.arg for x in getattr(a, "posonlyargs", [])]
    names += [x.arg for x in a.args]
    names += [x.arg for x in a.kwonlyargs]
    if a.vararg:
        names.append(a.vararg.arg)
    if a.kwarg:
        names.append(a.kwarg.arg)
    return names


def _find_unbound_e(path: Path) -> list[tuple[int, str]]:
    src = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []

    # 所有 except ... as e 的块体节点 id（嵌套 handler 可合法使用外层 e）
    enclosed_by_as_e: set[int] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ExceptHandler) and n.name == "e":
            for sub in ast.walk(ast.Module(body=n.body, type_ignores=[])):
                enclosed_by_as_e.add(id(sub))

    # 非 except 的 e 赋值点（行号），按行号判断"handler 之前已绑定"
    plain_e_stores: list[int] = [
        n.lineno for n in ast.walk(tree)
        if isinstance(n, ast.Name) and n.id == "e"
        and isinstance(n.ctx, (ast.Store, ast.Del))
    ]

    # 代码中任何位置定义了参数 e 的函数体行号区间（保守：任何函数参数 e
    # 都视为该文件可能存在的合法绑定，避免误报非缺陷写法）
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]

    bad: list[tuple[int, str]] = []
    for fn in [f for f in funcs if not isinstance(f, ast.Lambda)]:
        params_has_e = "e" in _args_of(fn)
        for h in [n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler)]:
            if h.name:  # 自身绑定 as e，跳过
                continue
            if id(h) in enclosed_by_as_e:  # 处于外层 as e 块体内，合法
                continue
            if params_has_e:  # 函数参数含 e，合法
                continue
            if any(ln < h.lineno for ln in plain_e_stores):  # handler 之前有非 except 赋值
                continue
            uses = [
                n for n in ast.walk(ast.Module(body=h.body, type_ignores=[]))
                if isinstance(n, ast.Name) and n.id == "e" and isinstance(n.ctx, ast.Load)
            ]
            if uses:
                bad.append((h.lineno, fn.name))
    return bad


@pytest.mark.parametrize("path", sorted(APP.glob("*.py")), ids=lambda p: p.name)
def test_no_unbound_exception_variable(path):
    bad = _find_unbound_e(path)
    assert not bad, f"{path.name} 存在未绑定 e 的 except 块: {bad}"


# ────────────── 块级判定自检：锁死判据本身不走漏 ──────────────

class TestGuardSensitivity:
    """用合成源码验证守卫的判据敏感度（防止判据被改宽后静默失效）。"""

    def _scan(self, tmp_path, source: str):
        f = tmp_path / "sample.py"
        f.write_text(source, encoding="utf-8")
        return _find_unbound_e(f)

    def test_catches_mixed_binding(self, tmp_path):
        """同函数内一处 as e、另一处未绑定且使用 e → 必须报出（旧函数级判据漏报）。"""
        src = (
            "def f():\n"
            "    try:\n"
            "        a()\n"
            "    except ValueError as e:\n"
            "        print(e)\n"
            "    try:\n"
            "        b()\n"
            "    except OSError:\n"
            "        print(str(e))\n"
        )
        bad = self._scan(tmp_path, src)
        assert len(bad) == 1

    def test_allows_nested_handler_using_outer_e(self, tmp_path):
        """嵌套在 as e 块体内的 handler 使用 e 合法（不误报）。"""
        src = (
            "def f():\n"
            "    try:\n"
            "        a()\n"
            "    except Exception as e:\n"
            "        try:\n"
            "            b()\n"
            "        except OSError:\n"
            "            print(e)\n"
        )
        assert self._scan(tmp_path, src) == []

    def test_allows_plain_assignment_before(self, tmp_path):
        """handler 之前存在非 except 的 e 赋值（如 e = None 初始化）→ 合法。"""
        src = (
            "def f():\n"
            "    e = None\n"
            "    try:\n"
            "        a()\n"
            "    except OSError:\n"
            "        print(e)\n"
        )
        assert self._scan(tmp_path, src) == []

    def test_catches_preceding_except_binding_not_reusable(self, tmp_path):
        """PEP 3110：前置 except as e 的绑定在后续 handler 中已被删除 → 必须报出。"""
        src = (
            "def f():\n"
            "    try:\n"
            "        a()\n"
            "    except ValueError as e:\n"
            "        print(e)\n"
            "    except OSError:\n"
            "        print(e)\n"
        )
        bad = self._scan(tmp_path, src)
        assert len(bad) == 1