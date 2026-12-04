namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// 位次换算引擎 - 高考志愿填报核心算法
/// 
/// 核心原理：高考填报永远位次优先，分数无效
/// 实现功能：
/// 1. 刚性位次映射：分数→位次单调映射唯一化
/// 2. 年度位次偏移修正：解决试卷难度、招生计划变动导致的位次通胀
/// 3. 位次密度权重：同分扎堆风险量化
/// 4. 等位分计算：跨年数据换算
/// 5. 冲稳保位次区间计算
/// </summary>
public class RankConversionEngine
{
    /// <summary>
    /// 位次密度权重计算
    /// 同分人数越多，权重越低，扎堆专业自动降风险
    /// </summary>
    /// <param name="sameScoreCount">同分数人数</param>
    /// <returns>密度权重 (0, 1]，人越多权重越低</returns>
    public static double CalculateDensityWeight(int sameScoreCount)
    {
        if (sameScoreCount <= 0) return 1.0;
        return 1.0 / Math.Sqrt(sameScoreCount);
    }

    /// <summary>
    /// 年度位次偏移修正算法
    /// 解决：每年试卷难度、全省人数、招生总计划变动导致位次通胀
    /// </summary>
    /// <param name="currentRank">当前年份位次</param>
    /// <param name="currentTotalStudents">今年全省总人数</param>
    /// <param name="historyTotalStudents">历年全省总人数</param>
    /// <param name="currentPlanCount">今年本科招生总量</param>
    /// <param name="historyPlanCount">历年本科招生总量</param>
    /// <returns>修正后的等效位次</returns>
    public static double AdjustRankForYear(
        int currentRank,
        int currentTotalStudents,
        int historyTotalStudents,
        int currentPlanCount,
        int historyPlanCount)
    {
        if (currentRank <= 0) return 0;
        if (historyTotalStudents <= 0 || historyPlanCount <= 0) return currentRank;

        // 位次修正公式
        double studentRatio = (double)historyTotalStudents / currentTotalStudents;
        double planRatio = (double)currentPlanCount / historyPlanCount;

        return currentRank * studentRatio * planRatio;
    }

    /// <summary>
    /// 位次差距风险系数
    /// 位次差距越大，风险越低
    /// </summary>
    /// <param name="studentRank">考生位次</param>
    /// <param name="admissionRank">院校录取位次</param>
    /// <returns>风险系数 [0, 1]，越小越安全</returns>
    public static double CalculateRankGapRisk(int studentRank, int admissionRank)
    {
        if (studentRank <= 0 || admissionRank <= 0) return 1.0;

        // 位次差
        int gap = studentRank - admissionRank;

        // 位次差为负或零（考生位次靠后或持平），风险高
        if (gap <= 0)
        {
            // 按差距比例计算风险
            return Math.Min(1.0, 0.5 + Math.Abs(gap) * 0.001);
        }

        // 位次差为正（考生位次靠前），风险低
        // 差距越大，风险越低，但有下限
        return Math.Max(0.05, 1.0 - gap * 0.0005);
    }

    /// <summary>
    /// 位次区间查询（二分查找优化）
    /// </summary>
    public static (int MinRank, int MaxRank) GetRankRange(
        List<(int Score, int CumulativeRank)> scoreSegments,
        int score,
        int tolerance = 5)
    {
        int minRank = int.MaxValue;
        int maxRank = 0;

        // 查找分数区间内的位次范围
        foreach (var segment in scoreSegments)
        {
            if (segment.Score >= score - tolerance && segment.Score <= score + tolerance)
            {
                minRank = Math.Min(minRank, segment.CumulativeRank);
                maxRank = Math.Max(maxRank, segment.CumulativeRank);
            }
        }

        return minRank == int.MaxValue ? (0, 0) : (minRank, maxRank);
    }

    /// <summary>
    /// 等位分计算 - 根据位次查找历年对应分数
    /// 核心公式：等位分 = 近3年同位次对应分数的平均值
    /// </summary>
    /// <param name="rank">考生位次</param>
    /// <param name="yearlyScoreSegments">历年一分一段表 {年份: [(分数, 累计位次)]}</param>
    /// <returns>等位分和各年对应分数</returns>
    public static (double EquivalentScore, Dictionary<int, int> YearlyScores) CalculateEquivalentScore(
        int rank,
        Dictionary<int, List<(int Score, int CumulativeRank)>> yearlyScoreSegments)
    {
        if (rank <= 0 || yearlyScoreSegments == null || yearlyScoreSegments.Count == 0)
            return (0, new Dictionary<int, int>());

        var yearlyScores = new Dictionary<int, int>();
        var scores = new List<int>();

        foreach (var (year, segments) in yearlyScoreSegments)
        {
            // 二分查找最接近的位次
            var score = FindScoreByRank(segments, rank);
            if (score > 0)
            {
                yearlyScores[year] = score;
                scores.Add(score);
            }
        }

        var equivalentScore = scores.Count > 0 ? scores.Average() : 0;
        return (equivalentScore, yearlyScores);
    }

    /// <summary>
    /// 二分查找：根据位次查找对应分数
    /// 位次值越小表示排名越靠前（第1名位次=1）
    /// 算法：按累计位次降序排列（从高到低），二分查找 targetRank 的插入位置
    /// </summary>
    private static int FindScoreByRank(List<(int Score, int CumulativeRank)> segments, int targetRank)
    {
        if (segments == null || segments.Count == 0) return 0;

        // 按累计位次降序排列（位次值大的在前 = 排名靠后的在前）
        // 查找目标位次 targetRank 的插入位置
        var sorted = segments.OrderByDescending(s => s.CumulativeRank).ToList();

        int left = 0, right = sorted.Count - 1;
        while (left <= right)
        {
            int mid = left + (right - left) / 2;
            if (sorted[mid].CumulativeRank == targetRank)
                return sorted[mid].Score;
            else if (sorted[mid].CumulativeRank > targetRank)
                left = mid + 1;
            else
                right = mid - 1;
        }

        if (left >= sorted.Count)
            return sorted[^1].Score;
        if (right < 0)
            return sorted[0].Score;
        return sorted[left].Score;
    }

    /// <summary>
    /// 冲稳保位次区间计算
    /// 核心公式（来自权威资料）：
    /// - 冲：位次 × 0.85 ~ 位次 × 0.95（录取位次高于考生5%-15%）
    /// - 稳：位次 × 0.97 ~ 位次 × 1.03（录取位次与考生持平±3%）
    /// - 保：位次 × 1.10 ~ 位次 × 1.25（录取位次低于考生10%-25%）
    /// </summary>
    /// <param name="studentRank">考生位次</param>
    /// <param name="riskPreference">风险偏好：激进/稳健/保守</param>
    /// <returns>冲稳保位次区间</returns>
    public static (RankRange Rush, RankRange Stable, RankRange Safe) CalculateRushStableSafeRanges(
        int studentRank,
        string riskPreference = "稳健")
    {
        if (studentRank <= 0) return (new RankRange(), new RankRange(), new RankRange());

        // 根据风险偏好调整系数
        var (rushMin, rushMax, stableMin, stableMax, safeMin, safeMax) = riskPreference switch
        {
            "激进" => (0.80, 0.90, 0.95, 1.00, 1.05, 1.15),  // 冲更多
            "保守" => (0.90, 0.95, 0.97, 1.05, 1.15, 1.30),  // 保更多
            _ => (0.85, 0.95, 0.97, 1.03, 1.10, 1.25)        // 稳健（默认）
        };

        return (
            new RankRange
            {
                MinRank = (int)(studentRank * rushMin),
                MaxRank = (int)(studentRank * rushMax),
                Level = "冲",
                ProbabilityRange = (0.30, 0.50)
            },
            new RankRange
            {
                MinRank = (int)(studentRank * stableMin),
                MaxRank = (int)(studentRank * stableMax),
                Level = "稳",
                ProbabilityRange = (0.60, 0.85)
            },
            new RankRange
            {
                MinRank = (int)(studentRank * safeMin),
                MaxRank = (int)(studentRank * safeMax),
                Level = "保",
                ProbabilityRange = (0.90, 0.98)
            }
        );
    }

    /// <summary>
    /// 根据分数段自动调整冲稳保比例
    /// 高分段（前20%）：冲35% + 稳30% + 保35%
    /// 中分段（中间60%）：冲20% + 稳50% + 保30%
    /// 低分段（后20%）：冲15% + 稳30% + 保55%
    /// </summary>
    public static (int RushCount, int StableCount, int SafeCount) CalculateLayerCounts(
        int studentRank,
        int totalStudents,
        int totalVolunteers)
    {
        if (totalStudents <= 0 || totalVolunteers <= 0)
            return (0, 0, 0);

        double percentile = (double)studentRank / totalStudents;

        // 根据分数段确定比例
        var (rushRatio, stableRatio, safeRatio) = percentile switch
        {
            <= 0.20 => (0.35, 0.30, 0.35),  // 高分段
            <= 0.80 => (0.20, 0.50, 0.30),  // 中分段
            _ => (0.15, 0.30, 0.55)         // 低分段
        };

        return (
            (int)Math.Ceiling(totalVolunteers * rushRatio),
            (int)Math.Ceiling(totalVolunteers * stableRatio),
            (int)Math.Ceiling(totalVolunteers * safeRatio)
        );
    }
}

/// <summary>
/// 位次区间
/// </summary>
public class RankRange
{
    public int MinRank { get; set; }
    public int MaxRank { get; set; }
    public string Level { get; set; } = "";
    public (double Min, double Max) ProbabilityRange { get; set; }
}
