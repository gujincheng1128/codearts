import sqlite3

# 连接数据库
conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 查询 Index 1001 和 1023 的信息
print("=== Index 1001 和 1023 的信息 ===")
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name 
    FROM heilongjiang_majors 
    WHERE rowid IN (1001, 1023)
""")
for row in cursor.fetchall():
    print(f"院校代码: {row[0]}, 院校名称: {row[1]}, 组代码: {row[2]}, 专业: {row[3]}")

# 查询北京大学和中国传媒大学的录取线
print("\n=== 北京大学和中国传媒大学录取线 ===")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityName LIKE '%北京大学%' OR UniversityName LIKE '%中国传媒%'
    ORDER BY UniversityName, GroupCode
""")
for row in cursor.fetchall():
    print(f"{row[0]} | {row[1]} | 组{row[2]} | 分数: {row[3]}")

# 查询分数段表，计算录取位次
print("\n=== 分数段表示例（计算录取位次）===")
cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = (SELECT MAX(Year) FROM ScoreSegments) AND SubjectType = '物理类'
    ORDER BY Score DESC
    LIMIT 20
""")
print("分数 | 累计位次")
for row in cursor.fetchall():
    print(f"{row[0]} | {row[1]}")

conn.close()
