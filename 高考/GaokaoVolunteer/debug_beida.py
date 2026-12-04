import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

student_rank = 10000
year = 2025
subject_type = '物理类'
province = '黑龙江%'

# 加载分数段表
cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = ? AND SubjectType = ? AND Province LIKE ?
    ORDER BY Score DESC
""", (year, subject_type, province))
rank_cache = cursor.fetchall()

# 加载录取线
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE Year = ? AND SubjectType = ? AND Province LIKE ?
""", (year, subject_type, province))
lines = {}
for row in cursor.fetchall():
    key = f"{row[0]}|{row[2]}"
    lines[key] = {
        'code': row[0],
        'name': row[1],
        'group': row[2],
        'score': row[3]
    }

# 检查北京大学的所有专业组
print("=== 北京大学（1001）的详细分析 ===\n")

# 专业表中的专业
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name
    FROM heilongjiang_majors
    WHERE university_code = '1001' AND source LIKE '%physics%'
""")
majors = cursor.fetchall()

for m in majors:
    key = f"{m[0]}|{m[2]}"
    print(f"专业: {m[1]} - 组 {m[2]} - {m[3]}")
    
    if key in lines:
        line = lines[key]
        score = line['score']
        
        # 查找录取位次
        rank = None
        for s, r in rank_cache:
            if s <= score:
                rank = r
                break
        
        if rank:
            rank_gap = (rank - student_rank) / student_rank
            print(f"  录取线: {score}分, 录取位次: {rank}")
            print(f"  位次差: {rank_gap:.2%}")
            
            # 判定档位
            if -0.40 <= rank_gap <= -0.20:
                print(f"  -> 冲一冲")
            elif -0.20 <= rank_gap < -0.05:
                print(f"  -> 稳一稳")
            elif -0.05 <= rank_gap < 0.15:
                print(f"  -> 保一保")
            elif 0.15 <= rank_gap <= 0.40:
                print(f"  -> 垫一垫")
            else:
                print(f"  -> 淘汰")
    else:
        # 无法匹配录取线
        default_rank = student_rank // 2
        rank_gap = (default_rank - student_rank) / student_rank
        print(f"  无匹配录取线，使用默认位次: {default_rank}")
        print(f"  位次差: {rank_gap:.2%}")
        print(f"  -> 淘汰（超出范围）")
    
    print()

print("\n=== 中国传媒大学（1023）的详细分析 ===\n")

cursor.execute("""
    SELECT university_code, university_name, group_code, major_name
    FROM heilongjiang_majors
    WHERE university_code = '1023' AND source LIKE '%physics%'
""")
majors = cursor.fetchall()

for m in majors:
    key = f"{m[0]}|{m[2]}"
    print(f"专业: {m[1]} - 组 {m[2]} - {m[3]}")
    
    if key in lines:
        line = lines[key]
        score = line['score']
        
        rank = None
        for s, r in rank_cache:
            if s <= score:
                rank = r
                break
        
        if rank:
            rank_gap = (rank - student_rank) / student_rank
            print(f"  录取线: {score}分, 录取位次: {rank}")
            print(f"  位次差: {rank_gap:.2%}")
            
            if -0.40 <= rank_gap <= -0.20:
                print(f"  -> 冲一冲")
            elif -0.20 <= rank_gap < -0.05:
                print(f"  -> 稳一稳")
            elif -0.05 <= rank_gap < 0.15:
                print(f"  -> 保一保")
            elif 0.15 <= rank_gap <= 0.40:
                print(f"  -> 垫一垫")
            else:
                print(f"  -> 淘汰")
    else:
        default_rank = student_rank // 2
        rank_gap = (default_rank - student_rank) / student_rank
        print(f"  无匹配录取线，使用默认位次: {default_rank}")
        print(f"  位次差: {rank_gap:.2%}")
        print(f"  -> 淘汰")
    
    print()

conn.close()
