# -*- coding: utf-8 -*-
"""DataUpdater 公共基建 —— 常量 / SSL 上下文 / 模块级辅助函数。

v3.13.74 结构重构：原 data_updater.py 单文件 6043 行，其中模块级的常量与
纯函数（省份归一、EOL URL 构造、限速退避、分数/位次解析、记录构建、去重播种）
被 CoreMixin / KzyMixin / EolMixin 等多个 Mixin 共用。此前只能把这些
依赖塞在搬不动的主文件里；本模块把它们下沉为唯一定义点，各 Mixin 星号导入复用。

对外保持向后兼容：data_updater.py 仍会把这些名字 re-export，
既有测试用例（``from gaokao_app.data_updater import _USER_AGENT`` 等）不受影响。
"""

from __future__ import annotations

import http.client
import logging
import ssl
import urllib.parse
import urllib.request
from typing import Callable, Optional

from .config import CRAWL_BASE_URLS, HLJ_PROVINCE_ID

try:
    import orjson  # noqa: F401  # 有条件导入，用于设置 _HAS_ORJSON 标志

    _HAS_ORJSON = True
except ImportError:
    _HAS_ORJSON = False

# 允许 ``from .data_updater_base import *`` 带走下划线开头的私有名：
# 这些名字历史上就是 data_updater 的模块级 API（测试与脚本直接引用）。
__all__ = [
    "logger",
    "_ctx",
    "_USER_AGENT",
    "_EOL_API_SUCCESS",
    "_EOL_API_RATE_LIMIT",
    "_EOL_SPECIAL_PAGE_SIZE",
    "_EOL_SCHOOL_PAGE_SIZE",
    "_CRAWL_YEARS",
    "_CRAWL_YEARS_FULL",
    "_DEFAULT_CRAWL_YEAR",
    "_PROVINCE_NORM",
    "_HEADERS",
    "_EOL_HEADERS",
    "_HAS_ORJSON",
    "_norm_province_key",
    "_rec_eol_school_id",
    "_eol_url",
    "_eol_rate_limit_wait",
    "_eol_parse_score",
    "_eol_special_record",
    "_eol_school_record",
    "_collect_school_names",
    "_seed_mt_dedup",
    "_HTTP_TRANSPORT",
    "_default_http_transport",
    "_http_transport",
    "set_http_transport",
]

logger = logging.getLogger(__name__)


# 始终验证服务器证书；不再支持通过 GAOKAO_SSL_VERIFY 环境变量关闭验证（生产环境强制开启）。
_ctx = ssl.create_default_context()


_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

# ────────────── 可替换的 HTTP 传输层（用于单元测试 mock）──────────────
# 默认使用 urllib.request.urlopen；测试时可通过 set_http_transport 注入 mock，
# 从而在不发起真实 HTTP 请求的情况下单测爬虫逻辑。
_HTTP_TRANSPORT: Optional[Callable] = None


def _default_http_transport(req, timeout: int, context) -> http.client.HTTPResponse:
    """默认 HTTP 传输：urllib.request.urlopen。"""
    return urllib.request.urlopen(req, timeout=timeout, context=context)


def _http_transport(req, timeout: int, context):
    """解析并调用当前的 HTTP 传输函数（默认或注入的 mock）。"""
    transport = _HTTP_TRANSPORT or _default_http_transport
    return transport(req, timeout=timeout, context=context)


def set_http_transport(func: Optional[Callable]) -> None:
    """注入自定义 HTTP 传输函数（用于单元测试 mock）。

    func 签名应与 urllib.request.urlopen 一致：(req, timeout, context) -> response。
    传入 None 可恢复默认的 urllib 传输。
    """
    global _HTTP_TRANSPORT
    _HTTP_TRANSPORT = func


_EOL_API_SUCCESS = "0000"


_EOL_API_RATE_LIMIT = "1069"


_EOL_SPECIAL_PAGE_SIZE = 20


_EOL_SCHOOL_PAGE_SIZE = 100


_CRAWL_YEARS = ["2026", "2025", "2024", "2023", "2022"]


_CRAWL_YEARS_FULL = [2026, 2025, 2024, 2023, 2022, 2021, 2020]


_DEFAULT_CRAWL_YEAR = "2026"


_PROVINCE_NORM = {
    "北京市": "北京",
    "天津市": "天津",
    "上海市": "上海",
    "重庆市": "重庆",
    "北京": "北京",
    "天津": "天津",
    "上海": "上海",
    "重庆": "重庆",
    "河北省": "河北",
    "山西省": "山西",
    "辽宁省": "辽宁",
    "吉林省": "吉林",
    "黑龙江省": "黑龙江",
    "江苏省": "江苏",
    "浙江省": "浙江",
    "安徽省": "安徽",
    "福建省": "福建",
    "江西省": "江西",
    "山东省": "山东",
    "河南省": "河南",
    "湖北省": "湖北",
    "湖南省": "湖南",
    "广东省": "广东",
    "海南省": "海南",
    "四川省": "四川",
    "贵州省": "贵州",
    "云南省": "云南",
    "陕西省": "陕西",
    "甘肃省": "甘肃",
    "青海省": "青海",
    "内蒙古自治区": "内蒙古",
    "内蒙古": "内蒙古",
    "广西壮族自治区": "广西",
    "广西": "广西",
    "西藏自治区": "西藏",
    "西藏": "西藏",
    "宁夏回族自治区": "宁夏",
    "宁夏": "宁夏",
    "新疆维吾尔自治区": "新疆",
    "新疆": "新疆",
    "台湾省": "台湾",
    "台湾": "台湾",
    "香港特别行政区": "香港",
    "香港": "香港",
    "澳门特别行政区": "澳门",
    "澳门": "澳门",
}


def _norm_province_key(name: str) -> str:
    """把任意形态的省份串归一到 31 个省级短名，用于排序 / 分组键比较。

    优先级：① 归一名表精确命中 → ② 剥离行政后缀（容忍地级市、自治州等历史脏值）。

    边界加固：非字符串入参（None / 数字 / 布尔）一律返回空串，与
    ``utils.normalize_province`` 口径一致，避免 ``123.strip`` 穿透到按钮主循环。
    """
    if not isinstance(name, str):
        return ""
    p = name.strip()
    if not p:
        return ""
    hit = _PROVINCE_NORM.get(p)
    if hit:
        return hit
    for suf in ("壮族自治区", "回族自治区", "维吾尔自治区", "自治区", "特别行政区", "省", "市"):
        if p.endswith(suf) and len(p) > len(suf):
            return p[: -len(suf)]
    return p


def _rec_eol_school_id(rec: dict) -> str:
    """读取一条记录里携带的 EOL 院校 ID（eol.cn 自有 id 空间）。

    v3.13.57 起新写入的字段名为 ``eol_school_id``；历史数据写的是 ``school_id``。
    两者都**不是**院校库主键 ``gaokao_school_id``（那才是可用于按校查询的 2896 个 ID），
    原名 ``school_id`` 极易被误当成后者 → 更名并在读写两侧双读兼容。
    """
    if not isinstance(rec, dict):
        return ""
    return str(rec.get("eol_school_id") or rec.get("school_id") or "")


_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": CRAWL_BASE_URLS["kzhiyuan"] + "/",
}


_EOL_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Referer": CRAWL_BASE_URLS["eol_referer"],
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.gaokao.cn",
}


def _eol_url(uri: str, year, page: int, size: int, category: str = "", province_id=None) -> str:
    """构造 EOL(gaokao.cn) 接口 URL。

    :param uri: 接口路径，如 ``apidata/api/gk/score/special``
    :param year: 年份
    :param page: 页码（从 1 开始）
    :param size: 每页条数（special 上限 20、school 上限 100，超限返回空）
    :param category: 科类（物理类/历史类）；为空则不拼该参数
    :param province_id: 省份 ID，默认黑龙江（``HLJ_PROVINCE_ID``）
    """
    url = f"{CRAWL_BASE_URLS['eol_api']}&local_province_id={HLJ_PROVINCE_ID if province_id is None else province_id}&uri={uri}&year={year}&page={page}&size={size}"
    if category:
        url += f"&local_type_name={urllib.parse.quote(category)}"
    return url


def _eol_rate_limit_wait(rate_limits: int) -> int:
    """按累计限速次数返回退避秒数（90s 起线性增长，上限 600s）。"""
    return min(90 * rate_limits, 600)


def _eol_parse_score(item: dict):
    """从 EOL 条目解析 ``(最低分, 最低位次)``。

    分数缺失或非法时返回 ``(None, None)``（调用方应跳过该条）；
    位次缺失属常见情况（部分年份不公布），此时位次为 None 而分数仍有效。
    非 dict 入参（脏数据）按缺分处理，避免 AttributeError。
    """
    if not isinstance(item, dict):
        return None, None
    raw_score = item.get("min")
    if raw_score in ("-", "", None):
        return None, None
    try:
        score = int(raw_score)
    except (ValueError, TypeError):
        return None, None

    raw_rank = item.get("min_section")
    if raw_rank in ("-", "", None, 0):
        return score, None
    try:
        return score, int(raw_rank)
    except (ValueError, TypeError):
        return score, None


def _eol_special_record(item: dict, year, score: int, rank, with_series: bool = True) -> dict:
    """构建专业级(score/special)记录。

    非 dict 入参（脏数据）按空条目处理，保证始终返回 dict 契约。
    """
    if not isinstance(item, dict):
        item = {}
    lt = item.get("local_type_name", "") or ""
    norm_cat = "历史类" if "历史" in lt or "文科" in lt else "物理类"
    yr = str(year)
    rec = {
        "name": item.get("name", "").strip(),
        "major_name": item.get("spname") or item.get("sp_name") or "",
        "min": score,
        "min_section": rank,
        "batch": item.get("local_batch_name", "") or "",
        "year": yr,
        "category": norm_cat,
        "province": "黑龙江",
        "source": "eol_special",
    }
    if with_series:
        rec["scores"] = {yr: score}
        if rank is not None:
            rec["ranks"] = {yr: rank}
    return rec


def _eol_school_record(name: str, year, category: str, score: int, rank, batch: str, with_series: bool = True) -> dict:
    """构建院校级(score/school)记录（专业名固定为“院校分数线”占位）。"""
    yr = str(year)
    rec = {
        "name": name,
        "major_name": "院校分数线",
        "min": score,
        "min_section": rank,
        "batch": batch,
        "year": yr,
        "local_type_name": category,
        "province": "黑龙江",
        "source": "eol_school",
    }
    if with_series:
        rec["scores"] = {yr: score}
        if rank is not None:
            rec["ranks"] = {yr: rank}
    return rec


def _collect_school_names(mt: dict) -> set:
    """汇总专业级结构 ``{年: {科类: [记录]}}`` 中已出现的全部校名。

    根节点非 dict（脏数据/未初始化）时返回空集合，不抛异常。
    """
    names = set()
    if not isinstance(mt, dict):
        return names
    for yd in mt.values():
        if not isinstance(yd, dict):
            continue
        for cat_recs in yd.values():
            if not isinstance(cat_recs, list):
                continue
            for r in cat_recs:
                if isinstance(r, dict):
                    names.add(r.get("name", ""))
    return names


def _seed_mt_dedup(mt: dict) -> dict:
    """按 ``(年, 科类)`` 预先播种专业级去重集合，避免抓取中反复全量扫描。

    根节点非 dict（脏数据/未初始化）时返回空字典，不抛异常。
    """
    dedup = {}
    if not isinstance(mt, dict):
        return dedup
    for yr, yd in mt.items():
        if not isinstance(yd, dict):
            continue
        for c, entries in yd.items():
            if not isinstance(entries, list):
                continue
            dedup[(yr, c)] = {(e.get("name", ""), e.get("major_name", ""), str(e.get("min", "")), e.get("batch", "")) for e in entries if isinstance(e, dict)}
    return dedup
