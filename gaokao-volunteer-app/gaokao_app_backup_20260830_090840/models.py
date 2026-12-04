"""
高考志愿填报助手 - 数据模型与异常定义

定义核心业务参数的 dataclass，替代多参数函数签名。
定义统一业务异常类，替代分散的 dict 返回错误。
所有字段均有默认值，支持渐进式迁移。
"""
from __future__ import annotations


from dataclasses import dataclass
from typing import Optional


# ────────────── 业务异常 ──────────────

class GaokaoError(Exception):
    """高考志愿填报助手统一业务异常基类。"""

    def __init__(self, message: str, code: str = "GENERAL", hint: str = ""):
        super().__init__(message)
        self.message = message
        self.code = code
        self.hint = hint

    def to_dict(self) -> dict:
        return {"error": self.message, "code": self.code, "hint": self.hint}


class ValidationError(GaokaoError):
    """输入校验失败。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message, code="VALIDATION", hint=hint)


class DataNotFoundError(GaokaoError):
    """请求的数据不存在。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message, code="DATA_NOT_FOUND", hint=hint)


# ────────────── 参数对象 ──────────────


@dataclass
class SearchParams:
    """院校搜索参数"""
    keyword: str = ""
    province: str = ""
    city: str = ""
    nature: str = ""
    level: str = ""
    f985: bool = False
    f211: bool = False
    dual_class: bool = False
    kzy_tag: str = ""
    limit: Optional[int] = None


@dataclass
class PlanParams:
    """方案生成参数"""
    province: str = ""
    score: Optional[int] = None
    category: str = ""
    rank: Optional[int] = None
    include_private: Optional[bool] = None
    preferences: Optional[dict] = None
    compare_years: Optional[list] = None


@dataclass
class ScoreRangeParams:
    """分数范围查询参数"""
    province: str = ""
    score: Optional[int] = None
    category: str = ""
    upper_offset: Optional[int] = None
    lower_offset: Optional[int] = None
    include_private: Optional[bool] = None
    preferences: Optional[dict] = None


@dataclass
class ManualRecordParams:
    """手动添加录取记录参数"""
    province: str = "黑龙江"
    year: str = ""
    category: str = ""
    school_name: str = ""
    major_name: str = ""
    min_score: Optional[int] = None
    min_section: Optional[int] = None
    batch: str = "本科批"