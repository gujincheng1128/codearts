"""
高考志愿填报助手 - 工具函数模块

提供纯函数工具：冲稳保分类、省份标准化、模糊查询、历年分数/位次提取、
录取数据去重、省份科类匹配、选科组合键、质量评分、院校标签、
格式化展示（方案/选科/统计计数）、趋势分析。

所有函数均为无副作用纯函数，便于单元测试。
依赖关系：仅依赖 config.py 中的常量，不依赖 engine/data_loader 等模块。
"""
from __future__ import annotations

import re
from collections import OrderedDict
from itertools import permutations
from typing import Optional

from .config import (
    QUALITY_211,
    QUALITY_985,
    QUALITY_LOCAL_CITY,
    SUBJECT_ABBREV,
)

# 东北省会城市集合（用于质量评分加分）
LOCAL_CITIES = frozenset({"哈尔滨", "长春", "沈阳"})

# 地级建制后缀（城市名归一时剥离）——院校库 `city` 存的是规范全称（如「哈尔滨市」）
_CITY_SUFFIXES = ("自治州", "地区", "特别行政区", "自治区", "盟", "市", "州", "县", "区")


def city_key(city) -> str:
    """城市名归一：把「哈尔滨市」→「哈尔滨」，用于 LOCAL_CITIES 等固定集合比对。

    与 `config_region.get_province_full_name`（省份全称）方向相反：这里做**去后缀**。
    幂等：非字符串入参返回 ``""``；已是短名则原样返回。
    """
    if not city or not isinstance(city, str):
        return ""
    t = city.strip()
    for suf in _CITY_SUFFIXES:
        if t.endswith(suf) and len(t) > len(suf):
            t = t[: -len(suf)]
            break
    return t

# 标识字段的「真值」字面量集合
_FLAG_TRUE_LITERALS = frozenset({"1", "True", "true", "yes", "是", "Y", "y", "T", "t"})


def is_flag(value) -> bool:
    """把 985/211/双一流 等标识字段统一转为布尔值 —— **全项目唯一判定入口**。

    必须用它而**不能**直接 `if s.get("f985")`：
    权威源（gaokao.cn）用字符串 ``"1"`` / ``"2"`` 表示是/否，
    而 ``"2"`` 在 Python 里是**非空字符串 = truthy**，
    裸判断会让「否」被当成「是」。

    历史事故：v3.13.58 曾把 ``f985="2"`` 直接写库，
    ``get_school_stats().f985`` 一度变成 2990（全库皆 985）。
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        # 数值容忍浮点误差：0.99 以上亦视为 1
        return value > 0 and abs(value - 1) < 0.01
    return str(value).strip() in _FLAG_TRUE_LITERALS


# 档位下界常量：diff 低于 -RUSH_HARD_FLOOR_RATIO * rush_th 视为无意义冲刺（不予推荐）
_RUSH_HARD_FLOOR_RATIO = 2
# 稳妥档下界常量：diff >= -STABLE_LOWER 即进入稳妥档
_STABLE_LOWER = 5


def _as_finite_number(value) -> Optional[float]:
    """将入参安全转为有限数值；None/bool/字符串/NaN/Inf 一律返回 None。

    bool 是 int 的子类，此处显式排除，避免 True 被当作 1 参与分档。
    """
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        return None
    return value


def safe_div(numerator, denominator, default: float = 0.0) -> float:
    """安全除法：分母为零 / None / 非数值 / 结果为 NaN 时返回 default，绝不抛异常。

    用于替代散落在各处的 ``a / b`` + 前置 ``b > 0`` 守卫，统一除零防护、
    消除重复的边界判断（验证分数的位次比、k 值分类等场景均依赖此函数）。
    """
    num = _as_finite_number(numerator)
    den = _as_finite_number(denominator)
    if num is None or den is None or den == 0:
        return default
    result = num / den
    if result != result or result in (float("inf"), float("-inf")):
        return default
    return result


def classify_tier(diff, rush_th: int = 25, stable_range: int = 20,
                  safe_upper: int = 80) -> Optional[dict]:
    """依据考生分差划分冲/稳/保三档并给出录取概率区间。

    diff = 考生分 - 院校去年最低分，值越大越稳妥。

    档位规则（阈值由参数驱动，支持 IQR 自适应）：
      保：stable_range < diff ≤ safe_upper        概率 90%+
      稳：-STABLE_LOWER ≤ diff ≤ stable_range      概率 80-90%
      冲：-rush_th ≤ diff < -STABLE_LOWER          概率 40-60%
      冲：-rush_th*2 ≤ diff < -rush_th             概率 20-40%
      不推荐：diff > safe_upper 或 diff < -rush_th*2

    注意：三个阈值参数均真实参与判定。默认取值（25/20/80）与历史硬编码行为一致，
    调用方传入 IQR 自适应阈值时，档位边界随之变化。
    """
    value = _as_finite_number(diff)
    if value is None or safe_upper is None:
        return None

    rush = _as_finite_number(rush_th)
    stable = _as_finite_number(stable_range)
    upper = _as_finite_number(safe_upper)
    if rush is None or stable is None or upper is None:
        return None

    hard_floor = -rush * _RUSH_HARD_FLOOR_RATIO

    if value > upper:
        return None
    if value > stable:
        return {"tier": "保", "probability": "90%+"}
    if value >= -_STABLE_LOWER:
        return {"tier": "稳", "probability": "80-90%"}
    if value >= -rush:
        return {"tier": "冲", "probability": "40-60%"}
    if value >= hard_floor:
        return {"tier": "冲", "probability": "20-40%"}
    return None


_PROVINCE_SUFFIXES = ("壮族自治区", "回族自治区", "维吾尔自治区", "自治区", "特别行政区", "省", "市")

def normalize_province(province) -> str:
    """去除省份/直辖市/自治区后缀，返回简称。长后缀优先匹配，避免误切。

    边界加固：非字符串入参（None / 数字 / 布尔等）一律安全转为空串返回，
    避免 ``123.endswith`` 触发 AttributeError 穿透到 GUI 层导致崩溃。
    上游调用方（validate_input / generate_plan / query_schools_by_score_range）
    拿到空串后会按"省份不能为空"给出清晰校验错误。
    """
    if not isinstance(province, str):
        return ""
    if not province:
        return ""
    for suffix in _PROVINCE_SUFFIXES:
        if province.endswith(suffix):
            province = province[: -len(suffix)]
            break
    return province.strip()


def normalize_category(raw) -> str:
    """将各种科类表述统一为 '物理类' 或 '历史类'。

    边界加固：非字符串或空入参一律默认为 '物理类'，
    避免 ``"历史" in 123`` 触发 TypeError 穿透到上层。
    """
    if not isinstance(raw, str) or not raw:
        return "物理类"
    if "历史" in raw or "文科" in raw or "文史" in raw:
        return "历史类"
    return "物理类"


def _find_fuzzy_key(data, key) -> Optional[str]:
    """在 data 的键中查找 key：精确优先，否则双向包含匹配。无匹配返回 None。

    空 data / 空 key / 非字符串 key 一律返回 None，避免 "" 命中任意键造成误匹配。
    """
    if not isinstance(data, dict) or not key or not isinstance(key, str):
        return None
    if key in data:
        return key
    for candidate in data:
        if not candidate or not isinstance(candidate, str):
            continue
        if key in candidate or candidate in key:
            return candidate
    return None


def fuzzy_get(data: dict, key: str, default=None):
    """精确命中后回退到包含匹配，找不到返回 default。空key不触发包含匹配。"""
    matched = _find_fuzzy_key(data, key)
    return data[matched] if matched is not None else default


def fuzzy_match_key(data: dict, category: str) -> str:
    """返回 data 中与 category 匹配的键，无匹配时原样返回 category。空category不触发包含匹配。

    非字符串 category 一律返回 ''（防御：避免非 str 泄漏到下游 dict 键查找）。
    """
    if not isinstance(category, str):
        return ''
    return _find_fuzzy_key(data, category) or category or ''


def get_latest_value(item: dict, dict_key: str, fallback_keys: tuple) -> Optional[int]:
    """从 item 中提取最新年份数值：优先 dict_key 子字典取最大年份，否则回退到 fallback_keys。

    负分数视为无效返回 0；非数字值跳过；空输入返回 None。
    """
    if not isinstance(item, dict):
        return None

    values = item.get(dict_key) or {}
    if isinstance(values, dict) and values:
        try:
            latest_year = max(
                (int(k) for k in values.keys() if str(k).isdigit()),
                default=None,
            )
            if latest_year is not None:
                val = values.get(str(latest_year), values.get(latest_year))
                if isinstance(val, (int, float)):
                    return max(int(val), 0)
        except (ValueError, TypeError):
            pass

    for key in fallback_keys:
        raw = item.get(key)
        if raw is None:
            continue
        try:
            return max(int(float(str(raw).strip())), 0)
        except (ValueError, TypeError):
            continue
    return None


def get_latest_score(item: dict) -> Optional[int]:
    """提取院校历年最低分（最新年份优先）。"""
    return get_latest_value(item, "scores", ("min", "min_score"))


def get_latest_rank(item: dict) -> Optional[int]:
    """提取院校历年最低位次（最新年份优先）。"""
    return get_latest_value(item, "ranks", ("min_section", "min_rank"))


def dedup_admission(data: list) -> list:
    """按 (院校名, 专业组代码, 专业名, 科类) 四元组去重，保留首次出现项。"""
    if not data:
        return []
    seen: set[tuple] = set()
    result: list[dict] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        key = (item.get("name", ""), item.get("group_code", ""),
               item.get("major_name", ""), item.get("local_type_name", ""))
        if key not in seen:
            seen.add(key)
            result.append(item)
    return result


def match_province_category(record: dict, province: str, category: str) -> bool:
    """判断记录是否匹配指定省份与科类；记录字段为空时视为通配。

    v3.13.74 边界加固：``province`` / ``category`` 非字符串（None / 数字）时按
    通配处理而非抛 ``TypeError: 'in <string>' requires string as left operand``
    —— 该异常曾在上层扫描用户导入文件时中断整批记录读取。
    """
    if not isinstance(record, dict):
        return False
    rec_prov = _text(record.get("province"))
    rec_cat = _text(record.get("local_type_name") or record.get("category"))
    if not rec_prov and not rec_cat:
        return True
    p = province if isinstance(province, str) else ""
    c = category if isinstance(category, str) else ""
    # 两侧都参与通配判定：① 记录该字段为空 → 视为通配；
    # ② 查询侧为空（未指定省/科类）→ 视为不加该条件，而不是"必须与空匹配"。
    # 后者会让记录被静默丢弃 —— 比抛异常更难排查。
    match_prov = not rec_prov or not p or p in rec_prov or rec_prov in p
    match_cat = not rec_cat or not c or c in rec_cat or rec_cat in c
    return match_prov and match_cat


# 全排列搜索的选科数上限：4 门 → 24 种排列；超出后仅按原顺序匹配，避免阶乘爆炸
_MAX_PERMUTATION_SUBJECTS = 4


def make_subject_key(subjects) -> str:
    """将选科列表转为简写键，如 ['物理','化学','生物'] -> '物化生'。

    非字符串元素（None/数字）直接跳过，避免切片时抛 TypeError。
    """
    if not subjects:
        return ""
    parts = []
    for subject in subjects:
        if not isinstance(subject, str) or not subject:
            continue
        parts.append(SUBJECT_ABBREV.get(subject, subject[:1]))
    return "".join(parts)


def try_subject_permutations(subject_major: dict, subjects: list) -> Optional[dict]:
    """在 subject_major 表中按选科全排列查找匹配项，命中则返回组合信息。

    命中结果形如 {"subjects": 原始选科, "key": 命中键, ...专业覆盖信息}。
    表内值非字典时跳过，防止 ** 解包非映射对象导致 TypeError。
    """
    if not subjects or not isinstance(subject_major, dict):
        return None

    key = make_subject_key(subjects)
    exact = subject_major.get(key)
    if isinstance(exact, dict):
        return {"subjects": subjects, "key": key, **exact}

    if len(subjects) > _MAX_PERMUTATION_SUBJECTS:
        return None
    for perm in permutations(subjects):
        perm_key = make_subject_key(list(perm))
        matched = subject_major.get(perm_key)
        if isinstance(matched, dict):
            return {"subjects": subjects, "key": perm_key, **matched}
    return None


def compute_quality_score(f985: bool, f211: bool, city: str) -> int:
    """计算院校质量评分：985/211/东北省会城市加权（v3.13.61 起城市项**正式启用**）。

    ⚠️ 历史演进（读懂再改，这是一条踩过三遍的坑）：
    - ``LOCAL_CITIES`` 是无后缀短名（「哈尔滨」），而院校库 ``city`` 是规范全称
      （「哈尔滨市」）→ 直接比对**永远 False**。该 +10 项因此长期**休眠**，
      属于"读一个永远为假的值"族缺陷（不报错、静默不生效）。
    - v3.13.60 引入 ``city_key()`` 归一后技术上可用了，但当时 ``city`` 覆盖率只有
      **51.6%**（1581/3046）—— 若在此覆盖率下启用，只有半边院校能拿到省会加分，
      结果**不公平**，故刻意保持休眠并上报待决。
    - v3.13.61 先把 ``city`` 覆盖率补到 **~95%+**（gaokao.cn 详情源），用户拍板启用，
      才把它打开。**「启用一个权重」的前提是「该权重的输入字段覆盖率足够」。**

    影响（已知并接受）：这是 ``_sort_tiers`` 里稳/保档的次级排序键，且排序发生在
    按档截断**之前** → 会**改变方案成员**（东北三省省会院校上移）。
    若要回退：把 ``city_hit`` 重新置为 ``False`` 即可，其余代码无需改动。
    """
    _city_key = city_key(city)            # 归一后的城市短名（「哈尔滨市」→「哈尔滨」）
    city_hit = _city_key in LOCAL_CITIES  # ← v3.13.61 启用（前提：city 覆盖率已补齐）
    return (
        (QUALITY_985 if f985 else 0)
        + (QUALITY_211 if f211 else 0)
        + (QUALITY_LOCAL_CITY if city_hit else 0)
    )


# 院校库状态标签（v3.13.58 起）：**非「正常」**的院校用状态替代星级标签，
# 避免用户把已停办/已更名院校误当在招院校填报。
SCHOOL_STATUS_LABELS = ("已停办", "已更名", "无数据", "活校·待拆分")

# 「无 gaokao_school_id」的**在招**院校标记（v3.13.61 起）。
# 权威源 static-data.gaokao.cn 的 ``list.json`` 实测**不是全量**
# （军校内部院校、部分分校区/成人高校均未收录），但这些院校在 kzhiyuan 投档数据里
# **真实出现且在招** —— 与上面四型「非正常」有本质区别，因此：
#   * 取值域并入 ``ALL_SCHOOL_STATUSES``（供「无ID必有说明」不变量断言）；
#   * **不**并入 ``SCHOOL_STATUS_LABELS`` → 不触发 ⚠、不顶替 985/211 标签、
#     不计入 ``abnormal_count``（它们是活校）。
SCHOOL_STATUS_NO_SOURCE_ID = "活跃·源无ID"

# 全部合法 school_status 取值（含「正常在招但源未收录」）。
ALL_SCHOOL_STATUSES = SCHOOL_STATUS_LABELS + (SCHOOL_STATUS_NO_SOURCE_ID,)

# 办学类别（v3.13.61 起）：学校**正常在招**，只是类别特殊 → **与 985/211 并存展示**
# （如「军事院校/985/211」），不像 school_status 那样整体顶替。
# 军校/武警院校不参加普通批投档，考生极易误填，故显式标注。
SCHOOL_CATEGORY_MILITARY = "军事院校"


def build_school_tags(s: dict, include_dual: bool = False) -> str:
    """生成院校标签字符串，如 '985/211'、'双一流/985/211' 或 '军事院校/985/211'。

    优先级：``school_status``（非正常状态，整体顶替）
            → ``school_category``（特殊类别，**前置叠加**）
            → 双一流 / 985 / 211 / kzy_tags → 「普通」。

    v3.13.74 边界加固：非 dict 入参（None / 字符串 / 列表）返回 ``"普通"``。
    院校查不到时上层常把 ``None`` 直接传进来，此前会抛
    ``AttributeError: 'NoneType' object has no attribute 'get'`` 并穿透到 GUI。
    """
    if not isinstance(s, dict):
        return "普通"
    status = s.get("school_status")
    if status in SCHOOL_STATUS_LABELS:
        return status
    parts = []
    if _text(s.get("school_category")):
        parts.append(_text(s.get("school_category")))
    if include_dual and is_flag(s.get("dual_class")):
        parts.append("双一流")
    if is_flag(s.get("f985")):
        parts.append("985")
    if is_flag(s.get("f211")):
        parts.append("211")
    if len(parts) == 0:
        kzy_tags = s.get("kzy_tags", [])
        if kzy_tags:
            parts.extend(kzy_tags[:3])
    return "/".join(parts) if parts else "普通"


def build_school_tag_symbol(s: dict) -> str:
    """院校标签符号：985→★，211→◆，非正常状态→⚠，军事院校→✦，其余→空格。

    v3.13.74 边界加固：非 dict 入参返回空格（与「无标记」同口径），不再抛
    ``AttributeError`` —— 表格单元格渲染时不允许因单条脏数据中断整张表。
    """
    if not isinstance(s, dict):
        return " "
    if s.get("school_status") in SCHOOL_STATUS_LABELS:
        return "⚠"
    if is_flag(s.get("f985")):
        return "★"
    if is_flag(s.get("f211")):
        return "◆"
    return "✦" if _text(s.get("school_category")) else " "


def _pos_int(value) -> int:
    """安全取正整数字段；非数字/空/负数一律返回 0（表示"无数据"）。"""
    if value is None or isinstance(value, bool):
        return 0
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return n if n > 0 else 0


def _text(value) -> str:
    """安全取字符串字段：非字符串（含数值/布尔/容器）一律返回空串。

    展示层绝不能因为数据里混进一个 int 就抛 ``AttributeError`` 穿透到 GUI。
    """
    if isinstance(value, str):
        return value.strip()
    return ""


_FOUNDED_YEAR_RE = re.compile(r"^(\d{4})")
_FOUNDED_YEAR_MIN, _FOUNDED_YEAR_MAX = 1800, 2026


def parse_founded_year(value) -> int:
    """从 ``create_date`` 之类的值解析建校年份；不可解析或超范围返回 0。

    容忍 ``"2005"`` / ``"1952-10-25"`` / ``"1952/10/25"`` / ``1952``；
    ``"0"`` / ``""`` / 非法串 → 0（表示"无数据"，而非公元 0 年）。
    Range 校验 ``1800..2026``，越界视为脏值丢弃。
    """
    if value is None or isinstance(value, bool):
        return 0
    m = _FOUNDED_YEAR_RE.match(str(value).strip())
    if not m:
        return 0
    y = int(m.group(1))
    return y if _FOUNDED_YEAR_MIN <= y <= _FOUNDED_YEAR_MAX else 0


def parse_former_names(s: dict) -> list:
    """解析院校的**曾用名**列表 —— 全项目唯一入口。

    v3.13.61 新增。合并三个来源并去重、剔除与现名相同者：
      - ``old_name``    —— gaokao.cn 详情源，逗号分隔可含多个
                          （如「天水师范高等专科学校,天水师范学院」）
      - ``bdold_name``  —— 更早的旧名（如「防灾科技学院,华北科技学院」）
      - ``former_names`` —— 本项目显式补充的别名（list）

    ⚠️ **为什么需要它**：院校库的权威源（gaokao.cn list.json，2991 所）只收录
    **现名**，而黑龙江投档数据横跨多年、用的是**当年的旧名**。旧名在库里查不到 →
    ``engine._school_name_map`` 命中不到 → 城市 / 985 / 建校年份 / 排名**全部取不到**，
    且**静默无提示**。实测黑龙江有 **50 余个旧名**属此类（湖州师范学院→湖州师范大学、
    华北科技学院→应急管理大学、南昌工程学院→江西水利电力大学 …）。
    修法是**别名映射**（旧名 → 库内条目），**不是**新增重复条目。
    """
    name = _text(s.get("name")) if isinstance(s, dict) else ""
    out, seen = [], set()
    if not isinstance(s, dict):
        return out
    for key in ("old_name", "bdold_name"):
        raw = _text(s.get(key))
        if not raw:
            continue
        for part in raw.replace("，", ",").replace("、", ",").split(","):
            p = part.strip()
            if p and p != name and p not in seen:
                seen.add(p)
                out.append(p)
    extra = s.get("former_names")
    if isinstance(extra, (list, tuple)):
        for p in extra:
            p = _text(p)
            if p and p != name and p not in seen:
                seen.add(p)
                out.append(p)
    return out


# 社会排名体系（v3.13.61）：按「展示优先级」排列，越靠前越权威。
# ``rank_eol``（中国教育在线）放最后但在**覆盖率**上是高职/职业本科的唯一来源，
# 故 `has_rank` 口径与 `build_school_facts` 都必须把它算进去。
RANK_SYSTEMS = (
    ("rank_ruanke", "软科", "软科"),
    ("rank_xyh", "校友会", "校友会"),
    ("rank_qs", "QS", "QS"),
    ("rank_us", "USNews", "USNews"),
    ("rank_eol", "教育在线", "教在线"),
)


def primary_rank(s: dict) -> tuple:
    """取院校**最优先可用**的社会排名，返回 ``(体系名, 名次)``；无则 ``("", 0)``。

    优先级见 ``RANK_SYSTEMS``。用于列表/表格这类**只能放一格**的场景；
    详情展示请用 ``build_school_facts``（会并列全部体系）。

    ⚠️ 不要直接读 ``rank_ruanke`` 当唯一排名 —— 高职院校只有 ``rank_eol`` 有值。

    v3.13.74 边界加固：非 dict 入参返回 ``("", 0)``（与「无排名」同口径）。
    """
    if not isinstance(s, dict):
        return "", 0
    for key, label, _short in RANK_SYSTEMS:
        n = _pos_int(s.get(key))
        if n:
            return label, n
    return "", 0


def build_school_facts(s: dict) -> list:
    """汇总院校的**真实可展示事实**（有数据才产出条目，无数据静默不显示）。

    返回 ``[(标签, 值), ...]``，由各展示层自行拼接分隔符。

    v3.13.61 新增展示项：``rank_eol``（教育在线排名，高职覆盖最好）、
    ``num_academician``（院士）、``school_category``（办学类别，如军事院校）、
    曾用名（``old_name`` / ``bdold_name``，见 ``parse_former_names``）。

    ⚠️ 刻意**不包含** ``discipline_assessment``（学科评估）：该字段全项目
    0/3046 从未有数据、也无任何可采集源（kzhiyuan / gaokao.cn 均不提供），
    属历史遗留死键。学科实力统一用 ``num_doctor``（博士点）/``num_master``（硕士点）
    /``num_subject``（学科数）表达 —— 这三个字段来自 gaokao.cn 详情源。
    新增展示项时请先确认字段在 ``school_database.all`` 中**实际存在**，
    否则读一个永远不存在的键与读一个永远为假的值，界面上都是静默不显示。
    """
    facts = []

    # 防御性入口：与 parse_former_names / build_school_tags 保持一致，
    # 非字典输入（None/字符串/列表等）一律视为无事实，返回空列表而非抛 AttributeError。
    if not isinstance(s, dict):
        return facts

    fy = parse_founded_year(s.get("founded_year")) or parse_founded_year(s.get("create_date"))
    if fy:
        facts.append(("建校年份", f"{fy} 年"))

    code = _pos_int(s.get("kzy_code"))
    rank = _pos_int(s.get("kzy_rank"))
    if code:
        v = f"掌上志愿码 {code}"
        if rank:
            v += f"  ·  掌上志愿排名 第 {rank} 名"
        facts.append(("院校编号", v))

    doc, mas, sub = (_pos_int(s.get("num_doctor")), _pos_int(s.get("num_master")),
                     _pos_int(s.get("num_subject")))
    seg = []
    if doc:
        seg.append(f"博士点 {doc}")
    if mas:
        seg.append(f"硕士点 {mas}")
    if sub:
        seg.append(f"学科数 {sub}")
    aca = _pos_int(s.get("num_academician"))
    if aca:
        seg.append(f"院士 {aca}")
    if seg:
        facts.append(("学科规模", "  ·  ".join(seg)))

    # 社会排名：多体系并列（各体系口径不同，**分别标注体系名**，不混算成"综合排名"）
    # v3.13.61：新增 ``rank_eol``（中国教育在线）—— 该体系对**高职/职业本科覆盖最好**，
    # 是「排名」覆盖率从 45.9% 提到 ~95% 的关键一环。
    rk = []
    for key, label, _short in RANK_SYSTEMS:
        r = _pos_int(s.get(key))
        if r:
            rk.append(f"{label} 第 {r}")
    if rk:
        facts.append(("社会排名", "  ·  ".join(rk)))

    # 办学类别（v3.13.61）：军事院校等特殊类别，非"状态"（学校正常在招），
    # 单独成项，避免与 school_status（已停办/已更名）混淆。
    cat = _text(s.get("school_category"))
    if cat:
        facts.append(("办学类别", cat))

    # 曾用名（v3.13.61）：投档数据用旧名、库内只有新名 → 展示曾用名便于用户对照。
    olds = parse_former_names(s)
    if olds:
        facts.append(("曾用名", "  ·  ".join(olds[:4])))

    area = _pos_int(s.get("area"))
    if area:
        facts.append(("占地面积", f"{area} 亩"))

    city = _text(s.get("city")) or _text(s.get("city_name"))
    town = _text(s.get("town_name"))
    if city:
        facts.append(("所在城市", f"{city}{(' ' + town) if town else ''}"))

    pc = _text(s.get("postcode"))
    if pc:
        facts.append(("邮编", pc))
    mail = _text(s.get("email"))
    if mail:
        facts.append(("邮箱", mail))

    return facts


# ═══════════════ 格式化展示工具 ═══════════════

def format_subject_result(subjects: list, result: dict) -> str:
    """格式化选科-专业对照分析结果为文本。"""
    text = (f"═══════════════════════════════════════════\n"
            f"  选科-专业对照分析\n"
            f"════════════════════════════════════════════\n"
            f"选科组合: {' + '.join(subjects)}\n"
            f"简写: {result.get('key', '')}\n"
            f"专业覆盖率: {result.get('coverage', '未知')}\n\n"
            f"可报专业方向:\n")
    for m in result.get("majors", []):
        text += f"  ● {m}\n"
    if result.get("restricted"):
        text += "\n受限专业:\n"
        for r in result["restricted"]:
            text += f"  ✗ {r}\n"
    text += ("\n════════════════════════════════════════════\n"
             "提示: 各校具体选科要求以招生章程为准\n"
             "════════════════════════════════════════════\n")
    return text


def format_tier(tier_name: str, items: list, prob_range: str,
                tag_builder=None, max_display: int = 20,
                compare_years: Optional[list] = None) -> str:
    """格式化冲/稳/保某一档的院校列表为文本表格，显示院校-专业组-专业及对比年分数。"""
    cmp_years = compare_years or []
    cmp_headers = "".join(f"│ {y[-2:]}年 " for y in cmp_years)

    text = f"{tier_name}（录取概率 {prob_range}）共 {len(items)} 条\n"
    text += f"┌────┬────────────────────────┬────────────────────────┬──────┬──────┬────────┬──────┬──────{cmp_headers}│\n"
    header = f"│ #  │ 院校                   │ 专业组/专业            │ 代码 │ 分差 │ 概率   │ 城市 │ 性质 {cmp_headers}│\n"
    text += header
    text += f"├────┼────────────────────────┼────────────────────────┼──────┼──────┼────────┼──────┼──────{cmp_headers}│\n"
    for i, s in enumerate(items[:max_display], 1):
        # 全部字段先 str() 归一，避免条目字段为 None/数字等非字符串时切片触发 TypeError
        name = str(s.get("school", "未知"))[:22].ljust(22)
        tag = tag_builder(s) if tag_builder else " "
        code = str(s.get("school_code", ""))[:4].ljust(4)
        diff = format_diff(s.get('diff', 0), s.get('rank_ratio'), compact=True).rjust(4)
        prob = str(s.get("probability", ""))[:6].ljust(6)
        city = str(s.get("city", ""))[:4].ljust(4)
        nat = str(s.get("nature", ""))[:4].ljust(4)
        group_str = str(s.get("group", ""))[:22].ljust(22)
        scores = s.get("scores", {}) or {}
        cmp_vals = ""
        for y in cmp_years:
            v = scores.get(y, "")
            cmp_vals += f"│ {str(v)[:4]:>4} "
        text += f"│ {i:2d} │{tag}{name}│ {group_str}│ {code}│ {diff}│ {prob}│ {city}│ {nat}{cmp_vals}│\n"
        if s.get("major"):
            major_str = f"  {str(s.get('major', ''))}"[:22].ljust(22)
            cmp_empty = "".join("│      " for _ in cmp_years)
            text += f"│    │                        │ {major_str}│      │      │        │      │      {cmp_empty}│\n"
    text += f"└────┴────────────────────────┴────────────────────────┴──────┴──────┴────────┴──────┴──────{cmp_headers}┘\n\n"
    return text


def count_user_records(user_adm: dict) -> int:
    """统计用户导入数据条数（支持 list 与 dict 嵌套结构）。"""
    if not user_adm or not isinstance(user_adm, dict):
        return 0
    total = 0
    for cats in user_adm.values():
        if isinstance(cats, list):
            total += len(cats)
        elif isinstance(cats, dict):
            total += sum(len(v) for v in cats.values() if isinstance(v, list))
    return total


def count_plan_records(plans: dict) -> int:
    """统计招生计划条数，结构为 plans[prov][year][cat] = [records]。

    兼容 cat 节点为 list 或 dict 的非常规情况，仅累计 list 节点长度。
    """
    if not isinstance(plans, dict):
        return 0
    total = 0
    for prov_data in plans.values():
        if not isinstance(prov_data, dict):
            continue
        for year_data in prov_data.values():
            if not isinstance(year_data, dict):
                continue
            for cat_data in year_data.values():
                if isinstance(cat_data, list):
                    total += len(cat_data)
                elif isinstance(cat_data, dict):
                    total += sum(len(v) for v in cat_data.values() if isinstance(v, list))
    return total


def analyze_trend(years: list, values: list, data_type: str) -> str:
    """分析历年数据趋势（分数或位次），返回趋势描述文本。

    years     : 年份列表（按时间顺序）
    values    : 对应年份的值列表
    data_type : "分数" 或 "位次"

    返回示例："持续上升（2023~2025：480~520，波动40分）"
    """
    if not years or not values or len(values) < 2:
        return "数据不足"

    try:
        numeric_values = []
        valid_years = []
        for i, v in enumerate(values):
            if v is not None:
                try:
                    numeric_values.append(int(v))
                    valid_years.append(years[i])
                except (ValueError, TypeError):
                    continue
        if len(numeric_values) < 2:
            return "数据不足"

        diffs = [numeric_values[i + 1] - numeric_values[i] for i in range(len(numeric_values) - 1)]
        avg_diff = sum(diffs) / len(diffs)

        if data_type == "位次":
            avg_diff = -avg_diff

        if avg_diff > 5:
            trend = "持续上升"
        elif avg_diff > 1:
            trend = "缓慢上升"
        elif avg_diff > -1:
            trend = "基本稳定"
        elif avg_diff > -5:
            trend = "缓慢下降"
        else:
            trend = "持续下降"

        max_val = max(numeric_values)
        min_val = min(numeric_values)
        range_val = max_val - min_val

        unit = "分" if data_type == "分数" else "位"
        return f"{trend}（{valid_years[0]}~{valid_years[-1]}：{min_val}~{max_val}，波动{range_val}{unit}）"
    except (ValueError, TypeError, IndexError):
        return "数据异常"


def format_diff(diff, rank_ratio=None, *, compact: bool = False) -> str:
    """统一安全格式化分差文本（位次比优先，否则按分差）。

    归一化原先散落在三处的分差格式化逻辑（format_diff_str / format_tier
    内联块 / exporter._fmt_diff），避免各写一套导致格式不一致：
      - rank_ratio 存在时优先展示位次比（表格用 compact='R12.3'，文本用'位次比12.34'）
      - int 分差显示带符号整数（如 +12），float 显示一位小数（+12.3）
      - None / 布尔 / 非法值一律返回 '-'，绝不抛异常
    """
    if rank_ratio:
        try:
            return f"R{rank_ratio:.1f}" if compact else f"位次比{rank_ratio:.2f}"
        except (TypeError, ValueError):
            pass
    if diff is None or isinstance(diff, bool):
        return "-"
    if isinstance(diff, int):
        return f"{diff:+d}"
    try:
        return f"{float(diff):+.1f}"
    except (TypeError, ValueError):
        return "-"


def format_diff_str(entry: dict) -> str:
    """安全格式化方案条目的分差文本（位次比优先，否则按分差）。委托给 format_diff。"""
    if not isinstance(entry, dict):
        return "-"
    return format_diff(entry.get("diff"), entry.get("rank_ratio"))


# 专业索引缓存上限：超出后淘汰最旧条目，避免长会话下内存无界增长
_MAJOR_CACHE_MAX = 8
# 有序字典实现简易 LRU：命中时移到末尾，淘汰时弹出队首
_major_data_cache: "OrderedDict[tuple, dict]" = OrderedDict()


def clear_major_data_cache():
    """清除专业数据缓存（数据重载后调用）。"""
    _major_data_cache.clear()


def _major_cache_key(mt_data) -> tuple:
    """构造专业索引缓存键：对象标识 + 顶层键集合。

    单独用 id() 可能因对象销毁后地址复用而误命中陈旧索引；
    单独用 keys 则数据内容更新后无法感知。三者组合兼顾正确性与失效灵敏度。
    """
    if not isinstance(mt_data, dict):
        return ()
    try:
        return (id(mt_data), tuple(sorted(str(k) for k in mt_data)))
    except Exception:
        return ()


def _build_major_index(mt_data: dict) -> dict:
    """扫描 major_toudang，构建 {院校名: {专业名: {years, categories}}} 倒排索引。"""
    index: dict = {}
    for year, cat_map in mt_data.items():
        if not isinstance(year, str) or not isinstance(cat_map, dict):
            continue
        for cat, items in cat_map.items():
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                name = item.get("name", "")
                major_name = item.get("major_name", "")
                school_entry = index.setdefault(name, {})
                major_entry = school_entry.get(major_name)
                if major_entry is None:
                    major_entry = {"years": {}, "categories": set()}
                    school_entry[major_name] = major_entry
                major_entry["years"][year] = {
                    "min": item.get("min", 0),
                    "min_section": item.get("min_section", 0),
                    "category": cat,
                }
                major_entry["categories"].add(cat)
    return index


def extract_major_data(school_name: str, mt_data: dict) -> dict:
    """从 major_toudang 中提取指定院校的专业历年数据（带 LRU 索引缓存）。

    首次访问按 (院校名, 专业名) 建倒排索引，后续查询 O(1) 命中；
    mt_data 被替换或内容变化时缓存键自动改变，不会返回陈旧数据。
    """
    if not isinstance(mt_data, dict) or not mt_data:
        return {}

    cache_key = _major_cache_key(mt_data)
    index = _major_data_cache.get(cache_key)
    if index is None:
        index = _build_major_index(mt_data)
        _major_data_cache[cache_key] = index
        while len(_major_data_cache) > _MAJOR_CACHE_MAX:
            _major_data_cache.popitem(last=False)
    else:
        # 命中后刷新访问顺序，保持 LRU 语义
        _major_data_cache.move_to_end(cache_key)

    return index.get(school_name, {}) if isinstance(index, dict) else {}


def dedup_admission_batch(data: list, batch_size: int = 10000) -> list:
    """分批去重：将大数据集按批次处理，避免内存峰值。
    
    Args:
        data: 录取数据列表，每项应为包含院校/专业信息的字典
        batch_size: 每批处理的最大记录数，建议 10000
    
    Returns:
        去重后的数据列表
    """
    if not data:
        return []
    seen: set[tuple] = set()
    result: list[dict] = []
    # Process in batches to limit memory usage
    for i in range(0, len(data), batch_size):
        batch = data[i:i + batch_size]
        for item in batch:
            if not isinstance(item, dict):
                continue
            key = (item.get("name", ""), item.get("group_code", ""),
                   item.get("major_name", ""), item.get("local_type_name", ""))
            if key not in seen:
                seen.add(key)
                result.append(item)
    return result


def build_school_tags_batch(schools: list[dict], batch_size: int = 10000, include_dual: bool = False) -> list[str]:
    """分批构建院校标签：避免一次性处理大量院校导致内存压力。
    
    Args:
        schools: 院校字典列表
        batch_size: 每批处理的数量
        include_dual: 是否包含双一流标识
    
    Returns:
        标签字符串列表，每个元素对应一个院校
    """
    from .utils import build_school_tags
    
    tags: list[str] = []
    for i in range(0, len(schools), batch_size):
        batch = schools[i:i + batch_size]
        for school in batch:
            tags.append(build_school_tags(school, include_dual=include_dual))
    return tags


def safe_div_batch(numerators: list, denominators: list, default: float = 0.0, batch_size: int = 10000) -> list[float]:
    """分批安全除法：避免大列表运算导致的内存峰值。
    
    Args:
        numerators: 分子列表
        denominators: 分母列表
        default: 默认返回值（当分母为0或无效时）
        batch_size: 每批处理的数量
    
    Returns:
         quotient 列表
    """
    from .utils import safe_div
    
    results: list[float] = []
    for i in range(0, max(len(numerators), len(denominators)), batch_size):
        batch_n = numerators[i:i + batch_size] if i < len(numerators) else []
        batch_d = denominators[i:i + batch_size] if i < len(denominators) else []
        for n, d in zip(batch_n, batch_d, strict=False):
            results.append(safe_div(n, d, default))
    return results
