# -*- coding: utf-8 -*-
"""验证修复后的外部看门狗判据（全离线，重定向到临时目录，不碰真实状态文件）。"""
import importlib.util
import os
import sys
import tempfile
import time

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
spec = importlib.util.spec_from_file_location("wd", os.path.join(ROOT, "_watchdog_2026.py"))
wd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wd)

TMP = tempfile.mkdtemp(prefix="wd_fix_")
wd.USER_DATA_DIR = TMP
wd.DONE = os.path.join(TMP, ".crawl_2026_done")
wd.PID_FILE = os.path.join(TMP, ".crawl_2026.pid")
wd.HB_FILE = os.path.join(TMP, ".crawl_2026.heartbeat")
wd.RUN_LOG = os.path.join(TMP, "_allprov_safe.log")
wd.WD_LOG = os.path.join(TMP, "_watchdog_2026.log")
print("py", sys.version.split()[0], "| TMP =", TMP)
print()

print("[1] 什么都没有（全新机器 / 上次被清理）")
print("    crawl_alive() =", wd.crawl_alive(), "| task_done() =", wd.task_done())

print("[2] 心跳新鲜（爬取进程每 30s 自写）")
with open(wd.HB_FILE, "w", encoding="utf-8") as f:
    f.write(str(int(time.time())))
print("    crawl_alive() =", wd.crawl_alive())

print("[3] 心跳陈旧（模拟进程被强杀，心跳停更 400s）")
old = time.time() - 400
os.utime(wd.HB_FILE, (old, old))
print("    crawl_alive() =", wd.crawl_alive())

print("[4] 心跳陈旧 + PID 指向「活着的进程」→ 仍判活")
with open(wd.PID_FILE, "w", encoding="utf-8") as f:
    f.write(str(os.getpid()))
print("    crawl_alive() =", wd.crawl_alive())

print("[5] PID 指向「不存在的进程」→ OpenProcess 判死")
with open(wd.PID_FILE, "w", encoding="utf-8") as f:
    f.write("999999")
print("    _pid_alive(999999) =", wd._pid_alive(999999), "| crawl_alive() =", wd.crawl_alive())

print("[6] 旧版爬取脚本兼容：无心跳无 pid，但日志 mtime 新鲜 → 判活")
os.remove(wd.PID_FILE)
os.remove(wd.HB_FILE)
with open(wd.RUN_LOG, "w", encoding="utf-8") as f:
    f.write("[LOG] 正在抓取...\n")
print("    crawl_alive() =", wd.crawl_alive())

print("[7] 日志也陈旧 → 全部判据失效 → 判死（此时才该重拉）")
os.utime(wd.RUN_LOG, (old, old))
print("    crawl_alive() =", wd.crawl_alive())

print("[8] 完成判定：陈旧日志里的历史完成标记不算数")
with open(wd.RUN_LOG, "w", encoding="utf-8") as f:
    f.write("[LOG] " + wd.DONE_MARK + "\n")
os.utime(wd.RUN_LOG, (old, old))
print("    陈旧日志标记 -> task_done() =", wd.task_done())
now = time.time()
os.utime(wd.RUN_LOG, (now, now))
print("    新鲜日志标记 -> task_done() =", wd.task_done())
with open(wd.DONE, "w", encoding="utf-8") as f:
    f.write("done")
os.utime(wd.RUN_LOG, (old, old))
print("    done 文件为主判据 -> task_done() =", wd.task_done())

print()
print("[9] 日志编码自修：UTF-16 旧日志被备份，新写入为 utf-8")
with open(wd.WD_LOG, "wb") as f:
    f.write(b"\xff\xfe" + "[WD 09:00:00] old".encode("utf-16-le"))
wd._enc_fixed = False
wd.log("编码修复自检")
raw = open(wd.WD_LOG, "rb").read()
print("    BOM =", raw[:2], "| 可 utf-8 解码:", end=" ")
print(raw.decode("utf-8", errors="replace").strip())
print("    备份存在:", os.path.exists(wd.WD_LOG + ".utf16.bak"))
