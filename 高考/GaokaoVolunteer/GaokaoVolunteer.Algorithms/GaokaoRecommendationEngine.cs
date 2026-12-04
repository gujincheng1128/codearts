namespace GaokaoVolunteer.Algorithms;

/// <summary>
/// 高考志愿推荐算法引擎 - 统一入口
/// 
/// 黄金算法组合（行业顶配 + 本地桌面最优）：
/// 1. 数据预处理：3σ异常截断 + 位次密度加权插值
/// 2. 位次映射：刚性位次模型 + 年度招生规模偏移修正
/// 3. 历史趋势分析：EWMA指数加权移动平均（识别大小年）
/// 4. 录取概率打分：加权TOPSIS多属性决策
/// 5. 冲稳保分层：自适应概率区间动态划分（非固定比例）
/// 6. 数据库检索：二分查找 + B+树索引 + 内存缓存
/// 7. 安全约束：本省平行志愿硬规则前置过滤（防滑档退档）
/// </summary>
public class GaokaoRecommendationEngine : IDisposable
{
    private readonly DatabaseOptimizationEngine _dbEngine;
    private bool _disposed = false;

    public GaokaoRecommendationEngine(string dbPath)
    {
        _dbEngine = new DatabaseOptimizationEngine(dbPath);
    }

    public GaokaoRecommendationEngine(DatabaseOptimizationEngine dbEngine)
    {
        _dbEngine = dbEngine ?? throw new ArgumentNullException(nameof(dbEngine));
    }

    /// <summary>
    /// 初始化引擎（预加载缓存）
    /// </summary>
    public async Task InitializeAsync()
    {
        await _dbEngine.PreloadCacheAsync();
    }

    /// <summary>
    /// 完整推荐流程
    /// </summary>
    /// <param name="student">考生信息</param>
    /// <param name="rules">省份规则</param>
    /// <param name="maxResults">最大返回结果数</param>
    /// <returns>推荐结果</returns>
    public async Task<RecommendationOutput> GenerateRecommendationsAsync(
        StudentInfo student,
        ProvinceRules rules,
        int maxResults = 40)
    {
        var output = new RecommendationOutput();

        try
        {
            // 1. 位次换算（如果只有分数）
            if (student.Rank <= 0 && student.Score > 0)
            {
                var targetYear = student.TargetYear > 0 ? student.TargetYear : 2024;
                var (rank, sameScoreCount) = _dbEngine.QueryRankByScore(
                    targetYear, "黑龙江", student.SelectedSubjects.Contains("历史") ? "历史类" : "物理类",
                    student.Score);

                student.Rank = rank;
                output.SameScoreCount = sameScoreCount;
                output.DensityWeight = RankConversionEngine.CalculateDensityWeight(sameScoreCount);
            }

            // 2. 获取候选院校
            var densityWeight = output.DensityWeight;
            var candidates = await GetCandidateUniversitiesAsync(student, densityWeight);

            // 3. 计算评分因子
            var scoringFactors = CalculateScoringFactors(candidates, student);

            // 4. TOPSIS 批量评分
            var scores = TopsisScoringEngine.CalculateBatchProbabilities(scoringFactors);

            // 5. 动态分层
            var candidateInfos = scores.Select((s, i) => new CandidateInfo(
                i,
                s.Probability,
                candidates[i].UniversityName,
                candidates[i].MajorName,
                candidates[i].AdmissionRank
            )).ToList();

            var layered = DynamicLayeringEngine.LayerAndSort(
                candidateInfos,
                student.Rank,
                maxResults);

            // 6. 风险检查
            foreach (var item in layered)
            {
                var volunteer = candidates[item.Index];
                var riskCheck = RiskAvoidanceEngine.ValidateVolunteer(volunteer, student, rules);

                item.RiskWarnings = riskCheck.Warnings;
                item.IsValid = riskCheck.IsValid;
                item.RiskScore = riskCheck.RiskScore;
            }

            // 7. 过滤无效志愿
            var validRecommendations = layered.Where(r => r.IsValid).ToList();

            // 8. 计算滑档概率
            output.SlipRisk = RiskAvoidanceEngine.CalculateSlipRisk(
                validRecommendations.Select(r => r.Probability).ToList());

            // 9. 梯度检查
            output.GradientWarnings = RiskAvoidanceEngine.CheckGradient(
                validRecommendations.Select(r => new VolunteerInfo
                {
                    UniversityName = r.UniversityName,
                    MajorName = r.MajorName,
                    AdmissionRank = r.AdmissionRank
                }).ToList());

            // 10. 组装输出
            output.Recommendations = validRecommendations;
            output.TotalCandidates = candidates.Count;
            output.ValidCount = validRecommendations.Count;

            // 统计
            output.RushCount = validRecommendations.Count(r => r.Level == "冲");
            output.StableCount = validRecommendations.Count(r => r.Level == "稳");
            output.SafeCount = validRecommendations.Count(r => r.Level == "保");
            output.CushionCount = validRecommendations.Count(r => r.Level == "垫");

            output.IsSuccess = true;
        }
        catch (Exception ex)
        {
            output.IsSuccess = false;
            output.ErrorMessage = ex.Message;
        }

        return output;
    }

    /// <summary>
    /// 获取候选院校列表
    /// </summary>
    private Task<List<VolunteerInfo>> GetCandidateUniversitiesAsync(StudentInfo student, double densityWeight)
    {
        var candidates = new List<VolunteerInfo>();
        var universities = _dbEngine.GetAllUniversities();

        var subjectFilter = student.SelectedSubjects.Contains("历史") ? "history" : "physics";
        var filtered = universities.Where(u => u.Source.Contains(subjectFilter));

        foreach (var uni in filtered)
        {
            var ranks = _dbEngine.GetAdmissionRanks(uni.UniversityCode, uni.GroupCode);
            if (ranks.Count == 0) continue;

            var trend = EwmaTrendEngine.AnalyzeTrend(
                ranks.Select(r => (r.Year, r.Rank)).ToList());

            candidates.Add(new VolunteerInfo
            {
                UniversityName = uni.UniversityName,
                MajorName = uni.GroupName,
                AdmissionRank = (int)trend.EwmaValue,
                SubjectRequirement = uni.Subjects,
                IsBigSmallYear = trend.IsBigSmallYear,
                DensityWeight = densityWeight
            });
        }

        return Task.FromResult(candidates);
    }

    /// <summary>
    /// 根据院校名称推导层次（985/211/本科）
    /// </summary>
    private static string InferUniversityLevel(string universityName)
    {
        if (string.IsNullOrEmpty(universityName)) return "本科";
        if (universityName.Contains("清华") || universityName.Contains("北大") ||
            universityName.Contains("复旦") || universityName.Contains("交大") ||
            universityName.Contains("浙大") || universityName.Contains("哈工大") ||
            universityName.Contains("南大") || universityName.Contains("中科大") ||
            universityName.Contains("人大") || universityName.Contains("同济"))
            return "985";
        if (universityName.Contains("211") || universityName.Contains("双一流") ||
            universityName.Contains("央财") || universityName.Contains("对外经贸") ||
            universityName.Contains("上财") || universityName.Contains("北航") ||
            universityName.Contains("北理工") || universityName.Contains("西交") ||
            universityName.Contains("华科") || universityName.Contains("武大"))
            return "211";
        return "本科";
    }

    /// <summary>
    /// 计算评分因子
    /// </summary>
    private List<ScoringFactors> CalculateScoringFactors(
        List<VolunteerInfo> candidates,
        StudentInfo student)
    {
        var factors = new List<ScoringFactors>();

        for (int i = 0; i < candidates.Count; i++)
        {
            var c = candidates[i];

            factors.Add(new ScoringFactors
            {
                OriginalIndex = i,
                RankGap = student.Rank - c.AdmissionRank,
                VolatilityRisk = c.IsBigSmallYear ? 0.3 : 0.1,
                PlanChangeRate = c.PlanChangeRate,
                DensityWeight = c.DensityWeight,
                TrendRisk = c.IsBigSmallYear ? 0.2 : 0.1,
                UniversityLevel = InferUniversityLevel(c.UniversityName)
            });
        }

        return factors;
    }

    /// <summary>
    /// 单次位次查询
    /// </summary>
    public (int Rank, int SameScoreCount, double DensityWeight) QueryRank(
        int year, string province, string subjectType, int score)
    {
        var (rank, sameScoreCount) = _dbEngine.QueryRankByScore(year, province, subjectType, score);
        return (rank, sameScoreCount, RankConversionEngine.CalculateDensityWeight(sameScoreCount));
    }

    /// <summary>
    /// 位次→分数逆查
    /// </summary>
    public int QueryScoreByRank(int year, string province, string subjectType, int rank)
    {
        return _dbEngine.QueryScoreByRank(year, province, subjectType, rank);
    }

    /// <summary>
    /// 获取缓存统计
    /// </summary>
    public (int ScoreSegments, int Universities, int AdmissionRanks) GetCacheStats()
    {
        return _dbEngine.GetCacheStats();
    }

    public void Dispose()
    {
        if (!_disposed)
        {
            _dbEngine?.Dispose();
            _disposed = true;
        }
    }
}

/// <summary>
/// 推荐输出结果
/// </summary>
public class RecommendationOutput
{
    public bool IsSuccess { get; set; }
    public string? ErrorMessage { get; set; }

    public List<LayeredRecommendation> Recommendations { get; set; } = new();
    
    public int TotalCandidates { get; set; }
    public int ValidCount { get; set; }
    
    public int RushCount { get; set; }
    public int StableCount { get; set; }
    public int SafeCount { get; set; }
    public int CushionCount { get; set; }

    public int SameScoreCount { get; set; }
    public double DensityWeight { get; set; }
    public double SlipRisk { get; set; }

    public List<string> GradientWarnings { get; set; } = new();
}
