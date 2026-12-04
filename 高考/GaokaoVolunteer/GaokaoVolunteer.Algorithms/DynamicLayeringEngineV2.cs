using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// 冲稳保动态分层引擎 V2 - 黑龙江省专用版
/// 基于《智能推荐院校专业选择标准》（2026年标准）
/// 
/// 核心改进：
/// 1. 以位次百分比为核心判定标准（不再依赖概率阈值）
/// 2. 支持双方案模式（稳妥型/冲刺型）
/// 3. 固定55个志愿分配
/// 4. 精确的档位判定逻辑
/// </summary>
public static class DynamicLayeringEngineV2
{
    #region 核心分层方法

    /// <summary>
    /// 根据新标准进行分层并排序
    /// </summary>
    /// <param name="candidates">候选列表（包含Index和AdmissionRank字段）</param>
    /// <param name="studentRank">考生位次</param>
    /// <param name="schemeType">方案类型：稳妥型/冲刺型</param>
    /// <param name="totalRank">全省总位次（用于计算百分比）</param>
    /// <returns>分层后的推荐结果</returns>
    public static List<LayeredRecommendation> LayerAndSortByStandard(
        List<SimpleCandidateInfo> candidates,
        int studentRank,
        string schemeType = "稳妥型",
        int totalRank = 0)
    {
        if (candidates.Count == 0) return new List<LayeredRecommendation>();

        // 1. 获取方案配置
        var scheme = GetSchemeConfig(schemeType);

        // 2. 计算每个候选的位次差百分比并分层
        var layered = candidates
            .Select(c => CreateLayeredRecommendationByStandard(c, studentRank, scheme))
            .Where(r => r.Level != "淘汰")
            .ToList();

        // 3. 按档位分配数量
        return BuildFinalListByStandard(layered, scheme);
    }

    /// <summary>
    /// 智能分层（考虑大小年、招生计划变化）
    /// </summary>
    public static List<LayeredRecommendation> SmartLayerAndSortByStandard(
        List<SimpleCandidateInfo> candidates,
        int studentRank,
        string schemeType,
        Dictionary<int, BigSmallYearResult> bigSmallYearInfo,
        Dictionary<int, double> planChangeRates,
        int totalRank = 0)
    {
        if (candidates.Count == 0) return new List<LayeredRecommendation>();

        var scheme = GetSchemeConfig(schemeType);

        var layered = new List<LayeredRecommendation>();

        foreach (var c in candidates)
        {
            var rec = CreateLayeredRecommendationByStandard(c, studentRank, scheme);

            // 大小年风险调整
            if (bigSmallYearInfo.TryGetValue(c.Index, out var bsyResult) && bsyResult.IsBigSmallYear)
            {
                rec.RiskWarnings.Add(bsyResult.Warning);
                rec.RiskScore += 0.2;

                // 大小年院校降低概率估算并可能调整档位
                if (rec.Level == "冲一冲")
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

        return BuildFinalListByStandard(layered, scheme);
    }

    #endregion

    #region 分层判定逻辑

    /// <summary>
    /// 根据新标准创建分层推荐结果
    /// 核心判定：位次差百分比
    /// </summary>
    private static LayeredRecommendation CreateLayeredRecommendationByStandard(
        SimpleCandidateInfo candidate,
        int studentRank,
        HeilongjiangRecommendationConfig.SchemeConfig scheme)
    {
        // 计算位次差百分比
        double rankGapPercent = HeilongjiangRecommendationConfig.CalculateRankGapPercent(
            studentRank, candidate.AdmissionRank);

        // 根据位次差百分比判定档位
        string tier = DetermineTierByRankGapPercent(rankGapPercent, scheme);

        // 估算录取概率
        double probability = EstimateProbabilityByRankGap(rankGapPercent, tier);

        return new LayeredRecommendation
        {
            Index = candidate.Index,
            Probability = probability,
            Level = tier,
            UniversityName = candidate.UniversityName,
            MajorName = candidate.MajorName,
            AdmissionRank = candidate.AdmissionRank,
            RankGap = studentRank - candidate.AdmissionRank,
            RankGapPercent = rankGapPercent
        };
    }

    /// <summary>
    /// 根据位次差百分比判定档位（新标准核心逻辑）
    /// 
    /// 位次差百分比 = (院校录取位次 - 考生位次) / 考生位次
    /// 负数：院校位次更靠前（冲刺）  正数：院校位次更靠后（保底）
    /// 
    /// 标准（以考生位次10000名为基准）：
    ///   冲一冲（6000-8000名）：位次差 -40% ~ -20%
    ///   稳一稳（8000-9500名）：位次差 -20% ~ -5%
    ///   保一保（9500-11500名）：位次差 -5% ~ 15%
    ///   垫一垫（11500-14000名）：位次差 15% ~ 40%
    /// </summary>
    private static string DetermineTierByRankGapPercent(
        double rankGapPercent,
        HeilongjiangRecommendationConfig.SchemeConfig scheme)
    {
        // 1. 冲一冲：目标院校录取位次约为考生位次的 115%–140%（位次差 -40%~-20%）
        if (rankGapPercent >= scheme.RushRankRange.Min && 
            rankGapPercent < scheme.RushRankRange.Max)
        {
            return "冲一冲";
        }

        // 2. 稳一稳：目标院校录取位次约为考生位次的 95%–115%（位次差 -20%~-5%）
        if (rankGapPercent >= scheme.StableRankRange.Min && 
            rankGapPercent < scheme.StableRankRange.Max)
        {
            return "稳一稳";
        }

        // 3. 保一保：目标院校录取位次优于考生位次 5%–20%（位次差 -5%~15%）
        if (rankGapPercent >= scheme.SafeRankRange.Min && 
            rankGapPercent < scheme.SafeRankRange.Max)
        {
            return "保一保";
        }

        // 4. 垫一垫：目标院校录取位次优于考生位次 20%–40%（位次差 15%~40%）
        if (rankGapPercent >= scheme.CushionRankRange.Min && 
            rankGapPercent <= scheme.CushionRankRange.Max)
        {
            return "垫一垫";
        }

        // 边界情况处理
        if (rankGapPercent > scheme.RushRankRange.Max)
        {
            // 位次差太大（院校位次远低于考生），归为垫底
            return "垫一垫";
        }

        if (rankGapPercent < scheme.RushRankRange.Min)
        {
            // 院校位次远高于考生，淘汰
            return "淘汰";
        }

        // 默认归为稳妥
        return "稳一稳";
    }

    /// <summary>
    /// 根据位次差百分比估算录取概率
    /// </summary>
    private static double EstimateProbabilityByRankGap(double rankGapPercent, string tier)
    {
        return tier switch
        {
            "冲一冲" => EstimateRushProbability(rankGapPercent),
            "稳一稳" => EstimateStableProbability(rankGapPercent),
            "保一保" => EstimateSafeProbability(rankGapPercent),
            "垫一垫" => 0.98,
            _ => 0.0
        };
    }

    #endregion

    #region 概率估算方法

    /// <summary>
    /// 冲刺档概率估算
    /// 位次差 -40%~-20% -> 概率 30%-50%
    /// 目标院校录取位次约为考生位次的 115%–140%
    /// </summary>
    private static double EstimateRushProbability(double rankGapPercent)
    {
        if (rankGapPercent < -0.40) return 0.25;
        if (rankGapPercent >= -0.20) return 0.55;

        double normalized = (rankGapPercent + 0.40) / 0.20;
        return 0.30 + normalized * 0.20;
    }

    /// <summary>
    /// 稳妥档概率估算
    /// 位次差 -20%~-5% -> 概率 60%-80%
    /// 目标院校录取位次约为考生位次的 95%–115%
    /// </summary>
    private static double EstimateStableProbability(double rankGapPercent)
    {
        if (rankGapPercent < -0.20) return 0.55;
        if (rankGapPercent >= -0.05) return 0.85;

        double normalized = (rankGapPercent + 0.20) / 0.15;
        return 0.60 + normalized * 0.20;
    }

    /// <summary>
    /// 保底档概率估算
    /// 位次差 -5%~15% -> 概率 80%-100%+
    /// 目标院校录取位次优于考生位次 5%–20%
    /// </summary>
    private static double EstimateSafeProbability(double rankGapPercent)
    {
        if (rankGapPercent < -0.05) return 0.75;
        if (rankGapPercent >= 0.15) return 1.15;

        double normalized = (rankGapPercent + 0.05) / 0.20;
        return 0.80 + normalized * 0.30;
    }

    #endregion

    #region 方案配置与构建

    /// <summary>
    /// 获取方案配置
    /// </summary>
    private static HeilongjiangRecommendationConfig.SchemeConfig GetSchemeConfig(string schemeType)
    {
        return HeilongjiangRecommendationConfig.Schemes.TryGetValue(schemeType, out var config)
            ? config
            : HeilongjiangRecommendationConfig.Schemes["稳妥型"];
    }

    /// <summary>
    /// 构建最终推荐列表（按档位分配数量）
    /// </summary>
    private static List<LayeredRecommendation> BuildFinalListByStandard(
        List<LayeredRecommendation> layered,
        HeilongjiangRecommendationConfig.SchemeConfig scheme)
    {
        // 按档位分组
        var rush = layered
            .Where(x => x.Level == "冲一冲")
            .OrderByDescending(x => x.Probability)
            .Take(scheme.RushCount);

        var stable = layered
            .Where(x => x.Level == "稳一稳")
            .OrderByDescending(x => x.Probability)
            .Take(scheme.StableCount);

        var safe = layered
            .Where(x => x.Level == "保一保")
            .OrderByDescending(x => x.Probability)
            .Take(scheme.SafeCount);

        var cushion = layered
            .Where(x => x.Level == "垫一垫")
            .OrderByDescending(x => x.Probability)
            .Take(scheme.CushionCount);

        // 合并结果
        var final = rush.Concat(stable).Concat(safe).Concat(cushion).ToList();

        // 设置志愿序号
        for (int i = 0; i < final.Count; i++)
        {
            final[i].Order = i + 1;
        }

        return final;
    }

    #endregion

    #region 辅助方法

    /// <summary>
    /// 计算考生位次百分比（0=垫底，1=最高）
    /// </summary>
    public static double CalculateRankPercentile(int studentRank, int totalRank)
    {
        if (studentRank <= 0 || totalRank <= 0) return 0.5;
        return Math.Clamp(1.0 - studentRank / (double)totalRank, 0.0, 1.0);
    }

    /// <summary>
    /// 根据录取概率判定档位（兼容旧逻辑）
    /// </summary>
    public static string DetermineTierByProbability(double probability)
    {
        probability = Math.Clamp(probability, 0.0, 1.0);

        if (probability < 0.30) return "淘汰";
        if (probability < 0.50) return "冲一冲";
        if (probability < 0.80) return "稳一稳";
        if (probability < 0.95) return "保一保";
        return "垫一垫";
    }

    #endregion
}

#region 扩展数据结构

/// <summary>
/// 分层推荐结果（扩展版）
/// </summary>
public class LayeredRecommendationV2
{
    /// <summary>
    /// 志愿序号（1-55）
    /// </summary>
    public int Order { get; set; }

    /// <summary>
    /// 原始索引
    /// </summary>
    public int Index { get; set; }

    /// <summary>
    /// 档位：冲一冲/稳一稳/保一保/垫一垫
    /// </summary>
    public string Level { get; set; } = "";

    /// <summary>
    /// 录取概率（0-1）
    /// </summary>
    public double Probability { get; set; }

    /// <summary>
    /// 院校名称
    /// </summary>
    public string UniversityName { get; set; } = "";

    /// <summary>
    /// 专业名称
    /// </summary>
    public string MajorName { get; set; } = "";

    /// <summary>
    /// 院校录取位次
    /// </summary>
    public int AdmissionRank { get; set; }

    /// <summary>
    /// 位次差（考生位次 - 院校位次）
    /// </summary>
    public int RankGap { get; set; }

    /// <summary>
    /// 位次差百分比（新增）
    /// </summary>
    public double RankGapPercent { get; set; }

    /// <summary>
    /// 是否有效
    /// </summary>
    public bool IsValid { get; set; } = true;

    /// <summary>
    /// 风险评分
    /// </summary>
    public double RiskScore { get; set; }

    /// <summary>
    /// 风险警告列表
    /// </summary>
    public List<string> RiskWarnings { get; set; } = new();

    /// <summary>
    /// 方案类型
    /// </summary>
    public string SchemeType { get; set; } = "";

    /// <summary>
    /// 是否服从调剂（冲刺档必选）
    /// </summary>
    public bool ObeyTransfer { get; set; } = true;
}

/// <summary>
/// 简化的候选信息（用于分层引擎）
/// </summary>
public class SimpleCandidateInfo
{
    /// <summary>
    /// 索引（用于关联详细数据）
    /// </summary>
    public int Index { get; set; }
    
    /// <summary>
    /// 院校录取位次
    /// </summary>
    public int AdmissionRank { get; set; }
    
    /// <summary>
    /// 院校名称
    /// </summary>
    public string UniversityName { get; set; } = "";
    
    /// <summary>
    /// 专业名称
    /// </summary>
    public string MajorName { get; set; } = "";
}

#endregion
