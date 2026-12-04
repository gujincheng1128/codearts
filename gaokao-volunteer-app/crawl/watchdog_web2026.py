# -*- coding: utf-8 -*-
"""看门狗：监控 crawl_web2026 进程，死后/卡死自动续跑，直到爬完 2952 所。
监控逻辑：每 60s 检查 PID 存活 + 心跳 staleness；进程死亡立即重启，心跳超 20min 且过冷却期则判定卡死重启。
单实例锁由 worker 自身保证，watchdog 重启前会清掉旧 PID 文件。
日志写入 crawl/watchdog_web2026.log。
"""
import os, time, ctypes, subprocess, json

BASE = r"G:\CodeArts\gz\gaokao-volunteer-app"
CRAWL = os.path.join(BASE, "crawl")
PY = r"G:\ruanjian\python-3.13\python3.8\python.exe"
WORKER = os.path.join(CRAWL, "crawl_web2026.py")
PID_FILE = os.path.join(CRAWL, "crawl_web2026.pid")
HB = os.path.join(CRAWL, "heartbeat.txt")
STATE = os.path.join(CRAWL, "crawl_state_web2026.json")
LOG = os.path.join(CRAWL, "watchdog_web2026.log")

TARGET = 2952
STALE_MIN = 20      # 心跳超过此分钟数视为卡死
CHECK_SEC = 60      # 健康时检查间隔
COOLDOWN = 100      # 重启后冷却秒数（避免重复拉起）
MAX_RESTARTS = 30


def log(msg):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def pid_alive(pid):
    try:
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x0400, False, pid)
        if h:
            k.CloseHandle(h)
            return True
    except Exception:
        pass
    return False


def curr_pid():
    if os.path.exists(PID_FILE):
        try:
            return int(open(PID_FILE).read().strip())
        except Exception:
            return None
    return None


def hb_age_min():
    if os.path.exists(HB):
        return (time.time() - os.path.getmtime(HB)) / 60
    return 9999


def processed():
    if os.path.exists(STATE):
        try:
            return len(json.load(open(STATE, encoding="utf-8")))
        except Exception:
            return 0
    return 0


def launch():
    try:
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
    except Exception as e:
        log(f"清PID失败: {e}")
    try:
        subprocess.Popen([PY, WORKER], cwd=CRAWL, creationflags=0x08000000)
        return True
    except Exception as e:
        log(f"启动失败: {e}")
        return False


def main():
    log("=== watchdog 启动 (target=%d) ===" % TARGET)
    restarts = 0
    last_restart = 0
    while True:
        p = processed()
        if p >= TARGET:
            log(f"已完成 {p}>={TARGET}，watchdog 退出")
            break
        pid = curr_pid()
        alive = pid_alive(pid) if pid else False
        age = hb_age_min()
        now = time.time()
        dead = (not alive)
        stale = (age > STALE_MIN) and (now - last_restart > COOLDOWN)
        if dead or stale:
            reason = "进程死亡" if dead else f"心跳卡死({age:.0f}min)"
            log(f"[{reason}] pid={pid} alive={alive} hb_age={age:.1f}min processed={p}/{TARGET} -> 重启")
            if launch():
                restarts += 1
                last_restart = now
                log(f"worker 已拉起 (第{restarts}次)")
            if restarts >= MAX_RESTARTS:
                log("重启次数超限，watchdog 退出并告警")
                break
            time.sleep(COOLDOWN)
        else:
            log(f"健康 pid={pid} hb_age={age:.1f}min processed={p}/{TARGET} ({p/TARGET*100:.1f}%)")
            time.sleep(CHECK_SEC)
    log("=== watchdog 结束 ===")


if __name__ == "__main__":
    main()
