# -*- coding: utf-8 -*-
"""
黑龙江省2025年招生计划PDF解析器 v2
策略: OCR文本 → 结构化提取

PDF布局: 双栏，每栏包含一个院校及其所有专业
每条记录 = 院校标题行 + N条专业行

院校行: "4位代号 院校名(城市)"
专业行: "3位代号 专业名 [数字字段...]"
"""
import os
import re
import json
import io
import sqlite3
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple

import fitz
import pytesseract

try:
    from PIL import Image
except ImportError:
    Image = None

pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'


@dataclass
class MajorRecord:
    university_code: str
    university_name: str
    university_city: str
    major_group_code: str
    major_name: str
    duration: str
    plan_count: str
    tuition: str
    subject_req: str   # 再选科目要求
    remarks: str


def clean(s: str) -> str:
    if not s:
        return ''
    s = re.sub(r'\s+', ' ', s)
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', s)
    return s.strip()


def find_numbers_at_end(s: str) -> Tuple[Optional[str], Optional[str], Optional[str], str]:
    """
    从字符串末尾提取数字
    匹配模式: [空格+数字]{1,3}$  → 学制/计划数/收费标准
    
    返回: (duration, plan_count, tuition, rest)
    """
    s = s.strip()
    
    # 模式: 学制(1-2位) 计划数(2-4位) 收费标准(3-5位) 在末尾
    m = re.search(r'(\d{1,2})\s+(\d{2,4})\s+(\d{3,5})\s*$', s)
    if m:
        return m.group(1), m.group(2), m.group(3), s[:m.start()].strip()
    
    # 备用: 学制 计划数
    m = re.search(r'(\d{1,2})\s+(\d{2,4})\s*$', s)
    if m:
        return m.group(1), m.group(2), '', s[:m.start()].strip()
    
    return '', '', '', s


def parse_university_line(line: str) -> Optional[dict]:
    """
    解析院校标题行
    例: "1415 佳木斯大学(佳木斯市)"
    """
    line = clean(line)
    m = re.match(r'^(\d{4})\s+(.+?)\s*[\(\[（]([^\)\]）]+?)[\)\])】]\s*$', line)
    if not m:
        m = re.match(r'^(\d{4})\s+(.+)$', line)
        if not m:
            return None
    
    code = m.group(1)
    rest = m.group(2).strip()
    
    # 提取城市
    m2 = re.search(r'[\(\[（]([^\)\]）]+)[\)\])】]\s*$', rest)
    if m2:
        name = clean(rest[:m2.start()])
        city = clean(m2.group(1))
    else:
        name = clean(rest)
        city = ''
    
    if len(code) == 4 and name:
        return {'code': code, 'name': name, 'city': city}
    return None


def parse_major_line(line: str) -> Optional[dict]:
    """
    解析专业数据行
    例: "06    临床医学                5    90     0A EAS YES 3 年以上户籍..."
    
    策略:
    1. 提取3位专业代号
    2. 专业名 = 代号后的非数字开头部分
    3. 从末尾提取数字字段
    4. 中间所有内容 = 混杂备注
    """
    line = clean(line)
    if not line or len(line) < 5:
        return None
    
    # 跳过标题/分类行
    skip_words = ['院校代号', '院校名称', '院校城市', '再选科目', '收费标准',
                  '学制', '计划数', '专业代号', '第', '普通类', '提前批',
                  '本科批', '专科批', '特殊类型', '国家专项', '高校专项',
                  '地方专项', '强基计划', '高水平', '单设批', '定向']
    for w in skip_words:
        if line.startswith(w) or line.startswith(f'{w} ') or line.startswith(f'{w}组'):
            return None
    
    # 匹配3位专业代号
    m = re.match(r'^(\d{3})\s+(.+)', line)
    if not m:
        return None
    
    major_code = m.group(1)
    rest = m.group(2).strip()
    
    # 从末尾提取数字
    duration, plan, tuition, after_name = find_numbers_at_end(rest)
    
    # 专业名 = after_name
    major_name = clean(after_name)
    
    # 备注 = 去除noise后剩余的非数字开头内容
    # OCR噪声通常来自相邻栏目的交叉污染，保留它
    remarks = rest  # 完整原始行作为备注参考
    
    return {
        'major_code': major_code,
        'major_name': major_name,
        'duration': duration,
        'plan_count': plan,
        'tuition': tuition,
        'remarks': clean(remarks)
    }


def parse_page_by_line(text: str) -> Tuple[List[dict], List[dict]]:
    """
    按行解析整页文本
    返回: (universities, major_records)
    """
    lines = text.split('\n')
    universities = []
    major_lines = []
    
    for line in lines:
        line = clean(line)
        if not line or len(line) < 3:
            continue
        
        # 检测院校行
        uni = parse_university_line(line)
        if uni:
            universities.append(uni)
            continue
        
        # 检测专业行
        major = parse_major_line(line)
        if major:
            major_lines.append(major)
    
    return universities, major_lines


def resolve_major_records(
    universities: List[dict],
    major_lines: List[dict]
) -> List[MajorRecord]:
    """
    将专业行与院校关联
    策略: 按顺序，前N个专业属于前N个院校
    （PDF布局: 每页院校不多，通常1-2个，每个院校有多个专业）
    """
    if not major_lines or not universities:
        return []
    
    # 简单策略: 所有专业归属于最后一个院校
    # （每页通常只有1-2个院校，专业属于当前院校）
    last_uni = universities[-1]
    
    records = []
    for m in major_lines:
        rec = MajorRecord(
            university_code=last_uni['code'],
            university_name=last_uni['name'],
            university_city=last_uni['city'],
            major_group_code=m['major_code'],
            major_name=m['major_name'],
            duration=m['duration'],
            plan_count=m['plan_count'],
            tuition=m['tuition'],
            subject_req='',   # 从OCR备注中提取（需要更精细的处理）
            remarks=m['remarks']
        )
        records.append(rec)
    
    return records


def process_pdf(pdf_path: str, output_json: str = None) -> dict:
    """处理整个PDF"""
    if not os.path.exists(pdf_path):
        raise FileNotFoundError(pdf_path)
    
    filename = os.path.basename(pdf_path)
    with fitz.open(pdf_path) as doc:
        total_pages = len(doc)
        
        all_records: List[MajorRecord] = []
        page_count = 0
        data_pages = 0
        
        for page_idx in range(total_pages):
            page = doc[page_idx]
            
            # 跳过空白页
            words = page.get_text('words')
            if len(words) < 5:
                continue
            
            # OCR
            mat = fitz.Matrix(2, 2)
            pix = page.get_pixmap(matrix=mat)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            
            text = pytesseract.image_to_string(
                img, lang='chi_sim+eng', config='--psm 6'
            )
            
            text = clean(text)
            if len(text) < 30:
                continue
            
            page_count += 1
            data_pages += 1
            
            # 解析
            universities, major_lines = parse_page_by_line(text)
            records = resolve_major_records(universities, major_lines)
            all_records.extend(records)
            
            if page_idx % 20 == 0:
                uni_names = [u['name'] for u in universities]
                print(f"  Page {page_idx+1}/{total_pages}: {len(universities)} universities, "
                      f"{len(major_lines)} majors, total so far: {len(all_records)}")
    
    result = {
        'file': filename,
        'total_pages': total_pages,
        'data_pages': data_pages,
        'total_records': len(all_records),
        'universities_found': len(set(r.university_code for r in all_records))
    }
    
    # 保存JSON
    if output_json:
        data_out = {
            'summary': result,
            'records': [asdict(r) for r in all_records]
        }
        with open(output_json, 'w', encoding='utf-8') as f:
            json.dump(data_out, f, ensure_ascii=False, indent=2)
        print(f"Saved {len(all_records)} records → {output_json}")
    
    return result


def import_to_db(records: List[MajorRecord], db_path: str, table_name: str = 'heilongjiang_major_groups'):
    """导入到SQLite"""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    
    cur.execute(f'''
        CREATE TABLE IF NOT EXISTS {table_name} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            university_code TEXT,
            university_name TEXT,
            university_city TEXT,
            major_group_code TEXT,
            major_name TEXT,
            duration TEXT,
            plan_count TEXT,
            tuition TEXT,
            subject_req TEXT,
            remarks TEXT,
            source_file TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cur.execute(f"DELETE FROM {table_name}")
    
    rows = [
        (
            r.university_code, r.university_name, r.university_city,
            r.major_group_code, r.major_name, r.duration,
            r.plan_count, r.tuition, r.subject_req, r.remarks, ''
        )
        for r in records
    ]
    
    cur.executemany(f'''
        INSERT INTO {table_name} 
        (university_code, university_name, university_city, major_group_code,
         major_name, duration, plan_count, tuition, subject_req, remarks, source_file)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', rows)
    
    conn.commit()
    cur.execute(f"SELECT COUNT(DISTINCT university_code), COUNT(*) FROM {table_name}")
    uni_cnt, total = cur.fetchone()
    conn.close()
    
    return uni_cnt, total


# ======================================================================
# 主程序
# ======================================================================
if __name__ == '__main__':
    base_dir = r'D:\aimax\claw\.qclaw\workspace\GaokaoVolunteer'
    db_path = os.path.join(base_dir, 'Database', 'gaokao.db')
    
    pdfs = [
        (r'D:\报考\W020250619504396535981.pdf',
         os.path.join(base_dir, 'heilongjiang_physical.json')),
        (r'D:\报考\W020250619504395758994.pdf',
         os.path.join(base_dir, 'heilongjiang_history.json')),
    ]
    
    print("=" * 60)
    print("黑龙江省2025年招生计划 PDF → SQLite")
    print("=" * 60)
    
    all_records: List[MajorRecord] = []
    
    for pdf_path, json_path in pdfs:
        if not os.path.exists(pdf_path):
            print(f"SKIP (not found): {pdf_path}")
            continue
        
        print(f"\nProcessing: {os.path.basename(pdf_path)}")
        result = process_pdf(pdf_path, json_path)
        print(f"  Result: {result}")
        
        with open(json_path, encoding='utf-8') as f:
            data = json.load(f)
        
        for r in data['records']:
            all_records.append(MajorRecord(**r))
    
    if all_records:
        uni_cnt, total = import_to_db(all_records, db_path)
        print(f"\nDatabase: {uni_cnt} universities, {total} records imported")
    
    print("\nDone!")
