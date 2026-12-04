# -*- coding: utf-8 -*-
"""
爬虫 worker 健康检查 + 强制重启清理脚本（供监控自动化调用）。
判定信号改为「高频心跳文件」crawl/heartbeat.txt（爬虫每处理一所即写入），
而非稀疏落盘的快照 mtime —— 避免把「刚启动/慢速但仍健康」的进程误杀。

逻辑：
  - 用 ctypes 检测 PID 文件指向的进程是否存活
  - 读心跳文件 mtime 计算 staleness（分钟），心跳真实反映进程在干活
  - 仅当「进程已死」或「进程存活但心跳 staleness > 阈值（卡死）」时，
    才 TerminateProcess 杀掉旧进程并删除 PID 文件，输出 ACTION=cleaned
  - 健康进程（存活且心跳新鲜）：绝不杀、绝不删 PID，输出 ACTION=none
监控随后无条件启动新 worker，单实例锁保证健康时不产生双 worker。
"""
import ctypes, os, time, sys

PID_FILE = "crawl/crawl_web2026.pid"
HEARTBEAT = "crawl/heartbeat.txt"
STALENESS_LIMIT = 20  # 分钟：心跳超过此时长未更新视为卡死


def proc_alive(pid):
    h = ctypes.windll.kernel32.OpenProcess(0x0400, False, pid)  # PROCESS_QUERY_INFORMATION
    alive = bool(h)
    if h:
        ctypes.windll.kernel32.CloseHandle(h)
    return alive


def main():
    # 1. 心跳 staleness（高频、真实反映进程在干活）
    staleness_min = 999.0
    hb_exists = os.path.exists(HEARTBEAT)
    if hb_exists:
        staleness_min = (time.time() - os.path.getmtime(HEARTBEAT)) / 60.0

    # 2. 进程存活
    pid = None
    alive = False
    if os.path.exists(PID_FILE):
        try:
            pid = int(open(PID_FILE).read().strip())
        except Exception:
            pid = None
        if pid:
            alive = proc_alive(pid)

    print(f"[check] hb_exists={hb_exists} staleness_min={staleness_min:.1f} pid={pid} alive={alive}")

    # 3. 判定：进程死 -> 清；进程活但心跳陈旧(卡死) -> 清；其余 -> 不动
    if not alive:
        need_clean = True
        reason = "dead"
    elif hb_exists and staleness_min > STALENESS_LIMIT:
        need_clean = True
        reason = f"stalled({staleness_min:.1f}min)"
    else:
        need_clean = False
        reason = None

    if not need_clean:
        print(f"[ACTION=none] worker healthy (staleness={staleness_min:.1f}min <= {STALENESS_LIMIT}min)")
        return

    # 4. 清理：杀进程 + 删 PID
    if pid and alive:
        h = ctypes.windll.kernel32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
        if h:
            ctypes.windll.kernel32.TerminateProcess(h, 1)
            ctypes.windll.kernel32.CloseHandle(h)
            print(f"[kill] terminated stale/blocked PID={pid} ({reason})")
    if os.path.exists(PID_FILE):
        try:
            os.remove(PID_FILE)
            print("[clean] removed stale pid file")
        except Exception as e:
            print(f"[clean] remove pid failed: {e}")
    print(f"[ACTION=cleaned] reason={reason}")


if __name__ == "__main__":
    main()
