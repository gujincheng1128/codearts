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
import sys
import threading
import tkinter as tk
from collections import deque
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Optional

from . import persist
from . import __version__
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

# Single shared logger so every pool operation logs under one name.
LOG = logging.getLogger("proxy_pool_studio")

# Where the quick import dialog opens, when that folder exists.
QUICK_IMPORT_DIR = r"F:\CG\DSH-ProxyUnifiedProject"

# Seconds between continuous-scrape rounds (stop stays responsive).
SCRAPE_ROUND_GAP_SECONDS = 5.0

# Compact layout marker: saved geometry is only honoured when it was
# written by the same layout generation.
UI_LAYOUT_VERSION = "compact-v2"


async def _sleep_until(cancel_event: "asyncio.Event", delay: float) -> None:
    """Await `delay` seconds, returning early if 停止 is pressed."""
    try:
        await asyncio.wait_for(cancel_event.wait(), timeout=delay)
    except asyncio.TimeoutError:
        pass

# Brand icon for the window title bar (bundled next to config.toml).
APP_ICON_REL = os.path.join("assets", "default-icon.ico")


def _app_base() -> str:
    """The exe's own directory when frozen, the project root otherwise.

    Every relative path (config.toml, pool db) must anchor here - never
    to the process cwd, which depends on how the app was launched and
    would scatter the pool database across random folders.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resource_path(rel: str) -> str:
    """Resolve a bundled asset both as source tree and frozen EXE."""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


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
        root.title(f"Proxy Pool Studio v{__version__}")
        root.geometry("700x600")
        root.minsize(620, 520)
        self._apply_window_icon()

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
        # Window geometry as seen by the GUI thread. Worker threads must
        # never call tkinter (it is not thread-safe), so session saves read
        # this cache instead of querying winfo_geometry() themselves.
        self._geometry_cache = "700x600"

        self._build_widgets()
        self._restore_session()
        self._poll()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------- widgets

    def _apply_window_icon(self) -> None:
        """Show the brand icon in the title bar; silently keep defaults
        when the asset is missing (e.g. a bare source checkout)."""
        candidates = [
            APP_ICON_REL,
            os.path.join("assets", "pps-icon.ico"),
        ]
        for rel in candidates:
            try:
                path = _resource_path(rel)
                if os.path.exists(path):
                    self.root.iconbitmap(path)
                    return
            except tk.TclError:
                continue

    def _build_widgets(self) -> None:
        top = ttk.LabelFrame(self.root, text="抓取与验证", padding=5)
        top.pack(fill="x", padx=6, pady=(6, 3))

        row = ttk.Frame(top)
        row.pack(fill="x")
        ttk.Label(row, text="配置文件：").pack(side="left")
        self.config_var = tk.StringVar(value="config.toml")
        self.config_entry = ttk.Entry(row, textvariable=self.config_var)
        self.config_entry.pack(side="left", fill="x", expand=True, padx=3)
        ttk.Button(row, text="浏览…", command=self._browse).pack(side="left", padx=(0, 6))
        self.start_button = ttk.Button(top, text="开始", command=self._start)
        self.start_button.pack(side="left", padx=1)
        self.stop_button = ttk.Button(top, text="停止", command=self._stop, state="disabled")
        self.stop_button.pack(side="left", padx=1)
        # 持续抓取：不停轮换来源抓取代理，直到点「停止」
        self.continuous_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            top, text="持续抓取直到点停止", variable=self.continuous_var
        ).pack(side="left", padx=(6, 0))

        mid = ttk.Frame(top)
        mid.pack(fill="x", pady=(3, 0))
        self.stage_var = tk.StringVar(value="待机")
        ttk.Label(mid, textvariable=self.stage_var, font=("", 9, "bold")).pack(side="left")
        self.counts_var = tk.StringVar(value="")
        ttk.Label(mid, textvariable=self.counts_var).pack(side="right")

        self.progress = ttk.Progressbar(top, orient="horizontal", mode="determinate")
        self.progress.pack(fill="x", pady=3)

        pool = ttk.LabelFrame(self.root, text="代理池", padding=4)
        pool.pack(fill="x", padx=6, pady=3)

        # 第一行：导入 + 验证
        prow1 = ttk.Frame(pool)
        prow1.pack(fill="x")
        ttk.Label(prow1, text="快速导入：").pack(side="left")
        self.protocol_var = tk.StringVar(value="http")
        ttk.Combobox(
            prow1, textvariable=self.protocol_var, values=PROTOCOL_CHOICES,
            width=6, state="readonly",
        ).pack(side="left", padx=(2, 0))
        ttk.Button(prow1, text="导入代理文件…", command=self._import_pool).pack(
            side="left", padx=4
        )
        self.auto_verify_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            prow1, text="导入后自动验证", variable=self.auto_verify_var
        ).pack(side="left", padx=(0, 4))
        ttk.Button(prow1, text="验证未验证", command=self._start_pool_verification).pack(
            side="left", padx=4
        )

        # 第二行：导出 + 池维护
        prow2 = ttk.Frame(pool)
        prow2.pack(fill="x", pady=(3, 0))
        ttk.Label(prow2, text="导出活代理：").pack(side="left")
        self.level_var = tk.StringVar(value=LEVEL_CHOICES[0][0])
        ttk.Combobox(
            prow2, textvariable=self.level_var,
            values=[c[0] for c in LEVEL_CHOICES], width=8, state="readonly",
        ).pack(side="left", padx=(2, 0))
        ttk.Button(prow2, text="导出…", command=self._export_pool).pack(side="left", padx=4)
        ttk.Button(prow2, text="导出全部…", command=self._export_all_pool).pack(side="left", padx=4)
        ttk.Button(prow2, text="刷新统计", command=self._refresh_pool_stats).pack(side="left", padx=4)
        ttk.Button(prow2, text="保存", command=self._save_now).pack(side="left", padx=4)
        ttk.Button(prow2, text="去重", command=self._dedup_pool).pack(side="left", padx=4)
        ttk.Button(prow2, text="清除未验证", command=self._clear_unchecked).pack(side="left", padx=4)

        self.pool_stats_var = tk.StringVar(value="总数 0　可用 0　超级匿名 0　匿名 0　透明 0　未验证 0")
        ttk.Label(pool, textvariable=self.pool_stats_var).pack(anchor="w", pady=(3, 0))
        self.pool_progress = ttk.Progressbar(pool, orient="horizontal", mode="determinate")
        self.pool_progress.pack(fill="x", pady=(3, 0))

        # 池浏览区：级别 / 协议 / 国家三重筛选，快至慢展示前 1000 条
        brow = ttk.LabelFrame(pool, text="池浏览（快至慢，最多 1000 条）", padding=3)
        brow.pack(fill="x", pady=(3, 0))
        brow_row = ttk.Frame(brow)
        brow_row.pack(fill="x")
        ttk.Label(brow_row, text="级别").pack(side="left")
        self.browse_level_var = tk.StringVar(value="全部可用")
        ttk.Combobox(
            brow_row, textvariable=self.browse_level_var,
            values=[c[0] for c in LEVEL_CHOICES], width=8, state="readonly",
        ).pack(side="left", padx=(2, 6))
        ttk.Label(brow_row, text="协议").pack(side="left")
        self.browse_protocol_var = tk.StringVar(value="全部")
        ttk.Combobox(
            brow_row, textvariable=self.browse_protocol_var,
            values=["全部"] + PROTOCOL_CHOICES, width=6, state="readonly",
        ).pack(side="left", padx=(2, 6))
        ttk.Label(brow_row, text="国家").pack(side="left")
        self.browse_country_var = tk.StringVar(value="全部")
        self.browse_country_combo = ttk.Combobox(
            brow_row, textvariable=self.browse_country_var,
            values=["全部"], width=12, state="readonly",
        )
        self.browse_country_combo.pack(side="left", padx=(2, 6))
        ttk.Button(brow_row, text="刷新列表", command=self._refresh_pool_browser).pack(
            side="left", padx=4
        )
        columns = ("endpoint", "anonymity", "country", "city", "timeout", "exit_ip")
        self.pool_tree = ttk.Treeview(brow, columns=columns, show="headings", height=5)
        for col, text, width in (
            ("endpoint", "端点", 150),
            ("anonymity", "匿名级别", 70),
            ("country", "国家", 80),
            ("city", "城市", 80),
            ("timeout", "延迟(秒)", 60),
            ("exit_ip", "出口IP", 100),
        ):
            self.pool_tree.heading(col, text=text)
            self.pool_tree.column(col, width=width, anchor="w")
        self.pool_tree.pack(fill="x", pady=(3, 0))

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
                "version": 2,
                "config_path": self.config_var.get(),
                "default_protocol": self.protocol_var.get(),
                "level": self.level_var.get(),
                "auto_verify": bool(self.auto_verify_var.get()),
                "output_dir": self.output_dir,
                "browse_level": self.browse_level_var.get(),
                "browse_protocol": self.browse_protocol_var.get(),
                "browse_country": self.browse_country_var.get(),
                "continuous": bool(self.continuous_var.get()),
                "geometry": self._geometry_cache,
                "ui_layout": UI_LAYOUT_VERSION,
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
            # 池浏览筛选（值不在候选里时回落到「全部」）
            self.browse_level_var.set(
                str(data.get("browse_level") or LEVEL_CHOICES[0][0])
            )
            browse_protocol = str(data.get("browse_protocol") or "全部")
            self.browse_protocol_var.set(
                browse_protocol if browse_protocol in ("全部", *PROTOCOL_CHOICES) else "全部"
            )
            browse_country = str(data.get("browse_country") or "全部")
            self.browse_country_var.set(browse_country)
            # 持续抓取开关
            self.continuous_var.set(bool(data.get("continuous", True)))
            # 窗口尺寸与位置：仅接受当前布局版本保存的几何，
            # 布局大改后旧尺寸一律作废，回落到新默认值
            if data.get("ui_layout") == UI_LAYOUT_VERSION:
                geometry = str(data.get("geometry") or "")
                if geometry:
                    try:
                        self.root.geometry(geometry)
                    except tk.TclError:
                        pass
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
            self._refresh_pool_browser()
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

    def _resolved_config_path(self) -> str:
        """Absolute config.toml path, anchored to the app base dir.

        A relative config entry used to resolve against the process cwd,
        so launching the exe from another folder silently opened a fresh
        empty pool - now relative paths always anchor to the exe. In a
        onedir build the bundled config lives in _internal, so try there
        too; a config dropped next to the exe always wins.
        """
        cfg = self.config_var.get().strip() or "config.toml"
        if os.path.isabs(cfg):
            return cfg
        base = _app_base()
        candidates = [
            os.path.join(base, cfg),
            os.path.join(base, "_internal", cfg),
        ]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(os.path.join(meipass, cfg))
        for cand in candidates:
            if os.path.exists(cand):
                return cand
        return candidates[0]

    def _pool_path(self) -> Path:
        cfg_path = self._resolved_config_path()
        try:
            config = load_config(cfg_path)
            p = Path(config.pool.path)
        except Exception:
            p = Path("proxy_pool.db")
        if not p.is_absolute():
            # Relative db path anchors to the config file's directory.
            p = Path(cfg_path).parent / p
        return p

    def _start(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            messagebox.showinfo("提示", "已有一轮在运行。")
            return
        config_path = self._resolved_config_path()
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
        """Request cancellation AND persist data/state right away.

        A stop never loses data: scrape/verify workers see the event and
        finish their current unit, the chunked verifier has already
        committed every completed batch, and this call snapshots the
        session so a restart picks up exactly where things stopped.
        """
        if self.cancel_event is not None and self.worker_loop is not None:
            self.worker_loop.call_soon_threadsafe(self.cancel_event.set)
            LOG.info("已请求停止，正在保存当前数据与状态…")
            self._save_session()

    def _save_now(self) -> None:
        """手动保存：把当前数据与状态快照写入 session_state.json。"""
        self._save_session()
        LOG.info("已手动保存当前数据与状态")
        self.output_var.set("已保存当前数据与状态")

    def _run_pipeline(self, config) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.worker_loop = loop
        cancel_event = asyncio.Event()
        self.cancel_event = cancel_event
        # 池数据库路径锚定到 exe 目录，绝不随启动目录漂移
        config.pool.path = self._pool_path()
        # 输出目录同样锚定：绝不往 C 盘（cwd 可能在系统盘）写任何数据
        if not config.output.path.is_absolute():
            config.output.path = Path(self._pool_path()).parent / config.output.path
        try:
            from .main import _run

            # 持续抓取模式：一轮接一轮，直到点「停止」；每轮结束立即
            # 保存会话，意外关闭/重启都能从上次进度继续。
            continuous = bool(self.continuous_var.get())
            while True:
                loop.run_until_complete(
                    _run(config, self.state, cancel_event, install_signals=False)
                )
                self._save_session()
                if not continuous or cancel_event.is_set():
                    break
                loop.run_until_complete(
                    _sleep_until(cancel_event, SCRAPE_ROUND_GAP_SECONDS)
                )
            if cancel_event.is_set():
                self.state.finish("已停止", ok=True)
                self._save_session()
        except asyncio.CancelledError:
            # A stop never loses data: workers saw the event and finished.
            self.state.finish("已停止", ok=True)
            self._save_session()
        except Exception as e:
            LOG.error("%s", e)
            self.state.finish(str(e), ok=False)
        finally:
            logging.getLogger().removeHandler(self.log_handler)
            self.log_handler = None
            self.worker_loop = None
            # Never touch tkinter from this thread; ask the poller instead.
            self.pool_queue.put(("refresh", None))

    # ------------------------------------------------------------ pool ops

    def _start_pool_op(self, kind: str, target, args: tuple) -> None:
        """Launch a background pool operation on the shared worker slot.

        Every pool action (import / dedup / clear / export) follows the
        same pattern: refuse when busy, start the indeterminate progress
        bar, spawn the daemon thread. Centralised here so behaviour stays
        consistent and each caller is only three lines.
        """
        if self.pool_worker is not None and self.pool_worker.is_alive():
            messagebox.showinfo("提示", "代理池操作进行中，请稍候。")
            return
        self.pool_busy_kind = kind
        self.pool_progress.configure(mode="indeterminate", maximum=100)
        self.pool_progress.start(12)
        self.pool_worker = threading.Thread(target=target, args=args, daemon=True)
        self.pool_worker.start()

    def _import_pool(self) -> None:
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
        self.pool_inserted = 0
        LOG.info(
            "开始导入 %s 到代理池 %s（默认协议 %s）",
            path, pool_path, default_protocol.lowercase,
        )
        self._start_pool_op(
            "importing", self._run_import,
            (pool_path, Path(path), default_protocol),
        )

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
            LOG.info(
                "导入完成：新增 %d 条（重复已忽略）", count
            )
            self.pool_queue.put(("done", count))
        except Exception as e:
            LOG.error("导入失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _export_pool(self) -> None:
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
        self._start_pool_op(
            "exporting", self._run_export,
            (self._pool_path(), Path(path), level),
        )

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
            config = load_config(self._resolved_config_path())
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
        # 池数据库路径锚定到 exe 目录，绝不随启动目录漂移
        config.pool.path = self._pool_path()
        try:
            from .main import verify_pool_task

            loop.run_until_complete(
                verify_pool_task(config, cancel_event, self.state)
            )
        except asyncio.CancelledError:
            self.state.finish("已停止", ok=True)
            self._save_session()
        except Exception as e:
            LOG.error("%s", e)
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
            LOG.info(
                "导出完成：%d 条%s代理 → %s", count, label, file_path
            )
            self.pool_queue.put(("done", count))
        except Exception as e:
            LOG.error("导出失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _dedup_pool(self) -> None:
        self._start_pool_op("deduping", self._run_dedup, (self._pool_path(),))

    def _run_dedup(self, pool_path: Path) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                removed = pool.dedup(across_protocols=True)
            finally:
                pool.close()
            LOG.info(
                "去重完成：移除 %d 条重复记录（每组保留验证过且最快的记录）", removed
            )
            self.pool_queue.put(("done", removed))
        except Exception as e:
            LOG.error("去重失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _clear_unchecked(self) -> None:
        if not messagebox.askyesno("清除未验证", "删除代理池中所有未验证的导入记录？"):
            return
        self._start_pool_op(
            "clearing", self._run_clear_unchecked, (self._pool_path(),)
        )

    def _run_clear_unchecked(self, pool_path: Path) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                count = pool.clear_unchecked()
            finally:
                pool.close()
            LOG.info("已清除 %d 条未验证记录", count)
            self.pool_queue.put(("done", count))
        except Exception as e:
            LOG.error("清除失败：%s", e)
            self.pool_queue.put(("error", str(e)))

    def _refresh_pool_browser(self) -> None:
        """Reload the pool browser table and the country dropdown.

        Runs on the GUI thread; the SQL LIMIT keeps this fast even on a
        500k-row pool.
        """
        try:
            level = dict(LEVEL_CHOICES).get(self.browse_level_var.get())
            protocol_name = self.browse_protocol_var.get()
            protocol = (
                ProxyType.parse(protocol_name) if protocol_name != "全部" else None
            )
            country = (
                self.browse_country_var.get()
                if self.browse_country_var.get() != "全部"
                else None
            )
            pool = ProxyPool(self._pool_path())
            try:
                rows = pool.browse(
                    limit=1000, anonymity=level, protocol=protocol, country=country
                )
                countries = pool.counts_by_country()
            finally:
                pool.close()
        except Exception as e:
            LOG.error("池浏览失败：%s", e)
            return
        self.pool_tree.delete(*self.pool_tree.get_children())
        for r in rows:
            self.pool_tree.insert(
                "", "end",
                values=(
                    r["endpoint"], r["anonymity"], r["country"], r["city"],
                    r["timeout"] if r["timeout"] is not None else "-",
                    r["exit_ip"] or "-",
                ),
            )
        known = [c for c, _ in countries if c != "未知"]
        self.browse_country_combo.configure(values=["全部"] + known[:200])

    def _export_all_pool(self) -> None:
        path = filedialog.asksaveasfilename(
            title="导出全部代理（含未验证）",
            defaultextension=".txt",
            initialfile="all_proxies.txt",
            filetypes=[("文本文件", "*.txt"), ("JSON", "*.json")],
        )
        if not path:
            return
        self._start_pool_op(
            "exporting", self._run_export_all, (self._pool_path(), Path(path))
        )

    def _run_export_all(self, pool_path: Path, file_path: Path) -> None:
        try:
            pool = ProxyPool(pool_path)
            try:
                count = pool.export_all(
                    file_path, as_json=str(file_path).endswith(".json")
                )
            finally:
                pool.close()
            LOG.info(
                "导出完成：%d 条全部代理（含未验证）→ %s", count, file_path
            )
            self.pool_queue.put(("done", count))
        except Exception as e:
            LOG.error("导出失败：%s", e)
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
        except Exception as e:
            LOG.warning("池统计刷新失败：%s", e)

    # -------------------------------------------------------------- polls

    def _poll(self) -> None:
        # Refresh the geometry cache on the GUI thread only; worker threads
        # read it when saving the session (tkinter is not thread-safe).
        try:
            self._geometry_cache = self.root.winfo_geometry()
        except tk.TclError:
            pass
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
                # Counters + browser table; run-threads never touch tkinter.
                self._refresh_pool_stats()
                self._refresh_pool_browser()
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
            # Give the worker time to finish its current unit and commit
            # its data: destroying the window right away would hard-kill a
            # daemon thread mid-write. Poll until it is done, then quit.
            self.stage_var.set("正在停止…等待收尾后自动退出")
            self.root.after(500, self._quit_when_worker_done)
            return
        # Everything held at this moment survives the restart.
        self._save_session()
        self.root.destroy()

    def _quit_when_worker_done(self) -> None:
        """Destroy the window only once the run worker has really ended."""
        if self.worker is not None and self.worker.is_alive():
            self.root.after(500, self._quit_when_worker_done)
            return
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
