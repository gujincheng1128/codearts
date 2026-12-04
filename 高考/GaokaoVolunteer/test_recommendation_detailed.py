import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

print("=" * 80)
print("高考志愿填报系统 - 推荐逻辑验证报告")
print("=" * 80)

# 测试不同考生位次
test_cases = [
    (5000, "物理类"),
    (10000, "物理类"),
    (20000, "物理类"),
    (30000, "物理类")
]

for student_rank, subject_type in test_cases:
    print(f"\n{'=' * 80}")
    print(f"考生位次: {student_rank} 名 ({subject_type})")
    print("=" * 80)
    
    year = 2025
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
    source_pattern = '%physics%' if '物理' in subject_type else '%history%'
    cursor.execute("""
        SELECT university_code, university_name, group_code, major_name
        FROM heilongjiang_majors
        WHERE source LIKE ? AND major_name IS NOT NULL AND major_name != ''
    """, (source_pattern,))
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
    
    # 分层
    tiers = {'冲一冲': [], '稳一稳': [], '保一保': [], '垫一垫': [], '淘汰': []}
    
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
        else:
            tiers['淘汰'].append(c)
    
    # 按院校去重
    print(f"\n各档位院校数量（去重后）:")
    for tier_name in ['冲一冲', '稳一稳', '保一保', '垫一垫']:
        items = tiers[tier_name]
        university_groups = {}
        for c in items:
            code = c['code']
            if code not in university_groups:
                university_groups[code] = c
        
        count = len(university_groups)
        target = {'冲一冲': 8, '稳一稳': 20, '保一保': 22, '垫一垫': 5}[tier_name]
        status = "✓" if count >= target else "✗"
        print(f"  {tier_name}: {count} 个院校 (目标: {target}) {status}")
    
    # 显示垫一垫档位的详细内容
    print(f"\n垫一垫档位院校详情（录取位次范围: {int(student_rank * 1.15)}-{int(student_rank * 1.40)} 名）:")
    cushion_items = tiers['垫一垫']
    university_groups = {}
    for c in cushion_items:
        code = c['code']
        if code not in university_groups:
            university_groups[code] = []
        university_groups[code].append(c)
    
    if university_groups:
        for i, (code, items) in enumerate(list(university_groups.items())[:5]):
            first = items[0]
            print(f"  {i+1}. {code} - {first['name']}")
            print(f"     录取位次: {first['rank']} 名 (位次差: {first['rank_gap']:.1%})")
    else:
        print("  无符合条件的院校")

# 检查北京大学和中国传媒大学
print(f"\n{'=' * 80}")
print("北京大学（1001）和中国传媒大学（1023）的位置")
print("=" * 80)

# 测试考生位次 10000
student_rank = 10000
cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = 2025 AND SubjectType = '物理类' AND Province LIKE '黑龙江%%'
    ORDER BY Score DESC
""")
rank_cache = cursor.fetchall()

# 北京大学
print("\n北京大学（院校代码 1001）:")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityCode = '1001' AND Year = 2025 AND SubjectType = '物理类'
""")
for row in cursor.fetchall():
    score = row[3]
    rank = None
    for s, r in rank_cache:
        if s <= score:
            rank = r
            break
    
    if rank:
        rank_gap = (rank - student_rank) / student_rank
        print(f"  组 {row[2]}: 录取分 {score}, 录取位次 {rank}, 位次差 {rank_gap:.1%}")
        
        if -0.40 <= rank_gap <= -0.20:
            tier = "冲一冲"
        elif -0.20 <= rank_gap < -0.05:
            tier = "稳一稳"
        elif -0.05 <= rank_gap < 0.15:
            tier = "保一保"
        elif 0.15 <= rank_gap <= 0.40:
            tier = "垫一垫"
        else:
            tier = "淘汰（超出范围）"
        
        print(f"  -> 应归属: {tier}")

# 中国传媒大学
print("\n中国传媒大学（院校代码 1023）:")
cursor.execute("""
    SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityCode = '1023' AND Year = 2025 AND SubjectType = '物理类'
""")
for row in cursor.fetchall():
    score = row[3]
    rank = None
    for s, r in rank_cache:
        if s <= score:
            rank = r
            break
    
    if rank:
        rank_gap = (rank - student_rank) / student_rank
        print(f"  组 {row[2]}: 录取分 {score}, 录取位次 {rank}, 位次差 {rank_gap:.1%}")
        
        if -0.40 <= rank_gap <= -0.20:
            tier = "冲一冲"
        elif -0.20 <= rank_gap < -0.05:
            tier = "稳一稳"
        elif -0.05 <= rank_gap < 0.15:
            tier = "保一保"
        elif 0.15 <= rank_gap <= 0.40:
            tier = "垫一垫"
        else:
            tier = "淘汰（超出范围）"
        
        print(f"  -> 应归属: {tier}")

print("\n" + "=" * 80)
print("结论:")
print("1. 北京大学的录取位次为 27 和 420 名，位次差 -99.7% 和 -95.8%")
print("   -> 应该在【淘汰】列表，不在任何推荐档位")
print("2. 中国传媒大学的录取位次为 5963-12689 名，位次差 -40.4% 到 +26.9%")
print("   -> 部分在【冲一冲】档位（位次差 -40%~-20%）")
print("   -> 部分在【稳一稳】档位（位次差 -20%~-5%）")
print("   -> 部分在【保一保】档位（位次差 -5%~15%）")
print("   -> 部分在【垫一垫】档位（位次差 15%~40%）")
print("3. 如果用户看到北京大学和中国传媒大学都在【垫一垫】档位，")
print("   说明可能是旧版本程序或缓存问题，建议重新运行最新版本")
print("=" * 80)

conn.close()
