# -*- coding: utf-8 -*-
"""只读：dump 指定模块的顶层结构（import / 常量 / 类 / 方法 + 行号）。"""
import ast
import io
import os
import sys

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"


def dump(path, out):
    src = open(path, encoding="utf-8", errors="replace").read()
    lines = src.splitlines()
    tree = ast.parse(src)
    out.write("### %s (%d 行)\n" % (os.path.basename(path), len(lines)))
    # 顶层 import 区
    imp_end = 0
    for i, nd in enumerate(tree.body):
        if isinstance(nd, (ast.Import, ast.ImportFrom)):
            imp_end = max(imp_end, nd.end_lineno or nd.lineno)
    out.write("[import 区] 1-%d\n" % imp_end)
    for nd in tree.body:
        if isinstance(nd, ast.Assign):
            for t in nd.targets:
                if isinstance(t, ast.Name):
                    out.write("[常量] L%-5d %s\n" % (nd.lineno, t.id))
        elif isinstance(nd, ast.ClassDef):
            out.write("[类]  L%-5d-%-5d %s (方法 %d)\n" % (
                nd.lineno, nd.end_lineno, nd.name,
                sum(1 for x in nd.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)))))
            for x in nd.body:
                if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    ln = (x.end_lineno or x.lineno) - x.lineno + 1
                    deco = "@" + x.decorator_list[0].id if x.decorator_list and isinstance(x.decorator_list[0], ast.Name) else ""
                    out.write("    L%-5d-%-5d %4d行 %-8s %-46s %s\n" % (
                        x.lineno, x.end_lineno, ln,
                        "static" if any(d.id == "staticmethod" for d in x.decorator_list if isinstance(d, ast.Name)) else (
                            "prop" if any(d.id == "property" for d in x.decorator_list if isinstance(d, ast.Name)) else ""),
                        x.name, deco))
        elif isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ln = (nd.end_lineno or nd.lineno) - nd.lineno + 1
            out.write("[函数] L%-5d-%-5d %4d行 %s\n" % (nd.lineno, nd.end_lineno, ln, nd.name))
    out.write("\n")


def main():
    targets = sys.argv[1:] or ["data_updater.py"]
    out = io.StringIO()
    for t in targets:
        dump(os.path.join(ROOT, "gaokao_app", t), out)
    text = out.getvalue()
    open(os.path.join(ROOT, "_outline_out.txt"), "w", encoding="utf-8").write(text)
    print(text[:6000])


if __name__ == "__main__":
    main()
