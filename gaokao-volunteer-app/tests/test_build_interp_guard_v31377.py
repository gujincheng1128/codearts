# -*- coding: utf-8 -*-
"""打包解释器守卫 —— 「非 3.8 静默出包」缺陷回归测试（v3.13.77）。

背景（真事故，本版本发现）：调用方用项目测试 venv（Python 3.13）执行
``build_win7.py``，脚本**只打印一行警告就继续**，PyInstaller 遂用 3.13 打包：

* 产物 ``_internal/python313.dll`` —— 在 Win7 上「不是有效的 Win32 应用程序」；
* PYZ 用 3.13 的 marshal 类型码，``verify_win7_exe.py`` 的 [B] 层（py38 解包）
  **558/558 模块全部** 报 ``bad marshal data (unknown type code)``，
  连"版本号对不对"都验不了；
* 包体 480MB、EXE 5.0MB（对照 3.8 产物 ~3.9MB），除体积外**毫无异常信号**。

修复：新增 ``_ensure_py38()`` —— 非 3.8 一律**委派**给
``D:/ruanjian/python38/python.exe`` 重新执行；3.8 缺失则**硬失败**（return 1），
绝不允许"未能验证/环境不符"被当成"通过"。

⚠️ 实测坑：委派**不能用** ``os.execv`` —— 本机沙箱内 execv 切到 python38.exe 后
子进程静默退出（无输出、无报错、产物不生成），返回码还是 0，属最难查的失效模式；
必须用 ``subprocess.call``。

全部离线、不触网、不读主数据、不起构建进程。
"""
import importlib.util
import os

import pytest

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_SCRIPT = os.path.join(PROJ, "build_win7.py")


def _load():
    spec = importlib.util.spec_from_file_location("_build_win7_probe", BUILD_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)   # 只执行模块级常量与函数定义，不跑 main()
    return mod


@pytest.fixture(scope="module")
def src():
    with open(BUILD_SCRIPT, encoding="utf-8") as f:
        return f.read()


class TestInterpreterGuard:
    def test_py38_constant_points_to_python38(self):
        """PY38 必须指向一个真实存在的 Python 3.8 解释器。

        不写死盘符/安装目录（本机曾从 D:/ruanjian/python38 迁到
        G:/ruanjian/python-3.13/python3.8），而是校验：
          ① 路径存在且文件名是 python.exe；
          ② 实际执行 ``-V`` 报告 3.8.x —— 避免常量指向 3.13 却仍放行出包。
        """
        py38 = _load().PY38
        assert os.path.isfile(py38), f"PY38 指向的解释器不存在: {py38}"
        assert os.path.basename(py38).lower() == "python.exe", f"PY38 文件名异常: {py38}"
        import subprocess
        out = subprocess.run([py38, "-V"], capture_output=True, text=True, timeout=30)
        ver = (out.stdout or "") + (out.stderr or "")
        assert ver.strip().startswith("Python 3.8."), f"PY38 不是 3.8 解释器: {ver.strip()}"

    def test_guard_delegates_via_subprocess_not_execv(self, src):
        """必须用 subprocess 委派；os.execv 在本机沙箱会静默失败（实测）。"""
        assert "subprocess.call(" in src, "缺少委派调用：非 3.8 时不会切到 Python 3.8"
        assert "os.execv(" not in src, "不得使用 os.execv —— 沙箱下静默退出，废包无痕"

    def test_no_warn_and_continue(self, src):
        """旧的「只警告继续」写法必须绝迹 —— 它正是本次废包的成因。"""
        assert "产出的 EXE 无法在 Windows 7 上运行！" not in src
        assert "[警告] 当前非 Python 3.8" not in src

    def test_guard_fails_hard_when_py38_missing(self, monkeypatch):
        """3.8 缺失时必须返回非 None 退出码（而不是放行）。"""
        mod = _load()
        monkeypatch.setattr(mod, "PY38", os.path.join(PROJ, "_no_such_python38.exe"))
        if mod.sys.version_info[:2] == (3, 8):
            pytest.skip("当前即 3.8：该分支无意义")
        assert mod._ensure_py38() == 1

    def test_guard_noop_on_py38(self):
        mod = _load()
        if mod.sys.version_info[:2] != (3, 8):
            pytest.skip("当前非 3.8")
        assert mod._ensure_py38() is None

    def test_main_never_reaches_pyinstaller_on_wrong_interp(self):
        """main() 的兜底分支必须是 return 1（硬失败），不能是 pass/警告。"""
        src = open(BUILD_SCRIPT, encoding="utf-8").read()
        assert "解释器仍非 Python 3.8，拒绝出包" in src


class TestDeliverablePurity:
    """产物侧判据：真正的 3.8 包含 python38.dll 且不含 python313.dll。"""

    DIST = os.path.join(PROJ, "dist", "高考志愿填报助手")

    def test_runtime_dll_matches_py38(self):
        internal = os.path.join(self.DIST, "_internal")
        if not os.path.isdir(internal):
            pytest.skip("dist 产物不存在（尚未出包）")
        names = {n.lower() for n in os.listdir(internal)}
        assert "python38.dll" in names, "产物缺少 python38.dll —— 不是在 3.8 下打包的"
        assert "python313.dll" not in names, "产物含 python313.dll —— 在 Win7 上无法启动"
