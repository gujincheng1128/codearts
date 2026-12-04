import sqlite3

conn = sqlite3.connect('Database/gaokao.db')
cursor = conn.cursor()

# 获取分数段表（降序）
cursor.execute("""
    SELECT Score, CumulativeRank 
    FROM ScoreSegments 
    WHERE Year = (SELECT MAX(Year) FROM ScoreSegments) AND SubjectType = '物理类'
    ORDER BY Score DESC
""")
rank_cache = cursor.fetchall()

# 测试：北京大学录取分 675，应该对应什么位次？
test_scores = [675, 580, 500, 400]

def lookup_rank(score):
    """正确的查找逻辑：找第一个 >= score 的位次"""
    for s, r in rank_cache:
        if s >= score:
            return r
    return rank_cache[-1][1]  # 如果找不到，返回最后一个

for score in test_scores:
    rank = lookup_rank(score)
    print(f"分数 {score} -> 位次 {rank}")

conn.close()
