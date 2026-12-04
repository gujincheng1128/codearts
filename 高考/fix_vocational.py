import sqlite3, os, re, openpyxl, xlrd

DB = r'D:\opencode\gz\高考\GaokaoVolunteer\Database\gaokao.db'
SJ = r'D:\opencode\gz\高考\sj'
conn = sqlite3.connect(DB)
cur = conn.cursor()

def find_file(kw):
    for f in os.listdir(SJ):
        if all(k in f for k in kw):
            return os.path.join(SJ, f)
    return None

def parse_score(val):
    m = re.search(r'\d+', str(val))
    return int(m.group()) if m else None

def subj_map(s):
    if '理工' in s or '物理' in s: return '物理类'
    if '文史' in s or '历史' in s or '文科' in s: return '历史类'
    return None

def import_voc_4col(fpath, year, label):
    """Import 4-column vocational .xls: 院校代码|科类|院校名称|投档分"""
    if not fpath: print(f'  [SKIP] {label}: file not found'); return 0
    wb = xlrd.open_workbook(fpath)
    ws = wb.sheet_by_index(0)
    rows = []
    for r in range(ws.nrows):
        v0 = str(ws.cell_value(r, 0)).strip()
        if r < 2 or not v0 or v0 == '院校代码':
            continue
        code = v0
        subject_raw = str(ws.cell_value(r, 1)).strip()
        name = str(ws.cell_value(r, 2)).strip()
        score = parse_score(ws.cell_value(r, 3))
        subject = subj_map(subject_raw)
        if not code or not name or score is None or not subject:
            continue
        rows.append((year, '黑龙江省', subject, code, name, '', '', score))
    wb.release_resources()
    cur.executemany(
        "INSERT OR IGNORE INTO VocationalAdmissionLines (Year, Province, SubjectType, UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore) VALUES (?,?,?,?,?,?,?,?)",
        rows
    )
    conn.commit()
    print(f'  {label}: {len(rows)} rows')
    return len(rows)

def import_voc_12col(fpath, year, label):
    """Import 12-column vocational .xlsx: same format as 本科"""
    if not fpath: print(f'  [SKIP] {label}: file not found'); return 0
    wb = openpyxl.load_workbook(fpath, read_only=True, data_only=True)
    ws = wb.active
    rows = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i < 2: continue
        subject_raw = str(row[0]).strip() if row[0] else ''
        code = str(row[1]).strip() if len(row) > 1 and row[1] else ''
        name = str(row[2]).strip() if len(row) > 2 and row[2] else ''
        gc = str(row[3]).strip() if len(row) > 3 and row[3] else ''
        gn = str(row[4]).strip() if len(row) > 4 and row[4] else ''
        score = parse_score(row[5]) if len(row) > 5 else None
        subject = subj_map(subject_raw)
        if not code or not name or score is None or not subject:
            continue
        rows.append((year, '黑龙江省', subject, code, name, gc, gn, score))
    wb.close()
    cur.executemany(
        "INSERT OR IGNORE INTO VocationalAdmissionLines (Year, Province, SubjectType, UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore) VALUES (?,?,?,?,?,?,?,?)",
        rows
    )
    conn.commit()
    print(f'  {label}: {len(rows)} rows')
    return len(rows)

print('=== 导入 Vocational 高职(专科)投档线 ===\n')

# 2021-2023: 4-column .xls format
import_voc_4col(find_file(['2021', '高职', '投档']), 2021, '2021 高职(专科)')
import_voc_4col(find_file(['2022', '高职', '投档']), 2022, '2022 高职(专科)')
import_voc_4col(find_file(['2023', '高职', '投档']), 2023, '2023 高职(专科)')

# 2024: 12-column .xlsx format
import_voc_12col(find_file(['2024', '高职', '历史']), 2024, '2024 高职(专科) 历史类')
import_voc_12col(find_file(['2024', '高职', '物理']), 2024, '2024 高职(专科) 物理类')

# 2025: 12-column .xlsx format
import_voc_12col(find_file(['2025', '高职', '历史']), 2025, '2025 高职(专科) 历史类')
import_voc_12col(find_file(['2025', '高职', '物理']), 2025, '2025 高职(专科) 物理类')

# Validation
print('\n=== VocationalAdmissionLines 验证 ===')
cur.execute('SELECT Year, SubjectType, COUNT(*) FROM VocationalAdmissionLines GROUP BY Year, SubjectType ORDER BY Year, SubjectType')
total = 0
for r in cur.fetchall():
    print(f'  {r[0]} {r[1]}: {r[2]:,} 行')
    total += r[2]
print(f'  合计: {total:,} 行')

conn.close()
print('\nDone!')
