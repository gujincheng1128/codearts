# -*- coding: utf-8 -*-
"""
高考招生计划 PDF 表格解析器（改进版）
使用 pdfplumber 的 extract_tables 功能
"""

import sqlite3
import re
from typing import List, Tuple, Optional
import pdfplumber


class GaokaoTableParser:
    """高考招生计划 PDF 表格解析器"""
    
    def __init__(self, pdf_path: str):
        """初始化解析器"""
        self.pdf_path = pdf_path
        self.data = []
    
    def parse_page(self, page_idx: int) -> List[List[str]]:
        """解析单页"""
        with pdfplumber.open(self.pdf_path) as pdf:
            if page_idx >= len(pdf.pages):
                return []
            
            page = pdf.pages[page_idx]
            tables = page.extract_tables(table_settings={
                'vertical_strategy': 'text',
                'horizontal_strategy': 'text'
            })
            
            if not tables:
                return []
            
            return tables[0] if tables else []
    
    def parse_range(self, start_page: int, end_page: int) -> List[dict]:
        """
        解析页面范围
        
        Returns:
            List of records with fields:
            - university_code: 院校代号
            - university_name: 院校名称
            - group_code: 专业组代号
            - major_code: 专业代号
            - major_name: 专业名称
            - duration: 学制
            - plan_count: 计划数
            - tuition: 收费标准
            - requirement: 科目要求
            - remarks: 备注
        """
        records = []
        current_university = None
        current_group = None
        
        with pdfplumber.open(self.pdf_path) as pdf:
            for page_idx in range(start_page, min(end_page, len(pdf.pages))):
                page = pdf.pages[page_idx]
                tables = page.extract_tables()
                
                if not tables:
                    continue
                
                for table in tables:
                    for row in table:
                        # 跳过表头
                        if not row or len(row) < 5:
                            continue
                        
                        # 检测是否为空行
                        if all(not cell or cell.strip() == '' for cell in row):
                            continue
                        
                        # 解析数据
                        record = self._parse_row(row, current_university, current_group)
                        if record:
                            # 更新当前院校/专业组
                            if record.get('university_code'):
                                current_university = record['university_code']
                            if record.get('group_code'):
                                current_group = record['group_code']
                            
                            records.append(record)
        
        return records
    
    def _parse_row(self, row: List[str], current_uni: str, current_group: str) -> Optional[dict]:
        """解析表格单行数据，识别院校/专业组/专业行"""
        # 清理单元格
        cells = [self._clean_cell(c) for c in row]
        
        # 尝试识别院校行（包含4位数字代号）
        for i, cell in enumerate(cells):
            uni_match = re.match(r'^(\d{4})(.+)\((.+)\)', cell)
            if uni_match:
                return {
                    'university_code': uni_match.group(1),
                    'university_name': uni_match.group(2).strip(),
                    'city': uni_match.group(3).strip(),
                    'type': 'university'
                }
        
        # 尝试识别专业组行（第XXX组）
        for cell in cells:
            group_match = re.search(r'^(\d{3})\s*第(\d{3})组', cell)
            if group_match:
                return {
                    'university_code': current_uni,
                    'group_code': group_match.group(1),
                    'group_name': f'第{group_match.group(2)}组',
                    'type': 'group'
                }
        
        # 尝试识别专业行（以2位数字开头）
        for i, cell in enumerate(cells):
            if re.match(r'^\d{2}$', cell.strip()):
                # 这是专业代号
                major_code = cell.strip()
                # 后续单元格包含专业名称等
                if i + 1 < len(cells):
                    return {
                        'university_code': current_uni,
                        'group_code': current_group,
                        'major_code': major_code,
                        'major_name': cells[i + 1] if i + 1 < len(cells) else '',
                        'type': 'major'
                    }
        
        return None
    
    def _clean_cell(self, cell: str) -> str:
        """清理单元格中的空白字符"""
        if not cell:
            return ''
        # 移除换行和多余空格
        return ' '.join(cell.split()).strip()
    
    def save_to_database(self, records: List[dict], db_path: str):
        """保存到数据库"""
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            
            # 创建表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS gaokao_plans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    university_code TEXT,
                    university_name TEXT,
                    city TEXT,
                    group_code TEXT,
                    group_name TEXT,
                    major_code TEXT,
                    major_name TEXT,
                    duration INTEGER,
                    plan_count INTEGER,
                    tuition TEXT,
                    requirement TEXT,
                    remarks TEXT,
                    record_type TEXT
                )
            ''')
            
            # 插入数据
            for rec in records:
                cursor.execute('''
                    INSERT INTO gaokao_plans 
                    (university_code, university_name, city, group_code, group_name, 
                     major_code, major_name, duration, plan_count, tuition, requirement, remarks, record_type)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    rec.get('university_code'),
                    rec.get('university_name'),
                    rec.get('city'),
                    rec.get('group_code'),
                    rec.get('group_name'),
                    rec.get('major_code'),
                    rec.get('major_name'),
                    rec.get('duration'),
                    rec.get('plan_count'),
                    rec.get('tuition'),
                    rec.get('requirement'),
                    rec.get('remarks'),
                    rec.get('type')
                ))
            
            conn.commit()
        finally:
            conn.close()
        
        return len(records)


def parse_and_save(pdf_path: str, db_path: str, start_page: int = 0, end_page: int = None) -> dict:
    """解析 PDF 并保存到数据库"""
    parser = GaokaoTableParser(pdf_path)
    
    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        if end_page is None:
            end_page = total_pages
    
    records = parser.parse_range(start_page, end_page)
    count = parser.save_to_database(records, db_path)
    
    return {
        'total_pages': total_pages,
        'parsed_pages': end_page - start_page,
        'records': count
    }


if __name__ == '__main__':
    import sys
    
    if len(sys.argv) < 3:
        print("Usage: python pdf_table_parser.py <pdf_path> <db_path> [start_page] [end_page]")
        sys.exit(1)
    
    pdf_path = sys.argv[1]
    db_path = sys.argv[2]
    start_page = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    end_page = int(sys.argv[4]) if len(sys.argv) > 4 else None
    
    print(f"Parsing: {pdf_path}")
    print(f"Database: {db_path}")
    
    result = parse_and_save(pdf_path, db_path, start_page, end_page)
    
    print(f"\nResult:")
    print(f"  Total pages: {result['total_pages']}")
    print(f"  Parsed pages: {result['parsed_pages']}")
    print(f"  Records: {result['records']}")
