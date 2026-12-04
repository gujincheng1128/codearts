# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# Test different student ranks
test_ranks = [5000, 10000, 20000, 30000]

print("Cushion Tier Test Report")
print("=" * 60)

for student_rank in test_ranks:
    year = 2025
    subject_type = '物理类'
    province = '黑龙江%'
    
    # Load rank cache
    cursor.execute("""
        SELECT Score, CumulativeRank 
        FROM ScoreSegments 
        WHERE Year = ? AND SubjectType = ? AND Province LIKE ?
        ORDER BY Score DESC
    """, (year, subject_type, province))
    rank_cache = cursor.fetchall()
    
    # Load admission lines
    cursor.execute("""
        SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore
        FROM AdmissionLines
        WHERE Year = ? AND SubjectType = ? AND Province LIKE ?
    """, (year, subject_type, province))
    lines = {}
    for row in cursor.fetchall():
        key = f"{row[0]}|{row[2]}"
        lines[key] = {'code': row[0], 'name': row[1], 'group': row[2], 'score': row[3]}
    
    # Load majors
    cursor.execute("""
        SELECT university_code, university_name, group_code, major_name
        FROM heilongjiang_majors
        WHERE source LIKE '%physics%' AND major_name IS NOT NULL
    """)
    majors = cursor.fetchall()
    
    # Build candidates
    candidates = []
    for m in majors:
        key = f"{m[0]}|{m[2]}"
        if key not in lines:
            continue
        
        line = lines[key]
        score = line['score']
        
        # Find admission rank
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
                'rank': rank
            })
    
    # Classify into tiers
    cushion = []
    for c in candidates:
        rank_gap = (c['rank'] - student_rank) / student_rank
        if 0.15 <= rank_gap <= 0.40:
            cushion.append(c)
    
    # Deduplicate by university code
    university_groups = {}
    for c in cushion:
        code = c['code']
        if code not in university_groups:
            university_groups[code] = c
    
    cushion_count = len(university_groups)
    
    print(f"\nStudent Rank: {student_rank}")
    print(f"  Cushion Tier: {cushion_count} universities (target: 5)")
    print(f"  Expected rank range: {int(student_rank * 1.15)} - {int(student_rank * 1.40)}")
    
    if cushion_count > 0:
        print(f"  Top 3 cushion universities:")
        for i, (code, c) in enumerate(list(university_groups.items())[:3]):
            print(f"    {i+1}. {code} - {c['name']} (rank: {c['rank']})")

# Check Peking University and Communication University
print("\n" + "=" * 60)
print("Peking University (1001) and Communication University (1023)")
print("=" * 60)

student_rank = 10000

cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = 2025 AND SubjectType = '物理类' AND Province LIKE '黑龙江%'
    ORDER BY Score DESC
""")
rank_cache = cursor.fetchall()

# Peking University
print("\nPeking University (Code 1001):")
cursor.execute("""
    SELECT UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityCode = '1001' AND Year = 2025 AND SubjectType = '物理类'
""")
for row in cursor.fetchall():
    score = row[2]
    rank = None
    for s, r in rank_cache:
        if s <= score:
            rank = r
            break
    
    if rank:
        rank_gap = (rank - student_rank) / student_rank
        print(f"  Group {row[1]}: score {score}, rank {rank}, gap {rank_gap:.1%}")
        
        if 0.15 <= rank_gap <= 0.40:
            print(f"    -> Should be in CUSHION tier")
        else:
            print(f"    -> NOT in cushion tier")

# Communication University
print("\nCommunication University (Code 1023):")
cursor.execute("""
    SELECT UniversityName, GroupCode, AdmissionScore
    FROM AdmissionLines
    WHERE UniversityCode = '1023' AND Year = 2025 AND SubjectType = '物理类'
""")
for row in cursor.fetchall():
    score = row[2]
    rank = None
    for s, r in rank_cache:
        if s <= score:
            rank = r
            break
    
    if rank:
        rank_gap = (rank - student_rank) / student_rank
        print(f"  Group {row[1]}: score {score}, rank {rank}, gap {rank_gap:.1%}")
        
        if 0.15 <= rank_gap <= 0.40:
            print(f"    -> Should be in CUSHION tier")
        else:
            print(f"    -> NOT in cushion tier (gap not in 15%-40% range)")

print("\n" + "=" * 60)
print("CONCLUSION:")
print("1. Peking University: rank 27-420, gap -99.7% to -95.8%")
print("   -> Should be in ELIMINATED list (not in any recommendation tier)")
print("2. Communication University: rank 5963-12689, gap -40.4% to +26.9%")
print("   -> Different groups in different tiers")
print("   -> Some in RUSH tier (gap -40% to -20%)")
print("   -> Some in STABLE tier (gap -20% to -5%)")
print("   -> Some in SAFE tier (gap -5% to 15%)")
print("   -> Some in CUSHION tier (gap 15% to 40%)")
print("3. If users see these universities in CUSHION tier,")
print("   it might be an old version or cache issue")
print("=" * 60)

conn.close()
