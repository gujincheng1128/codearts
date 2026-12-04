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

    # v3.13.100 修复 D7（停止竞态）：停止请求标志的类级默认值。
    # Mixin 不单独实例化，实例可能在未经 start/stop_watchdog 的场景下直接进入
    # 补全/看门狗循环（如离线回归测试），类级默认保证属性永远可读；
    # start/stop_watchdog 在实例上赋值覆盖即可生效。
    _stop_requested = False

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
            logger.debug("看门狗日志缓冲追加失败", exc_info=True)
        # 同时走主回调（若爬虫弹窗处于活动态）
        if self.log_callback:
            try:
                self.log_callback(line)
            except Exception:
                logger.debug("日志回调执行失败", exc_info=True)

    def _read_ckpt(self) -> set:
        try:
            if self._ckpt_path.exists():
                return {line.strip() for line in self._ckpt_path.read_text(encoding='utf-8').splitlines() if line.strip()}
        except Exception:
            logger.debug("检查点读取失败", exc_info=True)
        return set()

    def _append_ckpt(self, name: str):
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            with self._ckpt_path.open('a', encoding='utf-8') as f:
                f.write(name + '\n')
        except Exception:
            logger.warning("检查点写入失败", exc_info=True)

    def run_2026_national_supplement_safe(self) -> Dict[str, Any]:
        """带检查点续跑的 2026 全国录取数据补全。

        特点：
        1. 每完成一省立即落盘 USER_DATA_DIR/builtin_data.json（进程中断最多丢当前省）；
        2. 已处理省份写入检查点，重启后整段跳过（不重复调 API）；
        3. 项目根已有非空 2026 数据的省份直接预跳（避免对已覆盖省空翻数百页）；
        4. 全部省份遍历完写 .crawl_2026_done，看门狗据此退出。

        返回统计字典，与 fetch_all_provinces 兼容。
        """
        # v3.13.100 修复 D7（停止竞态）：原实现无条件清取消标志 —— stop_watchdog
        # 刚 cancel() 完，若此处被看门狗重拉的新线程执行，会把取消标志抹掉，
        # 后台继续爬取，「已停止」名不副实。现仅当未处于停止请求状态才清，
        # 停止期间新线程会立刻被循环内的取消分支判退。
        if not self._stop_requested:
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
            # 预跳：已有非空 2026 数据（toudang_groups 或 major_toudang）→ 跳过
            _tg = builtin.get('toudang_groups', {}).get(name, {})
            _mt = builtin.get('major_toudang', {}).get(name, {})
            _has_tg_2026 = isinstance(_tg, dict) and isinstance(_tg.get('2026'), dict) and any(
                isinstance(v, list) and v for v in _tg['2026'].values())
            _has_mt_2026 = isinstance(_mt, dict) and isinstance(_mt.get('2026'), dict) and any(
                isinstance(v, list) and v for v in _mt['2026'].values())
            if _has_tg_2026 or _has_mt_2026:
                _cnt = sum(len(v) for v in _tg['2026'].values() if isinstance(v, list)) if _has_tg_2026 else 0
                self._wlog(f'{name} 已有 2026 数据(投档组{_cnt}条), 跳过')
                self._append_ckpt(name)
                processed_count += 1
                continue
            task_idx, prov_added, tf = self._fetch_all_provinces_crawl(
                builtin, years, pinfo, pid, task_idx, total_tasks)
            total_added += prov_added
            total_fetched += tf
            province_results[name] = prov_added
            # 从 major_toudang 重建该省的 toudang_groups（院校投档组）
            # 条件：该省 major_toudang 有 2026 数据，且 toudang_groups 该省 2026 为空
            mt_prov = builtin.get('major_toudang', {}).get(name, {})
            tg_prov = builtin.get('toudang_groups', {}).get(name, {})
            has_mt_2026 = isinstance(mt_prov, dict) and isinstance(mt_prov.get('2026'), dict) and any(
                isinstance(v, list) and v for v in mt_prov['2026'].values())
            has_tg_2026 = isinstance(tg_prov, dict) and isinstance(tg_prov.get('2026'), dict) and any(
                isinstance(v, list) and v for v in tg_prov['2026'].values())
            need_rebuild = has_mt_2026 and not has_tg_2026
            
            tg_rebuilt = 0
            if need_rebuild:
                tg_rebuilt = self._rebuild_toudang_groups_from_mt(
                    mt_prov,
                    builtin.setdefault('toudang_groups', {}).setdefault(name, {}),
                    {})
                if tg_rebuilt > 0:
                    self._wlog(f'{name}: 投档组重建 +{tg_rebuilt} 条')
                    self._safe_save_builtin(builtin)  # 重建后立即落盘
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
            elif tg_rebuilt > 0:
                self._wlog(f'{name}: 重建投档组 +{tg_rebuilt}条 -> 落盘')
            else:
                self._wlog(f'{name}: 无新增(已覆盖或无可补)')

        if not self._canceled and processed_count >= len(PROV):
            try:
                USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
                self._ckpt_done_path.write_text('done', encoding='utf-8')
                self._wlog('=== 2026 全国补全全部完成 ===')
            except Exception:
                logger.warning("完成标记文件写入失败", exc_info=True)
            # 旧代码在此处误记「已取消」，与上面的「全部完成」自相矛盾，
            # 用户看到会以为任务被中断。完成分支不应有取消结束语。
        else:
            self._wlog('=== 2026 安全补全循环结束（待看门狗续跑） ===')

        return {
            'new_items': total_added,
            'total_fetched': total_fetched,
            'provinces': province_results,
            'canceled': self._canceled,
        }

    def _safe_crawl_wrapper(self):
        """2026 安全补全线程的异常兜底包装（v3.13.100 修复 D8）。

        线程内任何未捕获异常都在此捕获并记录日志，避免线程静默死亡后
        被看门狗按轮询周期无限重拉、日志刷屏且永不收敛。
        """
        try:
            self.run_2026_national_supplement_safe()
        except Exception as e:
            self._wlog(f'2026 安全补全线程异常退出: {type(e).__name__}: {e}')
            logger.error("2026 安全补全线程未捕获异常", exc_info=True)

    def start_watchdog(self, poll_sec: int = 60) -> bool:
        """启动 2026 补全看门狗：自动拉起/重拉安全补全线程，直到完成或被停止。

        Returns:
            是否成功启动（已在运行则 False）。
        """
        if self._watchdog_running:
            self._wlog('看门狗已在运行')
            return False
        self._watchdog_running = True
        # v3.13.100 修复 D7（停止竞态）：新一轮启动先清除上一次停止留下的
        # 请求标志，否则看门狗循环会因 stop_requested 一直拒绝重拉补全线程。
        self._stop_requested = False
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
        # v3.13.100 修复 D7（停止竞态）：进入停止流程第一时间置位请求标志，
        # 必须先于 cancel() —— 看门狗重拉分支与新补全线程开头都以它为闸门，
        # 否则 cancel() 与线程启动交错时取消标志会被无条件清掉，后台继续爬取。
        self._stop_requested = True
        self._watchdog_running = False
        self._wlog('看门狗停止中...')
        self.cancel()
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=5)
        # v3.13.100 修复 D7：兜底回收补全线程 —— 即使它刚被重拉启动、还没读到
        # 取消标志，也在这里等它退出；超时仅记日志提示仍在收尾，不强杀。
        if self._safe_crawl_thread and self._safe_crawl_thread.is_alive():
            self._safe_crawl_thread.join(timeout=5)
            if self._safe_crawl_thread.is_alive():
                self._wlog('看门狗：补全线程仍在收尾，等待其自然退出')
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
                    # v3.13.100 修复 D7（停止竞态）：停止请求期间不重拉补全线程，
                    # 否则 stop_watchdog 刚 cancel() 完，这里又拉起新线程并清掉
                    # 取消标志，后台继续爬取，「已停止」名不副实。
                    if self._stop_requested:
                        self._wlog('看门狗：检测到停止请求，退出（不再重拉）')
                        break
                    if self._canceled:
                        # v3.13.75 修复「取消后僵尸」：原实现在此只 sleep+continue，
                        # 结果 _watchdog_running 恒为 True、每个轮询周期刷一条「暂停拉起」，
                        # 状态标签一直显示「运行中」误导用户，且只能手动点停止才能脱身。
                        # 现改为直接退出循环（循环尾部会把 running 置 False）。
                        self._wlog('看门狗：检测到取消请求，退出（可再次启动以继续）')
                        break
                    self._wlog('看门狗：补全线程未运行，重拉...')
                    # v3.13.100 修复 D7：仅当未处于停止请求状态才清取消标志。
                    if not self._stop_requested:
                        self._canceled = False
                    # v3.13.100 修复 D8（重拉线程无异常包装）：线程目标改为异常兜底
                    # 包装方法 —— 原实现直接挂业务方法，任何未捕获异常都会让线程
                    # 静默死亡，看门狗 60s 后无限重拉、每轮刷一次异常日志永不收敛。
                    self._safe_crawl_thread = threading.Thread(
                        target=self._safe_crawl_wrapper, daemon=True)
                    self._safe_crawl_thread.start()
                else:
                    self._wlog('看门狗：补全线程运行中')
            except Exception as e:
                self._wlog(f'看门狗循环异常: {type(e).__name__}: {e}')
            _time.sleep(self._watchdog_poll_sec)
        self._watchdog_running = False
        self._wlog('看门狗线程退出')
