# -*- coding: utf-8 -*-
"""修复「except Exception: 内引用未绑定 e」的隐藏 NameError（AST 精确定位）。

背景：机械重构把 ``except Exception as e:`` 的 ``as e`` 剥掉了，但函数体内
仍留 ``str(e)`` —— 异常真正发生时，本想记录日志，却抛 NameError 覆盖原异常，
把网络故障伪装成代码崩溃。这类缺陷平时测试碰不到（异常分支不常走），
但恰恰在最需要日志排查的时候失效。

策略：AST 遍历，仅当 handler 无 as 绑定、且 handler body 内有 Load 态 Name('e')、
且该函数作用域内不存在任何 e 绑定时，才把该行 ``except Exception:`` 改为
``except Exception as e:``。--apply 才写盘。
"""
import ast
import glob
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
APPLY = "--apply" in sys.argv

targets = {}  # file -> set(lineno)
for fp in sorted(glob.glob(os.path.join(ROOT, "gaokao_app", "*.py"))):
    src = open(fp, encoding="utf-8").read()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        continue
    hits = set()
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        # 函数作用域内任意 e 绑定（赋值 / 其它 except as e / 参数）
        bound = any(
            (isinstance(n, ast.ExceptHandler) and n.name == "e")
            or (isinstance(n, ast.Name) and n.id == "e" and isinstance(n.ctx, ast.Store))
            for n in ast.walk(fn)
        ) or any(a.arg == "e" for a in list(fn.args.args) + list(fn.args.kwonlyargs))
        if bound:
            continue
        for h in [n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler)]:
            if h.name:
                continue
            uses = [
                n for n in ast.walk(ast.Module(body=h.body, type_ignores=[]))
                if isinstance(n, ast.Name) and n.id == "e" and isinstance(n.ctx, ast.Load)
            ]
            if uses:
                hits.add(h.lineno)
    if hits:
        targets[fp] = hits

total = 0
for fp, linenos in targets.items():
    lines = open(fp, encoding="utf-8").read().split("\n")
    changed = 0
    for ln in sorted(linenos):
        i = ln - 1
        old = lines[i]
        # 只匹配 except Exception: （允许尾部注释），不动 except OtherError:
        if "except Exception:" not in old:
            print(f"  [警告] {os.path.basename(fp)}:{ln} 非预期内容，跳过: {old.strip()[:60]}")
            continue
        indent = old[: len(old) - len(old.lstrip())]
        tail = ""
        if "#" in old:
            tail = "  " + old[old.index("#"):]
        lines[i] = f"{indent}except Exception as e:{tail}"
        changed += 1
    if changed and APPLY:
        tmp = fp + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
        os.replace(tmp, fp)
    rel = os.path.relpath(fp, ROOT)
    print(f"  [{'改' if APPLY else '待'}] {rel}: {changed} 处 (行 {sorted(linenos)})")
    total += changed

print(f"\n共 {'修复' if APPLY else '待修复'} {total} 处未绑定 e")
