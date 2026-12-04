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

print("分数段表（前20条）：")
print("分数 | 累计位次 | 说明")
for i, (score, rank) in enumerate(rank_cache[:20]):
    print(f"{score:4d} | {rank:8d} | 第{i+1}条")

print("\n=== 正确的查找逻辑 ===")

def lookup_rank_correct(score, cache):
    """
    正确逻辑：
    - cache 按 Score DESC 排序
    - 找第一个 Score <= 目标分数 的记录
    - 返回其 CumulativeRank
    """
    for s, r in cache:
        if s <= score:
            return r
    return cache[-1][1]  # 如果找不到，返回最后一个

test_scores = [675, 580, 500, 400, 360]

for score in test_scores:
    rank = lookup_rank_correct(score, rank_cache)
    print(f"分数 {score} -> 位次 {rank}")

conn.close()
