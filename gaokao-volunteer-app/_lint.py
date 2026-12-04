# -*- coding: utf-8 -*-
"""对 gaokao_app 全包跑 pyflakes，过滤 star-import 噪声，只报真问题。

用法: python _lint.py [子目录或文件，默认整个 gaokao_app]
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
NOISE = ("may be undefined, or defined from star imports",
         "unable to detect undefined names")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "gaokao_app")
    files = []
    if os.path.isfile(target):
        files = [target]
    else:
        for dp, dns, fns in os.walk(target):
            dns[:] = [d for d in dns if d not in ("__pycache__",)]
            files.extend(os.path.join(dp, f) for f in fns if f.endswith(".py"))
    out = subprocess.run([sys.executable, "-m", "pyflakes"] + sorted(files),
                         capture_output=True, text=True)
    real, noise_n = [], 0
    for line in (out.stdout or "").splitlines():
        if any(n in line for n in NOISE):
            noise_n += 1
            continue
        real.append(line)
    print("检查文件 %d 个；真问题 %d 条，star-import 噪声 %d 条" % (
        len(files), len(real), noise_n))
    for line in real:
        print(" ", line)


if __name__ == "__main__":
    main()
