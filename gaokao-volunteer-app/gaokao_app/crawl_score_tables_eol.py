# -*- coding: utf-8 -*-
"""
一分一段表爬虫 - 基于 eol.cn API
爬取各省教育考试院官网的 2026 年一分一段表数据
使用 eol.cn 官方 API (apidata/api/gk/score/province)
"""

import base64
import hashlib
import hmac
import json
import os
import ssl
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List

# 配置
SIGN_KEY = "D23ABC@#56"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
SIZE = 20
PAGE_SLEEP = 1.5
LONG_SLEEP_EVERY = 50
LONG_SLEEP_SECS = 30

# 省份 ID 映射 (标准行政区划代码)
PROVINCE_IDS = {
    '北京': 11, '天津': 12, '河北': 13, '山西': 14, '内蒙古': 15,
    '辽宁': 21, '吉林': 22, '黑龙江': 23,
    '上海': 31, '江苏': 32, '浙江': 33, '安徽': 34, '福建': 35, '江西': 36, '山东': 37,
    '河南': 41, '湖北': 42, '湖南': 43, '广东': 44, '广西': 45, '海南': 46,
    '重庆': 50, '四川': 51, '贵州': 52, '云南': 53, '西藏': 54,
    '陕西': 61, '甘肃': 62, '青海': 63, '宁夏': 64, '新疆': 65,
}

# 省份科类映射 (根据 eol.cn API 实际返回确定)
PROVINCE_CATEGORIES = {
    # 3+3 省份
    '北京': ['综合'],
    '天津': ['综合'],
    '上海': ['综合'],
    '浙江': ['综合'],
    '山东': ['综合'],
    '海南': ['综合'],
    # 3+1+2 省份
    '河北': ['物理类', '历史类'],
    '辽宁': ['物理类', '历史类'],
    '吉林': ['物理类', '历史类'],
    '黑龙江': ['物理类', '历史类'],
    '江苏': ['物理类', '历史类'],
    '福建': ['物理类', '历史类'],
    '江西': ['物理类', '历史类'],
    '安徽': ['物理类', '历史类'],
    '山西': ['物理类', '历史类'],
    '河南': ['物理类', '历史类'],
    '湖北': ['物理类', '历史类'],
    '湖南': ['物理类', '历史类'],
    '广东': ['物理类', '历史类'],
    '广西': ['物理类', '历史类'],
    '重庆': ['物理类', '历史类'],
    '四川': ['物理类', '历史类'],
    '贵州': ['物理类', '历史类'],
    '云南': ['物理类', '历史类'],
    '陕西': ['物理类', '历史类'],
    '甘肃': ['物理类', '历史类'],
    # 老高考省份
    '内蒙古': ['物理类', '历史类'],  # 内蒙古已转新高考
    '西藏': ['理科', '文科'],
    '宁夏': ['物理类', '历史类'],  # 宁夏已转新高考
    '青海': ['物理类', '历史类'],  # 青海已转新高考
    '新疆': ['理科', '文科'],
}

# SSL 策略统一到全局 config_paths.SSL_VERIFY_ENABLED（生产环境强制校验）。
# 旧代码在此处无条件关闭证书校验，与 data_updater_base.py 的安全策略冲突；
# 独立运行时若拿不到全局配置，默认仍走严格校验（安全侧默认）。
try:
    from .config_paths import SSL_VERIFY_ENABLED as _SSL_VERIFY
except (ImportError, ValueError):  # 独立脚本直跑（无包上下文）
    _SSL_VERIFY = True

CTX = ssl.create_default_context()
if not _SSL_VERIFY:
    # 仅当全局策略显式关闭时才降级（网络安全测试环境），并给出醒目告警
    print("[安全告警] SSL_VERIFY_ENABLED=False：HTTPS 证书校验已关闭，仅限可信内网使用", flush=True)
    CTX.check_hostname = False
    CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def signsafe(hpq: str) -> str:
    s = hpq.lstrip('/')
    if s.startswith('http://'):
        s = s[7:]
    elif s.startswith('https://'):
        s = s[8:]
    if s.startswith('/'):
        s = s[1:]
    o = hmac.new(SIGN_KEY.encode(), s.encode(), hashlib.sha1).digest()
    return hashlib.md5(base64.b64encode(o).decode().encode()).hexdigest()


def call_page(year: int, province_id: int, cat: str, page: int = 1, size: int = SIZE,
              uri: str = 'apidata/api/gk/score/province') -> Dict[str, Any]:
    """调用 eol.cn API"""
    host = "api.eol.cn/gkcx/api/"
    params = {
        "access_token": "",
        "local_province_id": province_id,
        "local_type_name": cat,
        "page": page,
        "platform": 2,
        "size": size,
        "uri": uri,
        "year": year,
    }
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}"
                  for k, v in sorted(params.items()))
    sign = signsafe(f"{host}?{qs}")
    url = f"https://{host}?{qs}&signsafe={sign}"
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.gaokao.cn/",
    })
    with urllib.request.urlopen(req, timeout=40, context=CTX) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


class EolScoreTableCrawler:
    """eol.cn 一分一段表爬虫"""

    def __init__(self, year: int = 2026, progress_callback=None):
        self.year = year
        self.progress_callback = progress_callback
        self.results = {}
        self.errors = []

    def crawl_all_provinces(self) -> Dict[str, Any]:
        """爬取所有省份的一分一段表"""
        provinces = list(PROVINCE_CATEGORIES.keys())
        total = len(provinces)

        for idx, province in enumerate(provinces):
            if self.progress_callback:
                self.progress_callback(idx + 1, total, f"爬取 {province} 一分一段表")

            try:
                result = self.crawl_province(province)
                self.results[province] = result
                total_records = sum(len(v) for v in result.get("categories", {}).values())
                log(f"✅ {province} 完成: {total_records} 条记录")
            except Exception as e:
                log(f"❌ {province} 失败: {e}")
                self.errors.append({"province": province, "error": str(e)})
                self.results[province] = {"error": str(e), "categories": {}}

            time.sleep(2)  # 省份间礼貌延迟

        total_records = sum(
            sum(len(v) for v in r.get("categories", {}).values())
            for r in self.results.values() if "categories" in r
        )

        return {
            "year": self.year,
            "provinces": self.results,
            "total_records": total_records,
            "errors": self.errors,
        }

    def crawl_province(self, province: str) -> Dict[str, Any]:
        """爬取单省一分一段表"""
        province_id = PROVINCE_IDS.get(province)
        if not province_id:
            raise ValueError(f"未找到省份 ID: {province}")

        categories = PROVINCE_CATEGORIES.get(province, ['综合'])
        all_categories = {}

        for cat in categories:
            cat_records = self.crawl_category(province_id, cat)
            if cat_records:
                all_categories[cat] = cat_records

        return {
            "province": province,
            "source": "eol.cn API",
            "categories": all_categories,
        }

    def crawl_category(self, province_id: int, cat: str) -> List[Dict]:
        """爬取单个科类的一分一段表数据"""
        records = []
        rate_limits = 0
        fail_streak = 0          # 连续失败计数：防止同一页无限重试（线程假死）
        max_fail = 3
        total_pages = None
        page = 1

        while True:
            if total_pages and page > total_pages:
                break

            try:
                r = call_page(self.year, province_id, cat, page)
            except Exception as e:
                fail_streak += 1
                log(f"  {cat} 页{page} 请求异常 {type(e).__name__}: {str(e)[:70]} "
                    f"连续失败 {fail_streak}/{max_fail}")
                if fail_streak >= max_fail:
                    log(f"  {cat} 页{page} 连续失败达上限，放弃本科类（已收 {len(records)} 条）")
                    break
                time.sleep(15)
                continue

            code = r.get("code")
            if code == "1069":
                rate_limits += 1
                back = [180, 300, 480, 780, 1260]
                wait = back[min(rate_limits - 1, len(back) - 1)]
                log(f"  {cat} 限速(1069) 第{rate_limits}次，退避 {wait}s")
                time.sleep(wait)
                continue

            if code != "0000":
                fail_streak += 1
                log(f"  {cat} 页{page} code={code!r} msg={str(r.get('message',''))[:40]!r} "
                    f"连续失败 {fail_streak}/{max_fail}")
                if fail_streak >= max_fail:
                    log(f"  {cat} 页{page} 非成功码连续达上限，放弃本科类（已收 {len(records)} 条）")
                    break
                time.sleep(20)
                continue

            fail_streak = 0      # 成功一次即清零，避免在长跑中累积误伤
            rate_limits = 0
            data = r.get("data") or {}
            if isinstance(data, str):
                # v3.13.100 修复（D16）：API 持续返回字符串 data（如风控页）时，
                # 旧写法此分支不递增 fail_streak，while True 永不退出（永久假死）。
                # 现与上方请求异常/非 0000 code 分支完全对齐：递增连续失败计数，
                # 达到 max_fail 时放弃本科类；sleep(20) 前后逻辑不变。
                fail_streak += 1
                log(f"  {cat} 页{page} 返回异常数据: {data[:50]} "
                    f"连续失败 {fail_streak}/{max_fail}")
                if fail_streak >= max_fail:
                    log(f"  {cat} 页{page} 异常数据连续达上限，放弃本科类（已收 {len(records)} 条）")
                    break
                time.sleep(20)
                continue

            items = data.get("item") or []
            num = data.get("numFound")
            if total_pages is None and isinstance(num, int):
                total_pages = max(1, (num + SIZE - 1) // SIZE)
                log(f"  {cat} {self.year}: numFound={num} 总页数≈{total_pages}")

            if items:
                for it in items:
                    # 转换为标准格式: score, count, cumulative
                    # eol API 可能返回字符串分数（如 "589"），必须先归一化再比较，
                    # 否则 `str > 0` 抛 TypeError 中断整省爬取。
                    raw_score = it.get("score") or it.get("min") or it.get("max")
                    raw_count = it.get("count") or it.get("num") or 0
                    raw_cumulative = it.get("cumulative") or it.get("total") or it.get("min_section") or 0
                    try:
                        score = int(raw_score)
                        count = int(raw_count) if raw_count else 0
                        cumulative = int(raw_cumulative) if raw_cumulative else 0
                    except (TypeError, ValueError):
                        continue  # 非数字字段（空串/None/异常文本）整条跳过

                    # 一分一段表通常有: score(分数), num(人数/同分人数), total(累计人数/位次)
                    if score > 0:
                        records.append({
                            "score": score,
                            "count": count,
                            "cumulative": cumulative,
                        })

            if page == 1 or page % 25 == 0:
                log(f"  {cat} 页{page}/{total_pages or '?'} +{len(items)} 累计{len(records)}")

            if not items or (total_pages and page >= total_pages):
                log(f"  {cat} ✅ 抓取完成，共 {len(records)} 条")
                break

            page += 1
            time.sleep(LONG_SLEEP_SECS if page % LONG_SLEEP_EVERY == 0 else PAGE_SLEEP)

        # 去重
        seen = set()
        unique = []
        for r in records:
            key = (r.get("score"), r.get("count"), r.get("cumulative"))
            if key not in seen:
                seen.add(key)
                unique.append(r)

        # 按分数降序排序
        unique.sort(key=lambda x: x["score"], reverse=True)
        return unique


def save_results(results: Dict[str, Any], output_dir: str = "data/score_tables_eol"):
    """保存爬取结果"""
    os.makedirs(output_dir, exist_ok=True)

    output_file = os.path.join(output_dir, f"score_tables_eol_{results['year']}.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    log(f"结果已保存到: {output_file}")
    return output_file


def merge_to_builtin_data(results: Dict[str, Any], builtin_data: Dict) -> Dict:
    """将爬取结果合并到 builtin_data.json (score_tables 字段)"""
    if "score_tables" not in builtin_data:
        builtin_data["score_tables"] = {}

    for province, data in results.get("provinces", {}).items():
        if "error" in data:
            continue

        categories = data.get("categories", {})
        if not categories:
            continue

        if province not in builtin_data["score_tables"]:
            builtin_data["score_tables"][province] = {}

        year_str = str(results.get("year", ""))
        if year_str not in builtin_data["score_tables"][province]:
            builtin_data["score_tables"][province][year_str] = {}

        for cat, records in categories.items():
            # 必须初始化为 dict：下方以 str(score) 为键写入，若初始化成 []
            # 会抛 TypeError: list indices must be integers（合并功能完全失效）。
            # v3.13.101 修复（score_tables 双格式统一）：本函数与
            # crawl_score_tables.py 的 merge 统一为 dict 格式（{str(score): count}），
            # 存量 list 槽位已由 _migrate_score_tables_v313101 迁移为 dict。
            # 此 isinstance 防御保留，防止历史/异常槽位再次造成结构冲突。
            if cat not in builtin_data["score_tables"][province][year_str]:
                builtin_data["score_tables"][province][year_str][cat] = {}
            elif not isinstance(builtin_data["score_tables"][province][year_str][cat], dict):
                # 兼容历史遗留的 list 值，避免对非 dict 做字符串键赋值
                builtin_data["score_tables"][province][year_str][cat] = {}

            # 标准化记录: 转为 score -> count 映射 (与黑龙江现有格式兼容)
            for record in records:
                score = record.get("score", 0)
                count = record.get("count", 0)
                # 存储为字符串 key 的字典格式 (统一格式，全库唯一 schema)
                builtin_data["score_tables"][province][year_str][cat][str(score)] = count

    return builtin_data


if __name__ == "__main__":
    # 测试单省爬取
    crawler = EolScoreTableCrawler(year=2026)
    result = crawler.crawl_province("北京")
    print(json.dumps(result, ensure_ascii=False, indent=2))