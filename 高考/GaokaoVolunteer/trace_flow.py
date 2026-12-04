import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 模拟推荐流程：考生位次 10000 名，物理类
print("=== 模拟推荐流程（考生位次 10000 名，物理类）===\n")

# 1. 获取最新年份
cursor.execute("""
    SELECT MAX(Year) FROM AdmissionLines WHERE SubjectType = '物理类'
""")
latest_year = cursor.fetchone()[0]
print(f"最新年份: {latest_year}")

# 2. 获取分数段表（按分数降序）
cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = ? AND SubjectType = '物理类' AND Province LIKE '黑龙江%%'
    ORDER BY Score DESC
""", (latest_year,))
rank_cache = cursor.fetchall()
print(f"分数段表记录数: {len(rank_cache)}")
print(f"最高分: {rank_cache[0][0]} - 位次 {rank_cache[0][1]}")
print(f"最低分: {rank_cache[-1][0]} - 位次 {rank_cache[-1][1]}")

# 3. 查看北京大学（1001）和中国传媒大学（1023）的录取信息
print("\n=== 北京大学（院校代码 1001）录取信息 ===")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore, Year
    FROM AdmissionLines
    WHERE UniversityCode = '1001' AND SubjectType = '物理类'
    ORDER BY Year DESC
    LIMIT 10
""")
for row in cursor.fetchall():
    print(f"代码: {row[0]}, 名称: {row[1]}, 组: {row[2]}, 分数: {row[3]}, 年份: {row[4]}")
    
    # 查找对应位次
    for score, rank in rank_cache:
        if score <= row[3]:
            print(f"  -> 分数 {row[3]} 对应位次: {rank}")
            break

print("\n=== 中国传媒大学（院校代码 1023）录取信息 ===")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore, Year
    FROM AdmissionLines
    WHERE UniversityCode = '1023' AND SubjectType = '物理类'
    ORDER BY Year DESC
    LIMIT 10
""")
for row in cursor.fetchall():
    print(f"代码: {row[0]}, 名称: {row[1]}, 组: {row[2]}, 分数: {row[3]}, 年份: {row[4]}")
    
    # 查找对应位次
    for score, rank in rank_cache:
        if score <= row[3]:
            print(f"  -> 分数 {row[3]} 对应位次: {rank}")
            break

# 4. 测试：查找录取位次在 11500-14000 的院校（垫一垫档位）
print("\n=== 录取位次在 11500-14000 的院校示例 ===")
cursor.execute("""
    SELECT DISTINCT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE Year = ? AND SubjectType = '物理类'
    ORDER BY AdmissionScore DESC
    LIMIT 50
""", (latest_year,))

found = []
for row in cursor.fetchall():
    # 查找对应位次
    for score, rank in rank_cache:
        if score <= row[3]:
            if 11500 <= rank <= 14000:
                found.append((row[0], row[1], row[2], row[3], rank))
            break

print(f"找到 {len(found)} 所符合条件的院校：")
for item in found[:10]:
    print(f"  {item[1]} - 组{item[2]} - 分数: {item[3]} - 位次: {item[4]}")

conn.close()
