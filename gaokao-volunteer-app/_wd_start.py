# -*- coding: utf-8 -*-
"""启动内嵌看门狗做 2026 全国联网补全（v3.13.76）。

用途：等价于 GUI「数据管理 → 自动化机制 → 启动看门狗」，但可无人值守运行：
  * 把 DataUpdater._wlog / _log 的日志同时落盘 UTF-8 文件（进程内缓冲只留 800 条，
    不落盘就无法事后溯源）；
  * 主线程保活并每分钟打印一次进度（检查点省份数 + 补全线程存活态）；
  * 检测到 .crawl_2026_done 或看门狗非正常退出即收尾，打印各省新增统计。

注意：补全结果写入 USER_DATA_DIR/builtin_data.json（= .gaokao-volunteer/），
**不会**自动覆盖项目根的主数据 builtin_data.json —— 根主数据的合并须单独执行，
以便做「改前基线 / 变化量守恒」校验。
"""
import datetime
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import orjson  # noqa: E402

from gaokao_app.config import USER_DATA_DIR, DATA_FILE  # noqa: E402
from gaokao_app.data_updater import DataUpdater  # noqa: E402

LOG_PATH = os.path.join(ROOT, '_wd_run_2026.log')


def w(msg: str):
    """带时间戳落盘 + 回显。"""
    line = f'[{datetime.datetime.now().strftime("%H:%M:%S")}] {msg}'
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass
    print(line, flush=True)


def count_2026(path):
    """统计某 builtin_data.json 的 2026 覆盖：{省: {科类: 条数}}。"""
    if not os.path.exists(path):
        return None, 0
    try:
        with open(path, 'rb') as f:
            d = orjson.loads(f.read())
    except Exception as e:
        w(f'统计失败 {path}: {type(e).__name__}: {e}')
        return None, 0
    mt = d.get('major_toudang', {})
    out, total = {}, 0
    for prov, years in sorted(mt.items()):
        y = years.get('2026') if isinstance(years, dict) else None
        if not isinstance(y, dict):
            continue
        per = {c: len(v) for c, v in y.items() if isinstance(v, list) and v}
        if per:
            out[prov] = per
            total += sum(per.values())
    return out, total


def main():
    w('=' * 62)
    w('内嵌看门狗启动（2026 全国联网补全）')
    w(f'主数据源 (读) : {DATA_FILE}')
    w(f'补全落点 (写) : {os.path.join(str(USER_DATA_DIR), "builtin_data.json")}')
    w(f'检查点        : {os.path.join(str(USER_DATA_DIR), ".crawl_2026_ckpt.txt")}')
    w(f'完成标记      : {os.path.join(str(USER_DATA_DIR), ".crawl_2026_done")}')

    up = DataUpdater(log_callback=lambda m: w(f'  << {m}'))

    before, before_total = count_2026(str(DATA_FILE))
    w(f'补全前主数据 2026 覆盖: {len(before or {})} 省 / {before_total} 条')
    w(f'  明细: {json.dumps(before, ensure_ascii=False)}')

    if up._ckpt_done_path.exists():
        w('⚠️ 完成标记已存在 —— 看门狗会立即退出。如需重跑，请先删除该文件。')
        return 2

    ck = up._read_ckpt()
    w(f'检查点已完成 {len(ck)} 省: {sorted(ck)}')

    if not up.start_watchdog(poll_sec=60):
        w('看门狗启动失败（可能已在运行）')
        return 3
    w('看门狗已拉起，进入保活监控（每 60s 一行进度）')

    started = time.time()
    last_ck = None
    stall = 0
    while True:
        time.sleep(60)
        alive = up._safe_crawl_thread is not None and up._safe_crawl_thread.is_alive()
        cur = up._read_ckpt()
        elapsed = int(time.time() - started)
        w(f'进度 +{elapsed // 60}m：检查点 {len(cur)} 省 | 补全线程存活={alive} '
          f'| 看门狗运行中={up.watchdog_running}')

        if up._ckpt_done_path.exists():
            w('检测到完成标记 .crawl_2026_done，补全结束')
            break
        if not up.watchdog_running:
            w('⚠️ 看门狗已自行退出（非完成）——多为轮询循环异常，见上方日志')
            break
        if cur == last_ck:
            stall += 1
            if stall >= 30 and not alive:
                w('⚠️ 检查点 30 分钟无变化且补全线程已死，放弃监控')
                break
        else:
            stall = 0
        last_ck = cur

    up.stop_watchdog()
    w('-' * 62)
    after, after_total = count_2026(os.path.join(str(USER_DATA_DIR), 'builtin_data.json'))
    w(f'补全落点产物 2026 覆盖: {len(after or {})} 省 / {after_total} 条')
    if after:
        for prov, per in sorted(after.items()):
            w(f'   {prov}: {per}')
    w(f'主数据(未变) 2026 覆盖: {len(before or {})} 省 / {before_total} 条')
    w('下一步：合并补全落点 → 根主数据（需单独执行守恒校验）')
    w('=' * 62)
    return 0


if __name__ == '__main__':
    sys.exit(main())
