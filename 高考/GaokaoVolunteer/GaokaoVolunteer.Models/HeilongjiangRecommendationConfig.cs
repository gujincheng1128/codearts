namespace GaokaoVolunteer.Models;

/// <summary>
/// 黑龙江省智能推荐配置（2026年标准）
/// 基于《智能推荐院校专业选择标准》
/// </summary>
public static class HeilongjiangRecommendationConfig
{
    #region 核心常量

    /// <summary>
    /// 总志愿数（黑龙江省本科批）
    /// </summary>
    public const int TotalVolunteers = 55;

    /// <summary>
    /// 默认方案类型
    /// </summary>
    public const string DefaultSchemeType = "稳妥型";

    #endregion

    #region 方案配置

    /// <summary>
    /// 推荐方案配置
    /// </summary>
    public class SchemeConfig
    {
        /// <summary>
        /// 方案名称
        /// </summary>
        public string Name { get; init; } = "";

        /// <summary>
        /// 方案描述
        /// </summary>
        public string Description { get; init; } = "";

        /// <summary>
        /// 适用人群
        /// </summary>
        public string TargetGroup { get; init; } = "";

        /// <summary>
        /// 冲刺数量
        /// </summary>
        public int RushCount { get; init; }

        /// <summary>
        /// 稳妥数量
        /// </summary>
        public int StableCount { get; init; }

        /// <summary>
        /// 保底数量
        /// </summary>
        public int SafeCount { get; init; }

        /// <summary>
        /// 垫底数量（固定5个）
        /// </summary>
        public int CushionCount { get; init; } = 5;

        /// <summary>
        /// 冲刺段位次范围（相对于自身位次的百分比）
        /// </summary>
        public (double Min, double Max) RushRankRange { get; init; }

        /// <summary>
        /// 稳妥段位次范围
        /// </summary>
        public (double Min, double Max) StableRankRange { get; init; }

        /// <summary>
        /// 保底段位次范围
        /// </summary>
        public (double Min, double Max) SafeRankRange { get; init; }

        /// <summary>
        /// 垫底段位次范围
        /// </summary>
        public (double Min, double Max) CushionRankRange { get; init; }
    }

    /// <summary>
    /// 方案配置库
    /// </summary>
    public static readonly Dictionary<string, SchemeConfig> Schemes = new()
    {
        ["稳妥型"] = new SchemeConfig
        {
            Name = "稳妥型",
            Description = "适配80%普通考生、分数/位次中游、求稳优先",
            TargetGroup = "普通考生、中游位次、求稳优先",
            RushCount = 8,
            StableCount = 22,
            SafeCount = 20,
            CushionCount = 5,
            RushRankRange = (-0.20, -0.10),
            StableRankRange = (-0.10, 0.10),
            SafeRankRange = (0.10, 0.20),
            CushionRankRange = (0.20, 0.40)
        },
        ["冲刺型"] = new SchemeConfig
        {
            Name = "冲刺型",
            Description = "适配高分考生、位次靠前、想冲优质院校",
            TargetGroup = "高分考生、位次靠前、冲刺目标院校",
            RushCount = 12,
            StableCount = 28,
            SafeCount = 10,
            CushionCount = 5,
            RushRankRange = (-0.20, -0.10),
            StableRankRange = (-0.10, 0.10),
            SafeRankRange = (0.10, 0.20),
            CushionRankRange = (0.20, 0.40)
        },
        ["按专业选学校"] = new SchemeConfig
        {
            Name = "按专业选学校",
            Description = "按专业意向选学校，45个志愿梯度分配",
            TargetGroup = "专业优先、位次中游、求稳",
            RushCount = 8,
            StableCount = 20,
            SafeCount = 12,
            CushionCount = 5,
            RushRankRange = (-0.40, -0.20),
            StableRankRange = (-0.20, -0.05),
            SafeRankRange = (-0.05, 0.15),
            CushionRankRange = (0.15, 0.40)
        }
    };

    #endregion

    #region 位次判定标准

    /// <summary>
    /// 位次档位判定标准
    /// </summary>
    public class RankTierStandard
    {
        /// <summary>
        /// 档位名称
        /// </summary>
        public string TierName { get; init; } = "";

        /// <summary>
        /// 位次差百分比范围（正数表示院校位次高于考生）
        /// </summary>
        public (double Min, double Max) RankGapPercentRange { get; init; }

        /// <summary>
        /// 录取概率范围
        /// </summary>
        public (double Min, double Max) ProbabilityRange { get; init; }

        /// <summary>
        /// 档位特点
        /// </summary>
        public string Characteristic { get; init; } = "";

        /// <summary>
        /// 风险等级
        /// </summary>
        public string RiskLevel { get; init; } = "";
    }

    /// <summary>
    /// 位次档位标准库（基于新标准）
    /// </summary>
    public static readonly Dictionary<string, RankTierStandard> TierStandards = new()
    {
        ["冲一冲"] = new RankTierStandard
        {
            TierName = "冲一冲",
            // 院校录取位次高出考生 10%-20%（位次差 -20%~-10%）
            // 即：院校录取位次更靠前（更优），适合冲刺优质院校
            RankGapPercentRange = (-0.20, -0.10),
            // 录取概率 30%-50%
            ProbabilityRange = (0.30, 0.50),
            Characteristic = "冲刺优质院校，存在一定风险但值得尝试；适合冲击更好层次的学校",
            RiskLevel = "高"
        },

        ["稳一稳"] = new RankTierStandard
        {
            TierName = "稳一稳",
            // 院校录取位次上下浮动 3%-10%（位次差 -10%~10%）
            // 即：与考生位次基本持平或略优，录取把握较大
            RankGapPercentRange = (-0.10, 0.10),
            // 录取概率 60%-80%
            ProbabilityRange = (0.60, 0.80),
            Characteristic = "主力区间，兼顾稳妥与竞争力，是录取的核心保障段",
            RiskLevel = "中"
        },

        ["保一保"] = new RankTierStandard
        {
            TierName = "保一保",
            // 院校录取位次低于考生 10%-20%（位次差 10%~20%）
            // 即：院校位次更靠后，保底有把握
            RankGapPercentRange = (0.10, 0.20),
            // 录取概率 80%-110%
            ProbabilityRange = (0.80, 1.10),
            Characteristic = "兜底主力，显著降低滑档风险，确保有学可上",
            RiskLevel = "低"
        },

        ["垫一垫"] = new RankTierStandard
        {
            TierName = "垫一垫",
            // 院校录取位次明显偏低（位次差 20%~40%）
            // 即：大幅优于考生，终极保险
            RankGapPercentRange = (0.20, 0.40),
            // 录取概率 110%-130%
            ProbabilityRange = (1.10, 1.30),
            Characteristic = "终极保险志愿，应对极小概率意外情况，确保有学上、避免落榜",
            RiskLevel = "极低"
        }
    };

    #endregion

    #region 辅助方法

    /// <summary>
    /// 根据位次差百分比判定档位
    /// 位次差百分比 = (院校录取位次 - 考生位次) / 考生位次
    /// 负数：院校位次更靠前（冲刺）  正数：院校位次更靠后（保底）
    /// 
    /// 标准（以考生位次10000名为基准）：
    ///   冲一冲（8000-9000名）：位次差 -20% ~ -10%（院校位次高出 10%-20%）
    ///   稳一稳（9000-11000名）：位次差 -10% ~ 10%（上下浮动 3%-10%）
    ///   保一保（11000-12000名）：位次差 10% ~ 20%（院校位次低于 10%-20%）
    ///   垫一垫（12000-14000名）：位次差 20% ~ 40%（院校位次明显偏低）
    /// </summary>
    public static string DetermineTierByRankGap(double rankGapPercent)
    {
        if (rankGapPercent >= -0.20 && rankGapPercent < -0.10)
            return "冲一冲";
        else if (rankGapPercent >= -0.10 && rankGapPercent < 0.10)
            return "稳一稳";
        else if (rankGapPercent >= 0.10 && rankGapPercent < 0.20)
            return "保一保";
        else if (rankGapPercent >= 0.20 && rankGapPercent <= 0.40)
            return "垫一垫";
        else if (rankGapPercent < -0.20)
            return "淘汰";
        else
            return "垫一垫";
    }

    /// <summary>
    /// 根据录取概率判定档位
    /// </summary>
    /// <param name="probability">录取概率（0-1）</param>
    /// <returns>档位名称</returns>
    public static string DetermineTierByProbability(double probability)
    {
        // 限制概率范围
        probability = Math.Clamp(probability, 0.0, 1.30);

        if (probability < 0.30)
            return "淘汰";
        else if (probability < 0.50)
            return "冲一冲";
        else if (probability < 0.80)
            return "稳一稳";
        else if (probability < 1.00)
            return "保一保";
        else
            return "垫一垫";
    }

    /// <summary>
    /// 计算位次差百分比
    /// </summary>
    /// <param name="studentRank">考生位次</param>
    /// <param name="universityRank">院校录取位次</param>
    /// <returns>位次差百分比</returns>
    public static double CalculateRankGapPercent(int studentRank, int universityRank)
    {
        if (studentRank <= 0) return 0;
        return (double)(universityRank - studentRank) / studentRank;
    }

    /// <summary>
    /// 根据档位和位次差估算录取概率
    /// </summary>
    /// <param name="tier">档位</param>
    /// <param name="rankGapPercent">位次差百分比</param>
    /// <returns>录取概率（0-1）</returns>
    public static double EstimateProbability(string tier, double rankGapPercent)
    {
        return tier switch
        {
            "冲一冲" => EstimateRushProbability(rankGapPercent),
            "稳一稳" => EstimateStableProbability(rankGapPercent),
            "保一保" => EstimateSafeProbability(rankGapPercent),
            "垫一垫" => 0.98, // 接近 100%
            _ => 0.0
        };
    }

    private static double EstimateRushProbability(double rankGapPercent)
    {
        // 冲一冲：位次差 -20%~-10% 映射到概率 30%-50%
        // rankGapPercent 越接近 0（院校位次更接近考生），概率越高
        if (rankGapPercent < -0.20) return 0.25;
        if (rankGapPercent >= -0.10) return 0.55;

        double normalized = (rankGapPercent + 0.20) / 0.10; // 0-1
        return 0.30 + normalized * 0.20; // 0.30 -> 0.50
    }

    private static double EstimateStableProbability(double rankGapPercent)
    {
        // 稳一稳：位次差 -10%~10% 映射到概率 60%-80%
        if (rankGapPercent < -0.10) return 0.55;
        if (rankGapPercent >= 0.10) return 0.85;

        double normalized = (rankGapPercent + 0.10) / 0.20; // 0-1
        return 0.60 + normalized * 0.20; // 0.60 -> 0.80
    }

    private static double EstimateSafeProbability(double rankGapPercent)
    {
        // 保一保：位次差 10%~20% 映射到概率 80%-100%+
        // rankGapPercent 越大（院校位次越靠后），概率越高
        if (rankGapPercent < 0.10) return 0.75;
        if (rankGapPercent >= 0.20) return 1.15;

        double normalized = (rankGapPercent - 0.10) / 0.10; // 0-1
        return 0.80 + normalized * 0.30; // 0.80 -> 1.10
    }

    #endregion
}
