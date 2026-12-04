# -*- coding: utf-8 -*-
"""pytest 驱动（本环境 bash PATH shim 失效，无法 cd）。用法: python _pt.py <pytest参数...>"""
import os
import sys

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
os.chdir(ROOT)
sys.path.insert(0, ROOT)
import pytest  # noqa: E402

if __name__ == "__main__":
    sys.exit(pytest.main(sys.argv[1:]))
