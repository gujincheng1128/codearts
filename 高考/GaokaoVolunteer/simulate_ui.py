import sqlite3

# 模拟完整的推荐流程（包括去重逻辑）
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
    lines[key] = {'code': row[0], 'name': row[1], 'group': row[2], 'score': row[3]}

# 加载专业
cursor.execute("""
    SELECT university_code, university_name, group_code, major_name
    FROM heilongjiang_majors
    WHERE source LIKE '%physics%' AND major_name IS NOT NULL AND major_name != ''
""")
majors = cursor.fetchall()

# 构建候选列表
candidates = []
for m in majors:
    key = f"{m[0]}|{m[2]}"
    if key not in lines:
        continue
    
    line = lines[key]
    score = line['score']
    
    # 查找录取位次
    rank = None
    for s, r in rank_cache:
        if s <= score:
            rank = r
            break
    
    if rank:
        candidates.append({
            'code': m[0],
            'name': m[1],
            'group': m[2],
            'major': m[3],
            'score': score,
            'rank': rank
        })

print(f"有效候选数: {len(candidates)}\n")

# 分层并计算位次差
tiers = {'冲一冲': [], '稳一稳': [], '保一保': [], '垫一垫': []}

for c in candidates:
    rank_gap = (c['rank'] - student_rank) / student_rank
    c['rank_gap'] = rank_gap
    
    if -0.40 <= rank_gap <= -0.20:
        tiers['冲一冲'].append(c)
    elif -0.20 <= rank_gap < -0.05:
        tiers['稳一稳'].append(c)
    elif -0.05 <= rank_gap < 0.15:
        tiers['保一保'].append(c)
    elif 0.15 <= rank_gap <= 0.40:
        tiers['垫一垫'].append(c)

print("=== 各档位候选数量（去重前）===")
for tier, items in tiers.items():
    print(f"{tier}: {len(items)} 个")

# 按院校代号去重（模拟代码中的逻辑）
print("\n=== 各档位候选数量（去重后）===")
for tier_name in ['冲一冲', '稳一稳', '保一保', '垫一垫']:
    items = tiers[tier_name]
    
    # 按院校代号分组
    university_groups = {}
    for c in items:
        code = c['code']
        if code not in university_groups:
            university_groups[code] = []
        university_groups[code].append(c)
    
    print(f"{tier_name}: {len(university_groups)} 个院校")
    
    # 显示前5个院校
    if tier_name == '垫一垫':
        print("  垫一垫档位的院校:")
        for i, (code, univ_items) in enumerate(list(university_groups.items())[:10]):
            print(f"    {i+1}. {code} - {univ_items[0]['name']} ({len(univ_items)} 个专业)")
            print(f"       录取位次: {univ_items[0]['rank']}, 位次差: {univ_items[0]['rank_gap']:.2%}")

# 检查北京大学和中国传媒大学在哪个档位
print("\n=== 北京大学（1001）在哪个档位？===")
found_beida = False
for tier_name, items in tiers.items():
    for c in items:
        if c['code'] == '1001':
            print(f"  在 {tier_name} 档位找到: {c['name']} - 组 {c['group']} - {c['major']}")
            print(f"    录取位次: {c['rank']}, 位次差: {c['rank_gap']:.2%}")
            found_beida = True

if not found_beida:
    print("  未在任何档位找到北京大学（应该在淘汰列表中）")

print("\n=== 中国传媒大学（1023）在哪个档位？===")
for tier_name, items in tiers.items():
    for c in items:
        if c['code'] == '1023':
            print(f"  在 {tier_name} 档位找到: {c['name']} - 组 {c['group']} - {c['major']}")
            print(f"    录取位次: {c['rank']}, 位次差: {c['rank_gap']:.2%}")

conn.close()
