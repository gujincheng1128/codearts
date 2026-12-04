# -*- coding: utf-8 -*-
"""
招生计划爬虫模块
爬取各省教育考试院官网的 2026 年招生计划数据
支持 PDF、HTML、Excel 等多种格式解析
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

try:
    import openpyxl
except ImportError:
    openpyxl = None

from .crawl_provincial_config import get_all_provinces, get_province_config

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class AdmissionPlanCrawler:
    """招生计划爬虫"""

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
        """爬取所有省份的招生计划"""
        provinces = get_all_provinces()
        total = len(provinces)
        results = {}

        for idx, province in enumerate(provinces):
            if self.progress_callback:
                self.progress_callback(idx + 1, total, f"爬取 {province} 招生计划")

            try:
                result = self.crawl_province(province)
                results[province] = result
                logger.info(f"✅ {province} 完成: {result.get('total_plans', 0)} 条")
            except Exception as e:
                logger.error(f"❌ {province} 失败: {e}")
                self.errors.append({"province": province, "error": str(e)})
                results[province] = {"error": str(e), "plans": []}

            time.sleep(2)  # 礼貌延迟

        return {
            "year": self.year,
            "provinces": results,
            "total_plans": sum(r.get("total_plans", 0) for r in results.values() if "total_plans" in r),
            "errors": self.errors,
        }

    def crawl_province(self, province: str) -> Dict[str, Any]:
        """爬取单省招生计划"""
        config = get_province_config(province)
        if not config:
            raise ValueError(f"未找到省份配置: {province}")

        url = config.get("admission_plan_url", "")
        if not url:
            raise ValueError(f"省份 {province} 无招生计划 URL")

        # 根据 URL 类型选择解析策略
        if url.endswith(".pdf") or "pdf" in url.lower():
            return self._crawl_pdf(province, url)
        elif url.endswith(".xls") or url.endswith(".xlsx") or "excel" in url.lower():
            return self._crawl_excel(province, url)
        else:
            return self._crawl_html(province, url)

    def _crawl_pdf(self, province: str, url: str) -> Dict[str, Any]:
        """爬取 PDF 格式招生计划"""
        if not pdfplumber:
            raise ImportError("需要安装 pdfplumber: pip install pdfplumber")

        logger.info(f"下载 PDF: {url}")
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()

        plans = []
        with pdfplumber.open(io.BytesIO(resp.content)) as pdf:
            for page in pdf.pages:
                tables = page.extract_tables()
                for table in tables:
                    parsed = self._parse_plan_table(table, province)
                    plans.extend(parsed)

        return {
            "province": province,
            "source_url": url,
            "format": "pdf",
            "total_plans": len(plans),
            "plans": plans,
        }

    def _crawl_excel(self, province: str, url: str) -> Dict[str, Any]:
        """爬取 Excel 格式招生计划"""
        if not openpyxl:
            raise ImportError("需要安装 openpyxl: pip install openpyxl")

        logger.info(f"下载 Excel: {url}")
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()

        plans = []
        wb = openpyxl.load_workbook(io.BytesIO(resp.content))
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            parsed = self._parse_excel_sheet(ws, province)
            plans.extend(parsed)

        return {
            "province": province,
            "source_url": url,
            "format": "excel",
            "total_plans": len(plans),
            "plans": plans,
        }

    def _crawl_html(self, province: str, url: str) -> Dict[str, Any]:
        """爬取 HTML 格式招生计划（含 PDF 链接跟随）"""
        logger.info(f"请求 HTML: {url}")
        resp = self.session.get(url, timeout=30)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"

        soup = BeautifulSoup(resp.text, "html.parser")

        plans = []

        # 1. 先尝试查找页面中的 PDF 链接（招生计划常以 PDF 形式发布）
        pdf_links = soup.find_all('a', href=True)
        # 预先统计 PDF 链接总数：旧代码在循环内重复 find_all，O(N²) DOM 扫描。
        pdf_count = sum(1 for link in pdf_links if '.pdf' in link['href'].lower())
        pdf_hrefs = []
        for a in pdf_links:
            href = a['href']
            if '.pdf' in href.lower():
                text = a.get_text().strip()
                if any(kw in text for kw in ['招生计划', '专业目录', '招生专业', '招生专业目录', '招生章程']) or \
                   any(kw in href.lower() for kw in ['plan', 'zhaosheng', 'zhuanye']):
                    pdf_hrefs.append(href)
                elif pdf_count <= 2:
                    pdf_hrefs.append(href)

        if pdf_hrefs:
            for pdf_href in pdf_hrefs:
                pdf_url = urljoin(url, pdf_href)
                logger.info(f"发现招生计划 PDF 链接: {pdf_url}")
                try:
                    pdf_result = self._crawl_pdf(province, pdf_url)
                    plans.extend(pdf_result.get("plans", []))
                except Exception as e:
                    logger.warning(f"PDF 解析失败 {pdf_url}: {e}")

        # 2. 如果 PDF 没数据，尝试 HTML 表格
        if not plans:
            tables = soup.find_all("table")
            for table in tables:
                parsed = self._parse_html_table(table, province)
                if parsed:
                    plans.extend(parsed)

        # 3. 列表
        if not plans:
            items = soup.find_all(["li", "div"], class_=re.compile(r"plan|major|school|招生|专业|院校"))
            for item in items:
                parsed = self._parse_plan_item(item, province)
                if parsed:
                    plans.append(parsed)

        return {
            "province": province,
            "source_url": url,
            "format": "html" if not plans else ("pdf" if "pdf" in str(plans) else "html"),
            "total_plans": len(plans),
            "plans": plans,
        }

    def _parse_plan_table(self, table: List[List[str]], province: str) -> List[Dict]:
        """解析 PDF 表格数据"""
        if not table or len(table) < 2:
            return []

        # 假设第一行是表头
        headers = [self._clean_cell(h) for h in table[0]]
        plans = []

        # 字段映射
        field_map = {
            "院校代码": "school_code",
            "院校名称": "school_name",
            "专业代码": "major_code",
            "专业名称": "major_name",
            "计划数": "plan_num",
            "批次": "batch",
            "科类": "category",
            "选考科目": "subject_req",
            "学费": "tuition",
            "备注": "remark",
        }

        for row in table[1:]:
            if len(row) < len(headers):
                continue

            plan = {"province": province, "year": self.year}
            for i, cell in enumerate(row):
                if i >= len(headers):
                    break
                key = field_map.get(self._clean_cell(headers[i]), f"field_{i}")
                plan[key] = self._clean_cell(cell)

            if plan.get("school_name") or plan.get("major_name"):
                plans.append(plan)

        return plans

    def _parse_excel_sheet(self, ws, province: str) -> List[Dict]:
        """解析 Excel 工作表"""
        plans = []
        rows = list(ws.iter_rows(values_only=True))

        if not rows:
            return plans

        headers = [self._clean_cell(str(h)) for h in rows[0]]
        field_map = {
            "院校代码": "school_code",
            "院校名称": "school_name",
            "专业代码": "major_code",
            "专业名称": "major_name",
            "计划数": "plan_num",
            "批次": "batch",
            "科类": "category",
            "选考科目": "subject_req",
            "学费": "tuition",
            "备注": "remark",
        }

        for row in rows[1:]:
            if not any(row):
                continue

            plan = {"province": province, "year": self.year}
            for i, cell in enumerate(row):
                if i >= len(headers):
                    break
                key = field_map.get(self._clean_cell(headers[i]), f"field_{i}")
                plan[key] = self._clean_cell(str(cell)) if cell else ""

            if plan.get("school_name") or plan.get("major_name"):
                plans.append(plan)

        return plans

    def _parse_html_table(self, table, province: str) -> List[Dict]:
        """解析 HTML 表格"""
        plans = []
        rows = table.find_all("tr")

        if len(rows) < 2:
            return plans

        headers = [self._clean_cell(th.get_text()) for th in rows[0].find_all(["th", "td"])]
        field_map = {
            "院校代码": "school_code",
            "院校名称": "school_name",
            "专业代码": "major_code",
            "专业名称": "major_name",
            "计划数": "plan_num",
            "批次": "batch",
            "科类": "category",
            "选考科目": "subject_req",
            "学费": "tuition",
            "备注": "remark",
        }

        for row in rows[1:]:
            cells = row.find_all(["td", "th"])
            if len(cells) < 2:
                continue

            plan = {"province": province, "year": self.year}
            for i, cell in enumerate(cells):
                if i >= len(headers):
                    break
                key = field_map.get(self._clean_cell(headers[i]), f"field_{i}")
                plan[key] = self._clean_cell(cell.get_text())

            if plan.get("school_name") or plan.get("major_name"):
                plans.append(plan)

        return plans

    def _parse_plan_item(self, item, province: str) -> Optional[Dict]:
        """解析列表项"""
        text = self._clean_cell(item.get_text())
        if len(text) < 5:
            return None

        # 简单的正则提取
        patterns = [
            r"(\d{4,6})\s*([^0-9]+?)\s*(\d{6})\s*([^0-9]+?)\s*(\d+)",
            r"院校代码[:：]\s*(\d+).*?院校名称[:：]\s*([^0-9]+).*?专业代码[:：]\s*(\d+).*?专业名称[:：]\s*([^0-9]+).*?计划数[:：]\s*(\d+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                groups = match.groups()
                return {
                    "province": province,
                    "year": self.year,
                    "school_code": groups[0] if len(groups) > 0 else "",
                    "school_name": groups[1] if len(groups) > 1 else "",
                    "major_code": groups[2] if len(groups) > 2 else "",
                    "major_name": groups[3] if len(groups) > 3 else "",
                    "plan_num": groups[4] if len(groups) > 4 else "",
                    "raw_text": text,
                }

        return None

    @staticmethod
    def _clean_cell(text: Any) -> str:
        """清理单元格文本"""
        if text is None:
            return ""
        return re.sub(r"\s+", " ", str(text)).strip()


def save_results(results: Dict[str, Any], output_dir: str = "data/admission_plans"):
    """保存爬取结果"""
    os.makedirs(output_dir, exist_ok=True)

    output_file = os.path.join(output_dir, f"admission_plans_{results['year']}.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    logger.info(f"结果已保存到: {output_file}")
    return output_file


def merge_to_builtin_data(results: Dict[str, Any], builtin_data: Dict) -> Dict:
    """将爬取结果合并到 builtin_data.json"""
    if "admission_plans" not in builtin_data:
        builtin_data["admission_plans"] = {}

    for province, data in results.get("provinces", {}).items():
        if "error" in data:
            continue

        plans = data.get("plans", [])
        if not plans:
            continue

        if province not in builtin_data["admission_plans"]:
            builtin_data["admission_plans"][province] = {}

        if str(results["year"]) not in builtin_data["admission_plans"][province]:
            builtin_data["admission_plans"][province][str(results["year"])] = {}

        # 按科类分组
        for plan in plans:
            cat = plan.get("category", "综合")
            if cat not in builtin_data["admission_plans"][province][str(results["year"])]:
                builtin_data["admission_plans"][province][str(results["year"])][cat] = []

            # 标准化字段
            standardized = {
                "school": plan.get("school_name", ""),
                "school_code": plan.get("school_code", ""),
                "major": plan.get("major_name", ""),
                "major_code": plan.get("major_code", ""),
                "plan_num": plan.get("plan_num", 0),
                "batch": plan.get("batch", ""),
                "category": plan.get("category", ""),
                "subject_req": plan.get("subject_req", ""),
                "tuition": plan.get("tuition", ""),
                "remark": plan.get("remark", ""),
            }
            builtin_data["admission_plans"][province][str(results["year"])][cat].append(standardized)

    return builtin_data


if __name__ == "__main__":
    # 测试单省爬取
    crawler = AdmissionPlanCrawler(year=2026)
    result = crawler.crawl_province("北京")
    print(json.dumps(result, ensure_ascii=False, indent=2))
