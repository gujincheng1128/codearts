# API 健康检查模块 - huxia-core v2.0
"""
huxia-core API 健康检查 - 融合 llm-api-tester

融合来源:
- llm-api-tester: API 批量测试 + 连通性验证
- huxia-core: 需要集成的 LLM 后端健康监控

核心能力:
- 批量测试：并行/顺序测试所有配置的 API
- 智能报告：可用/不可用状态 + 响应时间 + 错误原因
- 多格式输出：终端表格 + JSON + Markdown
- 配置外置：API 配置独立 JSON 文件
- 健康监控：定期巡检 LLM 服务状态

版本：v2.0
创建时间：2026-04-20
"""

import sys
import os
import json
import time
import ssl
import asyncio
import aiohttp
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from collections import defaultdict


# ============================================================
# Windows 编码修复
# ============================================================
if sys.platform == "win32":
    sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)
    sys.stderr = open(sys.stderr.fileno(), mode='w', encoding='utf-8', buffering=1)


# ============================================================
# 数据结构
# ============================================================

@dataclass
class APIConfig:
    """API 配置"""
    id: str
    name: str
    url: str
    key: str
    model: str
    key_header: str = "Authorization"
    key_prefix: str = "Bearer "
    timeout: int = 30
    enabled: bool = True
    
    @classmethod
    def from_dict(cls, api_id: str, data: dict) -> 'APIConfig':
        return cls(
            id=api_id,
            name=data.get('name', api_id),
            url=data.get('url', ''),
            key=data.get('key', ''),
            model=data.get('model', 'unknown'),
            key_header=data.get('key_header', 'Authorization'),
            key_prefix=data.get('key_prefix', 'Bearer '),
            timeout=data.get('timeout', 30),
            enabled=data.get('enabled', True)
        )
    
    def to_dict(self) -> dict:
        return {
            'name': self.name,
            'url': self.url,
            'key': self.key,
            'model': self.model,
            'key_header': self.key_header,
            'key_prefix': self.key_prefix,
            'timeout': self.timeout,
            'enabled': self.enabled
        }


@dataclass
class APIResult:
    """API 测试结果"""
    id: str
    name: str
    status: str
    model: str
    url: str
    latency_ms: float = -1
    reply_preview: str = ""
    error: str = None
    usage: Dict = field(default_factory=dict)
    tested_at: float = field(default_factory=time.time)
    
    @property
    def is_available(self) -> bool:
        return self.status == "OK"
    
    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'name': self.name,
            'status': self.status,
            'model': self.model,
            'url': self.url,
            'latency_ms': self.latency_ms,
            'reply_preview': self.reply_preview,
            'error': self.error,
            'usage': self.usage,
            'tested_at': self.tested_at
        }


@dataclass
class HealthReport:
    """健康报告"""
    timestamp: str
    total_apis: int
    available_count: int
    unavailable_count: int
    results: List[APIResult]
    recommended_api: Optional[str] = None
    recommended_latency: float = -1
    
    def to_dict(self) -> dict:
        return {
            'timestamp': self.timestamp,
            'total_apis': self.total_apis,
            'available_count': self.available_count,
            'unavailable_count': self.unavailable_count,
            'results': [r.to_dict() for r in self.results],
            'recommended_api': self.recommended_api,
            'recommended_latency': self.recommended_latency
        }


# ============================================================
# API 配置管理器
# ============================================================

class APIConfigManager:
    """
    API 配置管理器
    
    功能:
    - 加载/保存 API 配置
    - 管理 API 启用状态
    - 提供 API 列表
    """
    
    def __init__(self, config_path: str = None):
        if config_path:
            self.config_file = Path(config_path)
        else:
            # 默认位置
            self.config_file = Path("./data/apis/apis_config.json")
        
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.apis: Dict[str, APIConfig] = {}
        self._load()
    
    def _load(self):
        """加载配置"""
        if not self.config_file.exists():
            print(f"[INFO] Config file not found: {self.config_file}")
            print(f"[INFO] Creating empty config file...")
            self._save()
            return
        
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 过滤掉非 API 配置（如 _meta）
            for api_id, cfg in data.items():
                if not api_id.startswith("_") and isinstance(cfg, dict) and 'url' in cfg:
                    self.apis[api_id] = APIConfig.from_dict(api_id, cfg)
            
            print(f"[INFO] Loaded {len(self.apis)} API configurations")
        
        except Exception as e:
            print(f"[ERROR] Failed to load config: {e}")
            self.apis.clear()
    
    def _save(self):
        """保存配置"""
        data = {}
        for api_id, cfg in self.apis.items():
            data[api_id] = cfg.to_dict()
        
        with open(self.config_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def add_api(self, api_id: str, config: APIConfig):
        """添加 API"""
        self.apis[api_id] = config
        self._save()
    
    def remove_api(self, api_id: str) -> bool:
        """删除 API"""
        if api_id in self.apis:
            del self.apis[api_id]
            self._save()
            return True
        return False
    
    def update_api(self, api_id: str, config: APIConfig) -> bool:
        """更新 API"""
        if api_id in self.apis:
            self.apis[api_id] = config
            self._save()
            return True
        return False
    
    def get_api(self, api_id: str) -> Optional[APIConfig]:
        """获取 API 配置"""
        return self.apis.get(api_id)
    
    def list_apis(self, enabled_only: bool = False) -> List[APIConfig]:
        """列出所有 API"""
        if enabled_only:
            return [api for api in self.apis.values() if api.enabled]
        return list(self.apis.values())
    
    def enable_api(self, api_id: str) -> bool:
        """启用 API"""
        if api_id in self.apis:
            self.apis[api_id].enabled = True
            self._save()
            return True
        return False
    
    def disable_api(self, api_id: str) -> bool:
        """禁用 API"""
        if api_id in self.apis:
            self.apis[api_id].enabled = False
            self._save()
            return True
        return False
    
    def get_config_file(self) -> Path:
        """获取配置文件路径"""
        return self.config_file


# ============================================================
# API 测试器
# ============================================================

class APITester:
    """
    API 测试器 - 测试 LLM API 连通性
    
    核心功能:
    - 单个 API 测试
    - 批量测试（顺序/并行）
    - 多种输出格式
    - 健康报告生成
    """
    
    def __init__(self, config_manager: APIConfigManager = None):
        self.config_manager = config_manager or APIConfigManager()
        self._ssl_ctx = ssl.create_default_context()
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE
    
    def test_single_api(self, api_config: APIConfig) -> APIResult:
        """
        测试单个 API
        
        Args:
            api_config: API 配置
        
        Returns:
            APIResult 测试结果
        """
        result = APIResult(
            id=api_config.id,
            name=api_config.name,
            status="UNKNOWN",
            model=api_config.model,
            url=api_config.url
        )
        
        if not api_config.url:
            result.status = "NO_URL"
            result.error = "No URL configured"
            return result
        
        test_prompt = "Reply with exactly: OK"
        
        try:
            payload = json.dumps({
                "model": api_config.model,
                "messages": [{"role": "user", "content": test_prompt}],
                "max_tokens": 10,
                "temperature": 0,
            }).encode("utf-8")
            
            req = urllib.request.Request(
                api_config.url,
                data=payload,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    api_config.key_header: api_config.key_prefix + api_config.key,
                },
            )
            
            start = time.time()
            with urllib.request.urlopen(req, timeout=api_config.timeout, 
                                       context=self._ssl_ctx) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                elapsed_ms = (time.time() - start) * 1000
                
                reply = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                usage = data.get("usage", {})
                
                result.status = "OK"
                result.latency_ms = round(elapsed_ms, 1)
                result.reply_preview = reply[:100].replace("\n", " ").strip()
                result.usage = usage
        
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8")[:200]
            except Exception:
                pass
            result.status = f"HTTP_{e.code}"
            result.error = err_body or f"HTTP Error {e.code}"
        
        except urllib.error.URLError as e:
            result.status = "URL_ERROR"
            result.error = str(e.reason)[:200]
        
        except TimeoutError:
            result.status = "TIMEOUT"
            result.error = f"Timeout after {api_config.timeout}s"
        
        except Exception as e:
            result.status = "ERROR"
            result.error = f"{type(e).__name__}: {str(e)[:200]}"
        
        return result
    
    async def test_single_api_async(self, api_config: APIConfig) -> APIResult:
        """
        异步测试单个 API
        
        Args:
            api_config: API 配置
        
        Returns:
            APIResult 测试结果
        """
        result = APIResult(
            id=api_config.id,
            name=api_config.name,
            status="UNKNOWN",
            model=api_config.model,
            url=api_config.url
        )
        
        if not api_config.url:
            result.status = "NO_URL"
            result.error = "No URL configured"
            return result
        
        test_prompt = "Reply with exactly: OK"
        
        try:
            payload = {
                "model": api_config.model,
                "messages": [{"role": "user", "content": test_prompt}],
                "max_tokens": 10,
                "temperature": 0,
            }
            
            headers = {
                "Content-Type": "application/json",
                api_config.key_header: api_config.key_prefix + api_config.key,
            }
            
            async with aiohttp.ClientSession() as session:
                start = time.time()
                async with session.post(
                    api_config.url,
                    json=payload,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=api_config.timeout)
                ) as resp:
                    data = await resp.json()
                    elapsed_ms = (time.time() - start) * 1000
                    
                    reply = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                    usage = data.get("usage", {})
                    
                    result.status = "OK"
                    result.latency_ms = round(elapsed_ms, 1)
                    result.reply_preview = reply[:100].replace("\n", " ").strip()
                    result.usage = usage
        
        except aiohttp.ClientResponseError as e:
            result.status = f"HTTP_{e.status}"
            result.error = str(e.message)[:200]
        
        except asyncio.TimeoutError:
            result.status = "TIMEOUT"
            result.error = f"Timeout after {api_config.timeout}s"
        
        except Exception as e:
            result.status = "ERROR"
            result.error = f"{type(e).__name__}: {str(e)[:200]}"
        
        return result
    
    def test_all_apis(self, enabled_only: bool = True, 
                     parallel: bool = False) -> List[APIResult]:
        """
        测试所有 API
        
        Args:
            enabled_only: 只测试启用的 API
            parallel: 是否并行测试
        
        Returns:
            List[APIResult] 测试结果列表
        """
        apis = self.config_manager.list_apis(enabled_only=enabled_only)
        
        if not apis:
            print("[INFO] No APIs configured")
            return []
        
        if parallel:
            return asyncio.run(self.test_all_apis_async(apis))
        else:
            return self.test_all_apis_sequential(apis)
    
    def test_all_apis_sequential(self, apis: List[APIConfig]) -> List[APIResult]:
        """顺序测试所有 API"""
        results = []
        total = len(apis)
        
        for i, api_config in enumerate(apis, 1):
            print(f"[{i}/{total}] Testing {api_config.name} ... ", end="", flush=True)
            
            result = self.test_single_api(api_config)
            results.append(result)
            
            if result.status == "OK":
                print(f"[OK] {result.latency_ms}ms | {result.reply_preview[:50]}")
            else:
                err = result.error[:60] if result.error else ""
                print(f"[FAIL] {result.status}: {err}")
        
        return results
    
    async def test_all_apis_async(self, apis: List[APIConfig]) -> List[APIResult]:
        """并行测试所有 API"""
        tasks = [self.test_single_api_async(api) for api in apis]
        results = await asyncio.gather(*tasks)
        return list(results)
    
    def generate_health_report(self, results: List[APIResult]) -> HealthReport:
        """
        生成健康报告
        
        Args:
            results: 测试结果列表
        
        Returns:
            HealthReport 健康报告
        """
        available = [r for r in results if r.is_available]
        unavailable = [r for r in results if not r.is_available]
        
        # 找到最快的 API
        recommended_api = None
        recommended_latency = -1
        if available:
            fastest = min(available, key=lambda x: x.latency_ms)
            recommended_api = fastest.id
            recommended_latency = fastest.latency_ms
        
        return HealthReport(
            timestamp=datetime.now().isoformat(),
            total_apis=len(results),
            available_count=len(available),
            unavailable_count=len(unavailable),
            results=results,
            recommended_api=recommended_api,
            recommended_latency=recommended_latency
        )
    
    def print_summary(self, results: List[APIResult]):
        """打印汇总表格"""
        available = [r for r in results if r.is_available]
        unavailable = [r for r in results if not r.is_available]
        
        print()
        print("=" * 70)
        print(f"  LLM API Health Report | {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)
        print(f"  Total: {len(results)} | Available: [OK] {len(available)} | Failed: [FAIL] {len(unavailable)}")
        print("-" * 70)
        
        # 可用的 API（按响应速度排序）
        if available:
            available_sorted = sorted(available, key=lambda x: x.latency_ms)
            print(f"\n  [OK] Available APIs ({len(available)}):")
            print(f"  {'ID':<22} {'Name':<18} {'Model':<20} {'Latency':>10}")
            print(f"  {'-'*22} {'-'*18} {'-'*20} {'-'*10}")
            for r in available_sorted:
                print(f"  {r.id:<22} {r.name:<18} {r.model:<20} {r.latency_ms:>9.1f}ms")
        
        # 不可用的 API
        if unavailable:
            print(f"\n  [FAIL] Unavailable APIs ({len(unavailable)}):")
            for r in unavailable:
                err = r.error[:50] if r.error else ""
                print(f"    ✗ {r.name}: {r.status} - {err}")
        
        # 推荐配置
        if available:
            fastest = available_sorted[0]
            print(f"\n  >> Recommended (fastest): {fastest.name} ({fastest.latency_ms}ms)")
            print(f"     ID={fastest.id} | Model={fastest.model}")
        
        print()
    
    def output_json(self, report: HealthReport, output_file: str = None):
        """输出 JSON 格式报告"""
        text = json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
        
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(text)
            print(f"[OK] JSON report saved: {output_file}")
        else:
            print(text)
    
    def output_markdown(self, report: HealthReport, output_file: str = None):
        """输出 Markdown 格式报告"""
        available = [r for r in report.results if r.is_available]
        unavailable = [r for r in report.results if not r.is_available]
        available_sorted = sorted(available, key=lambda x: x.latency_ms)
        
        lines = [
            f"# LLM API Health Report",
            f"",
            f"**Date**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"**Total**: {report.total_apis} | **Available**: {report.available_count} | **Failed**: {report.unavailable_count}",
            f"",
            f"## Available APIs ({report.available_count})",
            f"",
            f"| # | Provider | Model | Latency | Preview |",
            f"|---|----------|-------|--------|---------|",
        ]
        
        for i, r in enumerate(available_sorted, 1):
            lines.append(
                f"| {i} | {r.name} | `{r.model}` | **{r.latency_ms}ms** | {r.reply_preview[:40]} |"
            )
        
        if unavailable:
            lines.extend([
                f"",
                f"## Failed APIs ({len(unavailable)})",
                f"",
                f"| Provider | Status | Error |",
                f"|----------|--------|-------|",
            ])
            for r in unavailable:
                err = (r.error or "")[:50].replace("|", "\\|")
                lines.append(f"| {r.name} | `{r.status}` | {err} |")
        
        # 推荐
        if report.recommended_api:
            lines.extend([
                f"",
                f"## Recommended",
                f"",
                f"**Fastest API**: {report.recommended_api} ({report.recommended_latency}ms)",
                f"",
            ])
        
        text = "\n".join(lines) + "\n"
        
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(text)
            print(f"[OK] Markdown report saved: {output_file}")
        else:
            print(text)


# ============================================================
# 全局实例
# ============================================================

_config_manager: Optional[APIConfigManager] = None
_api_tester: Optional[APITester] = None


def get_config_manager(config_path: str = None) -> APIConfigManager:
    """获取配置管理器实例"""
    global _config_manager
    if _config_manager is None:
        _config_manager = APIConfigManager(config_path)
    return _config_manager


def get_api_tester(config_manager: APIConfigManager = None) -> APITester:
    """获取 API 测试器实例"""
    global _api_tester
    if _api_tester is None:
        _api_tester = APITester(config_manager)
    return _api_tester


def check_api_health(enabled_only: bool = True, parallel: bool = True,
                    output_format: str = "summary", 
                    output_file: str = None) -> HealthReport:
    """
    快速检查 API 健康状态
    
    Args:
        enabled_only: 只检查启用的 API
        parallel: 是否并行测试
        output_format: 输出格式（summary/json/markdown）
        output_file: 输出文件（可选）
    
    Returns:
        HealthReport 健康报告
    """
    tester = get_api_tester()
    results = tester.test_all_apis(enabled_only=enabled_only, parallel=parallel)
    report = tester.generate_health_report(results)
    
    if output_format == "summary":
        tester.print_summary(results)
    elif output_format == "json":
        tester.output_json(report, output_file)
    elif output_format == "markdown":
        tester.output_markdown(report, output_file)
    
    return report


# ============================================================
# 工具装饰器
# ============================================================

def api_health_check(enabled_only: bool = True, parallel: bool = True):
    """
    API 健康检查装饰器 - 自动检查 API 可用性
    
    Args:
        enabled_only: 只检查启用的 API
        parallel: 是否并行测试
    
    Example:
        @api_health_check()
        def get_llm_backend():
            # 自动检查并返回可用的最快 API
            return check_api_health(enabled_only=True, parallel=True)
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            # 执行健康检查
            report = check_api_health(enabled_only, parallel)
            
            # 返回可用的 API
            if report.available_count > 0:
                fastest = next(r for r in report.results 
                              if r.id == report.recommended_api)
                return {
                    'available': True,
                    'api_id': fastest.id,
                    'api_name': fastest.name,
                    'model': fastest.model,
                    'latency': fastest.latency_ms
                }
            else:
                return {
                    'available': False,
                    'error': 'No available APIs',
                    'report': report
                }
        
        return wrapper
    
    return decorator


# ============================================================
# 导出
# ============================================================

__all__ = [
    "APIConfig",
    "APIResult",
    "HealthReport",
    "APIConfigManager",
    "APITester",
    "get_config_manager",
    "get_api_tester",
    "check_api_health",
    "api_health_check"
]
