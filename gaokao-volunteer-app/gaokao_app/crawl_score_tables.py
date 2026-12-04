# -*- coding: utf-8 -*-
"""
一分一段表爬虫模块
爬取各省教育考试院官网的 2026 年一分一段表数据
支持 PDF、HTML 表格解析
"""

import io
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

try:
    import pdfplumber
except ImportError:
    pdfplumber = None

from .crawl_provincial_config import get_all_provinces, get_province_config

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ScoreTableCrawler:
    """一分一段表爬虫"""

    def __init__(self, year: int = 2026, progress_callback=None):
        self.year = year
        self.progress_callback = progress_callback
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://www.gk100.com/',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        })
        self.results = {}
        self.errors = []

    def crawl_all_provinces(self) -> Dict[str, Any]:
        """爬取所有省份的一分一段表"""
        provinces = get_all_provinces()
        total = len(provinces)
        results = {}

        for idx, province in enumerate(provinces):
            if self.progress_callback:
                self.progress_callback(idx + 1, total, f"爬取 {province} 一分一段表")

            try:
                result = self.crawl_province(province)
                results[province] = result
                total_records = sum(len(v) for v in result.get("categories", {}).values())
                logger.info(f"✅ {province} 完成: {total_records} 条记录")
            except Exception as e:
                logger.error(f"❌ {province} 失败: {e}")
                self.errors.append({"province": province, "error": str(e)})
                results[province] = {"error": str(e), "categories": {}}

            time.sleep(2)  # 礼貌延迟

        total_records = sum(
            sum(len(v) for v in r.get("categories", {}).values())
            for r in results.values() if "categories" in r
        )

        return {
            "year": self.year,
            "provinces": results,
            "total_records": total_records,
            "errors": self.errors,
        }

    def crawl_province(self, province: str) -> Dict[str, Any]:
        """爬取单省一分一段表"""
        config = get_province_config(province)
        if not config:
            raise ValueError(f"未找到省份配置: {province}")

        # 优先使用直接 PDF 链接
        pdf_url = config.get("score_table_pdf", "")
        if pdf_url:
            logger.info(f"使用直接 PDF 链接: {pdf_url}")
            return self._crawl_pdf(province, pdf_url)

        url = config.get("score_table_url", "")
        if not url:
            raise ValueError(f"省份 {province} 无一分一段表 URL")

        # 根据 URL 类型选择解析策略
        if url.endswith(".pdf") or "pdf" in url.lower():
            return self._crawl_pdf(province, url)
        else:
            return self._crawl_html(province, url)

    def _crawl_pdf(self, province: str, url: str) -> Dict[str, Any]:
        """爬取 PDF 格式一分一段表"""
        # 复用顶部 try-import 的结果；旧代码在此局部 import 会把顶部的
        # pdfplumber=None 降级保护覆盖掉，缺依赖时抛原生 ImportError 而非友好提示。
        if pdfplumber is None:
            raise ImportError(
                "解析 PDF 一分一段表需要 pdfplumber，请先安装：pip install pdfplumber"
            )

        # 获取省份配置
        config = get_province_config(province)

        logger.info(f"下载 PDF: {url}")
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()

        categories = {}
        with pdfplumber.open(io.BytesIO(resp.content)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    parsed = self._parse_pdf_table(table, province, config)
                    for cat, records in parsed.items():
                        if cat not in categories:
                            categories[cat] = []
                        categories[cat].extend(records)

        # 去重
        for cat in categories:
            seen = set()
            unique = []
            for r in categories[cat]:
                key = (r.get("score"), r.get("count"), r.get("cumulative"))
                if key not in seen:
                    seen.add(key)
                    unique.append(r)
            categories[cat] = unique

        return {
            "province": province,
            "year": self.year,
            "source_url": url,
            "format": "pdf",
            "categories": categories,
        }

    def _crawl_html(self, province: str, url: str) -> Dict[str, Any]:
        """爬取 HTML 格式一分一段表（含 PDF 链接跟随）"""
        logger.info(f"请求 HTML: {url}")
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"

        soup = BeautifulSoup(resp.text, "html.parser")

        categories = {}

        # 1. 先尝试查找页面中的 PDF 链接（一分一段表常以 PDF 形式发布）
        pdf_links = soup.find_all('a', href=True)
        # 预统计 PDF 数，避免循环内重复 find_all 造成 O(N²) DOM 扫描
        pdf_count = sum(1 for link in pdf_links if '.pdf' in link['href'].lower())
        pdf_hrefs = []
        for a in pdf_links:
            href = a['href']
            if '.pdf' in href.lower():
                # 检查链接文本或 URL 是否包含相关关键词
                text = a.get_text().strip()
                if any(kw in text for kw in ['一分一段', '分数段', '成绩分布', '考生成绩', '分数分布']) or \
                   any(kw in href.lower() for kw in ['fenshu', 'score', 'fenduan', 'yifenyiduan']):
                    pdf_hrefs.append(href)
                # 如果没有明确关键词但页面只有 ≤2 个 PDF，也尝试
                elif pdf_count <= 2:
                    pdf_hrefs.append(href)

        if pdf_hrefs:
            # 转为绝对 URL
            for pdf_href in pdf_hrefs:
                pdf_url = urljoin(url, pdf_href)
                logger.info(f"发现 PDF 链接: {pdf_url}")
                try:
                    pdf_result = self._crawl_pdf(province, pdf_url)
                    for cat, records in pdf_result.get("categories", {}).items():
                        if cat not in categories:
                            categories[cat] = []
                        categories[cat].extend(records)
                except Exception as e:
                    logger.warning(f"PDF 解析失败 {pdf_url}: {e}")

        # 如果 PDF 解析成功，直接返回
        if categories:
            # 去重
            for cat in categories:
                seen = set()
                unique = []
                for r in categories[cat]:
                    key = (r.get("score"), r.get("count"), r.get("cumulative"))
                    if key not in seen:
                        seen.add(key)
                        unique.append(r)
                # 赋值须在 for r 循环外：旧缩进每处理一条就整体替换一次列表，
                # O(n²) 且中间状态是残缺的（与同文件 L239 / eol 版一致写法）。
                categories[cat] = unique

            return {
                "province": province,
                "year": self.year,
                "source_url": url,
                "format": "pdf",
                "categories": categories,
            }

        # 2. 如果 PDF 没数据，尝试 HTML 表格
        if not categories:
            tables = soup.find_all("table")
            for table in tables:
                parsed = self._parse_html_table(table, province)
                for cat, records in parsed.items():
                    if cat not in categories:
                        categories[cat] = []
                    categories[cat].extend(records)

        # 3. 文本解析（针对微信公众号等纯文本格式）
        if not categories:
            text = soup.get_text()
            parsed = self._parse_text_table(text, province)
            for cat, records in parsed.items():
                if cat not in categories:
                    categories[cat] = []
                categories[cat].extend(records)

        # 4. 如果是 gk100.com 格式，使用特定解析
        if "gk100.com" in url and not categories:
            parsed = self._parse_gk100_format(soup, province)
            for cat, records in parsed.items():
                if cat not in categories:
                    categories[cat] = []
                categories[cat].extend(records)

        # 去重
        for cat in categories:
            seen = set()
            unique = []
            for r in categories[cat]:
                key = (r.get("score"), r.get("count"), r.get("cumulative"))
                if key not in seen:
                    seen.add(key)
                    unique.append(r)
            categories[cat] = unique

        return {
            "province": province,
            "year": self.year,
            "source_url": url,
            "format": "html" if not categories else ("pdf" if "pdf" in str(categories) else "html"),
            "categories": categories,
        }

    def _parse_pdf_table(self, table: List[List[str]], province: str, config: Optional[dict] = None) -> Dict[str, List[Dict]]:
        """解析 PDF 表格数据"""
        categories = {}
        if not table or len(table) < 2:
            return categories

        # 获取科类：优先从配置获取，其次从表头检测
        headers = [self._clean_cell(h) for h in table[0]]
        cat = self._detect_category_from_headers(headers)
        
        # 如果表头无法识别，从省份配置获取
        if not cat and config:
            cat = config.get('categories', ['综合'])[0]
        elif not cat:
            cat = "综合"  # 默认

        for row in table[1:]:
            if len(row) < 2:
                continue

            cells_text = [self._clean_cell(cell) for cell in row]
            if len(cells_text) < 2:
                continue

            # 标准列: 分数、人数、累计人数
            score = self._parse_int(cells_text[0])
            count = self._parse_int(cells_text[1]) if len(cells_text) > 1 else 0
            cumulative = self._parse_int(cells_text[2]) if len(cells_text) > 2 else 0

            if score is not None and score > 0:
                if cat not in categories:
                    categories[cat] = []
                categories[cat].append({
                    "score": score,
                    "count": count,
                    "cumulative": cumulative,
                })

        if cat and cat not in categories:
            categories[cat] = []

        return {cat: categories[cat]} if cat else {}

    def _parse_html_table(self, table, province: str) -> Dict[str, List[Dict]]:
        """解析 HTML 表格"""
        categories = {}
        rows = table.find_all("tr")

        if len(rows) < 2:
            return categories

        # 检测表头
        headers = [self._clean_cell(th.get_text()) for th in rows[0].find_all(["th", "td"])]

        # 检测科类
        cat = self._detect_category_from_headers(headers) or self._detect_category_from_text(table.get_text())

        for row in rows[1:]:
            cells = row.find_all(["td", "th"])
            if len(cells) < 2:
                continue

            cells_text = [self._clean_cell(cell.get_text()) for cell in cells]
            if len(cells_text) < 2:
                continue

            # 标准列: 分数、人数、累计人数
            score = self._parse_int(cells_text[0])
            count = self._parse_int(cells_text[1]) if len(cells_text) > 1 else 0
            cumulative = self._parse_int(cells_text[2]) if len(cells_text) > 2 else 0

            if score is not None and score > 0:
                if cat not in categories:
                    categories[cat] = []
                categories[cat].append({
                    "score": score,
                    "count": count,
                    "cumulative": cumulative,
                })

        if cat and cat not in categories:
            categories[cat] = []

        return {cat: categories[cat]} if cat else {}

    def _parse_text_table(self, text: str, province: str) -> Dict[str, List[Dict]]:
        """解析纯文本格式（如微信公众号、文本表格）"""
        categories = {}

        lines = text.split("\n")
        cat = None
        # 数据行模式提取到循环外：旧写法在每行循环内重复构造列表，属冗余计算。
        # v3.13.95：同时删除了循环前未被使用的 patterns 死代码块。
        data_row_patterns = [
            r"^(\d{2,3})\s+(\d+)\s+(\d+)$",
            r"^(\d{2,3})\t+(\d+)\t+(\d+)$",
        ]

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # 检测科类
            if "物理" in line and "历史" not in line:
                cat = "物理"
            elif "历史" in line and "物理" not in line:
                cat = "历史"
            elif "综合" in line:
                cat = "综合"
            elif "理科" in line:
                cat = "理科"
            elif "文科" in line:
                cat = "文科"

            # 尝试匹配数据行
            for pattern in data_row_patterns:

                match = re.match(pattern, line)
                if match:
                    score = int(match.group(1))
                    count = int(match.group(2))
                    cumulative = int(match.group(3))
                    if score > 0 and count >= 0:
                        cat_key = cat or "综合"
                        if cat_key not in categories:
                            categories[cat_key] = []
                        categories[cat_key].append({
                            "score": score,
                            "count": count,
                            "cumulative": cumulative,
                        })
                    break

        return categories

    def _parse_gk100_format(self, soup, province: str) -> Dict[str, List[Dict]]:
        """解析 gk100.com 格式"""
        categories = {}

        # 查找表格数据
        tables = soup.find_all("table")
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all(["td", "th"])
                cells_text = [self._clean_cell(c.get_text()) for c in cells]

                # 检测表头行
                if any(kw in " ".join(cells_text) for kw in ["分数", "本段人数", "累计人数", "位次", "同分人数"]):
                    continue

                # 数据行
                if len(cells_text) >= 3:
                    try:
                        score = int(cells_text[0])
                        count = int(cells_text[1])
                        cumulative = int(cells_text[2])

                        if score > 0 and count >= 0:
                            cat = "综合"  # 默认，后续可细分
                            if cat not in categories:
                                categories[cat] = []
                            categories[cat].append({
                                "score": score,
                                "count": count,
                                "cumulative": cumulative,
                            })
                    except (ValueError, IndexError):
                        continue

        return categories

    def _detect_category_from_headers(self, headers: List[str]) -> Optional[str]:
        """从表头检测科类"""
        header_text = " ".join(headers)
        if "物理" in header_text:
            return "物理"
        elif "历史" in header_text:
            return "历史"
        elif "综合" in header_text:
            return "综合"
        elif "理科" in header_text:
            return "理科"
        elif "文科" in header_text:
            return "文科"
        return None

    def _detect_category_from_text(self, text: str) -> Optional[str]:
        """从文本检测科类"""
        if "物理" in text and "历史" not in text:
            return "物理"
        elif "历史" in text and "物理" not in text:
            return "历史"
        elif "综合" in text:
            return "综合"
        elif "理科" in text:
            return "理科"
        elif "文科" in text:
            return "文科"
        return None

    @staticmethod
    def _clean_cell(text: Any) -> str:
        if text is None:
            return ""
        return re.sub(r"\s+", " ", str(text)).strip()

    @staticmethod
    def _parse_int(text: str) -> Optional[int]:
        if not text:
            return None
        try:
            return int(re.sub(r"[,\s]", "", text))
        except (ValueError, TypeError):
            return None


def save_results(results: Dict[str, Any], output_dir: str = "data/score_tables"):
    """保存爬取结果"""
    os.makedirs(output_dir, exist_ok=True)

    output_file = os.path.join(output_dir, f"score_tables_{results['year']}.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    logger.info(f"结果已保存到: {output_file}")
    return output_file


def merge_to_builtin_data(results: Dict[str, Any], builtin_data: Dict) -> Dict:
    """将爬取结果合并到 builtin_data.json"""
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

        # 年份键必须来自 results["year"]：旧代码写 data.get("year") 恒为空串
        # （crawl_province 的 categories 子 dict 无 year 键），导致所有数据
        # 挤进 "" 年份桶，按年查询全部落空。
        year_str = str(results.get("year") or data.get("year") or "").strip()
        if not year_str:
            # 兼容极老的调用方：从任意一条记录里找 year 兜底
            for _recs in categories.values():
                for _r in _recs:
                    if _r.get("year"):
                        year_str = str(_r["year"])
                        break
                if year_str:
                    break
        if not year_str:
            # 仍无年份则跳过而非写入 "" 桶污染主数据
            continue

        if year_str not in builtin_data["score_tables"][province]:
            builtin_data["score_tables"][province][year_str] = {}

        for cat, records in categories.items():
            # v3.13.101 修复（score_tables 双格式统一）：本函数此前把科类槽位
            # 写为 list（[{score, count, cumulative}]），而 crawl_score_tables_eol.py
            # 写为 dict（{str(score): count}）——两版本共用 score_tables 槽位，
            # 先后运行时结构互踩（对 dict 调 append 抛 AttributeError）。
            # 统一为 dict 格式（与 eol 版、存量数据主格式、_lookup_rank 的
            # dict-only 消费口径一致）：初始化 dict，以 str(score) 为键写入
            # count。槽位存在但非 dict 时重置（防御历史 list/异常值）。
            if cat not in builtin_data["score_tables"][province][year_str]:
                builtin_data["score_tables"][province][year_str][cat] = {}
            elif not isinstance(builtin_data["score_tables"][province][year_str][cat], dict):
                builtin_data["score_tables"][province][year_str][cat] = {}

            # 标准化记录: 转为 score -> count 映射 (统一 dict 格式)
            for record in records:
                score = record.get("score", 0)
                count = record.get("count", 0)
                builtin_data["score_tables"][province][year_str][cat][str(score)] = count

    return builtin_data


if __name__ == "__main__":
    # 测试单省爬取
    crawler = ScoreTableCrawler(year=2026)
    result = crawler.crawl_province("北京")
    print(json.dumps(result, ensure_ascii=False, indent=2))
