"""tkinter GUI: configure, start, watch progress and stop a run; plus a
proxy-pool panel for fast import and per-level export.

The asyncio pipeline and pool operations run in worker threads; the GUI
thread polls a RunState snapshot and log/result queues, so tkinter never
touches asyncio or SQLite directly.
"""

from __future__ import annotations

import asyncio
import logging
import os
import queue
import threading
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Optional

from . import persist
from .anonymity import Anonymity
from .config import load_config
from .pool import ProxyPool
from .proxy import ProxyType
from .state import RunState

STAGE_LABELS = {
    RunState.IDLE: "待机",
    RunState.SCRAPING: "抓取来源中…",
    RunState.CHECKING: "验证代理中…",
    RunState.SAVING: "保存结果中…",
    RunState.DONE: "完成",
    RunState.ERROR: "出错",
}

LEVEL_CHOICES = [
    ("全部可用", None),
    (Anonymity.ELITE.label, Anonymity.ELITE),
    (Anonymity.ANONYMOUS.label, Anonymity.ANONYMOUS),
    (Anonymity.TRANSPARENT.label, Anonymity.TRANSPARENT),
]

PROTOCOL_CHOICES = ["http", "socks4", "socks5"]

# Where the quick import dialog opens, when that folder exists.
QUICK_IMPORT_DIR = r"F:\CG\DSH-ProxyUnifiedProject"


class _QueueHandler(logging.Handler):
    """A logging handler that feeds a thread-safe queue for the GUI."""

    def __init__(self, log_queue: "queue.Queue") -> None:
        super().__init__(logging.INFO)
        self.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
        )
        self._queue = log_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._queue.put_nowait(self.format(record))
        except Exception:  # never raise from the logging thread
            pass


class App:
    POLL_MS = 150

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Proxy Scraper Checker")
        root.geometry("860x640")
        root.minsize(700, 520)

        self.state = RunState()
        self.log_queue: "queue.Queue" = queue.Queue()
        self.pool_queue: "queue.Queue" = queue.Queue()
        # The tail of the log, kept so a restart can show the last session.
        self.log_lines: deque = deque(maxlen=300)
        self._last_stage: Optional[str] = None
        self._last_run_snapshot: Optional[dict] = None
        self._restored_banner = False  # idle stage keeps the restored summary
        self.log_handler: Optional[_QueueHandler] = None
        self.worker: Optional[threading.Thread] = None
        self.pool_worker: Optional[threading.Thread] = None
        self.pool_busy_kind = ""  # importing / exporting / clearing
        self.pool_inserted = 0  # written by the pool worker, read by _poll
        self.worker_loop: Optional[asyncio.AbstractEventLoop] = None
        self.cancel_event: Optional[asyncio.Event] = None
        self.output_dir = ""

        self._build_widgets()
        self._restore_session()
        self._poll()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------- widgets

    def _build_widgets(self) -> None:
        top = ttk.LabelFrame(self.root, text="抓取与验证", padding=8)
        top.pack(fill="x", padx=8, pady=(8, 4))

        row = ttk.Frame(top)
        row.pack(fill="x")
        ttk.Label(row, text="配置文件：").pack(side="left")
        self.config_var = tk.StringVar(value="config.toml")
        self.config_entry = ttk.Entry(row, textvariable=self.config_var)
        self.config_entry.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(row, text="浏览…", command=self._browse).pack(side="left", padx=(0, 8))
        self.start_button = ttk.Button(top, text="开始", command=self._start)
        self.start_button.pack(side="left", padx=2)
        self.stop_button = ttk.Button(top, text="停止", command=self._stop, state="disabled")
        self.stop_button.pack(side="left", padx=2)

        mid = ttk.Frame(top)
        mid.pack(fill="x", pady=(6, 0))
        self.stage_var = tk.StringVar(value="待机")
        ttk.Label(mid, textvariable=self.stage_var, font=("", 10, "bold")).pack(side="left")
        self.counts_var = tk.StringVar(value="")
        ttk.Label(mid, textvariable=self.counts_var).pack(side="right")

        self.progress = ttk.Progressbar(top, orient="horizontal", mode="determinate")
        self.progress.pack(fill="x", pady=6)

        pool = ttk.LabelFrame(self.root, text="代理池", padding=8)
        pool.pack(fill="x", padx=8, pady=4)

        prow = ttk.Frame(pool)
        prow.pack(fill="x")
        ttk.Label(prow, text="快速导入：").pack(side="left")
        ttk.Label(prow, text="默认协议").pack(side="left", padx=(12, 2))
        self.protocol_var = tk.StringVar(value="http")
        ttk.Combobox(
            prow, textvariable=self.protocol_var, values=PROTOCOL_CHOICES,
            width=7, state="readonly",
        ).pack(side="left")
        ttk.Button(prow, text="导入代理文件…", command=self._import_pool).pack(
            side="left", padx=8
        )
        self.auto_verify_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            prow, text="导入后自动验证", variable=self.auto_verify_var
        ).pack(side="left", padx=(0, 8))
        ttk.Button(prow, text="验证未验证", command=self._start_pool_verification).pack(
            side="left", padx=6
        )
        ttk.Label(prow, text="导出活代理：").pack(side="left", padx=(12, 2))
        self.level_var = tk.StringVar(value=LEVEL_CHOICES[0][0])
        ttk.Combobox(
            prow, textvariable=self.level_var,
            values=[c[0] for c in LEVEL_CHOICES], width=9, state="readonly",
        ).pack(side="left")
        ttk.Button(prow, text="导出…", command=self._export_pool).pack(side="left", padx=6)
        ttk.Button(prow, text="刷新统计", command=self._refresh_pool_stats).pack(
            side="left", padx=6
        )
        ttk.Button(prow, text="去重", command=self._dedup_pool).pack(side="left", padx=6)
        ttk.Button(prow, text="清除未验证", command=self._clear_unchecked).pack(
            side="left", padx=6
        )

        self.pool_stats_var = tk.StringVar(value="总数 0　可用 0　超级匿名 0　匿名 0　透明 0　未验证 0")
        ttk.Label(pool, textvariable=self.pool_stats_var).pack(anchor="w", pady=(6, 0))
        self.pool_progress = ttk.Progressbar(pool, orient="horizontal", mode="determinate")
        self.pool_progress.pack(fill="x", pady=(4, 0))

        self.log_text = scrolledtext.ScrolledText(
            self.root, wrap="word", state="disabled", font=("Consolas", 9)
        )
        self.log_text.pack(fill="both", expand=True, padx=8, pady=4)

        bottom = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        bottom.pack(fill="x")
        self.output_var = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=self.output_var, foreground="#555").pack(side="left")

    # ----------------------------------------------------- session state

    def _save_session(self) -> None:
        """Persist everything currently held, so a restart restores it.

        The last-run summary is cached in `_last_run_snapshot` so a pool
        operation done while idle keeps the previous run's numbers instead
        of stomping them with empty counters.
        """
        snap = self.state.snapshot()
        if snap["stage"] != RunState.IDLE:
            self._last_run_snapshot = {
                "stage": snap["stage"],
                "message": snap["message"],
                "found": snap["found"],
                "checked": snap["checked"],
                "check_total": snap["check_total"],
                "working": snap["working"],
                "saved": snap["saved"],
            }
        persist.save_state(
            {
                "version": 1,
                "config_path": self.config_var.get(),
                "default_protocol": self.protocol_var.get(),
                "level": self.level_var.get(),
                "auto_verify": bool(self.auto_verify_var.get()),
                "output_dir": self.output_dir,
                "last_run": self._last_run_snapshot or {},
                "log_tail": list(self.log_lines),
            }
        )

    def _restore_session(self) -> None:
        """Bring back what the last close left behind."""
        data = persist.load_state()
        if not data:
            return
        try:
            self.config_var.set(str(data.get("config_path") or "config.toml"))
            self.protocol_var.set(str(data.get("default_protocol") or "http"))
            self.level_var.set(str(data.get("level") or LEVEL_CHOICES[0][0]))
            self.auto_verify_var.set(bool(data.get("auto_verify", True)))
            output_dir = str(data.get("output_dir") or "")
            if output_dir:
                self.output_dir = output_dir
                self.output_var.set(f"输出目录：{output_dir}")
            last_run = data.get("last_run") or {}
            if last_run:
                self._last_run_snapshot = last_run
                stage = str(last_run.get("stage") or "")
                self.stage_var.set(
                    f"待机（上次：{STAGE_LABELS.get(stage, stage)}）"
                    if stage else self.stage_var.get()
                )
                self._restored_banner = True
                self.counts_var.set(
                    "上次运行　发现 {found}　已验证 {checked}/{total}　"
                    "存活 {working}　保存 {saved}".format(
                        found=last_run.get("found", 0),
                        checked=last_run.get("checked", 0),
                        total=last_run.get("check_total", 0),
                        working=last_run.get("working", 0),
                        saved=last_run.get("saved", 0),
                    )
                )
            for line in data.get("log_tail") or []:
                if isinstance(line, str):
                    self.log_lines.append(line)
            if self.log_lines:
                self.log_text.configure(state="normal")
                self.log_text.insert("end", "\n".join(self.log_lines) + "\n")
                self.log_text.see("end")
                self.log_text.configure(state="disabled")
            self._refresh_pool_stats()
        except Exception as e:  # corrupt state never blocks a start
            logging.getLogger(__name__).warning("failed to restore session: %s", e)

    # ------------------------------------------------------------ actions

    def _browse(self) -> None:
        path = filedialog.askopenfilename(
            title="选择配置文件",
            filetypes=[("TOML 配置", "*.toml"), ("所有文件", "*.*")],
        )
        if path:
            self.config_var.set(path)

    def _pool_path(self) -> Path:
        try:
            config = load_config(self.config_var.get().strip() or "config.toml")
            return config.pool.path
        except Exception:
            return Path("proxy_pool.db")

    def _start(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo("提示", "已有一轮在运行。")
            return
        config_path = self.config_var.get().strip() or "config.toml"
        try:
            config = load_config(config_path)
        except Exception as e:
            messagebox.showerror("配置错误", str(e))
            return

        self.state.reset()
        self.output_dir = str(config.output.path)
        self.output_var.set(f"输出目录：{self.output_dir}")
        self._clear_log()
        self.log_handler = _QueueHandler(self.log_queue)
        logging.getLogger().addHandler(self.log_handler)

        # The cancel event is created inside the worker thread (Python 3.8
        # binds asyncio primitives to their thread's loop at creation).
        self.cancel_event = None
        self.worker = threading.Thread(target=self._run_pipeline, args=(config,), daemon=True)
        self._set_running(True)
        self.worker.start()

    def _stop(self) -> None:
        if self.cancel_event is not None and self.worker_loop is not None:
            self.worker_loop.call_soon_threadsafe(self.cancel_event.set)

    def _run_pipeline(self, config) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.worker_loop = loop
        cancel_event = asyncio.Event()
        self.cancel_event = cancel_event
        try:
            from .main import _run

            loop.run_until_complete(
                _run(config, self.state, cancel_event, install_signals=False)
            )
        except asyncio.CancelledError:
            # A stop never loses data: workers saw the event and finished.
            self.state.finish("已停止", ok=True)
            self._save_session()
        except Exception as e:
            logging.getLogger("proxy_scraper_checker").error("%s", e)
            self.state.finish(str(e), ok=False)
        finally:
            logging.getLogger().removeHandler(self.log_handler)
            self.log_handler = None
            self.worker_loop = None
            # Never touch tkinter from this thread; ask the poller instead.
            self.pool_queue.put(("refresh", None))

    # ------------------------------------------------------------ pool ops

    def _import_pool(self) -> None:
        if self.pool_worker is not None and self.pool_worker.is_alive():
            messagebox.showinfo("提示", "代理池操作进行中，请稍候。")
            return
        initial = QUICK_IMPORT_DIR if os.path.isdir(QUICK_IMPORT_DIR) else None
        path = filedialog.askopenfilename(
            title="选择要导入的代理文件（支持数十万行）",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
            initialdir=initial,
        )
        if not path:
            return
        try:
            default_protocol = ProxyType.parse(self.protocol_var.get())
        except ValueError:
            default_protocol = ProxyType.HTTP
        pool_path = self._pool_path()
        self.pool_busy_kind = "importing"
        self.pool_inserted = 0
        self.pool_progress.configure(mode="indeterminate", maximum=100)
        self.pool_progress.start(12)
        logging.getLogger("proxy_scraper_checker").info(
            "开始导入 %s 到代理池 %s（默认协议 %s）", path, pool_path, default_protocol.lowercase
        )
        self.pool_worker = threading.Thread(
            target=self._run_import, args=(pool_path, Path(path), default_protocol),
            daemon=True,
        )
        self.pool_worker.start()

    def _run_import(self, pool_path: Path, file_path: Path, default_protocol) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                count = pool.import_file(
                    file_path,
                    default_protocol,
                    # Never touch tkinter from this thread; the GUI polls.
                    progress=lambda n: setattr(self, "pool_inserted", n),
                )
            finally:
                pool.close()
            logging.getLogger("proxy_scraper_checker").info(
                "导入完成：新增 %d 条（重复已忽略）", count
            )
            self.pool_queue.put(("done", count))
        except Exception as e:
            logging.getLogger("proxy_scraper_checker").error("导入失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _export_pool(self) -> None:
        if self.pool_worker is not None and self.pool_worker.is_alive():
            messagebox.showinfo("提示", "代理池操作进行中，请稍候。")
            return
        level_name = self.level_var.get()
        level = dict(LEVEL_CHOICES)[level_name]
        suffix = ".txt" if level is None else f"_{level.value}.txt"
        path = filedialog.asksaveasfilename(
            title="导出活代理",
            defaultextension=suffix,
            initialfile=f"working{suffix}",
            filetypes=[("文本文件", "*.txt"), ("JSON", "*.json")],
        )
        if not path:
            return
        pool_path = self._pool_path()
        self.pool_worker = threading.Thread(
            target=self._run_export, args=(pool_path, Path(path), level), daemon=True
        )
        self.pool_worker.start()

    def _start_pool_verification(self, auto: bool = False) -> None:
        """Verify the pool's unchecked proxies through the check pipeline.

        Shares the run-worker slot with「开始」, so a verification and a
        scrape run can never overlap.
        """
        if self.worker is not None and self.worker.is_alive():
            if not auto:
                messagebox.showinfo("提示", "已有一轮在运行。")
            return
        if self.pool_worker is not None and self.pool_worker.is_alive():
            if not auto:
                messagebox.showinfo("提示", "代理池操作进行中，请稍候。")
            return
        try:
            config = load_config(self.config_var.get().strip() or "config.toml")
        except Exception as e:
            if not auto:
                messagebox.showerror("配置错误", str(e))
            return
        if not config.checking.check_url:
            if not auto:
                messagebox.showerror(
                    "无法验证", "config.toml 未设置 checking.check_url，无法验证代理。"
                )
            return

        self.state.reset()
        self._clear_log()
        if self.log_handler is None:
            self.log_handler = _QueueHandler(self.log_queue)
            logging.getLogger().addHandler(self.log_handler)

        self.cancel_event = None
        self.worker = threading.Thread(
            target=self._run_pool_verification, args=(config,), daemon=True
        )
        self._set_running(True)
        self.worker.start()

    def _run_pool_verification(self, config) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.worker_loop = loop
        cancel_event = asyncio.Event()
        self.cancel_event = cancel_event
        try:
            from .main import verify_pool_task

            loop.run_until_complete(
                verify_pool_task(config, cancel_event, self.state)
            )
        except asyncio.CancelledError:
            self.state.finish("已停止", ok=True)
            self._save_session()
        except Exception as e:
            logging.getLogger("proxy_scraper_checker").error("%s", e)
            self.state.finish(str(e), ok=False)
        finally:
            if self.log_handler is not None:
                logging.getLogger().removeHandler(self.log_handler)
                self.log_handler = None
            self.worker_loop = None
            # Never touch tkinter from this thread; ask the poller instead.
            self.pool_queue.put(("refresh", None))

    def _run_export(self, pool_path: Path, file_path: Path, level) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                count = pool.export_working(file_path, level, as_json=str(file_path).endswith(".json"))
            finally:
                pool.close()
            label = level.label if level else "全部可用"
            logging.getLogger("proxy_scraper_checker").info(
                "导出完成：%d 条%s代理 → %s", count, label, file_path
            )
            self.pool_queue.put(("done", count))
        except Exception as e:
            logging.getLogger("proxy_scraper_checker").error("导出失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _dedup_pool(self) -> None:
        if self.pool_worker is not None and self.pool_worker.is_alive():
            messagebox.showinfo("提示", "代理池操作进行中，请稍候。")
            return
        self.pool_busy_kind = "deduping"
        self.pool_progress.configure(mode="indeterminate", maximum=100)
        self.pool_progress.start(12)
        self.pool_worker = threading.Thread(
            target=self._run_dedup, args=(self._pool_path(),), daemon=True
        )
        self.pool_worker.start()

    def _run_dedup(self, pool_path: Path) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                removed = pool.dedup(across_protocols=True)
            finally:
                pool.close()
            logging.getLogger("proxy_scraper_checker").info(
                "去重完成：移除 %d 条重复记录（每组保留验证过且最快的记录）", removed
            )
            self.pool_queue.put(("done", removed))
        except Exception as e:
            logging.getLogger("proxy_scraper_checker").error("去重失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _clear_unchecked(self) -> None:
        if self.pool_worker is not None and self.pool_worker.is_alive():
            messagebox.showinfo("提示", "代理池操作进行中，请稍候。")
            return
        if not messagebox.askyesno("清除未验证", "删除代理池中所有未验证的导入记录？"):
            return
        self.pool_busy_kind = "clearing"
        self.pool_worker = threading.Thread(
            target=self._run_clear_unchecked, args=(self._pool_path(),), daemon=True
        )
        self.pool_worker.start()

    def _run_clear_unchecked(self, pool_path: Path) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                count = pool.clear_unchecked()
            finally:
                pool.close()
            logging.getLogger("proxy_scraper_checker").info("已清除 %d 条未验证记录", count)
            self.pool_queue.put(("done", count))
        except Exception as e:
            logging.getLogger("proxy_scraper_checker").error("清除失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _refresh_pool_stats(self) -> None:
        try:
            pool = ProxyPool(self._pool_path())
            try:
                counts = pool.counts()
            finally:
                pool.close()
            self.pool_stats_var.set(
                "总数 {total}　可用 {working}　超级匿名 {elite}　匿名 {anon}　透明 {trans}"
                "　未验证 {unchecked}".format(
                    total=counts["total"],
                    working=counts["working"],
                    elite=counts[Anonymity.ELITE],
                    anon=counts[Anonymity.ANONYMOUS],
                    trans=counts[Anonymity.TRANSPARENT],
                    unchecked=counts["unchecked"],
                )
            )
        except Exception:
            pass

    # -------------------------------------------------------------- polls

    def _poll(self) -> None:
        while True:
            try:
                line = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self.log_lines.append(line)
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        pool_op_done = False
        while True:
            try:
                kind, _value = self.pool_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "refresh":
                # Only the counters; the run-threads never touch tkinter.
                self._refresh_pool_stats()
                continue
            self.pool_progress.stop()
            self.pool_progress.configure(value=0)
            was_importing = self.pool_busy_kind == "importing"
            self.pool_busy_kind = ""
            if self.pool_worker is None or not self.pool_worker.is_alive():
                self.pool_worker = None
            self._refresh_pool_stats()
            self._save_session()
            pool_op_done = was_importing and kind == "done"

        # An import that just finished chains straight into verification
        # when the checkbox asks for it.
        if pool_op_done and self.auto_verify_var.get():
            self._start_pool_verification(auto=True)

        if self.pool_worker is not None and self.pool_worker.is_alive():
            if self.pool_busy_kind == "importing":
                self.pool_stats_var.set(f"已导入 {self.pool_inserted} 条…")
        else:
            self.pool_busy_kind = ""

        snap = self.state.snapshot()
        self._update_stage_label(snap)

        if snap["stage"] == RunState.SCRAPING:
            done, total = snap["sources_done"], max(snap["sources_total"], 1)
            self.progress.configure(mode="determinate", maximum=100, value=done / total * 100)
            self.counts_var.set(
                f"来源 {snap['sources_done']}/{snap['sources_total']}　发现 {snap['found']}"
            )
        elif snap["stage"] in (RunState.CHECKING, RunState.SAVING, RunState.DONE):
            total = snap["check_total"]
            if total:
                self.progress.configure(mode="determinate", maximum=100,
                                        value=snap["checked"] / total * 100)
            self.counts_var.set(
                f"已验证 {snap['checked']}/{total}　存活 {snap['working']}　保存 {snap['saved']}"
            )
        elif snap["stage"] == RunState.ERROR:
            self.progress.configure(value=0)
        else:
            self.progress.configure(mode="determinate", value=0)
            self.counts_var.set("")

        running = self.worker is not None and self.worker.is_alive()
        self._set_running(running)
        # A run that just ended (or an idle->done transition) is worth keeping.
        if snap["stage"] in (RunState.DONE, RunState.ERROR) and \
                self._last_stage != snap["stage"]:
            self._save_session()
        self._last_stage = snap["stage"]
        self.root.after(self.POLL_MS, self._poll)

    def _update_stage_label(self, snap: dict) -> None:
        """Stage text, with the restored summary kept until a run starts."""
        if snap["stage"] == RunState.IDLE and self._restored_banner:
            return
        self.stage_var.set(STAGE_LABELS.get(snap["stage"], snap["stage"]))
        if snap["stage"] != RunState.IDLE:
            self._restored_banner = False

    def _set_running(self, running: bool) -> None:
        self.start_button.configure(state="disabled" if running else "normal")
        self.stop_button.configure(state="normal" if running else "disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _on_close(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            if not messagebox.askokcancel("退出", "仍在运行，确定要停止并退出吗？"):
                return
            self._stop()
        # Everything held at this moment survives the restart.
        self._save_session()
        self.root.destroy()


def run_gui() -> int:
    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
    return 0
