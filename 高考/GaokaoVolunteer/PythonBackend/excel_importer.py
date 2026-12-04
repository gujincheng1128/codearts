# -*- coding: utf-8 -*-
"""
Excel 导入模块
支持从 Excel 文件导入高考招生计划数据
"""

import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import List, Dict, Any

import pandas as pd
from openpyxl import load_workbook
from fastapi import UploadFile, File, HTTPException


def _safe_val(val) -> str:
    """
    安全提取标量值。
    解决 rename 后多列同名导致 row.get() 返回 Series 的问题。
    - 如果是 Series，取第一个值
    - 如果是普通值，直接转字符串
    - NaN/None 返回空字符串
    """
    if val is None:
        return ''
    if isinstance(val, pd.Series):
        # 多列同名 → pandas 返回 Series，取第一个非空值
        for v in val:
            if pd.notna(v):
                return str(v).strip()
        return ''
    if isinstance(val, (int, float)):
        if pd.isna(val):
            return ''
        # 整数去掉 .0 后缀
        if isinstance(val, float) and val == int(val):
            return str(int(val))
        return str(val)
    s = str(val).strip()
    return s if s.lower() != 'nan' else ''


class ExcelImporter:
    """Excel 数据导入器"""
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        """初始化数据库表结构"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS universities (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                city TEXT,
                province TEXT,
                level TEXT,
                type TEXT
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
                UNIQUE(university_code, group_code),
                FOREIGN KEY (university_code) REFERENCES universities(code)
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
                UNIQUE(university_code, group_code, major_code),
                FOREIGN KEY (university_code) REFERENCES universities(code)
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS import_preview (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                import_id TEXT,
                row_num INTEGER,
                university_code TEXT,
                university_name TEXT,
                group_code TEXT,
                group_name TEXT,
                major_code TEXT,
                major_name TEXT,
                duration TEXT,
                plan_count TEXT,
                tuition TEXT,
                subject_requirement TEXT,
                remarks TEXT,
                status TEXT DEFAULT 'pending'
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def preview_excel(self, excel_path: str, sheet_name: str = None, max_rows: int = 100) -> pd.DataFrame:
        """预览 Excel 文件内容（自动检测表头，防重复列）"""
        header_row = 0
        try:
            raw = pd.read_excel(excel_path, sheet_name=sheet_name, nrows=3, dtype=str, header=None)
            if isinstance(raw, dict):
                raw = list(raw.values())[0] if raw else pd.DataFrame()
            for h in range(min(3, len(raw))):
                row_str = str(raw.iloc[h].tolist() if hasattr(raw.iloc[h], 'tolist') else list(raw[h]))
                if any(p in row_str for p in ['院校', '专业', '代号', '名称', '投档', '省控线']):
                    header_row = h
                    break
        except Exception as e:
            print(f"Header detection failed: {e}")
        raw_df = pd.read_excel(excel_path, sheet_name=sheet_name, header=header_row, dtype=str, nrows=max_rows)
        if isinstance(raw_df, dict):
            raw_df = list(raw_df.values())[0]
        if raw_df.columns.duplicated().any():
            seen = {}
            new_cols = []
            for c in raw_df.columns:
                if c not in seen:
                    seen[c] = 0
                    new_cols.append(c)
                else:
                    seen[c] += 1
                    new_cols.append(f"{c}_dup{seen[c]}")
            raw_df.columns = new_cols
        return raw_df
    
    def get_sheet_names(self, excel_path: str) -> List[str]:
        """获取 Excel 文件的所有工作表名称"""
        wb = load_workbook(excel_path, read_only=True)
        sheets = wb.sheetnames
        wb.close()
        return sheets
    
    def import_from_excel(
        self,
        excel_path: str,
        sheet_name: str = None,
        column_mapping: Dict[str, str] = None,
        skip_header: bool = True
    ) -> Dict[str, Any]:
        """从 Excel 导入数据"""
        import_id = Path(excel_path).stem + '_' + pd.Timestamp.now().strftime('%Y%m%d%H%M%S')
        
        # 读取 Excel：自动检测列名行（避免跳行导致读错数据）
        header_row = 0
        try:
            raw = pd.read_excel(excel_path, sheet_name=sheet_name, nrows=3, dtype=str, header=None)
            if isinstance(raw, dict):
                raw = list(raw.values())[0] if raw else pd.DataFrame()
            for h in range(min(3, len(raw))):
                row_str = str(raw.iloc[h].tolist() if hasattr(raw.iloc[h], 'tolist') else list(raw[h]))
                if any(p in row_str for p in ['院校', '专业', '代号', '名称', '投档', '省控线']):
                    header_row = h
                    break
        except Exception as e:
            print(f"Header detection failed: {e}")

        raw_df = pd.read_excel(excel_path, sheet_name=sheet_name, header=header_row, dtype=str)
        # 处理 pandas 返回 dict 的情况（重复列名导致）
        if isinstance(raw_df, dict):
            raw_df = list(raw_df.values())[0]  # 取第一 sheet
        # 重命名重复列（保留第一个，去掉重复）
        if raw_df.columns.duplicated().any():
            seen = {}
            new_cols = []
            for c in raw_df.columns:
                if c not in seen:
                    seen[c] = 0
                    new_cols.append(c)
                else:
                    seen[c] += 1
                    new_cols.append(f"{c}_dup{seen[c]}")
            raw_df.columns = new_cols
        df = raw_df
        
        # 自动检测列映射（防重复）
        if not column_mapping:
            column_mapping = self._auto_detect_columns(df.columns.tolist(), df)
        
        # 重命名列（可能产生重复列名，由 _safe_val 处理）
        df = df.rename(columns=column_mapping)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        universities_count = 0
        groups_count = 0
        majors_count = 0
        preview_count = 0
        
        for idx, row in df.iterrows():
            uc = _safe_val(row.get('university_code'))
            un = _safe_val(row.get('university_name'))
            gc = _safe_val(row.get('group_code'))
            gn = _safe_val(row.get('group_name'))
            mc = _safe_val(row.get('major_code'))
            mn = _safe_val(row.get('major_name'))
            dur = _safe_val(row.get('duration'))
            pc = _safe_val(row.get('plan_count'))
            tui = _safe_val(row.get('tuition'))
            sr = _safe_val(row.get('subject_requirement'))
            rm = _safe_val(row.get('remarks'))
            
            # 写入预览表
            preview_count += 1
            cursor.execute('''
                INSERT INTO import_preview 
                (import_id, row_num, university_code, university_name, group_code, group_name,
                 major_code, major_name, duration, plan_count, tuition, subject_requirement, remarks)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                import_id,
                idx + 2 if skip_header else idx + 1,
                uc, un, gc, gn, mc, mn, dur, pc, tui, sr, rm
            ))
            
            # 插入院校表
            if uc and un:
                try:
                    cursor.execute('''
                        INSERT OR REPLACE INTO universities (code, name, city)
                        VALUES (?, ?, ?)
                    ''', (uc, un, ''))
                    universities_count += 1
                except Exception as e:
                    print(f"Insert university failed: {e}")
            
            # 插入专业组表
            if gc and uc:
                try:
                    plan = int(pc) if pc.isdigit() else 0
                    cursor.execute('''
                        INSERT OR REPLACE INTO major_groups 
                        (university_code, group_code, group_name, plan_count, subject_requirement)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (uc, gc, gn, plan, sr))
                    groups_count += 1
                except Exception as e:
                    print(f"Insert group failed: {e}")
            
            # 插入专业表
            if mc and uc:
                try:
                    dur_int = int(dur) if dur.isdigit() else 4
                    plan_int = int(pc) if pc.isdigit() else 0
                    cursor.execute('''
                        INSERT OR REPLACE INTO majors 
                        (university_code, group_code, major_code, major_name, duration, plan_count, tuition, remarks)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (uc, gc, mc, mn, dur_int, plan_int, tui, rm))
                    majors_count += 1
                except Exception as e:
                    print(f"Insert major failed: {e}")
        
        conn.commit()
        conn.close()
        
        return {
            'import_id': import_id,
            'total_rows': len(df),
            'universities': universities_count,
            'major_groups': groups_count,
            'majors': majors_count,
            'preview_rows': preview_count
        }
    
    def _auto_detect_columns(self, columns: List[str], df: pd.DataFrame = None) -> Dict[str, str]:
        """
        自动检测列名映射。
        防止多个同名列映射到同一目标——每个 target 只保留第一次匹配。
        """
        mapping = {}
        used_targets = set()
        
        patterns = {
            'university_code': ['院校代号', '院校代码', '学校代号'],
            'university_name': ['院校名称', '学校名称'],
            'group_code': ['专业组代号', '专业组代码', '组代号'],
            'group_name': ['专业组名称', '组名称'],
            'major_code': ['专业代号', '专业代码'],
            'major_name': ['专业名称'],
            'duration': ['学制', '学制/年'],
            'plan_count': ['计划数', '人数'],
            'tuition': ['收费', '学费', '收费标准'],
            'subject_requirement': ['科目要求', '再选科目'],
            'remarks': ['备注']
        }
        
        for col in columns:
            col_lower = str(col).lower().strip()
            for target, patterns_list in patterns.items():
                if target in used_targets:
                    continue
                for pattern in patterns_list:
                    if pattern in col_lower:
                        mapping[col] = target
                        used_targets.add(target)
                        break
        
        return mapping
    
    def get_import_preview(self, import_id: str) -> pd.DataFrame:
        """获取导入预览数据"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            'SELECT * FROM import_preview WHERE import_id = ? ORDER BY row_num',
            conn,
            params=(import_id,)
        )
        conn.close()
        return df
    
    def get_statistics(self) -> Dict[str, int]:
        """获取数据库统计信息"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM universities')
        universities = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM major_groups')
        groups = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM majors')
        majors = cursor.fetchone()[0]
        conn.close()
        return {'universities': universities, 'major_groups': groups, 'majors': majors}



def get_base_dir() -> str:
    """获取应用程序基础目录（支持 PyInstaller 打包）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print("Usage: python excel_importer.py <excel_path>")
        sys.exit(1)
    
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    import uvicorn
    
    app = FastAPI(title="高考志愿填报数据导入 API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    db_path = os.path.join(get_base_dir(), 'Database', 'gaokao.db')
    importer = ExcelImporter(db_path)
    
    @app.get("/")
    def root():
        return {"message": "高考志愿填报数据导入 API", "version": "1.1"}
    
    @app.get("/stats")
    def get_stats():
        return importer.get_statistics()
    
    @app.post("/upload")
    async def upload_excel(file: UploadFile = File(...)):
        if file.filename is None:
            raise HTTPException(status_code=400, detail="filename is None")
        if not file.filename.endswith(('.xlsx', '.xls')):
            raise HTTPException(status_code=400, detail="只支持 Excel 文件 (.xlsx, .xls)")
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
            content = await file.read()
            tmp.write(content)
            tmp_path = tmp.name
        
        try:
            return importer.import_from_excel(tmp_path)
        finally:
            os.unlink(tmp_path)
    
    uvicorn.run(app, host="127.0.0.1", port=8000)
