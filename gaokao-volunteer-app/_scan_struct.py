# -*- coding: utf-8 -*-
"""只读扫描：统计 gaokao_app 各模块行数 / 复杂度热点 / 裸露 except / 潜在健壮性风险点。"""
import ast, io, os, re, sys

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
PKG = os.path.join(ROOT, "gaokao_app")


def scan_file(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    lines = src.splitlines()
    n = len(lines)
    tree = None
    err = None
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        err = "SyntaxError: %s" % e
    info = {
        "file": os.path.basename(path),
        "lines": n,
        "ast": err or "ok",
        "funcs": 0,
        "classes": 0,
        "maxcc": 0,
        "maxcc_name": "",
        "bare_except": 0,
        "except_all": 0,  # except Exception as e: pass (静默)
        "todo": 0,
        "longest_func": 0,
    }
    if tree is None:
        return info
    silents = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                info["bare_except"] += 1
            # 静默 except: pass / continue
            body = [b for b in node.body if not isinstance(b, ast.Pass)]
            if not body:
                silents += 1
    info["except_all"] = silents
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            info["classes"] += 1
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["funcs"] += 1
    # 函数长度 + 圈复杂度近似（分支数）
    parents = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    def walk_funcs(nodes, prefix=""):
        for nd in nodes:
            if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
                ln = (nd.end_lineno or nd.lineno) - nd.lineno + 1
                info["longest_func"] = max(info["longest_func"], ln)
                cc = 1
                for sub in ast.walk(nd):
                    if isinstance(sub, (ast.If, ast.For, ast.AsyncFor, ast.While,
                                        ast.ExceptHandler, ast.With, ast.Assert,
                                        ast.BoolOp)):
                        cc += 1
                if cc > info["maxcc"]:
                    info["maxcc"] = cc
                    info["maxcc_name"] = prefix + nd.name + " (L%d, %d行)" % (nd.lineno, ln)
            walk_funcs(nd.body if hasattr(nd, "body") else [], prefix)
    walk_funcs(tree.body)
    for cls in parents:
        walk_funcs(cls.body, cls.name + ".")
    info["todo"] = len(re.findall(r"TODO|FIXME|XXX", src))
    return info


def main():
    out = io.StringIO()
    rows = []
    for fn in sorted(os.listdir(PKG)):
        if not fn.endswith(".py"):
            continue
        rows.append(scan_file(os.path.join(PKG, fn)))
    rows.sort(key=lambda r: -r["lines"])
    out.write("=== gaokao_app 模块规模 ===\n")
    out.write("%-24s %7s %6s %6s %6s %7s %s\n" % ("文件", "行数", "类", "函数", "裸exc", "静默exc", "AST"))
    for r in rows:
        out.write("%-24s %7d %6d %6d %6d %7d %s\n" % (
            r["file"], r["lines"], r["classes"], r["funcs"],
            r["bare_except"], r["except_all"], r["ast"]))
    total = sum(r["lines"] for r in rows)
    out.write("合计行数: %d\n\n" % total)

    out.write("=== 复杂度热点 (Top 15 by 近似圈复杂度) ===\n")
    allfn = []
    for r in rows:
        pass
    # 重扫一遍收集所有函数
    def collect(path):
        src = open(path, encoding="utf-8", errors="replace").read()
        tree = ast.parse(src)
        res = []
        def walk(nodes, prefix=""):
            for nd in nodes:
                if isinstance(nd, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    ln = (nd.end_lineno or nd.lineno) - nd.lineno + 1
                    cc = 1
                    for sub in ast.walk(nd):
                        if isinstance(sub, (ast.If, ast.For, ast.AsyncFor, ast.While,
                                            ast.ExceptHandler, ast.With, ast.Assert, ast.BoolOp)):
                            cc += 1
                    res.append((cc, ln, prefix + nd.name, path))
                    walk(nd.body, prefix + nd.name + ".")
                elif isinstance(nd, ast.ClassDef):
                    walk(nd.body, nd.name + ".")
                elif hasattr(nd, "body"):
                    walk(nd.body, prefix)
                for f in ("orelse", "finalbody"):
                    b = getattr(nd, f, None)
                    if b:
                        walk(b, prefix)
        walk(tree.body)
        return res
    for r in rows:
        allfn.extend(collect(os.path.join(PKG, r["file"])))
    allfn.sort(key=lambda x: -x[0])
    for cc, ln, name, path in allfn[:15]:
        out.write("CC=%-4d %-4d行  %-50s %s\n" % (cc, ln, name, os.path.basename(path)))
    out.write("\n=== 超长函数 (>150行) ===\n")
    for cc, ln, name, path in sorted(allfn, key=lambda x: -x[1])[:15]:
        if ln > 120:
            out.write("%-5d行 CC=%-4d %-50s %s\n" % (ln, cc, name, os.path.basename(path)))
    open(os.path.join(ROOT, "_scan_out.txt"), "w", encoding="utf-8").write(out.getvalue())
    print(out.getvalue()[:3000])


if __name__ == "__main__":
    main()
