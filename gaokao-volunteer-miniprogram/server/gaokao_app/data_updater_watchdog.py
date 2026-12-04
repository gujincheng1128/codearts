# -*- coding: utf-8 -*-
"""WatchdogMixin —— 长跑守护与断点

v3.13.74 结构重构：本文件由 data_updater.py（原 6043 行单文件）机械拆解而来，
承载「长跑守护线程与断点续跑」，通过 Mixin 注入 DataUpdater —— 对外 API 与调用方式完全不变。
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Dict

try:
    import orjson
except ImportError:
    orjson = None

from .config import (
    USER_DATA_DIR,
)

# 公共基建（常量 / SSL 上下文 / 模块级辅助函数）统一在 data_updater_base 定义，
# 各 Mixin 通过星号导入复用，避免同一份常量在 8 个模块里重复八遍。
from .data_updater_base import *  # noqa: F401,F403


class WatchdogMixin:
    """长跑守护线程与断点续跑

    本 Mixin 不单独实例化，由 ``data_updater.DataUpdater`` 组合继承。
    方法体内的 ``self.xxx`` 调用由 MRO 解析到任意兄弟 Mixin，功能不变。
    """

    # 日志缓冲硬上限：保留最近 N 条即可（长跑看门狗每分钟至少一条，
    # 不设上限会让进程内存与 GUI 文本框同步无界增长）。
    _WLOG_MAX = 800

    def _wlog(self, msg: str):
        """看门狗/2026 安全补全专用日志：仅进隔离缓冲，由 GUI 轮询回填文本框。

        v3.13.75 加固：缓冲加硬上限 ``_WLOG_MAX``。裁剪头部时同步递增
        ``_watchdog_log_base``（已丢弃条数），GUI 用「base + 下标」的绝对序号
        比对，因此裁剪后既不会漏行、也不会重复回填。
        """
        line = f'[{datetime.now().strftime("%H:%M:%S")}] {msg}'
        try:
            buf = self._watchdog_log_lines
            buf.append(line)
            overflow = len(buf) - self._WLOG_MAX
            if overflow > 0:
                del buf[:overflow]
                self._watchdog_log_base = getattr(self, '_watchdog_log_base', 0) + overflow
        except Exception:
            pass
        # 同时走主回调（若爬虫弹窗处于活动态）
        if self.log_callback:
            try:
                self.log_callback(line)
            except Exception:
                pass


    def _read_ckpt(self) -> set:
        try:
            if self._ckpt_path.exists():
                return {line.strip() for line in self._ckpt_path.read_text(encoding='utf-8').splitlines() if line.strip()}
        except Exception:
            pass
        return set()


    def _append_ckpt(self, name: str):
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            with self._ckpt_path.open('a', encoding='utf-8') as f:
                f.write(name + '\n')
        except Exception:
            pass


    def run_2026_national_supplement_safe(self) -> Dict[str, Any]:
        """带检查点续跑的 2026 全国录取数据补全。

        特点：
        1. 每完成一省立即落盘 USER_DATA_DIR/builtin_data.json（进程中断最多丢当前省）；
        2. 已处理省份写入检查点，重启后整段跳过（不重复调 API）；
        3. 项目根已有非空 2026 数据的省份直接预跳（避免对已覆盖省空翻数百页）；
        4. 全部省份遍历完写 .crawl_2026_done，看门狗据此退出。

        返回统计字典，与 fetch_all_provinces 兼容。
        """
        self._canceled = False
        years = [2026]
        PROV = self._fetch_all_provinces_table()
        self._wlog('=== 2026 全国安全补全（检查点续跑） ===')
        self._wlog(f'目标省份: {len(PROV)}个, 年份: {years}')

        builtin = self._load_builtin_dict()
        if builtin is None:
            return {'error': '内置数据加载失败'}

        finished = self._read_ckpt()
        if finished:
            self._wlog(f'检查点已完成省份: {len(finished)}个, 将跳过')

        total_added = 0
        total_fetched = 0
        province_results: Dict[str, int] = {}
        task_idx = 0
        # 任务数按**各省实际科类数**求和（3+3 省份只有「综合」一个科类，
        # 原实现硬编码 ×2 会让进度条虚高、永远跑不到 100%）。
        total_tasks = len(years) * sum(
            len(p.get('cats') or []) for p in PROV.values()) or 1
        processed_count = 0  # 已处理省份计数（含跳过与爬取）

        for pid, pinfo in PROV.items():
            if self._canceled:
                break
            name = pinfo['name']
            if name in finished:
                self._wlog(f'{name} 检查点已完成, 跳过')
                processed_count += 1
                continue
            # 预跳：项目根/用户数据已有非空 2026 数据
            _mt = builtin.get('major_toudang', {}).get(name, {})
            if isinstance(_mt, dict) and _mt.get('2026'):
                _cnt = sum(len(v) for v in _mt['2026'].values() if isinstance(v, list))
                if _cnt > 0:
                    self._wlog(f'{name} 已有 2026 数据({_cnt}条), 跳过')
                    self._append_ckpt(name)
                    processed_count += 1
                    continue
            task_idx, prov_added, tf = self._fetch_all_provinces_crawl(
                builtin, years, pinfo, pid, task_idx, total_tasks)
            total_added += prov_added
            total_fetched += tf
            province_results[name] = prov_added
            processed_count += 1
            # v3.13.76 修复「假完成」：检查点原先无条件写入 —— 网络抖动、接口返回
            # 非 0000、或 TLS 中断的省份同样被标记「已完成」，之后每轮重跑整段跳过，
            # 该省永久漏跑且无任何提示（实测北京/天津/山西/内蒙古/浙江 5 省即因此
            # 长期停留在「在检查点但 2026 数据为 0」）。
            # 现判据：本省**至少成功取回过一条数据**（tf > 0）或确有新增（prov_added > 0）
            # 才算跑通。两者皆 0 时不写检查点，留给下次重试——代价仅两次请求（秒级）。
            if tf > 0 or prov_added > 0:
                self._append_ckpt(name)
            else:
                self._wlog(f'{name}: 未取回任何数据（源侧无 2026 数据或请求失败），'
                           f'不写检查点，留待下次重试')
            if prov_added > 0:
                self._wlog(f'{name}: 合计+{prov_added}条 -> 落盘')
                self._safe_save_builtin(builtin)
            else:
                self._wlog(f'{name}: 无新增(已覆盖或无可补)')

        if not self._canceled and processed_count >= len(PROV):
            try:
                USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
                self._ckpt_done_path.write_text('done', encoding='utf-8')
                self._wlog('=== 2026 全国补全全部完成 ===')
            except Exception:
                pass
        elif self._canceled:
            self._wlog('=== 2026 安全补全已取消 ===')
        else:
            self._wlog('=== 2026 安全补全循环结束（待看门狗续跑） ===')

        return {
            'new_items': total_added,
            'total_fetched': total_fetched,
            'provinces': province_results,
            'canceled': self._canceled,
        }


    def start_watchdog(self, poll_sec: int = 60) -> bool:
        """启动 2026 补全看门狗：自动拉起/重拉安全补全线程，直到完成或被停止。

        Returns:
            是否成功启动（已在运行则 False）。
        """
        if self._watchdog_running:
            self._wlog('看门狗已在运行')
            return False
        self._watchdog_running = True
        # v3.13.75：显式启动即视为「继续补全」，先清掉可能残留的取消标记。
        # 否则取消过的实例重启后会立刻被循环内的取消分支判退，表现为「启动无效」。
        self._canceled = False
        self._watchdog_poll_sec = max(10, int(poll_sec))
        self._watchdog_thread = threading.Thread(target=self._watchdog_loop, daemon=True)
        self._watchdog_thread.start()
        self._wlog(f'看门狗已启动（轮询 {self._watchdog_poll_sec}s）')
        return True


    def stop_watchdog(self):
        """停止看门狗并取消正在进行的补全。"""
        self._watchdog_running = False
        self._wlog('看门狗停止中...')
        self.cancel()
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=5)
        self._wlog('看门狗已停止')


    @property
    def watchdog_running(self) -> bool:
        return self._watchdog_running


    def _watchdog_loop(self):
        """看门狗主循环：保障 2026 安全补全线程在进程存活期间持续运行。"""
        import time as _time
        while self._watchdog_running:
            try:
                # 已完成则退出循环（保留标志由 stop_watchdog 控制）
                if self._ckpt_done_path.exists():
                    self._wlog('看门狗：检测到补全完成标记，退出')
                    break
                alive = self._safe_crawl_thread is not None and self._safe_crawl_thread.is_alive()
                if not alive:
                    if self._canceled:
                        # v3.13.75 修复「取消后僵尸」：原实现在此只 sleep+continue，
                        # 结果 _watchdog_running 恒为 True、每个轮询周期刷一条「暂停拉起」，
                        # 状态标签一直显示「运行中」误导用户，且只能手动点停止才能脱身。
                        # 现改为直接退出循环（循环尾部会把 running 置 False）。
                        self._wlog('看门狗：检测到取消请求，退出（可再次启动以继续）')
                        break
                    self._wlog('看门狗：补全线程未运行，重拉...')
                    self._canceled = False
                    self._safe_crawl_thread = threading.Thread(
                        target=self.run_2026_national_supplement_safe, daemon=True)
                    self._safe_crawl_thread.start()
                else:
                    self._wlog('看门狗：补全线程运行中')
            except Exception as e:
                self._wlog(f'看门狗循环异常: {type(e).__name__}: {e}')
            _time.sleep(self._watchdog_poll_sec)
        self._watchdog_running = False
        self._wlog('看门狗线程退出')
