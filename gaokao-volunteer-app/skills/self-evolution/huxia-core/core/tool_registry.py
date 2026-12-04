# 工具注册表 - huxia-core v2.0
"""
huxia-core 工具注册表 - 融合 evolving-agent 工具注册中心

融合来源:
- evolving-agent: ToolRegistry (统一管理 + Function Calling 支持)
- huxia-core: 现有工具管理框架

核心能力:
- 工具注册：统一管理所有工具函数
- 分类查询：按类别（code/content/health/database/api）筛选
- Schema 生成：自动生成 Function Calling schema
- 工具执行：统一的工具调用接口

版本：v2.0
创建时间：2026-04-20
"""

from typing import Dict, List, Any, Optional, Callable, Tuple
import json
import inspect
import importlib
import pkgutil
from pathlib import Path
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ToolInfo:
    """工具信息"""
    name: str
    func: Callable
    category: str
    doc: str
    schema: Dict[str, Any] = field(default_factory=dict)
    usage_count: int = 0
    success_count: int = 0
    last_used: float = 0.0
    created_at: float = field(default_factory=lambda: datetime.now().timestamp())
    
    def to_dict(self) -> Dict:
        return {
            'name': self.name,
            'category': self.category,
            'doc': self.doc,
            'schema': self.schema,
            'usage_count': self.usage_count,
            'success_count': self.success_count,
            'success_rate': self.success_count / self.usage_count if self.usage_count > 0 else 0,
            'last_used': self.last_used,
            'created_at': self.created_at
        }


class ToolRegistry:
    """
    工具注册中心 - 统一管理所有工具
    
    核心功能:
    1. 工具注册：自动/手动注册工具函数
    2. 分类管理：按类别（code/content/health/database/api）组织
    3. Schema 生成：自动生成 Function Calling schema
    4. 执行监控：统计使用次数、成功率
    5. 动态加载：支持从模块自动发现工具
    """
    
    def __init__(self, tools_dir: str = None):
        self.tools: Dict[str, ToolInfo] = {}
        self.categories: Dict[str, List[str]] = {}  # category -> [tool_names]
        self.tools_dir = Path(tools_dir) if tools_dir else None
        
        # 自动加载工具
        if self.tools_dir and self.tools_dir.exists():
            self._auto_load_tools()
    
    def _auto_load_tools(self):
        """自动加载工具目录下的所有工具"""
        if not self.tools_dir.exists():
            return
        
        # 遍历所有 Python 文件
        for py_file in self.tools_dir.glob("*.py"):
            if py_file.name.startswith('_'):
                continue
            
            try:
                # 动态导入模块
                module_name = py_file.stem
                spec = importlib.util.spec_from_file_location(module_name, py_file)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                
                # 注册模块中的可调用对象
                for name in dir(module):
                    if name.startswith('_'):
                        continue
                    
                    obj = getattr(module, name)
                    if callable(obj) and hasattr(obj, '__doc__'):
                        # 推断类别（从文件名）
                        category = self._infer_category(py_file.stem)
                        self._register_tool(name, obj, category)
            
            except Exception as e:
                print(f"加载工具模块 {py_file.name} 失败：{e}")
    
    def _infer_category(self, filename: str) -> str:
        """从文件名推断类别"""
        filename = filename.lower()
        
        if 'code' in filename or 'debug' in filename:
            return 'code'
        elif 'content' in filename or 'write' in filename:
            return 'content'
        elif 'health' in filename or 'monitor' in filename:
            return 'health'
        elif 'db' in filename or 'database' in filename or 'sql' in filename:
            return 'database'
        elif 'api' in filename or 'http' in filename:
            return 'api'
        elif 'file' in filename:
            return 'file'
        else:
            return 'general'
    
    def register_tool(
        self,
        name: str,
        func: Callable,
        category: str = "general",
        override: bool = False
    ):
        """
        注册工具
        
        Args:
            name: 工具名称
            func: 工具函数
            category: 工具类别（code/content/health/database/api/file/general）
            override: 是否覆盖已存在的同名工具
        """
        # 检查是否已存在
        if name in self.tools and not override:
            print(f"工具 '{name}' 已存在，跳过注册")
            return
        
        # 生成 schema
        schema = self._generate_schema(name, func)
        
        # 创建工具信息
        tool_info = ToolInfo(
            name=name,
            func=func,
            category=category,
            doc=func.__doc__ or '',
            schema=schema
        )
        
        # 注册工具
        self.tools[name] = tool_info
        
        # 更新分类索引
        if category not in self.categories:
            self.categories[category] = []
        
        if name not in self.categories[category]:
            self.categories[category].append(name)
        
        print(f"注册工具：{name} (类别：{category})")
    
    def _generate_schema(self, name: str, func: Callable) -> Dict[str, Any]:
        """
        生成工具 schema（用于 Function Calling）
        
        返回格式:
        {
            "name": "tool_name",
            "description": "工具描述",
            "parameters": {
                "type": "object",
                "properties": {
                    "param1": {"type": "string", "description": "..."},
                    "param2": {"type": "integer", "description": "..."}
                },
                "required": ["param1", "param2"]
            }
        }
        """
        doc = func.__doc__ or ''
        
        # 提取函数签名
        try:
            sig = inspect.signature(func)
        except ValueError:
            sig = None
        
        properties = {}
        required = []
        
        if sig:
            for param_name, param in sig.parameters.items():
                # 跳过 self 和 cls
                if param_name in ('self', 'cls'):
                    continue
                
                # 跳过 *args 和 **kwargs
                if param.kind in (inspect.Parameter.VAR_POSITIONAL, 
                                 inspect.Parameter.VAR_KEYWORD):
                    continue
                
                # 推断类型
                param_type = "string"
                if param.annotation == int:
                    param_type = "integer"
                elif param.annotation == float:
                    param_type = "number"
                elif param.annotation == bool:
                    param_type = "boolean"
                elif param.annotation in (list, List):
                    param_type = "array"
                elif param.annotation in (dict, Dict):
                    param_type = "object"
                elif param.annotation == bytes:
                    param_type = "string"
                    param_type = "string"  # base64 encoded
                
                # 添加描述（从 docstring 提取）
                description = self._extract_param_description(doc, param_name)
                
                properties[param_name] = {
                    "type": param_type,
                    "description": description
                }
                
                # 检查是否必需
                if param.default == inspect.Parameter.empty:
                    required.append(param_name)
        
        return {
            "name": name,
            "description": doc.strip().split('\n')[0] if doc else '',
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required
            }
        }
    
    def _extract_param_description(self, docstring: str, param_name: str) -> str:
        """从 docstring 提取参数描述"""
        if not docstring:
            return ''
        
        # 简单提取 Args 部分
        lines = docstring.split('\n')
        in_args = False
        description = ''
        
        for line in lines:
            stripped = line.strip()
            
            if stripped.lower().startswith('args:'):
                in_args = True
                continue
            
            if in_args:
                if stripped.startswith(('Returns:', 'Raises:', 'Example:')):
                    break
                
                # 检查是否匹配参数名
                if stripped.startswith(f'{param_name}:'):
                    description = stripped[len(param_name) + 1:].strip()
                    break
        
        return description
    
    def execute(self, tool_name: str, **kwargs) -> Tuple[Any, bool]:
        """
        执行工具
        
        Args:
            tool_name: 工具名称
            **kwargs: 工具参数
        
        Returns:
            (结果，是否成功)
        """
        if tool_name not in self.tools:
            raise ValueError(f"工具 '{tool_name}' 未注册")
        
        tool = self.tools[tool_name]
        
        # 更新统计
        tool.usage_count += 1
        tool.last_used = datetime.now().timestamp()
        
        try:
            # 执行工具
            result = tool.func(**kwargs)
            tool.success_count += 1
            return result, True
        
        except Exception as e:
            print(f"执行工具 '{tool_name}' 失败：{e}")
            return {'error': str(e)}, False
    
    async def execute_async(self, tool_name: str, **kwargs) -> Tuple[Any, bool]:
        """异步执行工具"""
        if tool_name not in self.tools:
            raise ValueError(f"工具 '{tool_name}' 未注册")
        
        tool = self.tools[tool_name]
        
        # 更新统计
        tool.usage_count += 1
        tool.last_used = datetime.now().timestamp()
        
        try:
            # 检查是否是异步函数
            if inspect.iscoroutinefunction(tool.func):
                result = await tool.func(**kwargs)
            else:
                result = tool.func(**kwargs)
            
            tool.success_count += 1
            return result, True
        
        except Exception as e:
            print(f"执行工具 '{tool_name}' 失败：{e}")
            return {'error': str(e)}, False
    
    def list_all(self) -> List[str]:
        """列出所有工具名称"""
        return list(self.tools.keys())
    
    def list_tools_with_info(self) -> List[Dict]:
        """列出所有工具及信息"""
        return [tool.to_dict() for tool in self.tools.values()]
    
    def list_categories(self) -> List[str]:
        """列出所有类别"""
        return sorted(self.categories.keys())
    
    def get_by_category(self, category: str) -> List[str]:
        """按类别获取工具名称列表"""
        return self.categories.get(category, [])
    
    def get_by_category_with_info(self, category: str) -> List[Dict]:
        """按类别获取工具信息列表"""
        tool_names = self.categories.get(category, [])
        return [self.tools[name].to_dict() for name in tool_names]
    
    def get_tool(self, name: str) -> Optional[Callable]:
        """获取工具函数"""
        if name not in self.tools:
            return None
        return self.tools[name].func
    
    def get_tool_info(self, name: str) -> Optional[Dict]:
        """获取工具信息"""
        if name not in self.tools:
            return None
        return self.tools[name].to_dict()
    
    def get_schema(self, tool_name: str) -> Dict:
        """获取工具 schema（用于 Function Calling）"""
        if tool_name not in self.tools:
            return {}
        return self.tools[tool_name].schema
    
    def export_schemas(self) -> List[Dict]:
        """导出所有工具的 schema（用于 Function Calling）"""
        return [
            tool.schema
            for tool in self.tools.values()
        ]
    
    def search_tools(self, query: str) -> List[str]:
        """
        搜索工具（基于名称和描述）
        
        Args:
            query: 搜索关键词
        
        Returns:
            匹配的工具名称列表
        """
        query_lower = query.lower()
        matches = []
        
        for name, tool in self.tools.items():
            # 检查名称
            if query_lower in name.lower():
                matches.append(name)
                continue
            
            # 检查描述
            if query_lower in tool.doc.lower():
                matches.append(name)
                continue
        
        return matches
    
    def get_stats(self) -> Dict[str, Any]:
        """获取工具使用统计"""
        total_usage = sum(tool.usage_count for tool in self.tools.values())
        total_success = sum(tool.success_count for tool in self.tools.values())
        
        by_category = {}
        for category, tool_names in self.categories.items():
            category_tools = [self.tools[name] for name in tool_names]
            by_category[category] = {
                'count': len(tool_names),
                'usage': sum(t.usage_count for t in category_tools),
                'success_rate': sum(t.success_count for t in category_tools) / 
                               sum(t.usage_count for t in category_tools) if any(t.usage_count > 0 for t in category_tools) else 0
            }
        
        # 最常用工具
        sorted_tools = sorted(
            self.tools.values(),
            key=lambda t: t.usage_count,
            reverse=True
        )
        top_tools = [t.name for t in sorted_tools[:10]]
        
        return {
            'total_tools': len(self.tools),
            'total_categories': len(self.categories),
            'total_usage': total_usage,
            'total_success': total_success,
            'overall_success_rate': total_success / total_usage if total_usage > 0 else 0,
            'by_category': by_category,
            'top_tools': top_tools
        }
    
    def save_stats(self, filepath: str = None):
        """保存工具统计到文件"""
        if filepath is None:
            filepath = "./data/tool_stats.json"
        
        stats = self.get_stats()
        stats['tools'] = {name: tool.to_dict() for name, tool in self.tools.items()}
        stats['timestamp'] = datetime.now().isoformat()
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)
        
        print(f"工具统计已保存到：{filepath}")
    
    def load_stats(self, filepath: str = None):
        """从文件加载工具统计"""
        if filepath is None:
            filepath = "./data/tool_stats.json"
        
        if not Path(filepath).exists():
            return
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 恢复统计
            for name, tool_data in data.get('tools', {}).items():
                if name in self.tools:
                    self.tools[name].usage_count = tool_data.get('usage_count', 0)
                    self.tools[name].success_count = tool_data.get('success_count', 0)
                    self.tools[name].last_used = tool_data.get('last_used', 0)
            
            print(f"工具统计已从 {filepath} 加载")
        
        except Exception as e:
            print(f"加载工具统计失败：{e}")


# ========== 全局实例 ==========

_registry: Optional[ToolRegistry] = None


def get_registry(tools_dir: str = None) -> ToolRegistry:
    """
    获取全局工具注册表实例
    
    Args:
        tools_dir: 工具目录路径（首次初始化时指定）
    """
    global _registry
    if _registry is None:
        _registry = ToolRegistry(tools_dir)
    return _registry


def register_tool(name: str, func: Callable, category: str = "general"):
    """
    手动注册工具
    
    Args:
        name: 工具名称
        func: 工具函数
        category: 工具类别
    """
    registry = get_registry()
    registry.register_tool(name, func, category)


def execute_tool(tool_name: str, **kwargs) -> Tuple[Any, bool]:
    """
    执行工具
    
    Args:
        tool_name: 工具名称
        **kwargs: 工具参数
    
    Returns:
        (结果，是否成功)
    """
    registry = get_registry()
    return registry.execute(tool_name, **kwargs)


def get_tool(name: str) -> Optional[Callable]:
    """获取工具函数"""
    registry = get_registry()
    return registry.get_tool(name)


# ========== 工具装饰器 ==========

def tool(category: str = "general", name: str = None):
    """
    工具装饰器 - 自动注册工具
    
    Args:
        category: 工具类别
        name: 工具名称（默认使用函数名）
    
    Example:
        @tool(category="code")
        def debug_python(error_log: str) -> str:
            \"\"\"调试 Python 代码错误\"\"\"
            return "分析完成"
    """
    def decorator(func: Callable) -> Callable:
        tool_name = name or func.__name__
        
        # 延迟注册（在第一次导入时注册）
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        
        # 保存元数据
        wrapper._tool_category = category
        wrapper._tool_name = tool_name
        wrapper._tool_func = func
        
        # 自动注册
        try:
            registry = get_registry()
            registry.register_tool(tool_name, func, category)
        except:
            pass  # 注册表未初始化时跳过
        
        return wrapper
    
    return decorator


# ========== 导出 ==========
__all__ = [
    "ToolRegistry",
    "ToolInfo",
    "get_registry",
    "register_tool",
    "execute_tool",
    "get_tool",
    "tool"
]
