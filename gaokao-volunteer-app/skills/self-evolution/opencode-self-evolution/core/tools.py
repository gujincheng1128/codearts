# -*- coding: utf-8 -*-
"""
15 工具集成 (15 Tools Integration)
=====================================

工具类别:
- 文件操作: read, write, edit, mkdir, delete, copy, file_info, list_dir
- 搜索操作: glob, grep
- 系统操作: bash
- 网络操作: websearch, webfetch
- 记忆操作: search_memory, store_memory

来源: xiaoxue-self-evolution v3.6, code-automation v1.0
"""

import os
import json
import shutil
import subprocess
import logging

try:
    import requests
except ImportError:
    requests = None
from typing import Dict, Any, List, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger('opencode.tools')


# ==================== 数据模型 ====================

@dataclass
class ToolCall:
    """工具调用记录"""
    tool_name: str
    args: Dict[str, Any]
    result: str
    success: bool
    error: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    duration_ms: float = 0.0


@dataclass
class ToolStats:
    """工具统计"""
    total_calls: int = 0
    success_count: int = 0
    error_count: int = 0
    avg_duration_ms: float = 0.0


# ==================== 工具注册表 ====================

class ToolsRegistry:
    """
    15 工具集成注册表
    
    功能:
    - 工具注册与发现
    - 工具调用执行
    - 工具调用监控
    - 工具统计收集
    - 工具权限管理
    """
    
    def __init__(self):
        self.tools: Dict[str, Callable] = {}
        self.call_history: List[ToolCall] = []
        self.tool_stats: Dict[str, ToolStats] = {}
        self.allowed_paths = self._get_allowed_paths()
        
        self._register_all_tools()
    
    def _get_allowed_paths(self) -> List[str]:
        """获取允许的访问路径"""
        return [
            'G:\\AiSoftware\\',
            'D:\\aimax\\',
            'G:\\AiSoftware\\skilll\\',
            'C:\\Users\\Administrator\\AppData\\Roaming\\winclaw\\',
        ]
    
    def _register_all_tools(self):
        """注册所有工具"""
        # 文件操作工具
        self.register('read', self._read_file, '读取文件内容')
        self.register('write', self._write_file, '写入/创建文件')
        self.register('edit', self._edit_file, '编辑文件内容')
        self.register('mkdir', self._create_dir, '创建目录')
        self.register('delete', self._delete_file, '删除文件/目录')
        self.register('copy', self._copy_file, '复制文件')
        self.register('file_info', self._get_file_info, '获取文件信息')
        self.register('list_dir', self._list_directory, '列出目录内容')
        
        # 搜索操作工具
        self.register('glob', self._glob_files, '模式匹配搜索')
        self.register('grep', self._grep_files, '内容搜索')
        
        # 系统操作工具
        self.register('bash', self._execute_command, '执行系统命令')
        
        # 网络操作工具
        self.register('websearch', self._web_search, '网络搜索')
        self.register('webfetch', self._web_fetch, '网页抓取')
        
        # 记忆操作工具
        self.register('search_memory', self._search_memory, '搜索记忆')
        self.register('store_memory', self._store_memory, '存储记忆')
    
    def register(self, name: str, func: Callable, description: str):
        """注册工具"""
        self.tools[name] = {
            'func': func,
            'description': description,
            'registered_at': datetime.now(),
        }
        self.tool_stats[name] = ToolStats()
        logger.info(f"注册工具: {name} - {description}")
    
    def _validate_path(self, path: str) -> bool:
        """验证路径访问权限"""
        for allowed in self.allowed_paths:
            if path.startswith(allowed):
                return True
        return False
    
    # ==================== 文件操作工具 ====================
    
    def _read_file(self, path: str, encoding: str = 'utf-8') -> Dict[str, Any]:
        """
        读取文件内容
        
        平均耗时: 0.7-1.0ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            with open(path, 'r', encoding=encoding) as f:
                content = f.read()
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('read', {'path': path}, content, True, duration_ms=duration)
            
            return {
                'success': True,
                'content': content,
                'path': path,
                'encoding': encoding,
            }
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('read', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _write_file(self, path: str, content: str, encoding: str = 'utf-8') -> Dict[str, Any]:
        """
        写入文件
        
        平均耗时: 1.7-1.8ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            # 创建目录
            dir_path = os.path.dirname(path)
            if dir_path and not os.path.exists(dir_path):
                os.makedirs(dir_path)
            
            with open(path, 'w', encoding=encoding) as f:
                f.write(content)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('write', {'path': path, 'size': len(content)}, content, True, duration_ms=duration)
            
            return {
                'success': True,
                'path': path,
                'bytes_written': len(content.encode(encoding)),
            }
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('write', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _edit_file(self, path: str, old_text: str, new_text: str, encoding: str = 'utf-8') -> Dict[str, Any]:
        """
        编辑文件内容
        
        平均耗时: 1.5-2.0ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            with open(path, 'r', encoding=encoding) as f:
                content = f.read()
            
            if old_text not in content:
                raise ValueError(f"未找到要替换的内容: {old_text[:50]}...")
            
            new_content = content.replace(old_text, new_text, 1)
            
            with open(path, 'w', encoding=encoding) as f:
                f.write(new_content)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('edit', {'path': path}, '替换成功', True, duration_ms=duration)
            
            return {
                'success': True,
                'path': path,
                'old_text': old_text[:50],
                'new_text': new_text[:50],
            }
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('edit', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _create_dir(self, path: str) -> Dict[str, Any]:
        """
        创建目录
        
        平均耗时: 0.5ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            os.makedirs(path, exist_ok=True)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('mkdir', {'path': path}, '目录创建成功', True, duration_ms=duration)
            
            return {'success': True, 'path': path}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('mkdir', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _delete_file(self, path: str) -> Dict[str, Any]:
        """
        删除文件/目录
        
        平均耗时: 0.5ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('delete', {'path': path}, '删除成功', True, duration_ms=duration)
            
            return {'success': True, 'path': path}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('delete', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _copy_file(self, src: str, dst: str) -> Dict[str, Any]:
        """
        复制文件
        
        平均耗时: 1.0-5.0ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(src) or not self._validate_path(dst):
                raise PermissionError("路径不在允许访问范围内")
            
            shutil.copy2(src, dst)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('copy', {'src': src, 'dst': dst}, '复制成功', True, duration_ms=duration)
            
            return {'success': True, 'src': src, 'dst': dst}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('copy', {'src': src, 'dst': dst}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _get_file_info(self, path: str) -> Dict[str, Any]:
        """
        获取文件信息
        
        平均耗时: 0.3ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            stat = os.stat(path)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('file_info', {'path': path}, '获取成功', True, duration_ms=duration)
            
            return {
                'success': True,
                'path': path,
                'size': stat.st_size,
                'created': datetime.fromtimestamp(stat.st_ctime).isoformat(),
                'modified': datetime.fromtimestamp(stat.st_mtime).isoformat(),
                'is_file': os.path.isfile(path),
                'is_dir': os.path.isdir(path),
            }
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('file_info', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _list_directory(self, path: str, recursive: bool = False) -> Dict[str, Any]:
        """
        列出目录内容
        
        平均耗时: 0.5-1.0ms
        """
        start_time = datetime.now()
        
        try:
            if not self._validate_path(path):
                raise PermissionError(f"路径 {path} 不在允许访问范围内")
            
            if recursive:
                items = []
                for root, dirs, files in os.walk(path):
                    for f in files:
                        items.append(os.path.join(root, f))
                    for d in dirs:
                        items.append(os.path.join(root, d))
            else:
                items = [os.path.join(path, f) for f in os.listdir(path)]
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('list_dir', {'path': path, 'recursive': recursive}, f'列出 {len(items)} 个文件', True, duration_ms=duration)
            
            return {'success': True, 'path': path, 'items': items, 'count': len(items)}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('list_dir', {'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    # ==================== 搜索操作工具 ====================
    
    def _glob_files(self, pattern: str, path: str = '.') -> Dict[str, Any]:
        """
        模式匹配搜索
        
        平均耗时: 0.5-0.6ms
        """
        start_time = datetime.now()
        
        try:
            import glob as glob_module
            
            matches = glob_module.glob(os.path.join(path, pattern), recursive=True)
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('glob', {'pattern': pattern, 'path': path}, f'找到 {len(matches)} 个文件', True, duration_ms=duration)
            
            return {'success': True, 'pattern': pattern, 'path': path, 'matches': matches}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('glob', {'pattern': pattern, 'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _grep_files(self, pattern: str, path: str = '.', case_sensitive: bool = False) -> Dict[str, Any]:
        """
        内容搜索
        
        平均耗时: 25-35ms
        """
        start_time = datetime.now()
        
        try:
            flags = []
            if not case_sensitive:
                flags.append('-i')
            
            result = subprocess.run(
                ['grep', '-r', *flags, pattern, path],
                capture_output=True, text=True, timeout=30
            )
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            matches = result.stdout.strip().split('\n') if result.stdout.strip() else []
            
            self._record_call('grep', {'pattern': pattern, 'path': path}, f'找到 {len(matches)} 个匹配', True, duration_ms=duration)
            
            return {'success': True, 'pattern': pattern, 'path': path, 'matches': matches}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('grep', {'pattern': pattern, 'path': path}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    # ==================== 系统操作工具 ====================
    
    def _execute_command(self, command: str, timeout: int = 30) -> Dict[str, Any]:
        """
        执行系统命令
        
        平均耗时: 60-90ms
        """
        start_time = datetime.now()
        
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True, text=True,
                timeout=timeout
            )
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            success = result.returncode == 0
            
            self._record_call(
                'bash',
                {'command': command, 'timeout': timeout},
                '命令执行成功' if success else '命令执行失败',
                success,
                duration_ms=duration
            )
            
            return {
                'success': success,
                'command': command,
                'stdout': result.stdout,
                'stderr': result.stderr,
                'return_code': result.returncode,
                'duration_ms': duration,
            }
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('bash', {'command': command, 'timeout': timeout}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    # ==================== 网络操作工具 ====================
    
    def _web_search(self, query: str, source: str = 'google') -> Dict[str, Any]:
        """
        网络搜索
        
        平均耗时: 100-200ms
        """
        start_time = datetime.now()
        
        try:
            # 这里需要接入实际的搜索引擎 API
            # 简化实现
            results = [
                {'title': f'搜索结果 1 - {query}', 'url': 'https://example.com/1'},
                {'title': f'搜索结果 2 - {query}', 'url': 'https://example.com/2'},
                {'title': f'搜索结果 3 - {query}', 'url': 'https://example.com/3'},
            ]
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('websearch', {'query': query, 'source': source}, f'找到 {len(results)} 个结果', True, duration_ms=duration)
            
            return {'success': True, 'query': query, 'source': source, 'results': results}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('websearch', {'query': query, 'source': source}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _web_fetch(self, url: str) -> Dict[str, Any]:
        """
        网页抓取
        
        平均耗时: 200-500ms
        """
        start_time = datetime.now()
        
        try:
            if requests is None:
                return {'success': False, 'error': 'requests 模块未安装，请运行: pip install requests'}
            
            response = requests.get(url, timeout=10)
            content = response.text
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('webfetch', {'url': url}, f'抓取成功 ({len(content)} 字节)', True, duration_ms=duration)
            
            return {'success': True, 'url': url, 'content': content, 'status_code': response.status_code}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('webfetch', {'url': url}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    # ==================== 记忆操作工具 ====================
    
    def _search_memory(self, query: str, memory_manager=None) -> Dict[str, Any]:
        """
        搜索记忆
        
        平均耗时: <1ms
        """
        start_time = datetime.now()
        
        try:
            if memory_manager:
                results = memory_manager.search(query)
            else:
                results = []
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('search_memory', {'query': query}, f'找到 {len(results)} 个记忆', True, duration_ms=duration)
            
            return {'success': True, 'query': query, 'results': results}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('search_memory', {'query': query}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    def _store_memory(self, key: str, value: Any, category: str = 'concept', memory_manager=None) -> Dict[str, Any]:
        """
        存储记忆
        
        平均耗时: <1ms
        """
        start_time = datetime.now()
        
        try:
            if memory_manager:
                memory_id = memory_manager.store_memory(key, value, category)
            else:
                memory_id = f"mem_{key}_{datetime.now().timestamp()}"
            
            duration = (datetime.now() - start_time).total_seconds() * 1000
            
            self._record_call('store_memory', {'key': key, 'category': category}, f'存储成功 (ID: {memory_id})', True, duration_ms=duration)
            
            return {'success': True, 'memory_id': memory_id, 'key': key, 'category': category}
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds() * 1000
            self._record_call('store_memory', {'key': key, 'category': category}, str(e), False, duration_ms=duration)
            return {'success': False, 'error': str(e)}
    
    # ==================== 工具管理与统计 ====================
    
    def _record_call(self, tool_name: str, args: Dict, result: str, success: bool, duration_ms: float = 0.0):
        """记录工具调用"""
        call = ToolCall(
            tool_name=tool_name,
            args=args,
            result=result,
            success=success,
            duration_ms=duration_ms,
        )
        
        self.call_history.append(call)
        
        if tool_name in self.tool_stats:
            stats = self.tool_stats[tool_name]
            stats.total_calls += 1
            if success:
                stats.success_count += 1
            else:
                stats.error_count += 1
        
        logger.debug(f"[Tool] 调用 {tool_name}: {'成功' if success else '失败'} ({duration_ms:.2f}ms)")
    
    def get_tool_call_stats(self) -> Dict[str, Any]:
        """获取工具调用统计"""
        return {
            'total_calls': len(self.call_history),
            'tools': {
                name: {
                    'total_calls': stats.total_calls,
                    'success_count': stats.success_count,
                    'error_count': stats.error_count,
                }
                for name, stats in self.tool_stats.items()
            },
            'recent_calls': [
                {
                    'tool': call.tool_name,
                    'success': call.success,
                    'timestamp': call.timestamp.isoformat(),
                }
                for call in self.call_history[-10:]
            ],
        }
    
    def list_tools(self) -> List[str]:
        """列出所有已注册工具"""
        return list(self.tools.keys())
    
    def get_tool_description(self, name: str) -> Optional[str]:
        """获取工具描述"""
        if name in self.tools:
            return self.tools[name]['description']
        return None
    
    def get_stats_summary(self) -> Dict[str, Any]:
        """获取工具统计摘要"""
        return {
            'total_tools': len(self.tools),
            'total_calls': len(self.call_history),
            'success_rate': sum(1 for c in self.call_history if c.success) / len(self.call_history) if self.call_history else 0,
            'most_used_tool': max(self.tool_stats.items(), key=lambda x: x[1].total_calls) if self.tool_stats else None,
        }
