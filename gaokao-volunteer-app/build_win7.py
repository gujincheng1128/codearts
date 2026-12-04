# -*- coding: utf-8 -*-
"""Win7 兼容打包脚本 —— 确保在 Python 3.8.10 下执行 PyInstaller。

非 3.8 环境：委派给 D:/ruanjian/python38/python.exe 重新执行本脚本。
3.8 缺失：硬失败（return 1），绝不出包。
"""
import os
import subprocess
import sys

PY38 = r"G:\ruanjian\python-3.13\python3.8\python.exe"


def _ensure_py38():
    """如果当前不是 Python 3.8，委派给 PY38 重新执行；PY38 不存在则硬失败。"""
    if sys.version_info[:2] == (3, 8):
        return None
    if not os.path.isfile(PY38):
        print(f"[硬失败] 需要 Python 3.8 来打包 Win7 兼容 EXE，但 {PY38} 不存在。", file=sys.stderr)
        return 1
    print(f"[委派] 当前 Python {sys.version_info[:2]}，切换到 {PY38} 重新执行打包。")
    ret = subprocess.call([PY38, os.path.abspath(__file__)] + sys.argv[1:])
    return ret


def main():
    guard = _ensure_py38()
    if guard is not None:
        if guard == 1:
            print("解释器仍非 Python 3.8，拒绝出包。", file=sys.stderr)
        return guard

    subprocess.call([
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "gaokao_app.spec"),
    ])


if __name__ == "__main__":
    sys.exit(main() or 0)