# -*- coding: utf-8 -*-
"""院校库 3065 校数据补全（v3.13.99）。

三项本地补全，全部"只填缺失、不覆盖已有值"：
  1. department 主管部门编码：教育部2026名单文本 → "1"(教育部直属)/"2"(地方所属)
  2. 裸记录基础信息：教育部名单补 city/city_name/province_name/level/level_name/school_type_name/nature
  3. town_name 区县：从 address 严格正则反解（排除"校区/园区/新区"等误匹配）

安全约束：
  - 主数据 orjson 紧凑原子写（OPT_NON_STR_KEYS + 临时文件 + os.replace）
  - 写前备份 builtin_data_before_enrich_<ts>.json
  - 幂等：重复执行不产生二次变化
  - --apply 才写盘，默认只预览
"""
import os
import re
import sys
import shutil
import tempfile
from datetime import datetime

import orjson

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "builtin_data.json")
MOE = os.path.join(ROOT, "schools_moe_2026.json")

# 区县反解：直接扫描所有"2-4字 + 区/县"候选，取地址中第一个合法行政区。
# 关键：区县名限 2-4 字（"海淀区"/"南岗区"/"海勃湾区"），过长多为"XX片区/园区"拼接。
_DISTRICT_RE = re.compile(r"([\u4e00-\u9fa5]{2,4}(?:区|县))")
_BAD_DISTRICT_SUFFIX = (
    "新区", "园区", "校区", "开发区", "试验区", "风景区", "学区", "经济区",
    "片区", "矿区", "林区", "地区", "自治区", "行政区",
)
# 省级行政区全称/简称，绝不能当区县
_PROVINCE_NAMES = {
    "北京", "天津", "上海", "重庆", "河北", "山西", "辽宁", "吉林", "黑龙江",
    "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南", "湖北", "湖南",
    "广东", "海南", "四川", "贵州", "云南", "陕西", "甘肃", "青海", "台湾",
    "内蒙古", "广西", "西藏", "宁夏", "新疆", "香港", "澳门",
    "北京市", "天津市", "上海市", "重庆市",
}


def _is_missing(v):
    return v is None or v == "" or v == [] or v == {}


def _norm_dept(text):
    """教育部名单主管部门文本 → 主库编码。教育部/中央部委→1，其余→2。"""
    if not text:
        return None
    t = str(text).strip()
    if t == "教育部" or "中央" in t or t in {
        "工业和信息化部", "国家民族事务委员会", "公安部", "司法部",
        "交通运输部", "农业农村部", "国家卫生健康委员会", "中国民用航空局",
    }:
        return "1"
    return "2"


def _clean_district(d):
    """剥离候选中的省/市前缀，返回规范区县名（2-4字）。"""
    if len(d) > 4:
        # 候选过长 = 贪婪带入了"XX市/州"尾部，取最后一级行政区之后的片段
        for sep in ("自治州", "自治区", "市", "州", "省"):
            idx = d.rfind(sep)
            if idx >= 0:
                tail = d[idx + len(sep):]
                if re.fullmatch(r"[\u4e00-\u9fa5]{2,4}(?:区|县)", tail):
                    d = tail
                    break
    if not re.fullmatch(r"[\u4e00-\u9fa5]{2,4}(?:区|县)", d):
        return None
    if any(bad in d for bad in _BAD_DISTRICT_SUFFIX):
        return None
    if d[:-1] in _PROVINCE_NAMES:  # "海南省"/"广西"等省级误匹配
        return None
    if d in ("市辖区", "县", "自治区"):
        return None
    return d


def _extract_district(address):
    """从地址提取真实区县名，失败返回 None。"""
    if not address or not isinstance(address, str):
        return None
    for m in _DISTRICT_RE.finditer(address):
        d = _clean_district(m.group(1))
        if d:
            return d
    return None


def main(apply=False):
    data = orjson.loads(open(DATA, "rb").read())
    moe = {x["name"]: x for x in orjson.loads(open(MOE, "rb").read())["schools"]}
    schools = data["school_database"]["all"]
    by_name = {s["name"]: s for s in schools}

    stats = {"department": 0, "basic": 0, "town_name": 0}
    basic_fields = []
    detail = {"department": [], "basic": [], "town_name": []}

    for s in schools:
        name = s["name"]
        m = moe.get(name)

        # 1) department 编码：只填缺失
        if _is_missing(s.get("department")) and m:
            code = _norm_dept(m.get("department"))
            if code:
                s["department"] = code
                stats["department"] += 1
                if len(detail["department"]) < 6:
                    detail["department"].append((name, m.get("department"), code))

        # 2) 裸记录基础信息：只填缺失，且值来自教育部名单
        if m:
            fill_map = {
                "city": m.get("city"),
                "city_name": m.get("city"),
                "province_name": m.get("province"),
                "level": m.get("level"),
                "level_name": m.get("level"),
                "school_type_name": m.get("level"),
                "nature": m.get("department"),  # 主管部门文本
            }
            changed = False
            for k, v in fill_map.items():
                if _is_missing(s.get(k)) and not _is_missing(v):
                    s[k] = v
                    changed = True
            if changed:
                stats["basic"] += 1
                if len(detail["basic"]) < 6:
                    detail["basic"].append(name)

        # 3) town_name 反解：只填缺失
        if _is_missing(s.get("town_name")):
            d = _extract_district(s.get("address"))
            if d:
                s["town_name"] = d
                stats["town_name"] += 1
                if len(detail["town_name"]) < 6:
                    detail["town_name"].append((name, d))

    print("=== 补全预览（只填缺失）===")
    for k, v in stats.items():
        print(f"  {k}: {v} 校")
    for k in detail:
        print(f"  --- {k} 样本 ---")
        for row in detail[k]:
            print("    ", row)

    if apply:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = os.path.join(ROOT, f"builtin_data_before_enrich_{ts}.json")
        shutil.copy2(DATA, backup)
        print(f"\n备份: {backup}")

        # orjson 紧凑原子写
        fd, tmp = tempfile.mkstemp(dir=ROOT, prefix=".enrich_", suffix=".json")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, DATA)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        print(f"写入完成: {DATA}")
        print(f"新大小: {os.path.getsize(DATA):,} bytes")
    else:
        print("\n[预览模式] 加 --apply 才写盘")


if __name__ == "__main__":
    main(apply="--apply" in sys.argv)
