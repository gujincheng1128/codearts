namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// EWMA 指数加权移动平均引擎 - 院校录取波动趋势分析
/// 
/// 核心功能：
/// 1. 多年投档位次趋势分析
/// 2. 大小年识别（连续两年分差>15分）
/// 3. 波动风险量化
/// 4. 明年位次预测
/// </summary>
public static class EwmaTrendEngine
{
    #region 常量

    private const double DEFAULT_ALPHA = 0.7;
    private const double TREND_THRESHOLD = 100;
    private const double VOLATILITY_SCALE = 10000;
    private const double TREND_RISK_SCALE = 1000;
    private const double BIG_SMALL_RISK = 0.2;
    private const double MAX_TREND_RISK = 0.3;
    private const int BIG_SMALL_YEAR_THRESHOLD = 15;  // 大小年分差阈值（分）
    private const double PREDICT_TREND_WEIGHT = 0.3;  // 趋势修正权重
    private const double MAX_CONFIDENCE = 0.95;       // 最大置信度
    private const double BASE_CONFIDENCE = 0.5;       // 基础置信度
    private const double DATA_COUNT_WEIGHT = 0.1;     // 数据量置信度权重
    private const double VOLATILITY_NORMALIZATION = 50000.0; // 波动归一化系数

    #endregion

    /// <summary>
    /// EWMA 单步计算
    /// </summary>
    public static double Calculate(double lastValue, double nowValue, double alpha = DEFAULT_ALPHA) =>
        alpha * nowValue + (1 - alpha) * lastValue;

    /// <summary>
    /// 多年投档位次 EWMA 趋势分析
    /// </summary>
    public static TrendAnalysisResult AnalyzeTrend(
        List<(int Year, int Rank)> yearlyRanks,
        double alpha = DEFAULT_ALPHA)
    {
        if (yearlyRanks == null || yearlyRanks.Count == 0)
            return new TrendAnalysisResult();

        var sorted = yearlyRanks.OrderBy(x => x.Year).ToList();
        var ewmaValues = ComputeEwmaSequence(sorted, alpha);
        var volatility = ComputeVolatility(sorted);
        var trendSlope = CalculateTrendSlope(sorted);
        var isBigSmallYear = DetectBigSmallYear(sorted);
        var riskFactor = CalculateRiskFactor(volatility, trendSlope, isBigSmallYear);
        var prediction = PredictNextYearRank(sorted, ewmaValues, alpha);

        return new TrendAnalysisResult
        {
            EwmaValue = ewmaValues.LastOrDefault(),
            Volatility = volatility,
            TrendSlope = trendSlope,
            IsBigSmallYear = isBigSmallYear,
            RiskFactor = riskFactor,
            TrendDirection = DetermineTrendDirection(trendSlope),
            PredictedRank = prediction.Rank,
            PredictionConfidence = prediction.Confidence,
            Warning = GenerateWarning(isBigSmallYear, volatility, trendSlope)
        };
    }

    /// <summary>
    /// 大小年精确检测（基于分数波动）
    /// 核心规则：连续两年分差>15分，且方向相反
    /// </summary>
    public static BigSmallYearResult DetectBigSmallYearAdvanced(
        List<(int Year, int Score, int Rank)> yearlyData)
    {
        if (yearlyData == null || yearlyData.Count < 3)
            return new BigSmallYearResult { IsBigSmallYear = false };

        var sorted = yearlyData.OrderBy(x => x.Year).ToList();
        var scoreDiffs = new List<(int Year, int Diff)>();

        for (int i = 1; i < sorted.Count; i++)
        {
            int diff = sorted[i].Score - sorted[i - 1].Score;
            scoreDiffs.Add((sorted[i].Year, diff));
        }

        // 检测连续两年分差>15且方向相反
        for (int i = 1; i < scoreDiffs.Count; i++)
        {
            var prev = scoreDiffs[i - 1];
            var curr = scoreDiffs[i];

            if (Math.Abs(prev.Diff) > BIG_SMALL_YEAR_THRESHOLD &&
                Math.Abs(curr.Diff) > BIG_SMALL_YEAR_THRESHOLD &&
                Math.Sign(prev.Diff) != Math.Sign(curr.Diff))
            {
                return new BigSmallYearResult
                {
                    IsBigSmallYear = true,
                    BigYear = prev.Diff > 0 ? prev.Year : curr.Year,
                    SmallYear = prev.Diff < 0 ? prev.Year : curr.Year,
                    ScoreVolatility = Math.Abs(prev.Diff - curr.Diff) / 2.0,
                    Warning = $"检测到大小年现象：{prev.Year}年{(prev.Diff > 0 ? "大涨" : "大跌")}{Math.Abs(prev.Diff)}分，" +
                              $"{curr.Year}年{(curr.Diff > 0 ? "大涨" : "大跌")}{Math.Abs(curr.Diff)}分"
                };
            }
        }

        return new BigSmallYearResult { IsBigSmallYear = false };
    }

    /// <summary>
    /// 预测明年录取位次
    /// 使用 EWMA + 趋势修正
    /// </summary>
    public static (int Rank, double Confidence) PredictNextYearRank(
        List<(int Year, int Rank)> data,
        List<double> ewmaValues,
        double alpha)
    {
        if (data == null || data.Count < 2 || ewmaValues == null || ewmaValues.Count == 0)
            return (0, 0);

        // EWMA 预测值
        double ewmaPrediction = ewmaValues.Last();

        // 趋势修正
        double trendSlope = CalculateTrendSlope(data);
        int nextYear = data.Max(x => x.Year) + 1;
        double trendAdjustment = trendSlope * (nextYear - data.Last().Year);

        // 最终预测
        int predictedRank = (int)Math.Round(ewmaPrediction + trendAdjustment * PREDICT_TREND_WEIGHT);

        int dataCount = data.Count;
        double avgVolatility = ComputeVolatility(data);
        double confidence = Math.Clamp(
            BASE_CONFIDENCE + dataCount * DATA_COUNT_WEIGHT - avgVolatility / VOLATILITY_NORMALIZATION,
            0.3, MAX_CONFIDENCE);

        return (Math.Max(1, predictedRank), confidence);
    }

    private static List<double> ComputeEwmaSequence(List<(int Year, int Rank)> data, double alpha)
    {
        if (data == null || data.Count == 0) return new List<double>();
        var result = new List<double> { data[0].Rank };

        for (int i = 1; i < data.Count; i++)
            result.Add(Calculate(result[i - 1], data[i].Rank, alpha));

        return result;
    }

    private static double ComputeVolatility(List<(int Year, int Rank)> data)
    {
        var mean = data.Average(x => x.Rank);
        var variance = data.Average(x => Math.Pow(x.Rank - mean, 2));
        return Math.Sqrt(variance);
    }

    /// <summary>
    /// 计算趋势斜率（简单线性回归）
    /// </summary>
    private static double CalculateTrendSlope(List<(int Year, int Rank)> data)
    {
        if (data.Count < 2) return 0;

        int n = data.Count;
        double sumX = 0, sumY = 0, sumXY = 0, sumX2 = 0;

        foreach (var (x, y) in data)
        {
            sumX += x;
            sumY += y;
            sumXY += x * y;
            sumX2 += x * x;
        }

        double denominator = n * sumX2 - sumX * sumX;
        if (Math.Abs(denominator) < 1e-10) return 0;
        return (n * sumXY - sumX * sumY) / denominator;
    }

    /// <summary>
    /// 检测大小年（录取位次交替涨跌）
    /// </summary>
    private static bool DetectBigSmallYear(List<(int Year, int Rank)> data)
    {
        if (data.Count < 3) return false;

        int upCount = 0, downCount = 0;
        for (int i = 1; i < data.Count; i++)
        {
            if (data[i].Rank > data[i - 1].Rank) upCount++;
            else downCount++;
        }

        return Math.Abs(upCount - downCount) <= 1;
    }

    /// <summary>
    /// 计算综合风险因子
    /// </summary>
    private static double CalculateRiskFactor(double volatility, double trendSlope, bool isBigSmallYear)
    {
        double baseRisk = Math.Min(1.0, volatility / VOLATILITY_SCALE);
        double trendRisk = Math.Min(MAX_TREND_RISK, Math.Abs(trendSlope) / TREND_RISK_SCALE);
        double bigSmallRisk = isBigSmallYear ? BIG_SMALL_RISK : 0;

        return Math.Min(1.0, baseRisk + trendRisk + bigSmallRisk);
    }

    private static TrendDirection DetermineTrendDirection(double trendSlope) => trendSlope switch
    {
        > TREND_THRESHOLD => TrendDirection.Rising,
        < -TREND_THRESHOLD => TrendDirection.Falling,
        _ => TrendDirection.Stable
    };

    /// <summary>
    /// 生成风险预警
    /// </summary>
    private static string GenerateWarning(bool isBigSmallYear, double volatility, double trendSlope)
    {
        var warnings = new List<string>();

        if (isBigSmallYear)
            warnings.Add("存在大小年现象，录取分数波动较大");

        if (volatility > 5000)
            warnings.Add("位次波动剧烈，建议谨慎填报");

        if (Math.Abs(trendSlope) > 500)
            warnings.Add($"趋势明显{(trendSlope > 0 ? "上升" : "下降")}，可能{(trendSlope > 0 ? "更容易" : "更难")}录取");

        return warnings.Count > 0 ? string.Join("；", warnings) : "";
    }
}

#region 数据结构

/// <summary>
/// 趋势分析结果
/// </summary>
public class TrendAnalysisResult
{
    public double EwmaValue { get; set; }
    public double Volatility { get; set; }
    public double TrendSlope { get; set; }
    public bool IsBigSmallYear { get; set; }
    public double RiskFactor { get; set; }
    public TrendDirection TrendDirection { get; set; }
    public int PredictedRank { get; set; }
    public double PredictionConfidence { get; set; }
    public string Warning { get; set; } = "";
}

/// <summary>
/// 大小年检测结果
/// </summary>
public class BigSmallYearResult
{
    public bool IsBigSmallYear { get; set; }
    public int BigYear { get; set; }
    public int SmallYear { get; set; }
    public double ScoreVolatility { get; set; }
    public string Warning { get; set; } = "";
}

/// <summary>
/// 趋势方向
/// </summary>
public enum TrendDirection
{
    Rising,   // 位次上升（分数线下降）
    Falling,  // 位次下降（分数线上升）
    Stable    // 稳定
}

#endregion
