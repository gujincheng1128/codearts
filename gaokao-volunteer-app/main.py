"""
高考志愿填报助手
入口模块 - 使用 gaokao_app 包
"""
from __future__ import annotations


import sys
import logging
import traceback
from pathlib import Path

APP_DIR = Path(__file__).parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
)
logger = logging.getLogger(__name__)


def main():
    """应用主入口，带完整异常防护。"""
    try:
        from gaokao_app.data_loader import load_builtin_data, load_user_data
        from gaokao_app.engine import GaokaoEngine
        from gaokao_app.gui import GaokaoApp

        builtin_data = load_builtin_data()
        user_data = load_user_data()
        engine = GaokaoEngine(builtin_data, user_data)
        app = GaokaoApp(engine, builtin_data)
        _install_exception_barrier(app)
        app.mainloop()
    except ImportError as e:
        logger.critical("依赖导入失败: %s", e)
        _show_fatal_error("启动失败", f"缺少必要依赖：{e}\n\n请确保已安装 customtkinter 等依赖库。")
        sys.exit(1)
    except Exception as e:
        logger.critical("程序启动异常: %s", e, exc_info=True)
        _show_fatal_error("启动失败", f"程序启动时发生异常：\n{e}\n\n详细信息：\n{traceback.format_exc()}")
        sys.exit(1)


def _show_fatal_error(title: str, message: str):
    """致命错误时尝试用 Tk 弹窗提示，失败则打印到控制台。"""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
    except Exception:
        print(f"\n[{title}] {message}\n", file=sys.stderr)


def _install_exception_barrier(root):
    """拦截 Tk 事件回调中的未处理异常，避免界面静默崩溃。

    默认情况下，tkinter 回调里的异常只会打印到控制台并可能终止事件循环；
    这里改为记录日志并弹出友好提示，让程序继续运行。
    """
    from tkinter import messagebox

    def handler(exc_type, exc_value, exc_tb):
        import traceback as _tb
        msg = "".join(_tb.format_exception(exc_type, exc_value, exc_tb))
        logger.error("UI 回调异常已安全拦截:\n%s", msg)
        try:
            messagebox.showerror("运行异常", f"发生未预期错误，已被安全拦截：\n\n{str(exc_value)}")
        except Exception:
            pass

    try:
        root.report_callback_exception = handler
    except Exception:
        pass


if __name__ == "__main__":
    main()
