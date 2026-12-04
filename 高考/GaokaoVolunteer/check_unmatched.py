import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 检查有多少专业的录取位次为 0 或异常
cursor.execute("""
    SELECT COUNT(*) FROM heilongjiang_majors m
    LEFT JOIN AdmissionLines l 
        ON m.university_code = l.UniversityCode 
        AND m.group_code = l.GroupCode 
        AND l.Year = 2025 
        AND l.SubjectType = '物理类'
    WHERE m.source LIKE '%physics%' AND l.AdmissionScore IS NULL
""")
unmatched = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM heilongjiang_majors WHERE source LIKE '%physics%'")
total = cursor.fetchone()[0]

print(f"总专业数: {total}")
print(f"无匹配录取线的专业数: {unmatched}")
print(f"匹配率: {(total - unmatched) / total * 100:.1f}%")

# 检查北京大学和中国传媒大学的具体情况
print("\n=== 北京大学（1001）的专业组代码 ===")
cursor.execute("""
    SELECT DISTINCT group_code FROM heilongjiang_majors 
    WHERE university_code = '1001' AND source LIKE '%physics%'
""")
print(f"专业表中的组代码: {[r[0] for r in cursor.fetchall()]}")

cursor.execute("""
    SELECT DISTINCT GroupCode FROM AdmissionLines 
    WHERE UniversityCode = '1001' AND Year = 2025 AND SubjectType = '物理类'
""")
print(f"录取线表中的组代码: {[r[0] for r in cursor.fetchall()]}")

print("\n=== 中国传媒大学（1023）的专业组代码 ===")
cursor.execute("""
    SELECT DISTINCT group_code FROM heilongjiang_majors 
    WHERE university_code = '1023' AND source LIKE '%physics%'
""")
print(f"专业表中的组代码: {[r[0] for r in cursor.fetchall()]}")

cursor.execute("""
    SELECT DISTINCT GroupCode FROM AdmissionLines 
    WHERE UniversityCode = '1023' AND Year = 2025 AND SubjectType = '物理类'
""")
print(f"录取线表中的组代码: {[r[0] for r in cursor.fetchall()]}")

# 检查录取位次为 0 的专业会被如何处理
print("\n=== 检查代码逻辑：录取位次 <= 0 的处理 ===")
print("从代码看，如果 AdmissionRank <= 0，会使用默认值：")
print("    admissionRank = studentRank / 2")
print("这会导致录取位次被错误计算！")

conn.close()
