namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// TOPSIS 综合录取评分引擎 - 多属性决策最优算法
/// 
/// 核心功能：
/// 1. 多属性决策评分（位次、波动、招生计划、趋势、院校层次）
/// 2. 招生计划变化影响量化
/// 3. 专业热度因子
/// 4. 地域偏好因子
/// 5. 动态权重调整
/// </summary>
public static class TopsisScoringEngine
{
    #region 常量

    private const int FACTOR_COUNT = 8;  // 增加专业热度和地域偏好
    private const double EPSILON = 0.0001;

    // 默认权重配置（位次、波动、招生计划、密度、趋势、院校层次、专业热度、地域）
    private static readonly double[] DefaultWeights = { 0.25, 0.15, 0.15, 0.10, 0.10, 0.10, 0.08, 0.07 };

    // 位次差距阈值
    private static readonly int[] RankGapThresholds = { 5000, 2000, 1000, 500, 100, 0, -100, -500, -1000 };
    private static readonly double[] RankGapScores = { 1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2 };

    // 招生计划变化阈值（扩招为正，缩招为负）
    private static readonly double[] PlanChangeThresholds = { 0.3, 0.2, 0.1, 0, -0.1, -0.2, -0.3 };
    private static readonly double[] PlanChangeScores = { 1.0, 0.95, 0.85, 0.7, 0.5, 0.35, 0.2 };

    // 专业热度（冷门到热门）
    private static readonly string[] HotMajors = { "计算机", "人工智能", "数据科学", "软件工程", "电子信息", "电气", "自动化", "金融", "临床医学" };
    private static readonly string[] ColdMajors = { "土木", "生化环材", "农林", "矿业", "纺织", "公共事业" };

    private static readonly string[] CapitalCities = { "哈尔滨", "长春", "沈阳", "石家庄", "太原", "济南", "郑州", "合肥", "南京", "杭州", "福州", "南昌", "武汉", "长沙", "广州", "南宁", "成都", "贵阳", "昆明", "西安", "兰州", "西宁", "海口", "呼和浩特", "乌鲁木齐", "拉萨", "银川" };

    #endregion

    /// <summary>
    /// 计算综合录取概率
    /// </summary>
    public static double CalculateProbability(ScoringFactors factors, double[]? weights = null)
    {
        if (factors == null) throw new ArgumentNullException(nameof(factors));
        weights ??= DefaultWeights;

        var values = new double[FACTOR_COUNT]
        {
            NormalizeRankGap(factors.RankGap),
            1.0 - factors.VolatilityRisk,
            NormalizePlanChange(factors.PlanChangeRate),
            factors.DensityWeight,
            1.0 - factors.TrendRisk,
            NormalizeUniversityLevel(factors.UniversityLevel),
            NormalizeMajorHeat(factors.MajorName),
            NormalizeCityPreference(factors.CityName, factors.PreferredCities)
        };

        return ComputeWeightedAverage(values, weights);
    }

    /// <summary>
    /// 批量计算录取概率（TOPSIS 完整算法）
    /// </summary>
    public static List<ScoreResult> CalculateBatchProbabilities(
        List<ScoringFactors> candidates,
        double[]? weights = null)
    {
        if (candidates.Count == 0) return new List<ScoreResult>();

        weights ??= DefaultWeights;
        var matrix = BuildDecisionMatrix(candidates);
        var normalized = NormalizeMatrix(matrix);
        var weighted = ApplyWeights(normalized, weights);
        var (idealBest, idealWorst) = FindIdealSolutions(weighted);

        return ComputeCloseness(weighted, idealBest, idealWorst);
    }

    /// <summary>
    /// 根据招生计划变化调整预测位次
    /// 核心公式：扩招10% → 位次下降8%-12%
    /// </summary>
    public static int AdjustRankByPlanChange(int originalRank, double planChangeRate)
    {
        if (originalRank <= 0 || Math.Abs(planChangeRate) < 0.01)
            return originalRank;

        // 扩招：位次下降（更容易录取）
        // 缩招：位次上升（更难录取）
        double adjustmentFactor = planChangeRate switch
        {
            > 0.3 => 0.85,    // 扩招30%以上，位次降15%
            > 0.2 => 0.88,    // 扩招20%，位次降12%
            > 0.1 => 0.90,    // 扩招10%，位次降10%
            > 0 => 0.95,      // 小幅扩招
            > -0.1 => 1.05,   // 小幅缩招
            > -0.2 => 1.12,   // 缩招10%，位次升12%
            > -0.3 => 1.18,   // 缩招20%，位次升18%
            _ => 1.25         // 缩招30%以上，位次升25%
        };

        return (int)Math.Round(originalRank * adjustmentFactor);
    }

    /// <summary>
    /// 计算招生计划变化对录取概率的影响
    /// </summary>
    public static double CalculatePlanChangeImpact(double planChangeRate, int currentYear, int lastYear)
    {
        // 年份越近，影响越大
        double yearWeight = currentYear == lastYear ? 1.0 : 0.7;

        // 扩招提升概率，缩招降低概率
        double baseImpact = planChangeRate switch
        {
            > 0.3 => 0.15,    // 大幅扩招，概率提升15%
            > 0.2 => 0.10,    // 中等扩招
            > 0.1 => 0.05,    // 小幅扩招
            > 0 => 0.02,
            > -0.1 => -0.02,
            > -0.2 => -0.08,  // 中等缩招
            > -0.3 => -0.15,  // 大幅缩招
            _ => -0.20        // 极端缩招
        };

        return baseImpact * yearWeight;
    }

    private static double[,] BuildDecisionMatrix(List<ScoringFactors> candidates)
    {
        var matrix = new double[candidates.Count, FACTOR_COUNT];

        for (int i = 0; i < candidates.Count; i++)
        {
            matrix[i, 0] = NormalizeRankGap(candidates[i].RankGap);
            matrix[i, 1] = 1.0 - candidates[i].VolatilityRisk;
            matrix[i, 2] = NormalizePlanChange(candidates[i].PlanChangeRate);
            matrix[i, 3] = candidates[i].DensityWeight;
            matrix[i, 4] = 1.0 - candidates[i].TrendRisk;
            matrix[i, 5] = NormalizeUniversityLevel(candidates[i].UniversityLevel);
            matrix[i, 6] = NormalizeMajorHeat(candidates[i].MajorName);
            matrix[i, 7] = NormalizeCityPreference(candidates[i].CityName, candidates[i].PreferredCities);
        }

        return matrix;
    }

    private static double[,] NormalizeMatrix(double[,] matrix)
    {
        int n = matrix.GetLength(0);
        int m = matrix.GetLength(1);
        var result = new double[n, m];

        for (int j = 0; j < m; j++)
        {
            double sumSquares = 0;
            for (int i = 0; i < n; i++)
                sumSquares += matrix[i, j] * matrix[i, j];

            double norm = Math.Sqrt(sumSquares);

            for (int i = 0; i < n; i++)
                result[i, j] = norm > 0 ? matrix[i, j] / norm : 0;
        }

        return result;
    }

    private static double[,] ApplyWeights(double[,] matrix, double[] weights)
    {
        int n = matrix.GetLength(0);
        int m = matrix.GetLength(1);
        var result = new double[n, m];

        for (int i = 0; i < n; i++)
            for (int j = 0; j < m; j++)
                result[i, j] = matrix[i, j] * weights[j];

        return result;
    }

    private static (double[] Best, double[] Worst) FindIdealSolutions(double[,] matrix)
    {
        int n = matrix.GetLength(0);
        int m = matrix.GetLength(1);
        var best = new double[m];
        var worst = new double[m];

        for (int j = 0; j < m; j++)
        {
            double max = double.MinValue;
            double min = double.MaxValue;

            for (int i = 0; i < n; i++)
            {
                if (matrix[i, j] > max) max = matrix[i, j];
                if (matrix[i, j] < min) min = matrix[i, j];
            }

            best[j] = max;
            worst[j] = min;
        }

        return (best, worst);
    }

    private static List<ScoreResult> ComputeCloseness(
        double[,] matrix, double[] idealBest, double[] idealWorst)
    {
        int n = matrix.GetLength(0);
        var results = new List<ScoreResult>(n);

        for (int i = 0; i < n; i++)
        {
            double distBest = 0, distWorst = 0;

            for (int j = 0; j < FACTOR_COUNT; j++)
            {
                distBest += Math.Pow(matrix[i, j] - idealBest[j], 2);
                distWorst += Math.Pow(matrix[i, j] - idealWorst[j], 2);
            }

            distBest = Math.Sqrt(distBest);
            distWorst = Math.Sqrt(distWorst);

            double closeness = distWorst / (distBest + distWorst + EPSILON);

            results.Add(new ScoreResult(i, closeness, distBest, distWorst));
        }

        return results;
    }

    private static double ComputeWeightedAverage(double[] values, double[] weights)
    {
        double weightedSum = 0, weightSum = 0;

        for (int i = 0; i < values.Length && i < weights.Length; i++)
        {
            weightedSum += values[i] * weights[i];
            weightSum += weights[i];
        }

        return Math.Clamp(weightedSum / weightSum, 0, 1);
    }

    /// <summary>
    /// 位次差距归一化（越大越好）
    /// </summary>
    private static double NormalizeRankGap(int gap)
    {
        for (int i = 0; i < RankGapThresholds.Length; i++)
        {
            if (gap >= RankGapThresholds[i])
                return RankGapScores[i];
        }
        return 0.1;
    }

    /// <summary>
    /// 招生计划变化归一化
    /// </summary>
    private static double NormalizePlanChange(double changeRate)
    {
        for (int i = 0; i < PlanChangeThresholds.Length; i++)
        {
            if (changeRate >= PlanChangeThresholds[i])
                return PlanChangeScores[i];
        }
        return 0.2;
    }

    /// <summary>
    /// 院校层次归一化
    /// </summary>
    private static double NormalizeUniversityLevel(string? level) => level?.ToLower() switch
    {
        var l when l?.Contains("985") == true => 1.0,
        var l when l?.Contains("211") == true => 0.9,
        var l when l?.Contains("双一流") == true => 0.85,
        var l when l?.Contains("本科") == true => 0.7,
        _ => 0.5
    };

    /// <summary>
    /// 专业热度归一化（热门专业分数要求高，冷门专业容易录取）
    /// </summary>
    private static double NormalizeMajorHeat(string? majorName)
    {
        if (string.IsNullOrEmpty(majorName)) return 0.6;

        // 热门专业：竞争激烈，录取概率相对降低
        foreach (var hot in HotMajors)
            if (majorName.Contains(hot)) return 0.4;

        // 冷门专业：竞争较小，录取概率相对提高
        foreach (var cold in ColdMajors)
            if (majorName.Contains(cold)) return 0.9;

        // 普通专业
        return 0.6;
    }

    /// <summary>
    /// 地域偏好归一化
    /// </summary>
    private static double NormalizeCityPreference(string? cityName, List<string>? preferredCities)
    {
        if (string.IsNullOrEmpty(cityName)) return 0.5;
        if (preferredCities == null || preferredCities.Count == 0) return 0.5;

        foreach (var preferred in preferredCities)
            if (cityName.Contains(preferred) || preferred.Contains(cityName))
                return 1.0;

        var firstTierCities = new[] { "北京", "上海", "广州", "深圳" };
        if (firstTierCities.Any(c => cityName.Contains(c)))
            return 0.3;

        if (CapitalCities.Any(c => cityName.Contains(c)))
            return 0.6;

        return 0.5;
    }
}

#region 数据结构

/// <summary>
/// 评分因子
/// </summary>
public class ScoringFactors
{
    public int RankGap { get; set; }
    public double VolatilityRisk { get; set; }
    public double PlanChangeRate { get; set; }
    public double DensityWeight { get; set; } = 1.0;
    public double TrendRisk { get; set; }
    public string? UniversityLevel { get; set; }
    public string? MajorName { get; set; }
    public string? CityName { get; set; }
    public List<string>? PreferredCities { get; set; }
    public int OriginalIndex { get; set; }
}

/// <summary>
/// 评分结果
/// </summary>
public record ScoreResult(int Index, double Probability, double DistanceToIdeal, double DistanceToWorst);

#endregion
