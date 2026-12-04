namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// 数据预处理引擎 - 鲁棒归一化 + 3σ异常截断 + 位次密度插值补全
/// 
/// 解决问题：
/// 1. 同分扎堆
/// 2. 分数断层
/// 3. 缺段
/// 4. 历年投档线极值异常
/// 5. 大小年野值
/// </summary>
public class DataPreprocessingEngine
{
    /// <summary>
    /// 3σ 异常截断
    /// </summary>
    /// <param name="values">数据序列</param>
    /// <returns>截断后的数据</returns>
    public static List<double> SigmaClipping(List<double> values)
    {
        if (values.Count < 3) return values;

        double mean = values.Average();
        double stdDev = Math.Sqrt(values.Average(v => Math.Pow(v - mean, 2)));

        double lowerBound = mean - 3 * stdDev;
        double upperBound = mean + 3 * stdDev;

        return values.Select(v => Math.Clamp(v, lowerBound, upperBound)).ToList();
    }

    /// <summary>
    /// 鲁棒归一化（中位数 + MAD）
    /// 比均值+标准差更抗异常值
    /// </summary>
    public static List<double> RobustNormalize(List<double> values)
    {
        if (values.Count == 0) return values;

        // 计算中位数
        var sorted = values.OrderBy(x => x).ToList();
        double median = sorted.Count % 2 == 0
            ? (sorted[sorted.Count / 2 - 1] + sorted[sorted.Count / 2]) / 2
            : sorted[sorted.Count / 2];

        // 计算 MAD (Median Absolute Deviation)
        var deviations = values.Select(v => Math.Abs(v - median)).OrderBy(x => x).ToList();
        double mad = deviations.Count % 2 == 0
            ? (deviations[deviations.Count / 2 - 1] + deviations[deviations.Count / 2]) / 2
            : deviations[deviations.Count / 2];

        // 避免除零
        if (mad < 0.0001) mad = 1.0;

        // 归一化
        return values.Select(v => (v - median) / (1.4826 * mad)).ToList();
    }

    /// <summary>
    /// 位次密度插值补全
    /// 处理一分一段表中的缺段、断层
    /// </summary>
    public static List<ScoreSegmentData> InterpolateMissingSegments(
        List<ScoreSegmentData> segments,
        int minScore,
        int maxScore)
    {
        var result = new List<ScoreSegmentData>();
        var dict = new Dictionary<int, ScoreSegmentData>();
        foreach (var s in segments)
        {
            dict[s.Score] = s;
        }

        for (int score = maxScore; score >= minScore; score--)
        {
            if (dict.TryGetValue(score, out var existing))
            {
                result.Add(existing);
            }
            else
            {
                // 线性插值
                int lowerScore = score - 1;
                int upperScore = score + 1;

                // 找最近的上下界
                while (lowerScore >= minScore && !dict.ContainsKey(lowerScore)) lowerScore--;
                while (upperScore <= maxScore && !dict.ContainsKey(upperScore)) upperScore++;

                if (dict.TryGetValue(lowerScore, out var lower) && dict.TryGetValue(upperScore, out var upper))
                {
                    int interpolatedCount = (lower.SegmentCount + upper.SegmentCount) / 2;
                    int interpolatedCumulative = lower.CumulativeRank + interpolatedCount;

                    result.Add(new ScoreSegmentData
                    {
                        Score = score,
                        SegmentCount = interpolatedCount,
                        CumulativeRank = interpolatedCumulative,
                        IsInterpolated = true
                    });
                }
                else if (dict.TryGetValue(lowerScore, out var lowerOnly))
                {
                    result.Add(new ScoreSegmentData
                    {
                        Score = score,
                        SegmentCount = lowerOnly.SegmentCount,
                        CumulativeRank = lowerOnly.CumulativeRank + lowerOnly.SegmentCount,
                        IsInterpolated = true
                    });
                }
            }
        }

        return result.OrderByDescending(s => s.Score).ToList();
    }

    /// <summary>
    /// 处理一分一段重复位次（分数→位次单调映射唯一化）
    /// </summary>
    public static List<ScoreSegmentData> DeduplicateRanks(List<ScoreSegmentData> segments)
    {
        var result = new List<ScoreSegmentData>();
        int lastCumulative = int.MaxValue;

        foreach (var segment in segments.OrderByDescending(s => s.Score))
        {
            // 确保累计位次单调递增
            if (segment.CumulativeRank >= lastCumulative)
            {
                segment.CumulativeRank = lastCumulative - 1;
            }
            lastCumulative = segment.CumulativeRank;
            result.Add(segment);
        }

        return result;
    }

    /// <summary>
    /// 计算位次密度权重
    /// </summary>
    public static Dictionary<int, double> CalculateDensityWeights(List<ScoreSegmentData> segments)
    {
        var weights = new Dictionary<int, double>();

        foreach (var segment in segments)
        {
            // 密度权重 = 1 / sqrt(同分人数)
            // 人越多权重越低，扎堆专业自动降风险
            weights[segment.Score] = RankConversionEngine.CalculateDensityWeight(segment.SegmentCount);
        }

        return weights;
    }

    /// <summary>
    /// 历年投档线缺失年份线性插值
    /// </summary>
    public static Dictionary<int, int> InterpolateMissingYears(
        Dictionary<int, int> yearlyScores,
        int startYear,
        int endYear)
    {
        var result = new Dictionary<int, int>(yearlyScores);

        // 找出缺失年份
        for (int year = startYear; year <= endYear; year++)
        {
            if (!result.ContainsKey(year))
            {
                // 找最近的已知年份
                int? lowerYear = null, upperYear = null;
                for (int y = year - 1; y >= startYear && !lowerYear.HasValue; y--)
                {
                    if (result.ContainsKey(y)) lowerYear = y;
                }
                for (int y = year + 1; y <= endYear && !upperYear.HasValue; y++)
                {
                    if (result.ContainsKey(y)) upperYear = y;
                }

                // 线性插值
                if (lowerYear.HasValue && upperYear.HasValue)
                {
                    double ratio = (double)(year - lowerYear.Value) / (upperYear.Value - lowerYear.Value);
                    int interpolated = (int)(result[lowerYear.Value] + ratio * (result[upperYear.Value] - result[lowerYear.Value]));
                    result[year] = interpolated;
                }
                else if (lowerYear.HasValue)
                {
                    result[year] = result[lowerYear.Value];
                }
                else if (upperYear.HasValue)
                {
                    result[year] = result[upperYear.Value];
                }
            }
        }

        return result;
    }
}

/// <summary>
/// 一分一段数据
/// </summary>
public class ScoreSegmentData
{
    public int Score { get; set; }
    public int SegmentCount { get; set; }
    public int CumulativeRank { get; set; }
    public bool IsInterpolated { get; set; }
}
