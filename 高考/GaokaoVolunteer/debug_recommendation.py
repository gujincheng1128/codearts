import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 1. 检查 ScoreSegments 表的数据
print("=== ScoreSegments 表检查 ===")
cursor.execute("""
    SELECT Year, SubjectType, Province, COUNT(*) 
    FROM ScoreSegments 
    GROUP BY Year, SubjectType, Province
    ORDER BY Year DESC
""")
for row in cursor.fetchall():
    print(f"年份: {row[0]}, 科目: {row[1]}, 省份: {row[2]}, 记录数: {row[3]}")

# 2. 检查 AdmissionLines 表
print("\n=== AdmissionLines 表检查 ===")
cursor.execute("""
    SELECT Year, SubjectType, COUNT(*) 
    FROM AdmissionLines 
    GROUP BY Year, SubjectType
    ORDER BY Year DESC
""")
for row in cursor.fetchall():
    print(f"年份: {row[0]}, 科目: {row[1]}, 记录数: {row[2]}")

# 3. 检查 heilongjiang_majors 表
print("\n=== heilongjiang_majors 表检查 ===")
cursor.execute("""
    SELECT source, COUNT(*) 
    FROM heilongjiang_majors 
    GROUP BY source
""")
for row in cursor.fetchall():
    print(f"来源: {row[0]}, 记录数: {row[1]}")

# 4. 检查数据关联：一条完整的推荐链路
print("\n=== 测试数据关联 ===")
# 取一条专业记录
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name 
    FROM heilongjiang_majors 
    WHERE source LIKE '%physics%' 
    LIMIT 1
""")
major = cursor.fetchone()
if major:
    print(f"专业: {major[1]} - {major[3]} (代码: {major[0]}, 组: {major[2]})")
    
    # 查找对应的录取线
    cursor.execute("""
        SELECT UniversityName, GroupCode, AdmissionScore, Year
        FROM AdmissionLines
        WHERE UniversityCode = ? AND GroupCode = ? AND SubjectType = '物理类'
        ORDER BY Year DESC
        LIMIT 5
    """, (major[0], major[2]))
    print("\n对应录取线:")
    for line in cursor.fetchall():
        print(f"  {line[0]} - 组{line[1]} - 分数: {line[2]} - 年份: {line[3]}")
        
        # 查找分数对应的位次
        if line[2] and line[3]:
            cursor.execute("""
                SELECT Score, CumulativeRank
                FROM ScoreSegments
                WHERE Year = ? AND SubjectType = '物理类' AND Province LIKE '黑龙江%'
                AND Score <= ?
                ORDER BY Score DESC
                LIMIT 1
            """, (line[3], line[2]))
            rank_info = cursor.fetchone()
            if rank_info:
                print(f"    -> 对应位次: {rank_info[1]}")

conn.close()
