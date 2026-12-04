import sqlite3
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

DB_PATH = r'D:\opencode\gz\高考\GaokaoVolunteer\Database\gaokao.db'
FILES = {
    '历史类': r'D:\opencode\gz\高考\sj\2020年文史专业投档分数线.xlsx',
    '物理类': r'D:\opencode\gz\高考\sj\2020年理工专业投档分数线.xlsx',
}

import openpyxl

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

c.execute('''
    CREATE TABLE IF NOT EXISTS MajorAdmissionLines (
        Id INTEGER PRIMARY KEY AUTOINCREMENT,
        Year INTEGER NOT NULL,
        SubjectType TEXT NOT NULL,
        BatchName TEXT,
        UniversityCode TEXT,
        UniversityName TEXT,
        MajorName TEXT,
        MinScore INTEGER,
        MaxScore INTEGER,
        CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

c.execute('CREATE INDEX IF NOT EXISTS idx_major_year_subject ON MajorAdmissionLines(Year, SubjectType)')
c.execute('CREATE INDEX IF NOT EXISTS idx_major_university ON MajorAdmissionLines(UniversityCode, UniversityName)')

total = 0
for subject, path in FILES.items():
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    rows = []
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, values_only=True):
        batch, code, name, major, min_score, max_score = row
        try:
            min_score = int(float(str(min_score).replace(',', ''))) if min_score is not None else None
        except (ValueError, TypeError):
            import re
            nums = re.findall(r'\d+', str(min_score))
            min_score = int(nums[0]) if nums else None
        
        try:
            max_score = int(float(str(max_score).replace(',', ''))) if max_score is not None else None
        except (ValueError, TypeError):
            import re
            nums = re.findall(r'\d+', str(max_score))
            max_score = int(nums[0]) if nums else None
        
        rows.append((2020, subject, batch, str(code) if code else None, name, major, min_score, max_score))
    
    c.executemany(
        'INSERT INTO MajorAdmissionLines (Year, SubjectType, BatchName, UniversityCode, UniversityName, MajorName, MinScore, MaxScore) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        rows
    )
    print(f'{subject}: {len(rows)} rows imported')
    total += len(rows)

conn.commit()
c.execute('SELECT COUNT(*) FROM MajorAdmissionLines')
print(f'\nTotal MajorAdmissionLines: {c.fetchone()[0]} rows')

c.execute('SELECT COUNT(DISTINCT UniversityName) FROM MajorAdmissionLines')
print(f'Unique universities: {c.fetchone()[0]}')

c.execute('SELECT BatchName, COUNT(*) FROM MajorAdmissionLines GROUP BY BatchName ORDER BY BatchName')
print('\nBy batch:')
for r in c.fetchall():
    print(f'  {r[0]}: {r[1]}')

conn.close()
print('\nDone!')
