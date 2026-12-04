import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 模拟完整的推荐流程
student_rank = 10000  # 考生位次
subject_type = "物理类"
province = "黑龙江%"
year = 2025

print(f"=== 模拟完整推荐流程（考生位次 {student_rank} 名）===\n")

# 1. 加载分数段表
cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = ? AND SubjectType = ? AND Province LIKE ?
    ORDER BY Score DESC
""", (year, subject_type, province))
rank_cache = cursor.fetchall()

# 2. 加载录取线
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

print(f"录取线记录数: {len(lines)}")

# 3. 加载专业
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name
    FROM heilongjiang_majors
    WHERE source LIKE '%physics%' AND major_name IS NOT NULL AND major_name != ''
""")
majors = cursor.fetchall()
print(f"专业记录数: {len(majors)}")

# 4. 构建候选列表
candidates = []
for m in majors:
    key = f"{m[0]}|{m[2]}"
    if key not in lines:
        continue
    
    line = lines[key]
    admission_score = line['score']
    
    # 查找录取位次
    admission_rank = 0
    for score, rank in rank_cache:
        if score <= admission_score:
            admission_rank = rank
            break
    
    if admission_rank > 0:
        candidates.append({
            'code': m[0],
            'name': m[1],
            'group': m[2],
            'major': m[3],
            'score': admission_score,
            'rank': admission_rank,
            'rank_gap': (admission_rank - student_rank) / student_rank
        })

print(f"有效候选数: {len(candidates)}")

# 5. 分层
tiers = {
    '冲一冲': [],
    '稳一稳': [],
    '保一保': [],
    '垫一垫': [],
    '淘汰': []
}

for c in candidates:
    gap = c['rank_gap']
    
    if -0.40 <= gap <= -0.20:
        tier = '冲一冲'
    elif -0.20 <= gap < -0.05:
        tier = '稳一稳'
    elif -0.05 <= gap < 0.15:
        tier = '保一保'
    elif 0.15 <= gap <= 0.40:
        tier = '垫一垫'
    elif gap < -0.40:
        tier = '淘汰'
    else:
        tier = '淘汰'
    
    tiers[tier].append(c)

print("\n=== 各档位候选数量 ===")
for tier, items in tiers.items():
    print(f"{tier}: {len(items)} 个")

print("\n=== 垫一垫档位示例（前10个）===")
for i, c in enumerate(tiers['垫一垫'][:10]):
    print(f"{i+1}. {c['name']} - 组{c['group']} - {c['major']}")
    print(f"   录取分: {c['score']}, 录取位次: {c['rank']}, 位次差: {c['rank_gap']:.2%}")

# 6. 按院校代号去重
print("\n=== 按院校代号去重后的垫一垫档位 ===")
unique_universities = {}
for c in tiers['垫一垫']:
    code = c['code']
    if code not in unique_universities:
        unique_universities[code] = {
            'name': c['name'],
            'majors': []
        }
    unique_universities[code]['majors'].append(c['major'])

print(f"去重后院校数: {len(unique_universities)}")
for i, (code, info) in enumerate(list(unique_universities.items())[:10]):
    print(f"{i+1}. {code} - {info['name']} - {len(info['majors'])} 个专业")

conn.close()
