namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// 冲稳保动态分层引擎 - 自适应概率区间划分
/// 
/// 核心功能：
/// 1. 根据分数段自动调整冲稳保比例
/// 2. 根据风险偏好动态调整概率区间
/// 3. 招生计划变化感知
/// 4. 大小年风险规避
/// </summary>
public static class DynamicLayeringEngine
{
    #region 常量

    // 默认概率区间边界
    public const double DEFAULT_RUSH_MIN = 0.30;
    public const double DEFAULT_RUSH_MAX = 0.60;
    public const double DEFAULT_STABLE_MAX = 0.80;
    public const double DEFAULT_CUSHION_MIN = 0.95;

    // 位次百分比阈值
    private const double PERCENTILE_TOP_5 = 0.05;
    private const double PERCENTILE_TOP_15 = 0.15;
    private const double PERCENTILE_TOP_20 = 0.20;
    private const double PERCENTILE_TOP_30 = 0.30;
    private const double PERCENTILE_TOP_50 = 0.50;
    private const double PERCENTILE_TOP_80 = 0.80;

    // 默认配比
    private const double DEFAULT_RUSH_RATIO = 0.24;
    private const double DEFAULT_STABLE_RATIO = 0.40;
    private const double DEFAULT_SAFE_RATIO = 0.27;
    private const int DEFAULT_CUSHION_COUNT = 5;

    #endregion

    /// <summary>
    /// 根据录取概率划分冲稳保档次
    /// </summary>
    public static string DetermineLevel(double probability) => probability switch
    {
        < DEFAULT_RUSH_MIN => "淘汰",
        < DEFAULT_RUSH_MAX => "冲",
        < DEFAULT_STABLE_MAX => "稳",
        < DEFAULT_CUSHION_MIN => "保",
        _ => "垫"
    };

    /// <summary>
    /// 动态调整概率区间（根据考生位次百分比）
    /// </summary>
    public static ProbabilityBounds CalculateDynamicBounds(double rankPercentile)
    {
        return rankPercentile switch
        {
            <= PERCENTILE_TOP_5 => new ProbabilityBounds(0.25, 0.55, 0.55, 0.80, 0.95),
            <= PERCENTILE_TOP_15 => new ProbabilityBounds(0.28, 0.58, 0.58, 0.82, 0.95),
            <= PERCENTILE_TOP_30 => new ProbabilityBounds(DEFAULT_RUSH_MIN, DEFAULT_RUSH_MAX, DEFAULT_RUSH_MAX, DEFAULT_STABLE_MAX, DEFAULT_CUSHION_MIN),
            <= PERCENTILE_TOP_50 => new ProbabilityBounds(0.32, 0.62, 0.62, 0.85, 0.95),
            _ => new ProbabilityBounds(0.35, 0.65, 0.65, 0.88, 0.95)
        };
    }

    /// <summary>
    /// 根据风险偏好调整概率区间
    /// </summary>
    public static ProbabilityBounds AdjustBoundsByRiskPreference(
        ProbabilityBounds baseBounds,
        string riskPreference)
    {
        return riskPreference switch
        {
            "激进" => new ProbabilityBounds(
                baseBounds.RushMin - 0.05,
                baseBounds.RushMax + 0.05,
                baseBounds.StableMin + 0.05,
                baseBounds.StableMax + 0.05,
                baseBounds.CushionMin),
            "保守" => new ProbabilityBounds(
                baseBounds.RushMin + 0.05,
                baseBounds.RushMax - 0.05,
                baseBounds.StableMin - 0.05,
                baseBounds.StableMax - 0.05,
                baseBounds.CushionMin),
            _ => baseBounds
        };
    }

    /// <summary>
    /// 计算推荐的冲稳保垫数量配比
    /// 根据分数段自动调整：
    /// - 高分段（前20%）：冲35% + 稳30% + 保30% + 垫5
    /// - 中分段（20%-80%）：冲20% + 稳40% + 保35% + 垫5
    /// - 低分段（后20%）：冲15% + 稳30% + 保50% + 垫5
    /// </summary>
    public static LayerAllocation CalculateAllocation(int totalSlots, double rankPercentile)
    {
        var (rushRatio, stableRatio, safeRatio) = GetRatios(rankPercentile);
        int cushion = Math.Min(DEFAULT_CUSHION_COUNT, Math.Max(1, totalSlots / 10));

        int rush = (int)Math.Round((totalSlots - cushion) * rushRatio);
        int stable = (int)Math.Round((totalSlots - cushion) * stableRatio);
        int safe = totalSlots - rush - stable - cushion;

        return new LayerAllocation(
            Math.Max(1, rush),
            Math.Max(1, stable),
            Math.Max(1, safe),
            Math.Max(1, cushion)
        );
    }

    /// <summary>
    /// 根据风险偏好调整配比
    /// </summary>
    public static LayerAllocation AdjustAllocationByRiskPreference(
        LayerAllocation baseAllocation,
        string riskPreference,
        int totalSlots)
    {
        return riskPreference switch
        {
            "激进" => new LayerAllocation(
                Math.Min(totalSlots - 2, (int)(baseAllocation.RushCount * 1.3)),
                Math.Max(1, (int)(baseAllocation.StableCount * 0.8)),
                Math.Max(2, totalSlots - (int)(baseAllocation.RushCount * 1.3) - (int)(baseAllocation.StableCount * 0.8) - baseAllocation.CushionCount),
                Math.Max(1, baseAllocation.CushionCount)),
            "保守" => new LayerAllocation(
                Math.Max(1, (int)(baseAllocation.RushCount * 0.6)),
                (int)(baseAllocation.StableCount * 1.1),
                Math.Max(3, totalSlots - (int)(baseAllocation.RushCount * 0.6) - (int)(baseAllocation.StableCount * 1.1) - baseAllocation.CushionCount),
                Math.Max(1, baseAllocation.CushionCount)),
            _ => baseAllocation
        };
    }

    private static (double Rush, double Stable, double Safe) GetRatios(double rankPercentile)
    {
        // 高分段：冲多保多，稳少
        if (rankPercentile <= PERCENTILE_TOP_20)
            return (0.35, 0.30, 0.35);

        // 中分段：稳为主
        if (rankPercentile <= PERCENTILE_TOP_80)
            return (0.20, 0.50, 0.30);

        // 低分段：保为主
        return (0.15, 0.30, 0.55);
    }

    /// <summary>
    /// 根据位次计算百分比（0=垫底，1=最高）
    /// </summary>
    public static double CalculateRankPercentile(int studentRank, int totalRank)
    {
        if (studentRank <= 0 || totalRank <= 0) return 0.5;
        return Math.Clamp(1.0 - studentRank / (double)totalRank, 0.0, 1.0);
    }

    /// <summary>
    /// 批量分层并排序
    /// </summary>
    public static List<LayeredRecommendation> LayerAndSort(
        List<CandidateInfo> candidates,
        int studentRank,
        int totalSlots = 25,
        string riskPreference = "稳健",
        int totalRank = 0)
    {
        if (candidates.Count == 0) return new List<LayeredRecommendation>();

        double rankPercentile = CalculateRankPercentile(studentRank, totalRank);
        var baseBounds = CalculateDynamicBounds(rankPercentile);
        var bounds = AdjustBoundsByRiskPreference(baseBounds, riskPreference);
        var baseAllocation = CalculateAllocation(totalSlots, rankPercentile);
        var allocation = AdjustAllocationByRiskPreference(baseAllocation, riskPreference, totalSlots);

        var layered = candidates
            .Select(c => CreateLayeredRecommendation(c, studentRank, bounds))
            .Where(r => r.Level != "淘汰")
            .ToList();

        return BuildFinalList(layered, allocation);
    }

    /// <summary>
    /// 智能分层（考虑大小年、招生计划变化）
    /// </summary>
    public static List<LayeredRecommendation> SmartLayerAndSort(
        List<CandidateInfo> candidates,
        int studentRank,
        int totalSlots,
        string riskPreference,
        Dictionary<int, BigSmallYearResult> bigSmallYearInfo,
        Dictionary<int, double> planChangeRates,
        int totalRank = 0)
    {
        if (candidates.Count == 0) return new List<LayeredRecommendation>();

        double rankPercentile = CalculateRankPercentile(studentRank, totalRank);
        var baseBounds = CalculateDynamicBounds(rankPercentile);
        var bounds = AdjustBoundsByRiskPreference(baseBounds, riskPreference);
        var baseAllocation = CalculateAllocation(totalSlots, rankPercentile);
        var allocation = AdjustAllocationByRiskPreference(baseAllocation, riskPreference, totalSlots);

        var layered = new List<LayeredRecommendation>();

        foreach (var c in candidates)
        {
            var rec = CreateLayeredRecommendation(c, studentRank, bounds);

            // 大小年风险调整
            if (bigSmallYearInfo.TryGetValue(c.Index, out var bsyResult) && bsyResult.IsBigSmallYear)
            {
                rec.RiskWarnings.Add(bsyResult.Warning);
                rec.RiskScore += 0.2;

                // 大小年院校降低概率估算
                if (rec.Level == "冲")
                {
                    rec.Probability *= 0.85;
                    rec.RiskWarnings.Add("大小年风险：建议谨慎填报");
                }
            }

            // 招生计划变化调整
            if (planChangeRates.TryGetValue(c.Index, out var planChange))
            {
                if (planChange < -0.1) // 缩招
                {
                    rec.RiskWarnings.Add($"缩招{Math.Abs(planChange * 100):F0}%，竞争加剧");
                    rec.RiskScore += 0.15;
                    rec.Probability *= 0.9;
                }
                else if (planChange > 0.1) // 扩招
                {
                    rec.RiskWarnings.Add($"扩招{planChange * 100:F0}%，机会增加");
                    rec.Probability = Math.Min(0.98, rec.Probability * 1.1);
                }
            }

            if (rec.Level != "淘汰")
                layered.Add(rec);
        }

        return BuildFinalList(layered, allocation);
    }

    private static LayeredRecommendation CreateLayeredRecommendation(
        CandidateInfo candidate, int studentRank, ProbabilityBounds bounds)
    {
        string level;
        if (candidate.Probability < DEFAULT_RUSH_MIN)
            level = "淘汰";
        else if (candidate.Probability < bounds.RushMax)
            level = "冲";
        else if (candidate.Probability < bounds.StableMax)
            level = "稳";
        else if (candidate.Probability < bounds.CushionMin)
            level = "保";
        else
            level = "垫";

        return new LayeredRecommendation
        {
            Index = candidate.Index,
            Probability = candidate.Probability,
            Level = level,
            UniversityName = candidate.UniversityName,
            MajorName = candidate.MajorName,
            AdmissionRank = candidate.AdmissionRank,
            RankGap = studentRank - candidate.AdmissionRank
        };
    }

    private static List<LayeredRecommendation> BuildFinalList(
        List<LayeredRecommendation> layered, LayerAllocation allocation)
    {
        var rush = layered
            .Where(x => x.Level == "冲")
            .OrderByDescending(x => x.Probability)
            .Take(allocation.RushCount);

        var stable = layered
            .Where(x => x.Level == "稳")
            .OrderByDescending(x => x.Probability)
            .Take(allocation.StableCount);

        var safe = layered
            .Where(x => x.Level == "保")
            .OrderByDescending(x => x.Probability)
            .Take(allocation.SafeCount);

        var cushion = layered
            .Where(x => x.Level == "垫")
            .OrderByDescending(x => x.Probability)
            .Take(allocation.CushionCount);

        var final = rush.Concat(stable).Concat(safe).Concat(cushion).ToList();

        for (int i = 0; i < final.Count; i++)
            final[i].Order = i + 1;

        return final;
    }
}

#region 数据结构

/// <summary>
/// 概率区间边界
/// </summary>
public record ProbabilityBounds(double RushMin, double RushMax, double StableMin, double StableMax, double CushionMin);

/// <summary>
/// 冲稳保垫数量配比
/// </summary>
public record LayerAllocation(int RushCount, int StableCount, int SafeCount, int CushionCount);

/// <summary>
/// 候选信息
/// </summary>
public record CandidateInfo(
    int Index,
    double Probability,
    string UniversityName,
    string MajorName,
    int AdmissionRank
);

/// <summary>
/// 分层推荐结果
/// </summary>
public class LayeredRecommendation
{
    public int Order { get; set; }
    public int Index { get; set; }
    public string Level { get; set; } = "";
    public double Probability { get; set; }
    public string UniversityName { get; set; } = "";
    public string MajorName { get; set; } = "";
    public int AdmissionRank { get; set; }
    public int RankGap { get; set; }
    
    /// <summary>
    /// 位次差百分比（新标准核心指标）
    /// 正数：院校位次高（冲刺）
    /// 负数：院校位次低（保底）
    /// </summary>
    public double RankGapPercent { get; set; }
    
    public bool IsValid { get; set; } = true;
    public double RiskScore { get; set; }
    public List<string> RiskWarnings { get; set; } = new();
}

#endregion
