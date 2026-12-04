# -*- coding: utf-8 -*-
"""2026 全国录取数据补全 —— 外部看门狗守护脚本。

监控爬虫进程存活状态，当爬虫意外退出时自动重新拉起。
存活判据：心跳 / PID / 日志 mtime 三选一，不依赖 wmic / tasklist。

用法：python _watchdog_2026.py
"""
import os
import time

HB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".crawl_2026.heartbeat")
PID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".crawl_2026.pid")
DONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".crawl_2026_done")
RUN_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_allprov_safe.log")
WD_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_watchdog_2026.log")

HB_TIMEOUT = 120
LOG_FRESH = 180
DONE_MARK = "=== ALL PROVINCES DONE ==="


def _pid_alive(pid: int) -> bool:
    """判断 PID 是否存活（不使用 wmic / tasklist）。"""
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def crawl_alive() -> bool:
    """判断爬虫是否存活：心跳 / PID / 日志 mtime 三选一。"""
    now = time.time()

    if os.path.isfile(HB_FILE):
        try:
            mtime = os.path.getmtime(HB_FILE)
            if now - mtime < HB_TIMEOUT:
                return True
        except OSError:
            pass

    if os.path.isfile(PID_FILE):
        try:
            with open(PID_FILE, "r", encoding="utf-8") as f:
                pid_str = f.read().strip()
            if pid_str.isdigit():
                if _pid_alive(int(pid_str)):
                    return True
        except (OSError, ValueError):
            pass

    if os.path.isfile(RUN_LOG):
        try:
            mtime = os.path.getmtime(RUN_LOG)
            if now - mtime < LOG_FRESH:
                return True
        except OSError:
            pass

    return False


def task_done() -> bool:
    """判断任务是否完成：只认 done 标记文件，不认日志中的陈旧完成标记。"""
    return os.path.isfile(DONE)


def _wlog(msg: str):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)
    try:
        with open(WD_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def main():
    _wlog("看门狗启动")
    while True:
        if task_done():
            _wlog("检测到完成标记，看门狗退出")
            break
        if not crawl_alive():
            _wlog("爬虫未存活，重新拉起")
            try:
                import subprocess
                subprocess.Popen(
                    ["python", os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")],
                    creationflags=0x00000008,
                )
            except Exception as e:
                _wlog(f"拉起失败: {e}")
        time.sleep(60)


if __name__ == "__main__":
    main()