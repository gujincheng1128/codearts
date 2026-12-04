// ============================================================================
// 智能推荐服务 V2.1 - 重构优化版
// 基于：黄金算法组合 + 线差法 + EWMA趋势分析 + TOPSIS评分
// ============================================================================

using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;
using GaokaoVolunteer.Algorithms;
using System.Collections.Concurrent;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 智能推荐服务 V2.1
/// 算法：位次映射 + 线差法 + EWMA趋势 + TOPSIS评分 + 动态分层
/// </summary>
public class RecommendationServiceV2 : IRecommendationService, IDisposable
{
    #region 常量配置

    private const int TotalRecommendations = 25;  // 总推荐数（旧标准）
    private const int RushCount = 6;              // 冲刺数量
    private const int StableCount = 14;           // 稳妥数量
    private const int SafeCount = 5;              // 保底数量
    
    // 新标准：黑龙江省 55 个志愿
    private const int TotalVolunteers = 55;  // 总志愿数

    private const int DefaultControlLinePhysics = 360;  // 物理类默认省控线
    private const int DefaultControlLineHistory = 410;  // 历史类默认省控线

    #endregion

    #region 字段

    private readonly DatabaseInitializer _dbInitializer;
    private readonly ConcurrentDictionary<string, List<(int Year, int Score)>> _historyCache = new();
    private readonly SemaphoreSlim _initLock = new(1, 1);
    private GaokaoRecommendationEngine? _engine;
    private bool _initialized;
    private bool _disposed;

    #endregion

    #region 构造函数

    public RecommendationServiceV2(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
    }

    #endregion

    #region 公开方法 - IRecommendationService

    /// <summary>
    /// 生成推荐方案（核心方法）
    /// </summary>
    public async Task<List<RecommendationResult>> GenerateRecommendationsAsync(
        int score, int rank, string subject, string province)
    {
        // 参数校验
        if (score <= 0) return new List<RecommendationResult>();
        if (string.IsNullOrWhiteSpace(subject)) subject = "物理类";
        if (string.IsNullOrWhiteSpace(province)) province = "黑龙江省";

        // 初始化引擎
        await EnsureInitializedAsync();

        var subjectType = MapSubjectType(subject);
        var results = new List<RecommendationResult>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        // 1. 获取位次信息
        var studentRank = await GetStudentRankAsync(conn, score, rank, province, subjectType);
        var totalRank = await GetTotalRankAsync(conn, province, subjectType);

        // 2. 加载数据
        var (admissionLines, majors) = await LoadDataAsync(conn, subjectType, province);

        // 3. 计算评分并筛选候选
        var candidates = await BuildCandidatesAsync(conn, majors, admissionLines, studentRank, province, subjectType);

        // 4. TOPSIS评分
        var scores = TopsisScoringEngine.CalculateBatchProbabilities(candidates.Select(c => c.Factors).ToList());

        // 5. 动态分层
        var candidateInfos = scores.Select((s, i) => new Algorithms.CandidateInfo(
            i, s.Probability, candidates[i].Line.UniversityName,
            candidates[i].Major.MajorName, (int)candidates[i].Line.AdmissionScore)).ToList();
        var layered = DynamicLayeringEngine.LayerAndSort(candidateInfos, studentRank, TotalRecommendations, "稳健", totalRank);

        // 6. 构建结果
        foreach (var item in layered)
        {
            var c = candidates[item.Index];
            results.Add(CreateResult(c, item, studentRank));
        }

        return results;
    }

    /// <summary>
    /// 根据新标准生成推荐（支持双方案模式）
    /// 黑龙江省专用：55个志愿，位次百分比判定
    /// </summary>
    public async Task<List<RecommendationResult>> GenerateRecommendationsByStandardAsync(
        int score, int rank, string subject, string province, string schemeType = "稳妥型")
    {
        // 参数校验
        if (score <= 0) return new List<RecommendationResult>();
        if (string.IsNullOrWhiteSpace(subject)) subject = "物理类";
        if (string.IsNullOrWhiteSpace(province)) province = "黑龙江省";

        // 初始化引擎
        await EnsureInitializedAsync();

        var subjectType = MapSubjectType(subject);
        var results = new List<RecommendationResult>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        // 1. 获取位次信息
        var studentRank = await GetStudentRankAsync(conn, score, rank, province, subjectType);
        var totalRank = await GetTotalRankAsync(conn, province, subjectType);

        // 2. 加载数据
        var (admissionLines, majors) = await LoadDataAsync(conn, subjectType, province);

        // 3. 计算评分并筛选候选
        var candidates = await BuildCandidatesAsync(conn, majors, admissionLines, studentRank, province, subjectType);

        // 4. 转换为简化候选信息
        var simpleCandidates = candidates.Select((c, i) => new SimpleCandidateInfo
        {
            Index = i,
            AdmissionRank = c.AdmissionRank,
            UniversityName = c.Line.UniversityName,
            MajorName = c.Major.MajorName
        }).ToList();

        // 5. 使用新标准进行分层
        var layered = DynamicLayeringEngineV2.LayerAndSortByStandard(
            simpleCandidates, studentRank, schemeType, totalRank);

        // 6. 直接输出分层结果（每个专业组一个推荐，不按院校去重）
        //    黑龙江新高考为院校专业组模式，同一院校不同专业组可分别填报
        foreach (var item in layered)
        {
            var c = candidates[item.Index];
            var result = CreateResultByStandard(c, item, studentRank, schemeType);
            result.Remark = $"位次差:{item.RankGapPercent:P1}";
            results.Add(result);
        }

        return results;
    }

    /// <summary>
    /// 创建推荐结果（新标准）
    /// </summary>
    private RecommendationResult CreateResultByStandard(
        CandidateInfo c, LayeredRecommendation item, int studentRank, string schemeType)
    {
        var result = new RecommendationResult
        {
            Level = item.Level,
            UniversityName = c.Line.UniversityName,
            UniversityCode = c.Line.UniversityCode,
            MajorName = c.Major.MajorName,
            MajorCode = c.Major.MajorCode,
            AdmissionScore = (int)c.Line.AdmissionScore,
            AdmissionRank = c.AdmissionRank,
            Probability = item.Probability,
            PlanCount = c.Major.PlanCount,
            Tuition = c.Major.Tuition,
            SubjectRequirement = c.Major.SubjectRequirement,
            RankGapPercent = item.RankGapPercent,
            VolunteerOrder = item.Order,
            SchemeType = schemeType,
            RiskWarnings = item.RiskWarnings
        };

        return result;
    }

    /// <summary>
    /// 获取可用方案类型列表
    /// </summary>
    public static List<string> GetAvailableSchemeTypes()
    {
        return new List<string> { "稳妥型", "冲刺型", "按专业选学校" };
    }

    /// <summary>
    /// 获取按专业选学校 45 志愿预设模板（按考生位次动态缩放）
    /// </summary>
    public Task<List<RecommendationResult>> GetPresetTemplateAsync(int studentRank)
    {
        if (studentRank <= 0) studentRank = 10000;
        var items = Models.HeilongjiangPresetTemplate45.GetAllItems();
        var results = items.Select(item =>
        {
            var (minRank, maxRank) = Models.HeilongjiangPresetTemplate45.GetTierRankRange(item.Tier, studentRank);
            var admissionRank = (minRank + maxRank) / 2;
            var rankGapPercent = (double)(admissionRank - studentRank) / studentRank;

            var majors = item.Majors.Select(m => new AvailableMajorInfo
            {
                MajorName = m,
                PlanCount = "1",
                Tuition = "-",
                SubjectRequirement = "物理类/历史类"
            }).ToList();

            return new RecommendationResult
            {
                Level = item.Tier,
                UniversityName = item.UniversityName,
                UniversityCode = $"T{item.Order:D3}",
                MajorName = item.PrimaryMajor,
                MajorCode = "",
                AdmissionScore = 0,
                AdmissionRank = admissionRank,
                Probability = item.Probability,
                PlanCount = "1",
                Tuition = "-",
                SubjectRequirement = "物理类/历史类",
                Remark = $"目标位次：{minRank}–{maxRank}名 | 组内专业：{string.Join("、", item.Majors)}",
                AvailableMajors = majors,
                RankGapPercent = rankGapPercent,
                VolunteerOrder = item.Order,
                SchemeType = "按专业选学校",
                RiskWarnings = new List<string>()
            };
        }).ToList();

        return Task.FromResult(results);
    }

    /// <summary>
    /// 线差法推荐
    /// </summary>
    public async Task<List<RecommendationResult>> GenerateLineDiffRecommendationsAsync(
        int score, string subject, string province)
    {
        if (score <= 0) return new List<RecommendationResult>();

        var subjectType = MapSubjectType(subject);
        var results = new List<RecommendationResult>();

        try
        {
            using var conn = _dbInitializer.CreateConnection();
            await conn.OpenAsync();

            var controlLine = await GetControlLineAsync(conn, 2024, subjectType, province);
            if (controlLine <= 0)
                controlLine = subjectType == "历史类" ? DefaultControlLineHistory : DefaultControlLinePhysics;

            var studentDiff = score - controlLine;
            var (admissionLines, majors) = await LoadDataAsync(conn, subjectType, province);

            // 计算候选并分层
            var candidates = majors
                .Where(m => admissionLines.ContainsKey($"{m.UniversityCode}|{m.GroupCode}"))
                .Select(m => 
                {
                    var line = admissionLines[$"{m.UniversityCode}|{m.GroupCode}"];
                    var uniDiff = line.AdmissionScore - controlLine;
                    var gap = studentDiff - uniDiff;
                    var level = ClassifyByLineDiff(gap);
                    return (Major: m, Line: line, Gap: gap, Level: level);
                })
                .ToList();

            // 分层选取
            var rush = candidates.Where(c => c.Level == "冲").OrderBy(c => c.Gap).Take(RushCount);
            var stable = candidates.Where(c => c.Level == "稳").OrderByDescending(c => c.Gap).Take(StableCount);
            var safe = candidates.Where(c => c.Level == "保").OrderByDescending(c => c.Gap).Take(SafeCount);

            foreach (var c in rush.Concat(stable).Concat(safe))
            {
                results.Add(new RecommendationResult
                {
                    Level = c.Level,
                    UniversityCode = c.Line.UniversityCode,
                    UniversityName = c.Line.UniversityName,
                    MajorName = c.Major.MajorName,
                    AdmissionScore = c.Line.AdmissionScore,
                    Probability = c.Level == "冲" ? 0.4 : c.Level == "稳" ? 0.7 : 0.95,
                    PlanCount = c.Major.PlanCount,
                    Tuition = c.Major.Tuition,
                    SubjectRequirement = c.Major.SubjectRequirement,
                    Remark = $"线差法：考生{studentDiff}分，院校{c.Gap:F0}分"
                });
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"线差法推荐失败: {ex.Message}");
        }

        return results;
    }

    /// <summary>
    /// 多年对比分析
    /// </summary>
    public async Task<List<YearComparisonResult>> GenerateYearComparisonAsync(
        int score, int rank, string subject, List<int> years)
    {
        if (score <= 0 || years == null || years.Count == 0)
            return new List<YearComparisonResult>();

        await EnsureInitializedAsync();
        var subjectType = MapSubjectType(subject);
        var province = "黑龙江省";

        try
        {
            // 1. 对每个对比年份计算位次等效分
            var eqScores = new Dictionary<int, int>();
            foreach (var year in years)
            {
                var eqScore = _engine!.QueryScoreByRank(year, province, subjectType, rank);
                eqScores[year] = eqScore > 0 ? eqScore : score;
            }

            using var conn = _dbInitializer.CreateConnection();
            await conn.OpenAsync();

            var sql = $@"
                SELECT Year, UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore
                FROM AdmissionLines
                WHERE SubjectType = @Subject AND Province LIKE '黑龙江%' 
                  AND Year IN ({string.Join(",", years.Select((_, i) => $"@Y{i}"))})
                  AND AdmissionScore > 0
                ORDER BY UniversityCode, GroupCode, Year";

            using var cmd = new SqliteCommand(sql, conn);
            cmd.Parameters.AddWithValue("@Subject", subjectType);
            for (int i = 0; i < years.Count; i++)
                cmd.Parameters.AddWithValue($"@Y{i}", years[i]);

            var groups = new Dictionary<string, YearComparisonResult>();
            using var reader = await cmd.ExecuteReaderAsync();
            
            while (await reader.ReadAsync())
            {
                var key = $"{reader.GetString(1)}|{reader.GetString(3)}";
                if (!groups.TryGetValue(key, out var result))
                {
                    result = new YearComparisonResult
                    {
                        UniversityCode = reader.GetString(1),
                        UniversityName = reader.GetString(2),
                        GroupCode = reader.GetString(3),
                        GroupName = reader.IsDBNull(4) ? "" : reader.GetString(4),
                        SubjectType = subjectType,
                        StudentScore = score
                    };
                    groups[key] = result;
                }
                result.YearScores[reader.GetInt32(0)] = reader.GetInt32(5);
            }

            // 2. 计算趋势和建议，按各年等效分范围过滤
            var results = new List<YearComparisonResult>();
            foreach (var r in groups.Values)
            {
                var anyYearInRange = r.YearScores.Any(kvp =>
                    eqScores.TryGetValue(kvp.Key, out var eq) &&
                    kvp.Value >= eq - 30 && kvp.Value <= eq + 30);

                if (!anyYearInRange) continue;

                r.Score2025 = r.YearScores.TryGetValue(2025, out var s25) ? s25.ToString() : "—";
                r.Score2024 = r.YearScores.TryGetValue(2024, out var s24) ? s24.ToString() : "—";
                r.Score2023 = r.YearScores.TryGetValue(2023, out var s23) ? s23.ToString() : "—";
                r.Score2022 = r.YearScores.TryGetValue(2022, out var s22) ? s22.ToString() : "—";
                r.Score2021 = r.YearScores.TryGetValue(2021, out var s21) ? s21.ToString() : "—";
                r.AvgScore = r.YearScores.Values.DefaultIfEmpty(0).Average();
                r.Trend = CalculateTrend(r.YearScores);
                r.Suggestion = CalculateSuggestion(score, r.AvgScore);

                results.Add(r);
            }

            return results
                .OrderByDescending(r => r.AvgScore)
                .Take(50)
                .ToList();
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"GenerateYearComparisonAsync 失败: {ex.Message}");
            return new List<YearComparisonResult>();
        }
    }

    public async Task<int> GetRecommendationCountAsync()
    {
        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();
        using var cmd = new SqliteCommand(
            "SELECT COUNT(DISTINCT university_code || group_code) FROM (SELECT university_code, group_code FROM heilongjiang_majors UNION ALL SELECT university_code, group_code FROM heilongjiang_majors_bak)", conn);
        var result = await cmd.ExecuteScalarAsync();
        return result != null && result != DBNull.Value ? Convert.ToInt32(result) : 0;
    }

    /// <summary>
    /// 按填报方案生成推荐（黑龙江 2026 规则版）
    /// 进取型 (16:14:15) / 稳妥型 (4:22:19) 等
    /// </summary>
    public async Task<List<RecommendationResult>> GenerateWithPlanAsync(
        int score, int rank, string subject, string province,
        GaokaoVolunteer.Models.FillingPlanType plan,
        GaokaoVolunteer.Models.FillingBatch batch,
        GaokaoVolunteer.Models.RecommendationConfig? config = null)
    {
        if (score <= 0) return new List<RecommendationResult>();
        if (rank < 0) rank = 0;
        if (string.IsNullOrWhiteSpace(subject)) subject = "物理类";
        if (string.IsNullOrWhiteSpace(province)) province = "黑龙江省";

        config ??= GaokaoVolunteer.Models.Heilongjiang2026Config.Create();
        var planCfg = config.GetPlan(plan, batch);
        if (planCfg == null) return new List<RecommendationResult>();

        await EnsureInitializedAsync();
        var subjectType = MapSubjectType(subject);
        var results = new List<RecommendationResult>();

        try
        {
            using var conn = _dbInitializer.CreateConnection();
            await conn.OpenAsync();

            var studentRank = await GetStudentRankAsync(conn, score, rank, province, subjectType);
            var totalRank = await GetTotalRankAsync(conn, province, subjectType);
            var (admissionLines, majors) = await LoadDataAsync(conn, subjectType, province);
            var candidates = await BuildCandidatesAsync(conn, majors, admissionLines, studentRank, province, subjectType);

            if (candidates.Count == 0) return new List<RecommendationResult>();

            var scores = TopsisScoringEngine.CalculateBatchProbabilities(
                candidates.Select(c => c.Factors).ToList());

            // 按位次百分比分类（黑龙江 2026 标准：冲10%-20%/稳±10%/保10%-20%）
            var classified = ClassifyByRankGap(candidates, scores, config.RankGapRules, studentRank);

            // 全局去重：每所学校在整个推荐中最多出现一次（只取最优专业）
            // 同时收集该院校下所有可选专业用于可视化
            var takenUniversities = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var uniAllMajors = new Dictionary<string, List<AvailableMajorInfo>>(StringComparer.OrdinalIgnoreCase);
            foreach (var c in candidates)
            {
                var uni = c.Line.UniversityName;
                if (!uniAllMajors.ContainsKey(uni))
                    uniAllMajors[uni] = new List<AvailableMajorInfo>();
                if (!uniAllMajors[uni].Any(m => m.MajorName == c.Major.MajorName))
                    uniAllMajors[uni].Add(new AvailableMajorInfo
                    {
                        MajorName = c.Major.MajorName,
                        PlanCount = c.Major.PlanCount,
                        Tuition = c.Major.Tuition,
                        SubjectRequirement = c.Major.SubjectRequirement
                    });
            }

            List<RankGapClassified> TakeLevel(string level, int count)
            {
                var sorted = classified
                    .Where(c => c.Level == level && !takenUniversities.Contains(c.Source.Line.UniversityName))
                    .OrderByDescending(c => c.Probability)
                    .ToList();

                var result = new List<RankGapClassified>();
                foreach (var c in sorted)
                {
                    var uni = c.Source.Line.UniversityName;
                    if (!takenUniversities.Add(uni))
                        continue;
                    result.Add(c);
                    if (result.Count >= count) break;
                }
                return result;
            }

            var rushList = TakeLevel("冲", planCfg.RushCount);
            var stableList = TakeLevel("稳", planCfg.StableCount);
            var safeList = TakeLevel("保", planCfg.SafeCount);

            // 垫层：从已分类为 "垫" 的候选中取最接近考生位次的，按全局去重
            var cushionCandidates = classified
                .Where(c => !takenUniversities.Contains(c.Source.Line.UniversityName) && c.Level == "垫")
                .OrderByDescending(c => c.RankGap)
                .ToList();
            var cushionList = new List<RankGapClassified>();
            foreach (var c in cushionCandidates)
            {
                var uni = c.Source.Line.UniversityName;
                if (!takenUniversities.Add(uni))
                    continue;
                cushionList.Add(c);
                if (cushionList.Count >= planCfg.CushionCount) break;
            }
            foreach (var c in cushionList)
            {
                c.Level = "垫";
                c.Probability = CalculateTierProbability("垫", c.RankGap / (double)studentRank, studentRank);
            }

            foreach (var item in rushList.Concat(stableList).Concat(safeList).Concat(cushionList))
            {
                var c = item.Source;
                var r = CreateResult(c, new LayeredRecommendation
                {
                    Level = item.Level,
                    Probability = item.Probability,
                    AdmissionRank = item.AdmissionRank,
                    RankGap = item.RankGap
                }, studentRank);
                r.Remark = $"[{planCfg.Type}/{planCfg.Batch}] {planCfg.Ratio} | 位次差:{item.RankGap:+#;-#;0}";
                if (uniAllMajors.TryGetValue(r.UniversityName, out var uniMajors))
                    r.AvailableMajors = uniMajors;
                results.Add(r);
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"方案推荐失败: {ex.Message}");
        }

        return results;
    }

    /// <summary>
    /// 按位次差规则分类（覆盖 DynamicLayeringEngine 的概率分类）
    /// 使用 BuildCandidatesAsync 中已算好的 Factors.RankGap
    /// </summary>
    private static List<RankGapClassified> ClassifyByRankGap(
        List<CandidateInfo> candidates,
        List<ScoreResult> scores,
        List<GaokaoVolunteer.Models.RankGapRule> rules,
        int studentRank)
    {
        if (candidates == null || candidates.Count == 0 || studentRank <= 0)
            return new List<RankGapClassified>();
        var rushRule = rules.FirstOrDefault(r => r.Level == "冲");
        var stableRule = rules.FirstOrDefault(r => r.Level == "稳");
        var safeRule = rules.FirstOrDefault(r => r.Level == "保");
        var cushionRule = rules.FirstOrDefault(r => r.Level == "垫");
        if (rushRule == null || stableRule == null || safeRule == null)
            return new List<RankGapClassified>();

        var list = new List<RankGapClassified>();
        for (int i = 0; i < candidates.Count; i++)
        {
            var c = candidates[i];
            var gap = c.Factors.RankGap;
            var gapPct = studentRank != 0 ? gap / (double)studentRank : 0;

            string level;
            if (gapPct >= rushRule.PercentMin && gapPct <= rushRule.PercentMax) level = "冲";
            else if (cushionRule != null && gapPct >= cushionRule.PercentMin && gapPct <= cushionRule.PercentMax) level = "垫";
            else if (gapPct >= safeRule.PercentMin && gapPct <= safeRule.PercentMax) level = "保";
            else if (gapPct >= stableRule.PercentMin && gapPct <= stableRule.PercentMax) level = "稳";
            else if (gapPct > rushRule.PercentMax) level = "冲";
            else if (cushionRule != null && gapPct < cushionRule.PercentMin) level = "垫";
            else level = "稳";

            // 录取概率 = 按档位和位次差百分比计算，替代 TOPSIS 相对评分
            var prob = CalculateTierProbability(level, gapPct, studentRank);
            list.Add(new RankGapClassified
            {
                Source = c,
                Level = level,
                Probability = prob,
                AdmissionRank = c.AdmissionRank,
                RankGap = gap
            });
        }
        return list;
    }

    /// <summary>
    /// 按档位和位次差百分比计算录取概率
    /// 冲 30%-50% | 稳 60%-80% | 保 80%-110% | 垫 110%-130%
    /// </summary>
    private static double CalculateTierProbability(string level, double gapPct, int studentRank)
    {
        var absPct = Math.Abs(gapPct);
        return level switch
        {
            // 冲：gapPct 0.10~0.20+, 越大概率越低
            "冲" => Math.Round(0.50 - Math.Min(absPct, 0.30) * 1.0, 2),
            // 稳：gapPct ±0~0.10, 偏离越大概率越低
            "稳" => Math.Round(0.80 - absPct * 2.0, 2),
            // 保：gapPct -0.10~-0.20+, 越负概率越高
            "保" => Math.Round(Math.Min(1.0, 0.80 + (absPct - 0.10) * 2.0), 2),
            // 垫：终极兜底
            "垫" => 0.98,
            _ => 0.50
        };
    }

    private class RankGapClassified
    {
        public CandidateInfo Source { get; set; } = null!;
        public string Level { get; set; } = "";
        public double Probability { get; set; }
        public int AdmissionRank { get; set; }
        public int RankGap { get; set; }
    }

    public async Task<List<int>> GetAvailableAdmissionYearsAsync()
    {
        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();
        using var cmd = new SqliteCommand(
            "SELECT DISTINCT Year FROM AdmissionLines WHERE AdmissionScore > 0 ORDER BY Year DESC", conn);
        
        var years = new List<int>();
        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync()) years.Add(reader.GetInt32(0));
        return years;
    }

    /// <summary>
    /// 精准分析推荐（支持专业类别、城市、风险偏好筛选）
    /// </summary>
    public async Task<(List<RecommendationResult> Rush, List<RecommendationResult> Stable, List<RecommendationResult> Safe)>
        GeneratePrecisionAnalysisAsync(
            int score, int rank, string subject, string province,
            string majorCategory, string cityPreference, string riskPreference)
    {
        if (score <= 0) return (new(), new(), new());

        await EnsureInitializedAsync();
        var subjectType = MapSubjectType(subject);

        var (rush, stable, safe) = GetLayerCounts(riskPreference);

        try
        {
            using var conn = _dbInitializer.CreateConnection();
            await conn.OpenAsync();

            var studentRank = await GetStudentRankAsync(conn, score, rank, province, subjectType);
            var totalRank = await GetTotalRankAsync(conn, province, subjectType);
            var (admissionLines, majors) = await LoadDataAsync(conn, subjectType, province);

            // 专业类别筛选
            if (!string.IsNullOrEmpty(majorCategory) && majorCategory != "不限")
            {
                majors = FilterByMajorCategory(majors, majorCategory);
            }

            // 城市筛选
            if (!string.IsNullOrEmpty(cityPreference) && cityPreference != "不限")
            {
                admissionLines = FilterByCity(admissionLines, cityPreference);
            }

            var candidates = await BuildCandidatesAsync(conn, majors, admissionLines, studentRank, province, subjectType);

            if (candidates.Count == 0) return (new(), new(), new());

            // TOPSIS评分
            var scores = TopsisScoringEngine.CalculateBatchProbabilities(
                candidates.Select(c => c.Factors).ToList());

            var candidateInfos = scores.Select((s, i) => new Algorithms.CandidateInfo(
                i, s.Probability, candidates[i].Line.UniversityName,
                candidates[i].Major.MajorName, (int)candidates[i].Line.AdmissionScore)).ToList();

            var layered = DynamicLayeringEngine.LayerAndSort(candidateInfos, studentRank, rush + stable + safe, "稳健", totalRank);

            var rushResults = layered.Where(l => l.Level == "冲").Take(rush)
                .Select(l => CreateResult(candidates[l.Index], l, studentRank)).ToList();
            var stableResults = layered.Where(l => l.Level == "稳").Take(stable)
                .Select(l => CreateResult(candidates[l.Index], l, studentRank)).ToList();
            var safeResults = layered.Where(l => l.Level == "保").Take(safe)
                .Select(l => CreateResult(candidates[l.Index], l, studentRank)).ToList();

            return (rushResults, stableResults, safeResults);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"精准分析失败: {ex.Message}");
            return (new(), new(), new());
        }
    }

    private static List<MajorData> FilterByMajorCategory(List<MajorData> majors, string category)
    {
        var keywords = category switch
        {
            "计算机类" => new[] { "计算机", "软件", "网络", "人工智能", "数据科学" },
            "电子信息类" => new[] { "电子", "通信", "信息", "微电子", "光电" },
            "机械类" => new[] { "机械", "车辆", "汽车", "智能制造" },
            "土木类" => new[] { "土木", "建筑", "城乡规划", "风景园林" },
            "医学类" => new[] { "医学", "临床", "护理", "药学", "口腔" },
            "经济管理类" => new[] { "经济", "管理", "金融", "会计", "工商管理" },
            "法学类" => new[] { "法学", "法律" },
            "师范类" => new[] { "师范", "教育", "学前教育" },
            "艺术类" => new[] { "艺术", "设计", "音乐", "美术" },
            _ => Array.Empty<string>()
        };

        return majors.Where(m => keywords.Any(kw => m.MajorName.Contains(kw))).ToList();
    }

    private static Dictionary<string, AdmissionLineData> FilterByCity(
        Dictionary<string, AdmissionLineData> lines, string city)
    {
        return lines.Where(kv => kv.Value.UniversityName.Contains(city))
            .ToDictionary(kv => kv.Key, kv => kv.Value);
    }

    private static (int rush, int stable, int safe) GetLayerCounts(string risk) => risk switch
    {
        "激进" => (8, 12, 5),
        "保守" => (4, 10, 11),
        _ => (6, 14, 5)
    };

    #endregion

    /// <summary>
    /// 跨年等位分匹配推荐
    /// 流程：当年分数→位次→对比年等效分→对比年投档线筛选
    /// </summary>
    public async Task<List<RecommendationResult>> GenerateCrossYearRecommendationsAsync(
        int score, int rank, string subject, string province, List<int> comparisonYears)
    {
        if (score <= 0 || comparisonYears == null || comparisonYears.Count == 0)
            return new List<RecommendationResult>();

        await EnsureInitializedAsync();
        var subjectType = MapSubjectType(subject);
        var results = new List<RecommendationResult>();

        try
        {
            using var conn = _dbInitializer.CreateConnection();
            await conn.OpenAsync();

            var studentRank = await GetStudentRankAsync(conn, score, rank, province, subjectType);
            if (studentRank <= 0) studentRank = rank > 0 ? rank : 10000;

            foreach (var year in comparisonYears.OrderByDescending(y => y))
            {
                var eqScore = _engine!.QueryScoreByRank(year, province, subjectType, studentRank);
                if (eqScore <= 0) continue;

                var lines = await LoadAdmissionLinesByYearAsync(conn, year, subjectType, province);
                if (lines.Count == 0) continue;

                var majors = await LoadMajorsAsync(conn, subjectType);
                var scoreRange = 20;

                foreach (var m in majors)
                {
                    var key = $"{m.UniversityCode}|{m.GroupCode}";
                    if (!lines.TryGetValue(key, out var line)) continue;
                    if (line.AdmissionScore < eqScore - scoreRange ||
                        line.AdmissionScore > eqScore + scoreRange)
                        continue;

                    var level = ClassifyByScoreGap(eqScore, line.AdmissionScore);
                    var prob = CalculateCrossYearProbability(level, eqScore, line.AdmissionScore);

                    results.Add(new RecommendationResult
                    {
                        Level = level,
                        UniversityCode = line.UniversityCode,
                        UniversityName = line.UniversityName,
                        MajorName = m.MajorName,
                        MajorCode = m.MajorCode,
                        AdmissionScore = line.AdmissionScore,
                        AdmissionRank = 0,
                        Probability = prob,
                        PlanCount = m.PlanCount,
                        Tuition = m.Tuition,
                        SubjectRequirement = m.SubjectRequirement,
                        SourceYear = year,
                        Remark = $"[{year}年] 等效分:{eqScore} | 投档线:{line.AdmissionScore} | 分差:{line.AdmissionScore - eqScore:+#;-#;0}"
                    });
                }
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"跨年等位分匹配失败: {ex.Message}");
        }

        return results;
    }

    private static string ClassifyByScoreGap(int eqScore, int admissionScore)
    {
        var diff = eqScore - admissionScore;
        if (diff >= 10) return "保";
        if (diff >= -5) return "稳";
        if (diff >= -20) return "冲";
        return "垫";
    }

    private static double CalculateCrossYearProbability(string level, int eqScore, int admissionScore)
    {
        var diff = eqScore - admissionScore;
        return level switch
        {
            "冲" => Math.Round(0.50 - Math.Min(Math.Abs(diff) * 0.02, 0.30), 2),
            "稳" => Math.Round(0.80 - Math.Abs(diff) * 0.03, 2),
            "保" => Math.Round(Math.Min(1.0, 0.85 + Math.Abs(diff) * 0.01), 2),
            "垫" => 0.98,
            _ => 0.50
        };
    }

    #region 私有方法 - 数据加载

    private async Task EnsureInitializedAsync()
    {
        if (_initialized) return;
        await _initLock.WaitAsync();
        try
        {
            if (_initialized) return;
            _engine = new GaokaoRecommendationEngine(_dbInitializer.GetDatabasePath());
            await _engine.InitializeAsync();
            _initialized = true;
        }
        finally { _initLock.Release(); }
    }

    private static async Task<int> GetLatestYearAsync(SqliteConnection conn, string province, string subjectType)
    {
        try
        {
            var pattern = province.Contains("黑龙江") ? "黑龙江%" : province;
            using var cmd = new SqliteCommand(
                "SELECT MAX(Year) FROM ScoreSegments WHERE SubjectType=@S AND Province LIKE @P",
                conn);
            cmd.Parameters.AddWithValue("@S", subjectType);
            cmd.Parameters.AddWithValue("@P", pattern);
            var r = await cmd.ExecuteScalarAsync();
            return r != null && r != DBNull.Value ? Convert.ToInt32(r) : DateTime.Now.Year;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"GetLatestYearAsync 失败: {ex.Message}");
            return DateTime.Now.Year;
        }
    }

    private async Task<int> GetStudentRankAsync(SqliteConnection conn, int score, int rank, string province, string subjectType)
    {
        if (_engine == null) return rank > 0 ? rank : 10000;

        var year = await GetLatestYearAsync(conn, province, subjectType);
        var (calculatedRank, _, _) = _engine.QueryRank(year, province, subjectType, score);
        return calculatedRank > 0 ? calculatedRank : (rank > 0 ? rank : 10000);
    }

    private static async Task<int> GetTotalRankAsync(SqliteConnection conn, string province, string subjectType)
    {
        try
        {
            var pattern = province.Contains("黑龙江") ? "黑龙江%" : province;
            var year = await GetLatestYearAsync(conn, province, subjectType);
            using var cmd = new SqliteCommand(
                "SELECT MAX(CumulativeRank) FROM ScoreSegments WHERE Year=@Y AND SubjectType=@S AND Province LIKE @P",
                conn);
            cmd.Parameters.AddWithValue("@Y", year);
            cmd.Parameters.AddWithValue("@S", subjectType);
            cmd.Parameters.AddWithValue("@P", pattern);
            var result = await cmd.ExecuteScalarAsync();
            return result != null && result != DBNull.Value ? Convert.ToInt32(result) : 0;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"GetTotalRankAsync 失败: {ex.Message}");
            return 0;
        }
    }

    private async Task<(Dictionary<string, AdmissionLineData> Lines, List<MajorData> Majors)> LoadDataAsync(
        SqliteConnection conn, string subjectType, string province)
    {
        var lines = await LoadAdmissionLinesAsync(conn, subjectType, province);
        var majors = await LoadMajorsAsync(conn, subjectType);
        return (lines, majors);
    }

    private async Task<Dictionary<string, AdmissionLineData>> LoadAdmissionLinesAsync(
        SqliteConnection conn, string subjectType, string province)
    {
        var dict = new Dictionary<string, AdmissionLineData>();
        var pattern = province.Contains("黑龙江") ? "黑龙江%" : province;

        using var cmd = new SqliteCommand(@"
            SELECT UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore
            FROM AdmissionLines WHERE Year = (SELECT MAX(Year) FROM AdmissionLines WHERE SubjectType = @Subject) AND SubjectType = @Subject AND Province LIKE @Province", conn);
        cmd.Parameters.AddWithValue("@Subject", subjectType);
        cmd.Parameters.AddWithValue("@Province", pattern);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            var key = $"{reader.GetString(0)}|{reader.GetString(2)}";
            dict.TryAdd(key, new AdmissionLineData
            {
                UniversityCode = reader.GetString(0),
                UniversityName = reader.GetString(1),
                GroupCode = reader.GetString(2),
                GroupName = reader.IsDBNull(3) ? "" : reader.GetString(3),
                AdmissionScore = reader.IsDBNull(4) ? 0 : reader.GetInt32(4)
            });
        }
        return dict;
    }

    private async Task<Dictionary<string, AdmissionLineData>> LoadAdmissionLinesByYearAsync(
        SqliteConnection conn, int year, string subjectType, string province)
    {
        var dict = new Dictionary<string, AdmissionLineData>();
        var pattern = province.Contains("黑龙江") ? "黑龙江%" : province;

        using var cmd = new SqliteCommand(@"
            SELECT UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore
            FROM AdmissionLines WHERE Year = @Year AND SubjectType = @Subject AND Province LIKE @Province AND AdmissionScore > 0", conn);
        cmd.Parameters.AddWithValue("@Year", year);
        cmd.Parameters.AddWithValue("@Subject", subjectType);
        cmd.Parameters.AddWithValue("@Province", pattern);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            var key = $"{reader.GetString(0)}|{reader.GetString(2)}";
            dict.TryAdd(key, new AdmissionLineData
            {
                UniversityCode = reader.GetString(0),
                UniversityName = reader.GetString(1),
                GroupCode = reader.GetString(2),
                GroupName = reader.IsDBNull(3) ? "" : reader.GetString(3),
                AdmissionScore = reader.IsDBNull(4) ? 0 : reader.GetInt32(4)
            });
        }
        return dict;
    }

    private async Task<List<MajorData>> LoadMajorsAsync(SqliteConnection conn, string subjectType)
    {
        var list = new List<MajorData>();
        var pattern = subjectType.Contains("历史") ? "%history%" : "%physics%";

        using var cmd = new SqliteCommand(@"
            SELECT university_code, university_name, group_code, major_code, major_name, plan_count, tuition, subjects
            FROM heilongjiang_majors
            WHERE major_name IS NOT NULL AND major_name != '' AND plan_count != '0' AND source LIKE @Source
            UNION ALL
            SELECT university_code, university_name, group_code, major_code, major_name, plan_count, tuition, subjects
            FROM heilongjiang_majors_bak
            WHERE major_name IS NOT NULL AND major_name != '' AND plan_count != '0' AND source LIKE @Source", conn);
        cmd.Parameters.AddWithValue("@Source", pattern);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            list.Add(new MajorData
            {
                UniversityCode = reader.GetString(0),
                UniversityName = reader.GetString(1),
                GroupCode = reader.IsDBNull(2) ? "" : reader.GetString(2),
                MajorCode = reader.IsDBNull(3) ? "" : reader.GetString(3),
                MajorName = reader.IsDBNull(4) ? "" : reader.GetString(4),
                PlanCount = reader.IsDBNull(5) ? "0" : reader.GetString(5),
                Tuition = reader.IsDBNull(6) ? "" : reader.GetString(6),
                SubjectRequirement = reader.IsDBNull(7) ? "" : reader.GetString(7)
            });
        }
        return list;
    }

    private async Task<List<CandidateInfo>> BuildCandidatesAsync(
        SqliteConnection conn, List<MajorData> majors,
        Dictionary<string, AdmissionLineData> lines, int studentRank,
        string province, string subjectType)
    {
        var candidates = new List<CandidateInfo>();
        int year = await GetLatestYearAsync(conn, province, subjectType);
        var pattern = province.Contains("黑龙江") ? "黑龙江%" : province;

        // 预加载 ScoreSegments，保留排序用于二分查找
        var rankCache = new List<(int Score, int Rank)>();
        using (var loadCmd = new SqliteCommand(
            "SELECT Score, CumulativeRank FROM ScoreSegments WHERE Year=@Y AND SubjectType=@ST AND Province LIKE @P ORDER BY Score DESC", conn))
        {
            loadCmd.Parameters.AddWithValue("@Y", year);
            loadCmd.Parameters.AddWithValue("@ST", subjectType);
            loadCmd.Parameters.AddWithValue("@P", pattern);
            using var reader = await loadCmd.ExecuteReaderAsync();
            while (await reader.ReadAsync())
                rankCache.Add((reader.GetInt32(0), reader.GetInt32(1)));
        }

        // 预加载院校标签用于 GetLevel
        var nameTagCache = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        using (var tagCmd = new SqliteCommand(
            "SELECT UniversityName, CASE WHEN Level985=1 THEN '985' WHEN Level211=1 THEN '211' ELSE '本科' END FROM UniversityTags", conn))
        using (var tagReader = await tagCmd.ExecuteReaderAsync())
        {
            while (await tagReader.ReadAsync())
                nameTagCache[tagReader.GetString(0)] = tagReader.GetString(1);
        }

        foreach (var m in majors)
        {
            var key = $"{m.UniversityCode}|{m.GroupCode}";
            if (!lines.TryGetValue(key, out var line)) continue;

            var historyScores = await GetHistoryScoresAsync(conn, m.UniversityCode, m.GroupCode);
            var trend = EwmaTrendEngine.AnalyzeTrend(historyScores);

            int admissionRank = LookupAdmissionRankCached(rankCache, historyScores);
            if (admissionRank <= 0) admissionRank = studentRank / 2;

            candidates.Add(new CandidateInfo
            {
                Major = m,
                Line = line,
                AdmissionRank = admissionRank,
                Factors = new ScoringFactors
                {
                    OriginalIndex = candidates.Count,
                    RankGap = studentRank - admissionRank,
                    VolatilityRisk = trend.RiskFactor,
                    TrendRisk = trend.IsBigSmallYear ? 0.3 : 0.1,
                    UniversityLevel = nameTagCache.TryGetValue(line.UniversityName, out var lv) ? lv : GetLevel(line.UniversityName)
                }
            });
        }

        return candidates;
    }

    private static int LookupAdmissionRankCached(List<(int Score, int Rank)> rankCache, List<(int Year, int Score)> historyScores)
    {
        var latestScore = historyScores.Count > 0 ? historyScores[^1].Score : 0;
        if (latestScore <= 0 || rankCache.Count == 0) return 0;

        // 二分查找：rankCache 按 Score DESC 排序，找第一个 Score <= latestScore
        int lo = 0, hi = rankCache.Count - 1;
        while (lo < hi)
        {
            var mid = (lo + hi) / 2;
            if (rankCache[mid].Score <= latestScore)
                hi = mid;
            else
                lo = mid + 1;
        }
        return rankCache[lo].Score <= latestScore ? rankCache[lo].Rank : rankCache[^1].Rank;
    }

    private async Task<List<(int Year, int Score)>> GetHistoryScoresAsync(SqliteConnection conn, string code, string group)
    {
        var key = $"{code}|{group}";
        if (_historyCache.TryGetValue(key, out var cached)) return new List<(int, int)>(cached);

        var list = new List<(int, int)>();
        using var cmd = new SqliteCommand(
            "SELECT Year, AdmissionScore FROM AdmissionLines WHERE UniversityCode = @Code AND GroupCode = @Group ORDER BY Year", conn);
        cmd.Parameters.AddWithValue("@Code", code);
        cmd.Parameters.AddWithValue("@Group", group);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            var year = reader.GetInt32(0);
            var score = reader.IsDBNull(1) ? 0 : reader.GetInt32(1);
            list.Add((year, score));
        }

        _historyCache[key] = list;
        return new List<(int, int)>(list);
    }

    private async Task<int> GetControlLineAsync(SqliteConnection conn, int year, string subjectType, string province)
    {
        using var cmd = new SqliteCommand(
            "SELECT ControlScore FROM ProvinceControlLines WHERE Year = @Y AND SubjectType = @S AND BatchType = '本科批'", conn);
        cmd.Parameters.AddWithValue("@Y", year);
        cmd.Parameters.AddWithValue("@S", subjectType);
        
        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : 0;
    }

    #endregion

    #region 私有方法 - 辅助函数

    private static string MapSubjectType(string subject) => 
        subject.Contains("历史") ? "历史类" : "物理类";

    private static string ClassifyByLineDiff(int gap) => gap switch
    {
        < -10 => "冲",
        <= 5 => "稳",
        _ => "保"
    };

    private static string GetLevel(string name) => name switch
    {
        _ when name.Contains("清华") || name.Contains("北大") => "985",
        _ when name.Contains("复旦") || name.Contains("交大") || name.Contains("浙大") => "985",
        _ when name.Contains("哈工大") || name.Contains("南大") => "985",
        _ when name.Contains("211") || name.Contains("双一流") => "211",
        _ => "本科"
    };

    private static string CalculateTrend(Dictionary<int, int> scores)
    {
        if (scores.Count < 2) return "—";
        var sorted = scores.OrderBy(x => x.Key).Select(x => x.Value).ToList();
        var diff = sorted.Last() - sorted.First();
        return diff > 10 ? "上升" : diff < -10 ? "下降" : "稳定";
    }

    private static string CalculateSuggestion(int score, double avgScore)
    {
        var diff = score - avgScore;
        return diff switch
        {
            < -20 => "风险",
            < 0 => "冲",
            < 30 => "稳",
            _ => "保"
        };
    }

    private static RecommendationResult CreateResult(CandidateInfo c, LayeredRecommendation item, int studentRank)
    {
        return new RecommendationResult
        {
            Level = item.Level,
            UniversityCode = c.Line.UniversityCode,
            UniversityName = c.Line.UniversityName,
            MajorName = c.Major.MajorName,
            AdmissionScore = c.Line.AdmissionScore,
            AdmissionRank = item.AdmissionRank,
            Probability = item.Probability,
            PlanCount = c.Major.PlanCount,
            Tuition = c.Major.Tuition,
            SubjectRequirement = c.Major.SubjectRequirement,
            Remark = $"位次差:{item.RankGap}"
        };
    }

    #endregion

    #region IDisposable

    public void Dispose()
    {
        if (!_disposed)
        {
            _engine?.Dispose();
            _initLock.Dispose();
            _disposed = true;
        }
    }

    #endregion

    #region 内部类

    private class CandidateInfo
    {
        public MajorData Major { get; set; } = null!;
        public AdmissionLineData Line { get; set; } = null!;
        public ScoringFactors Factors { get; set; } = null!;
        public int AdmissionRank { get; set; }
    }

    #endregion
}
