"""Python 自动编译流水线 — 4 条并行编译通道

文档来源: Python 自动编程与自动编译技能及架构体系

架构:
┌─────────────────────────────────────────────────────────────┐
│                 Python 自动编译流水线                         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  通道1: 字节码预编译 ── .py → .pyc (compileall/py_compile)    │
│  通道2: JIT即时编译  ── Numba/PyPy 动态加速                   │
│  通道3: 静态编译     ── Nuitka/Cython → 原生二进制            │
│  通道4: 打包发布     ── PyInstaller → .exe/可执行包          │
│                                                              │
└─────────────────────────────────────────────────────────────┘
"""
import os
import sys
import subprocess
import compileall
import py_compile
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PipelineResult:
    channel: str
    success: bool
    output_path: Optional[str]
    artifacts: list
    errors: list
    elapsed_ms: float
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class PipelineReport:
    results: list
    total_success: int
    total_fail: int
    total_elapsed_ms: float


class CompilePipeline:
    """编译流水线管理器

    使用方式:
        pipe = CompilePipeline()
        report = pipe.run_all("src/", channels=["bytecode", "pack"])
    """

    def __init__(self, workdir: str = "."):
        self.workdir = Path(workdir)

    def run_all(self, source_path: str,
                channels: list = None,
                output_dir: str = None) -> PipelineReport:
        """运行所有指定通道"""
        channels = channels or ["bytecode"]
        if output_dir is None:
            output_dir = str(self.workdir / "dist")
        Path(output_dir).mkdir(parents=True, exist_ok=True)

        results = []
        for ch in channels:
            ch = ch.lower()
            if ch == "bytecode":
                r = self.bytecode_compile(source_path, output_dir)
            elif ch == "jit":
                r = self.jit_compile(source_path, output_dir)
            elif ch == "static":
                r = self.static_compile(source_path, output_dir)
            elif ch == "pack":
                r = self.pack_exe(source_path, output_dir)
            else:
                continue
            results.append(r)

        ok = sum(1 for r in results if r.success)
        fail = sum(1 for r in results if not r.success)
        total_ms = sum(r.elapsed_ms for r in results)
        return PipelineReport(results, ok, fail, total_ms)

    def bytecode_compile(self, source_path: str, output_dir: str = None) -> PipelineResult:
        """通道1: 字节码预编译 — .py → .pyc"""
        import time
        start = time.perf_counter()
        errors = []
        artifacts = []
        if output_dir is None:
            output_dir = str(self.workdir / "__pycache__")

        src = Path(source_path)
        if not src.exists():
            return PipelineResult("bytecode", False, None, [],
                                  [f"路径不存在: {source_path}"], 0)

        if src.is_file():
            try:
                out = py_compile.compile(str(src), doraise=True)
                artifacts.append(str(out))
            except py_compile.PyCompileError as e:
                errors.append(str(e))
        else:
            ok = compileall.compile_dir(str(src), force=True, quiet=1)
            if not ok:
                errors.append("部分文件编译失败")
            for pyc in src.rglob("__pycache__/*.pyc"):
                artifacts.append(str(pyc))

        elapsed = (time.perf_counter() - start) * 1000
        return PipelineResult("bytecode", len(errors) == 0,
                              str(self.workdir / "__pycache__"),
                              artifacts, errors, elapsed)

    def jit_compile(self, source_path: str, output_dir: str = None) -> PipelineResult:
        """通道2: JIT 即时编译检测（Numba/PyPy）"""
        import time
        start = time.perf_counter()
        errors = []
        artifacts = []

        src = Path(source_path)
        if not src.exists():
            return PipelineResult("jit", False, None, [], ["路径不存在"], 0)

        if src.is_file():
            content = src.read_text(encoding="utf-8", errors="ignore")
            has_numba = "@jit" in content or "@njit" in content or "import numba" in content
            if has_numba:
                artifacts.append(f"检测到 Numba JIT 装饰器: {source_path}")

        has_pypy = sys.implementation.name == "pypy"
        report = f"JIT 可用: Numba={'numba' in sys.modules}, PyPy={has_pypy}"
        artifacts.append(report)

        elapsed = (time.perf_counter() - start) * 1000
        return PipelineResult("jit", True,
                              f"JIT分析报告: {report}",
                              artifacts, errors, elapsed)

    def static_compile(self, source_path: str, output_dir: str = None) -> PipelineResult:
        """通道3: 静态编译（Nuitka/Cython）"""
        import time
        start = time.perf_counter()
        errors = []
        artifacts = []

        src = Path(source_path)
        if not src.exists():
            return PipelineResult("static", False, None, [], ["路径不存在"], 0)

        try:
            import nuitka
            has_nuitka = True
        except ImportError:
            has_nuitka = False

        if has_nuitka and src.is_file():
            try:
                out_name = src.stem + ".exe" if sys.platform == "win32" else src.stem
                out_path = Path(output_dir) / out_name
                result = subprocess.run(
                    [sys.executable, "-m", "nuitka",
                     "--standalone", "--onefile",
                     f"--output-dir={output_dir}",
                     str(src)],
                    capture_output=True, text=True, timeout=300
                )
                if result.returncode == 0:
                    artifacts.append(str(out_path))
                else:
                    errors.append(result.stderr[:500])
            except Exception as e:
                errors.append(str(e))
        else:
            errors.append("Nuitka 未安装，静态编译不可用")
            artifacts.append("提示: pip install nuitka")

        elapsed = (time.perf_counter() - start) * 1000
        return PipelineResult("static", len(errors) == 0,
                              str(Path(output_dir)),
                              artifacts, errors, elapsed)

    def pack_exe(self, source_path: str, output_dir: str = None) -> PipelineResult:
        """通道4: 打包发布（PyInstaller）"""
        import time
        start = time.perf_counter()
        errors = []
        artifacts = []

        src = Path(source_path)
        if not src.exists():
            return PipelineResult("pack", False, None, [], ["路径不存在"], 0)

        try:
            import PyInstaller
            has_pi = True
        except ImportError:
            has_pi = False

        if has_pi and src.is_file():
            try:
                result = subprocess.run(
                    [sys.executable, "-m", "PyInstaller",
                     "--onefile", "--clean",
                     f"--distpath={output_dir}",
                     str(src)],
                    capture_output=True, text=True, timeout=300
                )
                if result.returncode == 0:
                    exe_name = src.stem + ".exe" if sys.platform == "win32" else src.stem
                    exe_path = Path(output_dir) / exe_name
                    if exe_path.exists():
                        artifacts.append(str(exe_path))
                else:
                    errors.append(result.stderr[:500])
            except Exception as e:
                errors.append(str(e))
        else:
            errors.append("PyInstaller 未安装，打包不可用")
            artifacts.append("提示: pip install pyinstaller")

        elapsed = (time.perf_counter() - start) * 1000
        return PipelineResult("pack", len(errors) == 0,
                              str(Path(output_dir)),
                              artifacts, errors, elapsed)

    @staticmethod
    def check_toolchain() -> dict:
        """检查编译工具链可用性"""
        tools = {
            "py_compile": True,
            "compileall": True,
            "numba": False,
            "nuitka": False,
            "pyinstaller": False,
        }
        try:
            import numba
            tools["numba"] = True
        except ImportError:
            pass
        try:
            import nuitka
            tools["nuitka"] = True
        except ImportError:
            pass
        try:
            import PyInstaller
            tools["pyinstaller"] = True
        except ImportError:
            pass
        return tools
