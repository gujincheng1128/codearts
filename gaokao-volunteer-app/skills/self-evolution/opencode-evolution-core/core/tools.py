"""15 工具集成层 — 统一接口"""
import os, re, json, shutil, subprocess, time, fnmatch
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
from functools import lru_cache
import urllib.request, urllib.error


@dataclass
class ToolResult:
    success: bool
    output: any = None
    error: str = ""
    elapsed_ms: float = 0.0
    cached: bool = False


class ToolIntegration:
    def __init__(self):
        self._cache: dict = {}
        self._cache_ttl = 3600
        self._cache_times: dict = {}
        self._tools = {
            "read": self._read, "write": self._write, "edit": self._edit,
            "mkdir": self._mkdir, "delete": self._delete, "copy": self._copy,
            "file_info": self._file_info, "list_dir": self._list_dir,
            "glob": self._glob, "grep": self._grep,
            "bash": self._bash,
            "websearch": self._websearch, "webfetch": self._webfetch,
            "search_memory": None, "store_memory": None,
        }

    def call(self, name: str, **kwargs) -> ToolResult:
        fn = self._tools.get(name)
        if fn is None:
            return ToolResult(False, error=f"工具 '{name}' 不可用")
        if not callable(fn):
            return ToolResult(False, error=f"工具 '{name}' 未实现")
        return fn(**kwargs)

    def list_tools(self) -> list:
        return [k for k, v in self._tools.items() if callable(v)]

    # ---- file ----
    def _read(self, path: str, encoding: str = "utf-8") -> ToolResult:
        start = time.perf_counter()
        ck = f"read:{path}"
        if ck in self._cache and time.time() - self._cache_times.get(ck, 0) < self._cache_ttl:
            return ToolResult(True, self._cache[ck], elapsed_ms=0.0, cached=True)
        try:
            p = Path(path)
            if not p.exists():
                return ToolResult(False, error=f"文件不存在: {path}")
            content = p.read_text(encoding=encoding)
            self._cache[ck] = content
            self._cache_times[ck] = time.time()
            return ToolResult(True, content, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _write(self, path: str, content: str, encoding: str = "utf-8") -> ToolResult:
        start = time.perf_counter()
        try:
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding=encoding)
            self._cache.pop(f"read:{path}", None)
            self._cache_times.pop(f"read:{path}", None)
            return ToolResult(True, f"已写入 {len(content)} 字符", elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _edit(self, path: str, old: str, new: str, encoding: str = "utf-8") -> ToolResult:
        start = time.perf_counter()
        r = self._read(path, encoding)
        if not r.success:
            return r
        new_content = r.output.replace(old, new)
        if r.output == new_content:
            return ToolResult(False, error=f"未找到: {old[:50]}...")
        return self._write(path, new_content, encoding)

    def _mkdir(self, path: str) -> ToolResult:
        start = time.perf_counter()
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
            return ToolResult(True, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _delete(self, path: str) -> ToolResult:
        start = time.perf_counter()
        try:
            p = Path(path)
            if p.is_file():
                p.unlink()
            elif p.is_dir():
                shutil.rmtree(p)
            else:
                return ToolResult(False, error=f"路径不存在: {path}")
            return ToolResult(True, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _copy(self, src: str, dst: str) -> ToolResult:
        start = time.perf_counter()
        try:
            s, d = Path(src), Path(dst)
            if not s.exists():
                return ToolResult(False, error=f"源不存在: {src}")
            d.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if s.is_dir() else shutil.copy2)(s, d)
            return ToolResult(True, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _file_info(self, path: str) -> ToolResult:
        start = time.perf_counter()
        try:
            p = Path(path)
            if not p.exists():
                return ToolResult(False, error=f"不存在: {path}")
            s = p.stat()
            from datetime import datetime
            return ToolResult(True, {
                "path": str(p.absolute()), "name": p.name, "size": s.st_size,
                "is_file": p.is_file(), "is_dir": p.is_dir(), "ext": p.suffix,
                "modified": datetime.fromtimestamp(s.st_mtime).isoformat(),
            }, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _list_dir(self, path: str, pattern: str = "*") -> ToolResult:
        start = time.perf_counter()
        try:
            p = Path(path)
            if not p.exists():
                return ToolResult(False, error=f"目录不存在: {path}")
            items = [{"name": x.name, "is_file": x.is_file(), "is_dir": x.is_dir()}
                     for x in p.glob(pattern)]
            return ToolResult(True, items, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    # ---- search ----
    def _glob(self, pattern: str, root: str = ".", recursive: bool = True) -> ToolResult:
        start = time.perf_counter()
        try:
            items = list(Path(root).rglob(pattern) if recursive else Path(root).glob(pattern))
            results = [str(i.relative_to(root)) for i in items]
            return ToolResult(True, results, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def _grep(self, pattern: str, root: str = ".", file_pattern: str = "*",
              ignore_case: bool = True) -> ToolResult:
        start = time.perf_counter()
        try:
            regex = re.compile(pattern, re.I if ignore_case else 0)
            results = []
            for fp in Path(root).rglob(file_pattern):
                if not fp.is_file():
                    continue
                try:
                    for i, line in enumerate(fp.read_text("utf-8", errors="ignore").split("\n"), 1):
                        if regex.search(line):
                            results.append({"file": str(fp.relative_to(root)), "line": i,
                                            "content": line.strip()[:200]})
                except Exception:
                    continue
            return ToolResult(True, results, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    # ---- system ----
    def _bash(self, command: str, cwd: str = None, timeout: int = 60) -> ToolResult:
        start = time.perf_counter()
        try:
            r = subprocess.run(command, shell=True, cwd=cwd, timeout=timeout,
                               capture_output=True, text=True)
            return ToolResult(r.returncode == 0, {
                "stdout": r.stdout, "stderr": r.stderr, "code": r.returncode,
            }, elapsed_ms=(time.perf_counter() - start) * 1000)
        except subprocess.TimeoutExpired:
            return ToolResult(False, error=f"超时({timeout}s)")
        except Exception as e:
            return ToolResult(False, error=str(e))

    # ---- network ----
    def _websearch(self, query: str, max_results: int = 5) -> ToolResult:
        from urllib.parse import quote
        start = time.perf_counter()
        try:
            url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            results = re.findall(r'class="result__title".*?href="(.*?)".*?>(.*?)<', html, re.DOTALL)
            output = [{"url": u, "title": re.sub(r"<.*?>", "", t).strip()}
                      for u, t in results[:max_results]]
            return ToolResult(True, output, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception:
            return ToolResult(False, error="websearch 暂不可用（需网络）")

    def _webfetch(self, url: str, timeout: int = 30) -> ToolResult:
        start = time.perf_counter()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                content = resp.read(1024 * 1024).decode("utf-8", errors="ignore")
            return ToolResult(True, content, elapsed_ms=(time.perf_counter() - start) * 1000)
        except Exception as e:
            return ToolResult(False, error=str(e))

    def connect_memory(self, memory_system):
        self._tools["search_memory"] = lambda query, **kw: memory_system.retrieve(query, **kw)
        self._tools["store_memory"] = lambda content, **kw: memory_system.store("L1", content, **kw)
