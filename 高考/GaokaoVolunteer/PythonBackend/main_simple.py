# -*- coding: utf-8 -*-
"""
高考志愿填报系统 - Python 后端（简化测试版）
"""

import os
import sys

def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

BASE_DIR = get_base_dir()
print(f"Base directory: {BASE_DIR}")

if __name__ == '__main__':
    print("Hello from simplified version!")
    print("Server would start here...")