"""
高考志愿填报助手 - 数据模型与异常定义

定义核心业务参数的 dataclass，替代多参数函数签名。
定义统一业务异常类，替代分散的 dict 返回错误。
所有字段均有默认值，支持渐进式迁移。
所有参数类提供 validate() 方法，在使用前可显式校验输入合法性。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# ────────────── 业务异常 ──────────────

class GaokaoError(Exception):
    """高考志愿填报助手统一业务异常基类。

    Attributes:
        message: 人类可读的错误描述
        code:    机器可读的错误码（大写英文字母组合）
        hint:    建议用户如何处理的提示文本
    """

    def __init__(self, message: str, code: str = "GENERAL", hint: str = ""):
        super().__init__(message)
        self.message = message
        self.code = code
        self.hint = hint

    def to_dict(self) -> dict:
        """序列化为前端可直接使用的字典。"""
        return {"error": self.message, "code": self.code, "hint": self.hint}


class ValidationError(GaokaoError):
    """输入校验失败：用户输入参数不合法或不完整。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message, code="VALIDATION", hint=hint)


class DataNotFoundError(GaokaoError):
    """请求的数据不存在：无录取数据、无院校信息等。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message, code="DATA_NOT_FOUND", hint=hint)


class DataSourceError(GaokaoError):
    """数据源错误：联网抓取失败、API 异常、数据格式损坏。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message, code="DATA_SOURCE", hint=hint)


class ExportError(GaokaoError):
    """导出失败：磁盘空间不足、文件被占用、依赖缺失等。"""

    def __init__(self, message: str, hint: str = ""):
        super().__init__(message, code="EXPORT", hint=hint)


# ────────────── 通用校验工具 ──────────────

def _clean_str(val) -> str:
    """安全地将入参转成去空格字符串；None / 非字符串一律返回空串。"""
    if val is None:
        return ""
    if isinstance(val, str):
        return val.strip()
    try:
        return str(val).strip()
    except (ValueError, TypeError):
        return ""


def _coerce_positive_int(val) -> Optional[int]:
    """将入参转为正整数；失败 / 非正数返回 None。"""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    try:
        n = int(val)
        return n if n > 0 else None
    except (ValueError, TypeError):
        return None


def _coerce_non_negative_int(val) -> Optional[int]:
    """将入参转为非负整数；失败返回 None。"""
    if val is None:
        return None
    if isinstance(val, bool):
        return None
    try:
        n = int(val)
        return n if n >= 0 else None
    except (ValueError, TypeError):
        return None


# ────────────── 参数对象 ──────────────

@dataclass
class SearchParams:
    """院校搜索参数。

    调用方传入后，可通过 validate() 清理字段并获得错误列表。
    """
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

    def validate(self) -> list[str]:
        """清理非法字段并返回校验错误列表（空列表表示通过）。"""
        errors: list[str] = []
        self.keyword = _clean_str(self.keyword)
        self.province = _clean_str(self.province)
        self.city = _clean_str(self.city)
        self.nature = _clean_str(self.nature)
        self.level = _clean_str(self.level)
        self.kzy_tag = _clean_str(self.kzy_tag)
        self.f985 = bool(self.f985)
        self.f211 = bool(self.f211)
        self.dual_class = bool(self.dual_class)
        if self.limit is not None:
            n = _coerce_positive_int(self.limit)
            if n is None:
                errors.append(f"搜索上限 limit 须为正整数，当前={self.limit}")
                self.limit = None
            else:
                self.limit = n
        return errors


@dataclass
class PlanParams:
    """方案生成参数。

    仅 province / score 为必填项；rank 提供后自动切换为位次模式。
    """
    province: str = ""
    score: Optional[int] = None
    category: str = ""
    rank: Optional[int] = None
    include_private: Optional[bool] = None
    preferences: Optional[dict] = None
    compare_years: Optional[list] = None

    def validate(self) -> list[str]:
        """校验输入合法性，自动清理字段，返回错误列表。"""
        errors: list[str] = []
        self.province = _clean_str(self.province)
        self.category = _clean_str(self.category) or "物理类"
        if not self.province:
            errors.append("省份不能为空")

        if self.score is None:
            errors.append("分数不能为空")
        else:
            n = _coerce_non_negative_int(self.score)
            # v3.13.95 修复（M-1）：下界从 0 改为 1，与引擎 generate_plan 的
            # 拒绝口径（score<=0 报错）对齐。旧写法 validate 放行 0 分、
            # 引擎却拒绝，破坏"validate 通过即可使用"的约定。
            if n is None or not (1 <= n <= 750):
                errors.append(f"分数须为 1-750 的整数，当前={self.score}")
            else:
                self.score = n

        if self.rank is not None:
            r = _coerce_positive_int(self.rank)
            if r is None:
                errors.append(f"位次须为正整数，当前={self.rank}")
                self.rank = None
            else:
                self.rank = r

        if self.include_private is not None:
            self.include_private = bool(self.include_private)

        if self.preferences is not None and not isinstance(self.preferences, dict):
            errors.append("偏好参数 preferences 须为 dict")
            self.preferences = None

        if self.compare_years is not None:
            if not isinstance(self.compare_years, list):
                errors.append("比对年份 compare_years 须为 list")
                self.compare_years = None
            else:
                cleaned = []
                for y in self.compare_years:
                    yc = _coerce_positive_int(y)
                    if yc is not None and 2000 <= yc <= 2099:
                        cleaned.append(str(yc))
                # v3.13.100 修复（F-14）：全部条目非法时清为 None（"未指定"语义）
                # 而非 []（空列表）。[] 是合法值，会让 engine._merge_plan_params
                # 的 `is not None` 判定采纳它并覆盖位置参数 compare_years，
                # 等效分对比被静默关闭且校验错误用户不可见。
                self.compare_years = cleaned if cleaned else None
        return errors


@dataclass
class ScoreRangeParams:
    """分数范围查询参数。

    upper_offset: 向上浮动的分数偏移（院校去年线上浮）
    lower_offset: 向下浮动的分数偏移（院校去年线下探）
    """
    province: str = ""
    score: Optional[int] = None
    category: str = ""
    upper_offset: Optional[int] = None
    lower_offset: Optional[int] = None
    include_private: Optional[bool] = None
    preferences: Optional[dict] = None

    def validate(self) -> list[str]:
        """校验并清理字段，返回错误列表。"""
        errors: list[str] = []
        self.province = _clean_str(self.province)
        self.category = _clean_str(self.category) or "物理类"
        if not self.province:
            errors.append("省份不能为空")

        if self.score is None:
            errors.append("分数不能为空")
        else:
            n = _coerce_non_negative_int(self.score)
            if n is None or not (0 <= n <= 750):
                errors.append(f"分数须为 0-750 的整数，当前={self.score}")
            else:
                self.score = n

        for name in ("upper_offset", "lower_offset"):
            val = getattr(self, name)
            if val is not None:
                n = _coerce_non_negative_int(val)
                if n is None:
                    errors.append(f"{name} 须为非负整数，当前={val}")
                    setattr(self, name, 0)
                else:
                    setattr(self, name, n)

        if self.include_private is not None:
            self.include_private = bool(self.include_private)
        if self.preferences is not None and not isinstance(self.preferences, dict):
            errors.append("偏好参数 preferences 须为 dict")
            self.preferences = None
        return errors


@dataclass
class ManualRecordParams:
    """手动添加录取记录参数。

    所有必填字段（院校/专业/年份/科类）均可在 validate() 中被检查。
    """
    province: str = "黑龙江"
    year: str = ""
    category: str = ""
    school_name: str = ""
    major_name: str = ""
    min_score: Optional[int] = None
    min_section: Optional[int] = None
    batch: str = "本科批"

    def validate(self) -> list[str]:
        """校验并清理字段，返回错误列表。"""
        errors: list[str] = []
        self.province = _clean_str(self.province) or "黑龙江"
        self.year = _clean_str(self.year)
        self.category = _clean_str(self.category)
        self.school_name = _clean_str(self.school_name)
        self.major_name = _clean_str(self.major_name)
        self.batch = _clean_str(self.batch) or "本科批"

        if not self.year:
            errors.append("年份不能为空")
        else:
            yn = _coerce_positive_int(self.year)
            if yn is None or not (2000 <= yn <= 2099):
                errors.append(f"年份须为 2000-2099 的整数，当前={self.year}")
            else:
                self.year = str(yn)

        if not self.category:
            errors.append("科类不能为空")
        if not self.school_name:
            errors.append("院校名称不能为空")
        if not self.major_name:
            errors.append("专业名称不能为空")

        if self.min_score is None:
            errors.append("分数不能为空")
        else:
            n = _coerce_non_negative_int(self.min_score)
            if n is None or not (0 <= n <= 750):
                errors.append(f"分数须为 0-750 的整数，当前={self.min_score}")
            else:
                self.min_score = n

        if self.min_section is not None:
            n = _coerce_non_negative_int(self.min_section)
            if n is None:
                errors.append(f"位次须为非负整数，当前={self.min_section}")
            else:
                self.min_section = n
        return errors
