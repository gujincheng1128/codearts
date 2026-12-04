# -*- coding: utf-8 -*-
"""看门狗：监控 2026 全国爬取，进程死亡且未完成任务时自动重拉（爬取本身带检查点续跑）。
轮询间隔 60s；日志追加到 _watchdog_2026.log。
"""
import io, sys, os, time, subprocess, signal
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

ROOT = r"D:\CodeArts\gz\gaokao-volunteer-app"
SAFE = os.path.join(ROOT, "_run_allprov_2026_safe.py")
LOG = os.path.join(ROOT, "_allprov_safe.log")
PY = r"D:\ruanjian\python38\python.exe"
CKPT = os.path.join(ROOT, ".gaokao-volunteer", "crawl_2026_ckpt.txt")

DONE_MARK = "=== 全国爬取循环结束 ==="

def log(m):
    print(f"[WD {time.strftime('%H:%M:%S')}] {m}", flush=True)

def proc_alive():
    """判断爬取子进程是否存活（排除看门狗自身）。"""
    me = os.getpid()
    try:
        out = subprocess.run(["wmic", "process", "where", "name='python.exe'",
                              "get", "ProcessId,CommandLine", "/format:csv"],
                             capture_output=True, text=True, timeout=15).stdout
        for line in out.splitlines():
            if "_run_allprov_2026_safe.py" in line and str(me) not in line:
                return True
        return False
    except Exception:
        # 回退：仅看是否存在非自身的 python
        try:
            pids = [int(p) for p in subprocess.run(["tasklist", "/FI", "IMAGENAME eq python.exe", "/NH", "/FO", "CSV"],
                                                   capture_output=True, text=True, timeout=15).stdout.split() if p.isdigit()]
            return any(p != me for p in pids)
        except Exception:
            return False

def task_done():
    try:
        with open(LOG, "r", encoding="utf-8", errors="replace") as f:
            tail = f.read()[-4000:]
        return DONE_MARK in tail
    except Exception:
        return False

def relaunch():
    log("重拉爬取进程...")
    # 后台启动，日志追加
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    with open(LOG, "a", encoding="utf-8") as lf:
        subprocess.Popen([PY, SAFE], cwd=ROOT, stdout=lf, stderr=subprocess.STDOUT,
                         startupinfo=si, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    log("已重拉")

def main():
    log("看门狗启动")
    launched = False
    while True:
        try:
            if task_done():
                log("任务已完成，看门狗退出")
                break
            if not proc_alive():
                if launched and not task_done():
                    relaunch()
                else:
                    # 首次：启动一次
                    relaunch()
                    launched = True
            else:
                if not launched:
                    launched = True
        except Exception as e:
            log(f"watchdog 异常: {e}")
        time.sleep(60)

if __name__ == "__main__":
    main()
