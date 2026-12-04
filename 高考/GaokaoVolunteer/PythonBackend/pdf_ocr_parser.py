# -*- coding: utf-8 -*-
"""
OCR 解析模块
使用 Tesseract OCR 识别 PDF 图像中的表格数据
"""

import os
import re
import sqlite3
import tempfile
import sys
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

OCR_AVAILABLE = False
pytesseract = None
convert_from_path = None
Image = None

try:
    import pytesseract
    from pdf2image import convert_from_path
    from PIL import Image
    OCR_AVAILABLE = True
except ImportError:
    pass


@dataclass
class ParsedRecord:
    university_code: str = ''
    university_name: str = ''
    city: str = ''
    group_code: str = ''
    group_name: str = ''
    major_code: str = ''
    major_name: str = ''
    duration: int = 4
    plan_count: int = 0
    tuition: str = ''
    subject_requirement: str = ''
    remarks: str = ''
    record_type: str = 'unknown'


class OCRParser:
    def __init__(self, tesseract_path: str = None):
        if not OCR_AVAILABLE:
            raise RuntimeError("OCR 依赖未安装。请安装: pip install pytesseract pdf2image pillow")
        
        if tesseract_path is None:
            if os.path.exists(r"F:\OCR\tesseract.exe"):
                tesseract_path = r"F:\OCR\tesseract.exe"
            elif os.path.exists(r"C:\Program Files\Tesseract-OCR\tesseract.exe"):
                tesseract_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        
        try:
            pytesseract.get_tesseract_version()
        except Exception as e:
            raise RuntimeError(
                f"Tesseract 未安装或配置错误。\n"
                f"请从 https://github.com/UB-Mannheim/tesseract/wiki 下载安装。\n"
                f"错误详情: {e}"
            )
    
    def pdf_to_images(self, pdf_path: str, dpi: int = 300) -> list:
        images = convert_from_path(pdf_path, dpi=dpi)
        return images
    
    def ocr_image(self, image, lang: str = 'chi_sim+eng') -> str:
        text = pytesseract.image_to_string(image, lang=lang)
        return text
    
    def parse_text_to_records(self, text: str) -> List[ParsedRecord]:
        records = []
        lines = text.split('\n')
        
        current_university = None
        current_group = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            uni_match = re.match(r'^(\d{4})\s+(.+?)\s*\((.+?)\)', line)
            if uni_match:
                record = ParsedRecord(
                    university_code=uni_match.group(1),
                    university_name=uni_match.group(2).strip(),
                    city=uni_match.group(3).strip(),
                    record_type='university'
                )
                records.append(record)
                current_university = record.university_code
                continue
            
            group_match = re.match(r'^(\d{3})\s*第(\d{3})组\s+(\d+)\s+(.+)', line)
            if group_match:
                record = ParsedRecord(
                    university_code=current_university or '',
                    group_code=group_match.group(1),
                    group_name=f'第{group_match.group(2)}组',
                    plan_count=int(group_match.group(3)),
                    subject_requirement=group_match.group(4).strip(),
                    record_type='group'
                )
                records.append(record)
                current_group = record.group_code
                continue
            
            major_match = re.match(r'^(\d{2})\s+(.+?)\s+(\d)\s+(\d+)\s+(\d+|学费待定)\s*(.*)', line)
            if major_match:
                record = ParsedRecord(
                    university_code=current_university or '',
                    group_code=current_group or '',
                    major_code=major_match.group(1),
                    major_name=major_match.group(2).strip(),
                    duration=int(major_match.group(3)),
                    plan_count=int(major_match.group(4)),
                    tuition=major_match.group(5),
                    remarks=major_match.group(6).strip(),
                    record_type='major'
                )
                records.append(record)
                continue
        
        return records
    
    def parse_pdf_page(self, pdf_path: str, page_num: int, dpi: int = 300) -> List[ParsedRecord]:
        images = self.pdf_to_images(pdf_path, dpi=dpi)
        if page_num >= len(images):
            return []
        image = images[page_num]
        text = self.ocr_image(image)
        records = self.parse_text_to_records(text)
        return records
    
    def parse_pdf_range(self, pdf_path: str, start_page: int = 0, end_page: int = None, dpi: int = 300, progress_callback=None) -> List[ParsedRecord]:
        images = self.pdf_to_images(pdf_path, dpi=dpi)
        total_pages = len(images)
        if end_page is None:
            end_page = total_pages
        
        all_records = []
        for page_idx in range(start_page, min(end_page, total_pages)):
            image = images[page_idx]
            text = self.ocr_image(image)
            records = self.parse_text_to_records(text)
            all_records.extend(records)
            
            if progress_callback:
                progress_callback(page_idx + 1, total_pages, len(records))
        
        return all_records
    
    def save_to_database(self, records: List[ParsedRecord], db_path: str) -> Dict[str, int]:
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS universities (
                    code TEXT PRIMARY KEY,
                    name TEXT,
                    city TEXT
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS major_groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    university_code TEXT,
                    group_code TEXT,
                    group_name TEXT,
                    plan_count INTEGER,
                    subject_requirement TEXT,
                    UNIQUE(university_code, group_code)
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS majors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    university_code TEXT,
                    group_code TEXT,
                    major_code TEXT,
                    major_name TEXT,
                    duration INTEGER,
                    plan_count INTEGER,
                    tuition TEXT,
                    remarks TEXT,
                    UNIQUE(university_code, group_code, major_code)
                )
            ''')
            
            universities = 0
            groups = 0
            majors = 0
            
            for record in records:
                if record.record_type == 'university':
                    cursor.execute(
                        'INSERT OR REPLACE INTO universities VALUES (?, ?, ?)',
                        (record.university_code, record.university_name, record.city)
                    )
                    universities += 1
                elif record.record_type == 'group':
                    cursor.execute(
                        'INSERT OR REPLACE INTO major_groups (university_code, group_code, group_name, plan_count, subject_requirement) VALUES (?, ?, ?, ?, ?)',
                        (record.university_code, record.group_code, record.group_name, record.plan_count, record.subject_requirement)
                    )
                    groups += 1
                elif record.record_type == 'major':
                    cursor.execute(
                        'INSERT OR REPLACE INTO majors (university_code, group_code, major_code, major_name, duration, plan_count, tuition, remarks) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                        (record.university_code, record.group_code, record.major_code, record.major_name, record.duration, record.plan_count, record.tuition, record.remarks)
                    )
                    majors += 1
            
            conn.commit()
        finally:
            conn.close()
        
        return {
            'universities': universities,
            'groups': groups,
            'majors': majors,
            'total': len(records)
        }


def check_tesseract_installed() -> Tuple[bool, str]:
    if not OCR_AVAILABLE:
        return False, "OCR Python 依赖未安装。请执行: pip install pytesseract pdf2image pillow"
    
    try:
        version = pytesseract.get_tesseract_version()
        return True, f"Tesseract 已安装，版本: {version}"
    except Exception as e:
        return False, (
            f"Tesseract 未安装。\n"
            f"请从以下地址下载安装:\n"
            f"https://github.com/UB-Mannheim/tesseract/wiki\n\n"
            f"安装后，将 Tesseract 路径添加到系统 PATH，或在代码中指定:\n"
            f"pytesseract.pytesseract.tesseract_cmd = r'C:\\Program Files\\Tesseract-OCR\\tesseract.exe'"
        )


if __name__ == '__main__':
    import uvicorn
    from fastapi import FastAPI, UploadFile, File, HTTPException, Query
    
    app = FastAPI(title="高考志愿填报 OCR 解析 API")
    
    @app.get("/ocr/status")
    def ocr_status_endpoint():
        installed, message = check_tesseract_installed()
        return {
            "ocr_available": OCR_AVAILABLE,
            "tesseract_installed": installed,
            "message": message
        }
    
    @app.post("/ocr/parse-pdf")
    async def parse_pdf_ocr_endpoint(
        file: UploadFile = File(...),
        start_page: int = Query(0, description="起始页码（0-indexed）"),
        end_page: Optional[int] = Query(None, description="结束页码（不包含）"),
        dpi: int = Query(300, description="图像分辨率")
    ):
        installed, message = check_tesseract_installed()
        if not installed:
            raise HTTPException(status_code=400, detail=message)
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
        
        try:
            parser = OCRParser()
            records = parser.parse_pdf_range(tmp_path, start_page, end_page, dpi)
            
            return {
                "total_records": len(records),
                "records": [
                    {
                        "type": r.record_type,
                        "university_code": r.university_code,
                        "university_name": r.university_name,
                        "group_code": r.group_code,
                        "major_code": r.major_code,
                        "major_name": r.major_name
                    }
                    for r in records[:100]
                ]
            }
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
    
    uvicorn.run(app, host="127.0.0.1", port=8001)
