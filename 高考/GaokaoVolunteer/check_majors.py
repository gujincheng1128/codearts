import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 检查 heilongjiang_majors 表中是否有北京大学和中国传媒大学
print("=== heilongjiang_majors 表中的北京大学 ===")
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name, source
    FROM heilongjiang_majors
    WHERE university_code = '1001' AND source LIKE '%physics%'
    LIMIT 10
""")
for row in cursor.fetchall():
    print(f"代码: {row[0]}, 名称: {row[1]}, 组: {row[2]}, 专业: {row[3]}, 来源: {row[4]}")

print("\n=== heilongjiang_majors 表中的中国传媒大学 ===")
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name, source
    FROM heilongjiang_majors
    WHERE university_code = '1023' AND source LIKE '%physics%'
    LIMIT 10
""")
for row in cursor.fetchall():
    print(f"代码: {row[0]}, 名称: {row[1]}, 组: {row[2]}, 专业: {row[3]}, 来源: {row[4]}")

# 检查 heilongjiang_majors 表中有多少条记录
cursor.execute("SELECT COUNT(*) FROM heilongjiang_majors WHERE source LIKE '%physics%'")
total_physics = cursor.fetchone()[0]
print(f"\n物理类专业总数: {total_physics}")

# 检查 AdmissionLines 表中是否有对应的录取线
print("\n=== AdmissionLines 表中的北京大学（2025年物理类）===")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityCode = '1001' AND Year = 2025 AND SubjectType = '物理类'
""")
for row in cursor.fetchall():
    print(f"代码: {row[0]}, 名称: {row[1]}, 组: {row[2]}, 分数: {row[3]}")

print("\n=== AdmissionLines 表中的中国传媒大学（2025年物理类）===")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityCode = '1023' AND Year = 2025 AND SubjectType = '物理类'
""")
for row in cursor.fetchall():
    print(f"代码: {row[0]}, 名称: {row[1]}, 组: {row[2]}, 分数: {row[3]}")

# 检查匹配关系
print("\n=== 检查专业和录取线的匹配关系 ===")
cursor.execute("""
    SELECT DISTINCT m.university_code, m.university_name, m.group_code, l.AdmissionScore
    FROM heilongjiang_majors m
    LEFT JOIN AdmissionLines l 
        ON m.university_code = l.UniversityCode 
        AND m.group_code = l.GroupCode 
        AND l.Year = 2025 
        AND l.SubjectType = '物理类'
    WHERE m.university_code = '1001' AND m.source LIKE '%physics%'
    LIMIT 10
""")
print("北京大学专业与录取线匹配:")
for row in cursor.fetchall():
    print(f"  代码: {row[0]}, 组: {row[2]}, 录取分: {row[3]}")

cursor.execute("""
    SELECT DISTINCT m.university_code, m.university_name, m.group_code, l.AdmissionScore
    FROM heilongjiang_majors m
    LEFT JOIN AdmissionLines l 
        ON m.university_code = l.UniversityCode 
        AND m.group_code = l.GroupCode 
        AND l.Year = 2025 
        AND l.SubjectType = '物理类'
    WHERE m.university_code = '1023' AND m.source LIKE '%physics%'
    LIMIT 10
""")
print("中国传媒大学专业与录取线匹配:")
for row in cursor.fetchall():
    print(f"  代码: {row[0]}, 组: {row[2]}, 录取分: {row[3]}")

conn.close()
