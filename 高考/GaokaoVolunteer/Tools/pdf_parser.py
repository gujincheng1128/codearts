#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF 招生计划书解析器
提取：院校专业组及专业代号、院校专业组及专业名称、学制/年、计划数、收费标准/(元/年)、院校专业组再选科目要求及专业备注
"""

import pdfplumber
import pandas as pd
import re
import os

# 配置
PDF_FILES = [
    r"D:\报考\W020250619504396535981.pdf",
    r"D:\报考\W020250619504395758994.pdf"
]
OUTPUT_DIR = r"D:\aimax\claw\.qclaw\workspace\GaokaoVolunteer\Data"

def extract_table_data(pdf_path):
    """从 PDF 提取表格数据"""
    print(f"\n正在解析: {pdf_path}")
    
    all_data = []
    
    with pdfplumber.open(pdf_path) as pdf:
        print(f"总页数: {len(pdf.pages)}")
        
        for page_num, page in enumerate(pdf.pages, 1):
            print(f"  处理第 {page_num} 页...", end="")
            
            # 提取表格
            tables = page.extract_tables()
            
            for table in tables:
                if table and len(table) > 0:
                    # 清理数据
                    for row in table:
                        # 过滤空行
                        if any(cell and str(cell).strip() for cell in row):
                            all_data.append(row)
            
            print(f" 提取 {len(tables)} 个表格")
    
    return all_data

def parse_structure(data):
    """解析数据结构，识别表头和数据行"""
    
    # 期望的列名（根据用户要求）
    expected_columns = [
        "院校专业组及专业代号",
        "院校专业组及专业名称", 
        "学制/年",
        "计划数",
        "收费标准/(元/年)",
        "院校专业组再选科目要求及专业备注"
    ]
    
    # 尝试识别表头
    header_row = None
    data_rows = []
    
    for i, row in enumerate(data):
        row_text = " ".join([str(cell).strip() if cell else "" for cell in row])
        
        # 检查是否是表头行
        if any(keyword in row_text for keyword in ["代号", "名称", "学制", "计划数", "收费", "科目"]):
            if header_row is None:
                header_row = row
                print(f"  找到表头行 (第{i+1}行): {row_text[:80]}...")
        else:
            # 数据行应该有一定的长度
            if len([c for c in row if c and str(c).strip()]) >= 3:
                data_rows.append(row)
    
    return header_row, data_rows

def clean_and_structure_data(header, data_rows):
    """清理并结构化数据"""
    
    records = []
    
    for row in data_rows:
        # 确保行长度一致
        if header and len(row) < len(header):
            row = row + [""] * (len(header) - len(row))
        elif header and len(row) > len(header):
            row = row[:len(header)]
        
        record = {}
        if header:
            for i, col_name in enumerate(header):
                if i < len(row):
                    record[col_name] = str(row[i]).strip() if row[i] else ""
                else:
                    record[col_name] = ""
        else:
            # 如果没有表头，使用默认列名
            for i, val in enumerate(row):
                record[f"列{i+1}"] = str(val).strip() if val else ""
        
        records.append(record)
    
    return records

def main():
    """主函数"""
    print("=" * 80)
    print("PDF 招生计划书解析器")
    print("=" * 80)
    
    # 确保输出目录存在
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    all_records = []
    
    for pdf_file in PDF_FILES:
        if not os.path.exists(pdf_file):
            print(f"错误: 文件不存在 - {pdf_file}")
            continue
        
        # 提取数据
        raw_data = extract_table_data(pdf_file)
        
        if not raw_data:
            print(f"  警告: 未提取到数据")
            continue
        
        # 解析结构
        header, data_rows = parse_structure(raw_data)
        
        print(f"  数据行数: {len(data_rows)}")
        
        # 结构化数据
        records = clean_and_structure_data(header, data_rows)
        all_records.extend(records)
        
        # 保存单个文件的结果
        base_name = os.path.splitext(os.path.basename(pdf_file))[0]
        
        # 保存为 CSV
        df = pd.DataFrame(records)
        csv_path = os.path.join(OUTPUT_DIR, f"{base_name}.csv")
        df.to_csv(csv_path, index=False, encoding='utf-8-sig')
        print(f"  已保存 CSV: {csv_path}")
        
        # 保存为 JSON
        json_path = os.path.join(OUTPUT_DIR, f"{base_name}.json")
        df.to_json(json_path, orient='records', force_ascii=False, indent=2)
        print(f"  已保存 JSON: {json_path}")
    
    # 合并所有数据
    if all_records:
        print("\n" + "=" * 80)
        print("合并所有数据...")
        
        # 使用 pandas 合并
        all_df = pd.DataFrame(all_records)
        
        # 去重
        before_dedup = len(all_df)
        all_df = all_df.drop_duplicates()
        after_dedup = len(all_df)
        
        print(f"  合并前: {before_dedup} 条")
        print(f"  去重后: {after_dedup} 条")
        
        # 保存合并结果
        merged_csv = os.path.join(OUTPUT_DIR, "merged_admission_plan.csv")
        all_df.to_csv(merged_csv, index=False, encoding='utf-8-sig')
        print(f"  已保存合并 CSV: {merged_csv}")
        
        merged_json = os.path.join(OUTPUT_DIR, "merged_admission_plan.json")
        all_df.to_json(merged_json, orient='records', force_ascii=False, indent=2)
        print(f"  已保存合并 JSON: {merged_json}")
        
        # 显示数据预览
        print("\n数据预览 (前5行):")
        print(all_df.head().to_string())
        
        print("\n数据列名:")
        for i, col in enumerate(all_df.columns, 1):
            print(f"  {i}. {col}")
        
        print("\n数据统计:")
        print(f"  总行数: {len(all_df)}")
        print(f"  总列数: {len(all_df.columns)}")
    
    print("\n" + "=" * 80)
    print("解析完成!")
    print(f"输出目录: {OUTPUT_DIR}")
    print("=" * 80)

if __name__ == "__main__":
    main()
