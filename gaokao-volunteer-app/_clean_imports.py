# -*- coding: utf-8 -*-
"""按 pyflakes 报告裁剪模块里未使用的 import（结构重构的规范化收尾）。

实现要点：
  - 用整文件 AST 定位 import 节点，支持括号换行的多行 from-import；
  - 只删 pyflakes 判定为 unused 的**具体名字**，star import 一律保留；
  - 若某个 import 节点的**全部**名字都无用 → 整节点删除。

用法: python _clean_imports.py <file1.py> [file2.py ...] [--apply]
不带 --apply 只预览。
"""
from __future__ import annotations

import ast
import subprocess
import sys


def unused_of(path: str):
    """返回 {lineno: set(叶子名)}（pyflakes 视角的 `imported but unused`）。"""
    out = subprocess.run([sys.executable, "-m", "pyflakes", path],
                         capture_output=True, text=True)
    res = {}
    for line in (out.stdout or "").splitlines():
        if "imported but unused" not in line:
            continue
        try:
            loc, msg = line.rsplit(": ", 1)
            lineno = int(loc.rsplit(":", 2)[1])
            name = msg.split("'")[1]
        except (ValueError, IndexError):
            continue
        res.setdefault(lineno, set()).add(name)
    return res


def clean(path: str, apply: bool) -> int:
    src = open(path, encoding="utf-8").read()
    lines = src.splitlines()
    unused = unused_of(path)
    tree = ast.parse(src)
    drop_ranges = []   # [(start, end, new_text_or_None)]
    for nd in tree.body:
        if not isinstance(nd, (ast.Import, ast.ImportFrom)):
            continue
        is_star = isinstance(nd, ast.ImportFrom) and any(a.name == "*" for a in nd.names)
        if is_star:
            continue
        bad = set()
        for lineno in range(nd.lineno, (nd.end_lineno or nd.lineno) + 1):
            bad |= unused.get(lineno, set())
        names = nd.names
        keep = [a for a in names
                if (a.name not in bad) and ((a.asname or a.name) not in bad)]
        if len(keep) == len(names):
            continue
        if not keep:
            drop_ranges.append((nd.lineno, nd.end_lineno, None))
            continue
        parts = ", ".join(a.name + (" as " + a.asname if a.asname else "") for a in keep)
        if isinstance(nd, ast.ImportFrom):
            new = "from %s%s import %s" % ("." * nd.level, nd.module or "", parts)
        else:
            new = "import " + parts
        drop_ranges.append((nd.lineno, nd.end_lineno, new))
    if not drop_ranges:
        print("%s: 无冗余 import" % path)
        return 0
    print("%s:" % path)
    for a, b, new in drop_ranges:
        print("   L%d-%d -> %s" % (a, b, "删除" if new is None else new[:70]))
    if not apply:
        return 0
    keep = []
    drop_map = {a: (b, new) for a, b, new in drop_ranges}
    i = 1
    while i <= len(lines):
        if i in drop_map:
            b, new = drop_map[i]
            if new is not None:
                keep.append(new)
            i = b + 1
            continue
        keep.append(lines[i - 1])
        i += 1
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(keep) + "\n")
    print("   已重写 %s（%d → %d 行）" % (path, len(lines), len(keep)))
    return 0


def main():
    apply = "--apply" in sys.argv
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    for p in files:
        clean(p, apply)


if __name__ == "__main__":
    sys.exit(main())
