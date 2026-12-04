# -*- coding: utf-8 -*-
"""会话内 45 分钟通报计时器（v3.13.76）。

用途：本环境 automation 的 RRULE **不支持 45 分钟粒度**（MINUTELY 被拒；
DAILY 的 BYHOUR 只接受单个 0–23 整数，无法做「每小时不同分钟」的相位序列），
故用「会话内 Python 计时器链」实现精确节拍：

运行 → sleep N 分钟 → 进程结束触发 task-notification → 主代理读进度通报
→ 再拉起下一轮。之所以用 Python 而不是 shell `sleep`：实测后台 `sleep 2700`
会被宿主立即回收（返回瞬间即 completed），而 Python 长进程可稳定存活数小时
（首轮 `_wd_start.py` 实测存活 151 分钟）。

用法：python _wd_tick.py [分钟数，默认 45]
"""
import datetime
import sys
import time

minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 45
print(f'计时开始 {datetime.datetime.now().strftime("%H:%M:%S")}，'
      f'将于 {minutes} 分钟后唤醒', flush=True)
time.sleep(minutes * 60)
print(f'TICK {minutes}min @ {datetime.datetime.now().strftime("%H:%M:%S")} '
      f'（该通报进度了）', flush=True)
