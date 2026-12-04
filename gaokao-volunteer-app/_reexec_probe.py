# -*- coding: utf-8 -*-
"""最小重入探针：验证 os.execv 切到 Python 3.8 后子进程是否正常续跑并落盘。"""
import os
import sys

PY38 = r"D:/ruanjian/python38/python.exe"

print("[probe] A pid=%d ver=%s" % (os.getpid(), sys.version.split()[0]), flush=True)
if sys.version_info[:2] != (3, 8):
    print("[probe] re-exec -> %s" % PY38, flush=True)
    sys.stdout.flush()
    os.execv(PY38, [PY38, os.path.abspath(__file__)])
    print("[probe] UNREACHABLE", flush=True)
else:
    print("[probe] B pid=%d ver=%s  <- 重入成功" % (os.getpid(), sys.version.split()[0]), flush=True)
