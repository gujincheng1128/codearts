# -*- coding: utf-8 -*-
"""
省级教育考试院官网配置
用于 admission_plans (招生计划) 和 score_tables (一分一段表) 爬虫
数据来源: gk100.com 汇总 + 各省官网验证
"""

PROVINCIAL_EXAM_AUTHORITIES = {
    # 3+3 省份
    "北京": {
        "name": "北京教育考试院",
        "url": "https://www.bjeea.cn",
        "score_table_url": "https://www.bjeea.cn/html/gkgz/tzgg/2025/0625/87165.html",
        "score_table_pdf": "https://www.bjeea.cn/uploads/soft/250625/172-2506250Q456.pdf",
        "admission_plan_url": "https://www.bjeea.cn/html/gkgz/tzgg/2026/0625/87165.html",  # 待更新2026版
        "category": "3+3",
        "categories": ["综合"],
    },
    "天津": {
        "name": "天津市教育招生考试院",
        "url": "http://www.zhaokao.net",
        "score_table_url": "http://www.zhaokao.net/zkzx/system/2026/06/23/030009893.shtml",
        "score_table_pdf": "http://www.zhaokao.net/gkck/doc/003/000/115/00300011511_809a8ff0.pdf",
        "admission_plan_url": "http://www.zhaokao.net/zkzx/system/2026/06/23/030009893.shtml",
        "category": "3+3",
        "categories": ["综合"],
    },
    "上海": {
        "name": "上海市教育考试院",
        "url": "https://www.shmeea.edu.cn",
        "score_table_url": "https://www.shmeea.edu.cn/download/20260623/2/0.pdf",
        "score_table_pdf": "https://www.shmeea.edu.cn/download/20260623/2/0.pdf",
        "admission_plan_url": "https://www.shmeea.edu.cn/download/20260623/2/0.pdf",
        "category": "3+3",
        "categories": ["综合"],
    },
    "浙江": {
        "name": "浙江省教育考试院",
        "url": "https://www.zjzs.net",
        "score_table_url": "https://www.gk100.com/read_26639218.htm",
        "admission_plan_url": "https://www.gk100.com/read_26639218.htm",
        "category": "3+3",
        "categories": ["综合"],
    },
    "山东": {
        "name": "山东省教育招生考试院",
        "url": "https://www.sdzk.cn",
        "score_table_url": "https://www.sdzk.cn/NewsInfo.aspx?NewsID=7234",
        "score_table_pdf": "https://www.sdzk.cn/Floadup/file/20260615/6391711706576257131628231.pdf",
        "admission_plan_url": "https://www.sdzk.cn/NewsInfo.aspx?NewsID=7234",
        "category": "3+3",
        "categories": ["综合"],
    },
    "海南": {
        "name": "海南省考试局",
        "url": "http://ea.hainan.gov.cn",
        "score_table_url": "https://www.gk100.com/read_27910481.htm",
        "admission_plan_url": "https://www.gk100.com/read_27910481.htm",
        "category": "3+3",
        "categories": ["综合"],
    },

    # 3+1+2 省份
    "河北": {
        "name": "河北省教育考试院",
        "url": "http://www.hebeea.edu.cn",
        "score_table_url": "https://www.gk100.com/read_34881639.htm",
        "admission_plan_url": "https://www.gk100.com/read_34881639.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "辽宁": {
        "name": "辽宁招生考试之窗",
        "url": "https://www.lnzsks.com",
        "score_table_url": "https://www.gk100.com/read_31227605.htm",
        "admission_plan_url": "https://www.gk100.com/read_31227605.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "吉林": {
        "name": "吉林省教育考试院",
        "url": "http://www.jleea.edu.cn",
        "score_table_url": "https://www.gk100.com/read_33196469.htm",
        "admission_plan_url": "https://www.gk100.com/read_33196469.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "黑龙江": {
        "name": "黑龙江省招生考试信息港",
        "url": "https://www.lzk.hl.cn",
        "score_table_url": "https://www.gk100.com/read_31227605.htm",
        "admission_plan_url": "https://www.gk100.com/read_31227605.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "江苏": {
        "name": "江苏省教育考试院",
        "url": "https://www.jseea.cn",
        "score_table_url": "https://www.gk100.com/read_26639218.htm",  # gk100 汇总页
        "admission_plan_url": "https://www.gk100.com/read_26639218.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "福建": {
        "name": "福建省教育考试院",
        "url": "https://www.eeafj.cn",
        "score_table_url": "https://www.gk100.com/read_28476225.htm",
        "admission_plan_url": "https://www.gk100.com/read_28476225.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "江西": {
        "name": "江西省教育考试院",
        "url": "http://www.jxeea.cn",
        "score_table_url": "https://www.gk100.com/read_28476225.htm",
        "admission_plan_url": "https://www.gk100.com/read_28476225.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "安徽": {
        "name": "安徽省教育招生考试院",
        "url": "https://www.ahzsks.cn",
        "score_table_url": "https://www.gk100.com/read_31856773.htm",
        "admission_plan_url": "https://www.gk100.com/read_31856773.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "山西": {
        "name": "山西招生考试网",
        "url": "http://www.sxkszx.cn",
        "score_table_url": "https://www.gk100.com/read_23211854.htm",
        "admission_plan_url": "https://www.gk100.com/read_23211854.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "河南": {
        "name": "河南招生考试信息网",
        "url": "http://www.heao.com.cn",
        "score_table_url": "https://www.gk100.com/read_31698432.htm",
        "admission_plan_url": "https://www.gk100.com/read_31698432.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "湖北": {
        "name": "湖北教育考试院",
        "url": "https://gkbm.hbea.edu.cn",
        "score_table_url": "https://www.gk100.com/read_29760943.htm",
        "admission_plan_url": "https://www.gk100.com/read_29760943.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "湖南": {
        "name": "湖南省招生考试信息港",
        "url": "https://www.hneeb.cn",
        "score_table_url": "https://www.gk100.com/read_35487087.htm",
        "admission_plan_url": "https://www.gk100.com/read_35487087.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "广东": {
        "name": "广东省教育考试院",
        "url": "https://eea.gd.gov.cn",
        "score_table_url": "https://www.gk100.com/read_35487087.htm",
        "admission_plan_url": "https://www.gk100.com/read_35487087.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "广西": {
        "name": "广西招生考试院",
        "url": "https://www.gxeea.cn",
        "score_table_url": "https://www.gk100.com/read_27910481.htm",
        "admission_plan_url": "https://www.gk100.com/read_27910481.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "重庆": {
        "name": "重庆市教育考试院",
        "url": "https://www.cqksy.cn",
        "score_table_url": "https://www.gk100.com/read_37508692.htm",
        "admission_plan_url": "https://www.gk100.com/read_37508692.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "四川": {
        "name": "四川省教育考试院",
        "url": "https://www.sceea.cn",
        "score_table_url": "https://www.gk100.com/read_16043396.htm",
        "admission_plan_url": "https://www.gk100.com/read_16043396.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "贵州": {
        "name": "贵州省招生考试院",
        "url": "https://zsksy.guizhou.gov.cn",
        "score_table_url": "https://www.gk100.com/read_34261850.htm",
        "admission_plan_url": "https://www.gk100.com/read_34261850.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "云南": {
        "name": "云南省招生考试院",
        "url": "https://www.ynzs.cn",
        "score_table_url": "https://www.gk100.com/read_43173993.htm",
        "admission_plan_url": "https://www.gk100.com/read_43173993.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "陕西": {
        "name": "陕西招生考试信息网",
        "url": "https://www.sneac.com",
        "score_table_url": "https://www.gk100.com/read_28557842.htm",
        "admission_plan_url": "https://www.gk100.com/read_28557842.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },
    "甘肃": {
        "name": "甘肃省教育考试院",
        "url": "https://www.ganseea.cn",
        "score_table_url": "https://www.gk100.com/read_33990869.htm",
        "admission_plan_url": "https://www.gk100.com/read_33990869.htm",
        "category": "3+1+2",
        "categories": ["物理", "历史"],
    },

    # 老高考省份
    # v3.13.95 修复：删除与 192 行重复定义的"贵州"键（两处内容一致，后值覆盖前值）
    "内蒙古": {
        "name": "内蒙古招生考试信息网",
        "url": "https://www.nm.zsks.cn",
        "score_table_url": "https://www.gk100.com/read_45600660.htm",
        "admission_plan_url": "https://www.gk100.com/read_45600660.htm",
        "category": "老高考",
        "categories": ["理科", "文科"],
    },
    "新疆": {
        "name": "新疆教育考试院",
        "url": "https://www.xjzk.gov.cn",
        "score_table_url": "https://www.gk100.com/read_40915982.htm",
        "admission_plan_url": "https://www.gk100.com/read_40915982.htm",
        "category": "老高考",
        "categories": ["理科", "文科"],
    },
    "西藏": {
        "name": "西藏自治区教育考试院",
        "url": "https://www.xzjyks.cn",
        "score_table_url": "https://www.gk100.com/read_43173993.htm",
        "admission_plan_url": "https://www.gk100.com/read_43173993.htm",
        "category": "老高考",
        "categories": ["理科", "文科"],
    },
    "宁夏": {
        "name": "宁夏教育考试院",
        "url": "https://www.nxjyks.cn",
        "score_table_url": "https://www.gk100.com/read_44485992.htm",
        "admission_plan_url": "https://www.gk100.com/read_44485992.htm",
        "category": "老高考",
        "categories": ["理科", "文科"],
    },
    "青海": {
        "name": "青海省教育考试网",
        "url": "http://www.qhjyks.com",
        "score_table_url": "https://www.gk100.com/read_33990869.htm",
        "admission_plan_url": "https://www.gk100.com/read_33990869.htm",
        "category": "老高考",
        "categories": ["理科", "文科"],
    },
}


def get_province_config(province: str) -> dict:
    """获取省份配置"""
    return PROVINCIAL_EXAM_AUTHORITIES.get(province, {})


def get_all_provinces() -> list:
    """获取所有省份列表"""
    return list(PROVINCIAL_EXAM_AUTHORITIES.keys())


def get_provinces_by_category(category: str) -> list:
    """按高考模式分类获取省份"""
    return [p for p, c in PROVINCIAL_EXAM_AUTHORITIES.items() if c.get("category") == category]


# 统计
if __name__ == "__main__":
    print(f"总省份数: {len(PROVINCIAL_EXAM_AUTHORITIES)}")
    print(f"3+3省份: {len(get_provinces_by_category('3+3'))}")
    print(f"3+1+2省份: {len(get_provinces_by_category('3+1+2'))}")
    print(f"老高考省份: {len(get_provinces_by_category('老高考'))}")
