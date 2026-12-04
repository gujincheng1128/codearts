using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Microsoft.Data.Sqlite;
using System.Collections.ObjectModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Linq;
using GaokaoVolunteer.Models;
using GaokaoVolunteer.Services;

namespace GaokaoVolunteer.WPF.ViewModels;

public partial class RecommendationViewModel : ObservableObject
{
    private readonly IRecommendationService _recommendationService;
    private readonly DatabaseInitializer _databaseInitializer;
    private readonly RiskCheckService _riskCheckService;
    private readonly VolunteerSchemeService _schemeService;

    #region 常量

    private static readonly Dictionary<string, string[]> MajorCategoryKeywords = new()
    {
        ["计算机类"] = new[] { "计算机", "软件", "网络" },
        ["电子信息类"] = new[] { "电子", "通信", "信息" },
        ["机械类"] = new[] { "机械", "车辆" },
        ["土木类"] = new[] { "土木", "建筑" },
        ["医学类"] = new[] { "医学", "临床", "护理" },
        ["经济管理类"] = new[] { "经济", "管理", "金融" },
        ["法学类"] = new[] { "法学", "法律" },
        ["师范类"] = new[] { "师范", "教育" },
        ["艺术类"] = new[] { "艺术", "设计" }
    };

    #endregion

    #region 属性

    [ObservableProperty] private int _score;
    [ObservableProperty] private int _rank;
    [ObservableProperty] private string _selectedSubject = "物理类";
    [ObservableProperty] private string _selectedProvince = "黑龙江省";
    [ObservableProperty] private bool _isGenerating;

    [ObservableProperty] private ObservableCollection<RecommendationResult> _recommendations = new();
    [ObservableProperty] private ObservableCollection<RecommendationResult> _rushUniversities = new();
    [ObservableProperty] private ObservableCollection<RecommendationResult> _stableUniversities = new();
    [ObservableProperty] private ObservableCollection<RecommendationResult> _safeUniversities = new();
    [ObservableProperty] private ObservableCollection<RecommendationResult> _cushionUniversities = new();
    [ObservableProperty] private ObservableCollection<string> _subjects = new() { "物理类", "历史类" };
    [ObservableProperty] private ObservableCollection<string> _provinces = new() { "黑龙江省", "湖南省", "浙江省", "山东省" };

    [ObservableProperty] private int _rushCount;
    [ObservableProperty] private int _stableCount;
    [ObservableProperty] private int _safeCount;
    [ObservableProperty] private int _cushionCount;
    [ObservableProperty] private int _totalCount;

    // 多年对比
    [ObservableProperty] private string _selectedComparisonMode = "近3年对比";
    [ObservableProperty] private ObservableCollection<string> _comparisonModes = new() { "单年推荐", "近3年对比", "近5年对比", "自选年份" };
    [ObservableProperty] private ObservableCollection<int> _availableYears = new();
    [ObservableProperty] private int _selectedComparisonYear;
    [ObservableProperty] private string _comparisonHint = "选择对比模式，查看院校多年录取趋势";
    [ObservableProperty] private ObservableCollection<YearComparisonResult> _comparisonResults = new();
    [ObservableProperty] private string _comparisonSummary = "";

    // 跨年等位分匹配
    [ObservableProperty] private ObservableCollection<RecommendationResult> _crossYearResults = new();
    [ObservableProperty] private string _crossYearSummary = "";
    [ObservableProperty] private bool _isCrossYearEnabled;
    [ObservableProperty] private ObservableCollection<int> _selectedCrossYears = new() { 2025, 2024, 2023 };

    private Visibility _customYearVisibility = Visibility.Collapsed;
    public Visibility CustomYearVisibility
    {
        get => _customYearVisibility;
        set => SetProperty(ref _customYearVisibility, value);
    }

    // 精准分析
    [ObservableProperty] private string _selectedRiskPreference = "稳健";
    [ObservableProperty] private ObservableCollection<string> _riskPreferences = new() { "激进", "稳健", "保守" };
    [ObservableProperty] private string _selectedMajorCategory = "不限";
    [ObservableProperty] private ObservableCollection<string> _majorCategories = new() { "不限", "计算机类", "电子信息类", "机械类", "土木类", "医学类", "经济管理类", "法学类", "师范类", "艺术类" };
    [ObservableProperty] private string _selectedCityPreference = "不限";
    [ObservableProperty] private ObservableCollection<string> _cityPreferences = new() { "不限", "北京", "上海", "广州", "深圳", "杭州", "南京", "武汉", "成都", "西安", "哈尔滨", "沈阳" };
    [ObservableProperty] private string _precisionAnalysisResult = "";
    [ObservableProperty] private string _riskCheckResult = "";
    
    [ObservableProperty] private string _searchText = "";

    // 全量数据备份（用于筛选）
    private List<RecommendationResult> _allRushUniversities = new();
    private List<RecommendationResult> _allStableUniversities = new();
    private List<RecommendationResult> _allSafeUniversities = new();
    private List<RecommendationResult> _allCushionUniversities = new();

    [ObservableProperty] private string _selectedSchemeType = "稳妥型";
    [ObservableProperty] private ObservableCollection<string> _schemeTypes = new() { "稳妥型", "冲刺型", "按专业选学校" };
    [ObservableProperty] private string _schemeDescription = "适配80%普通考生、分数/位次中游、求稳优先\n分配：冲8 + 稳22 + 保20 + 垫5 = 55个志愿";

    // 黑龙江 2026 填报方案
    [ObservableProperty] private GaokaoVolunteer.Models.FillingPlanType _selectedFillingPlan = GaokaoVolunteer.Models.FillingPlanType.冲刺型;
    [ObservableProperty] private ObservableCollection<GaokaoVolunteer.Models.FillingPlanType> _fillingPlans = new() { GaokaoVolunteer.Models.FillingPlanType.冲刺型, GaokaoVolunteer.Models.FillingPlanType.稳妥型, GaokaoVolunteer.Models.FillingPlanType.按专业选学校 };
    [ObservableProperty] private GaokaoVolunteer.Models.FillingBatch _selectedFillingBatch = GaokaoVolunteer.Models.FillingBatch.本科批;
    [ObservableProperty] private ObservableCollection<GaokaoVolunteer.Models.FillingBatch> _fillingBatches = new() { GaokaoVolunteer.Models.FillingBatch.本科批, GaokaoVolunteer.Models.FillingBatch.专科批 };
    [ObservableProperty] private string _planConfigHint = "";

    #endregion

    public RecommendationViewModel(
        IRecommendationService recommendationService,
        DatabaseInitializer databaseInitializer,
        RiskCheckService riskCheckService,
        VolunteerSchemeService schemeService)
    {
        _recommendationService = recommendationService ?? throw new ArgumentNullException(nameof(recommendationService));
        _databaseInitializer = databaseInitializer ?? throw new ArgumentNullException(nameof(databaseInitializer));
        _riskCheckService = riskCheckService ?? throw new ArgumentNullException(nameof(riskCheckService));
        _schemeService = schemeService ?? throw new ArgumentNullException(nameof(schemeService));
        UpdatePlanConfigHint();
        _ = InitializeAsync();
    }

    private async Task InitializeAsync()
    {
        try { await LoadAvailableYearsAsync(); }
        catch (Exception ex) { System.Diagnostics.Trace.TraceError($"RecommendationVM初始化失败: {ex.Message}"); }
    }

    partial void OnSelectedFillingPlanChanged(GaokaoVolunteer.Models.FillingPlanType value) => UpdatePlanConfigHint();
    partial void OnSelectedFillingBatchChanged(GaokaoVolunteer.Models.FillingBatch value) => UpdatePlanConfigHint();
    
    /// <summary>
    /// 方案类型切换时更新描述
    /// </summary>
    partial void OnSelectedSchemeTypeChanged(string value)
    {
        UpdateSchemeDescription();
    }

    partial void OnSearchTextChanged(string value)
    {
        ApplyFilter();
    }

    /// <summary>根据搜索文本筛选显示列表</summary>
    private void ApplyFilter()
    {
        var filter = SearchText?.Trim() ?? "";

        void FillDisplay(ObservableCollection<RecommendationResult> display, List<RecommendationResult> source)
        {
            display.Clear();
            if (string.IsNullOrEmpty(filter))
            {
                foreach (var item in source) display.Add(item);
            }
            else
            {
                foreach (var item in source)
                    if (item.UniversityName.Contains(filter, StringComparison.OrdinalIgnoreCase) ||
                        item.MajorName.Contains(filter, StringComparison.OrdinalIgnoreCase))
                        display.Add(item);
            }
        }

        FillDisplay(RushUniversities, _allRushUniversities);
        FillDisplay(StableUniversities, _allStableUniversities);
        FillDisplay(SafeUniversities, _allSafeUniversities);
        FillDisplay(CushionUniversities, _allCushionUniversities);
        UpdateCounts();
    }
    
    /// <summary>
    /// 更新方案描述
    /// </summary>
    private void UpdateSchemeDescription()
    {
        SchemeDescription = SelectedSchemeType switch
        {
            "稳妥型" => "适配80%普通考生、分数/位次中游、求稳优先\n分配：冲8 + 稳22 + 保20 + 垫5 = 55个志愿",
            "冲刺型" => "适配高分考生、位次靠前、想冲优质院校\n分配：冲12 + 稳28 + 保10 + 垫5 = 55个志愿",
            "按专业选学校" => "按专业意向选学校，位次范围更宽\n分配：冲8 + 稳20 + 保12 + 垫5 = 45个志愿",
            _ => "请选择方案类型"
        };
    }

    private void UpdatePlanConfigHint()
    {
        var cfg = GaokaoVolunteer.Models.Heilongjiang2026Config.Create();
        var plan = cfg.GetPlan(SelectedFillingPlan, SelectedFillingBatch);
        PlanConfigHint = plan == null
            ? "未找到匹配的方案配置"
            : $"【{plan.Type}·{plan.Batch}】{plan.Ratio} ({plan.RushCount}冲 + {plan.StableCount}稳 + {plan.SafeCount}保 = {plan.TotalSlots})\n{plan.Description}\n适合：{plan.SuitableFor}";
    }

    #region 普通推荐

    [RelayCommand]
    private async Task GenerateRecommendations()
    {
        if (SelectedSchemeType != "按专业选学校" && Score <= 0)
        {
            MessageBox.Show("请输入有效的高考分数！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }
        if (Rank < 0) Rank = 0;

        IsGenerating = true;
        Recommendations.Clear();
        _allRushUniversities.Clear();
        _allStableUniversities.Clear();
        _allSafeUniversities.Clear();
        _allCushionUniversities.Clear();
        RushUniversities.Clear();
        StableUniversities.Clear();
        SafeUniversities.Clear();
        CushionUniversities.Clear();

        try
        {
            List<RecommendationResult> results;
            if (SelectedSchemeType == "按专业选学校")
            {
                // 使用 Excel 预设 45 志愿模板
                var studentRank = Rank > 0 ? Rank : 10000;
                if (_recommendationService is RecommendationServiceV2 v2)
                    results = await v2.GetPresetTemplateAsync(studentRank);
                else
                    results = new List<RecommendationResult>();
            }
            else if (_recommendationService is RecommendationServiceV2 v2Service)
            {
                // 使用新标准：位次百分比判定 + 双方案模式
                results = await v2Service.GenerateRecommendationsByStandardAsync(
                    Score, Rank, SelectedSubject, SelectedProvince, SelectedSchemeType);
            }
            else
            {
                results = await _recommendationService.GenerateRecommendationsAsync(Score, Rank, SelectedSubject, SelectedProvince);
            }

            if (results.Count == 0)
            {
                MessageBox.Show($"未找到匹配的推荐数据。\n\n请检查数据库中是否有 {SelectedProvince} 的投档线数据", "提示", MessageBoxButton.OK, MessageBoxImage.Information);
                return;
            }

            foreach (var result in results)
            {
                Recommendations.Add(result);
                switch (result.Level)
                {
                    case "冲一冲": _allRushUniversities.Add(result); break;
                    case "稳一稳": _allStableUniversities.Add(result); break;
                    case "保一保": _allSafeUniversities.Add(result); break;
                    case "垫一垫": _allCushionUniversities.Add(result); break;
                    default: 
                        if (result.Level.Contains("冲")) _allRushUniversities.Add(result);
                        else if (result.Level.Contains("稳")) _allStableUniversities.Add(result);
                        else if (result.Level.Contains("保")) _allSafeUniversities.Add(result);
                        else if (result.Level.Contains("垫")) _allCushionUniversities.Add(result);
                        else _allSafeUniversities.Add(result);
                        break;
                }
            }

            ApplyFilter();

            MessageBox.Show($"生成完成！\n方案：{SelectedSchemeType}\n\n冲一冲：{RushUniversities.Count} 个\n稳一稳：{StableUniversities.Count} 个\n保一保：{SafeUniversities.Count} 个\n垫一垫：{CushionUniversities.Count} 个\n\n总计：{results.Count} 个志愿", "推荐结果", MessageBoxButton.OK, MessageBoxImage.Information);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"GenerateRecommendations 失败: {ex.Message}");
            MessageBox.Show($"生成推荐失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
        finally
        {
            IsGenerating = false;
        }
    }

    #endregion

    #region 精准分析

    [RelayCommand]
    private async Task GeneratePrecisionAnalysis()
    {
        if (!ValidateScore()) return;

        IsGenerating = true;
        ClearRecommendations();

        try
        {
            // 使用 V2 引擎的精准分析方法
            if (_recommendationService is RecommendationServiceV2 v2Service)
            {
                var (rush, stable, safe) = await v2Service.GeneratePrecisionAnalysisAsync(
                    Score, Rank, SelectedSubject, SelectedProvince,
                    SelectedMajorCategory, SelectedCityPreference, SelectedRiskPreference);

                foreach (var r in rush) { Recommendations.Add(r); _allRushUniversities.Add(r); }
                foreach (var r in stable) { Recommendations.Add(r); _allStableUniversities.Add(r); }
                foreach (var r in safe) { Recommendations.Add(r); _allSafeUniversities.Add(r); }
                ApplyFilter();

                MessageBox.Show(
                    $"精准分析完成！\n\n冲一冲：{RushUniversities.Count} 个\n稳一稳：{StableUniversities.Count} 个\n保一保：{SafeUniversities.Count} 个\n\n筛选：{SelectedMajorCategory} / {SelectedCityPreference} / {SelectedRiskPreference}",
                    "精准分析", MessageBoxButton.OK, MessageBoxImage.Information);
            }
            else
            {
                // 兜底：使用原有逻辑
                await GeneratePrecisionAnalysisLegacyAsync();
            }
        }
        catch (Exception ex)
        {
            MessageBox.Show($"精准分析失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
        finally
        {
            IsGenerating = false;
        }
    }

    private async Task GeneratePrecisionAnalysisLegacyAsync()
    {
        using var connection = _databaseInitializer.CreateConnection();
        await connection.OpenAsync();

        var subjectType = GetSubjectType();
        var controlLine = await GetControlLineAsync(connection, 2024, subjectType);
        var studentLineDiff = Score - controlLine;

        var admissionLines = await LoadAdmissionLinesAsync(connection, subjectType);
        var majors = await LoadMajorsAsync(connection, subjectType, SelectedMajorCategory, SelectedCityPreference);

        var candidates = await BuildCandidatesAsync(connection, majors, admissionLines, studentLineDiff, controlLine);
        var (rush, stable, safe) = PartitionCandidates(candidates);

        PopulateResults(rush, stable, safe);

        MessageBox.Show(
            $"精准分析完成！\n\n冲一冲：{RushUniversities.Count} 个\n稳一稳：{StableUniversities.Count} 个\n保一保：{SafeUniversities.Count} 个\n\n筛选：{SelectedMajorCategory} / {SelectedCityPreference} / {SelectedRiskPreference}",
            "精准分析", MessageBoxButton.OK, MessageBoxImage.Information);
    }

    private bool ValidateScore()
    {
        if (Score <= 0)
        {
            MessageBox.Show("请输入有效的高考分数！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return false;
        }
        return true;
    }

    private void ClearRecommendations()
    {
        Recommendations.Clear();
        _allRushUniversities.Clear();
        _allStableUniversities.Clear();
        _allSafeUniversities.Clear();
        _allCushionUniversities.Clear();
        RushUniversities.Clear();
        StableUniversities.Clear();
        SafeUniversities.Clear();
        CushionUniversities.Clear();
        UpdateCounts();
    }

    private void UpdateCounts()
    {
        RushCount = RushUniversities.Count;
        StableCount = StableUniversities.Count;
        SafeCount = SafeUniversities.Count;
        CushionCount = CushionUniversities.Count;
        TotalCount = Recommendations.Count;
    }

    private string GetSubjectType() => SelectedSubject.Contains("历史") ? "历史类" : "物理类";

    private async Task<List<CandidateInfo>> BuildCandidatesAsync(
        SqliteConnection connection,
        List<(string UniversityCode, string GroupCode, string MajorName, string PlanCount, string Tuition, string SubjectRequirement)> majors,
        Dictionary<string, (string Name, int Score)> admissionLines,
        int studentLineDiff,
        int controlLine)
    {
        var candidates = new List<CandidateInfo>();

        // 预加载所有院校标签，避免 N+1 查询
        var tagCache = new Dictionary<string, UniversityTag>();
        using (var tagCmd = new SqliteCommand("SELECT UniversityCode, Level985, Level211, DoubleFirstClass FROM UniversityTags", connection))
        using (var tagReader = await tagCmd.ExecuteReaderAsync())
        {
            while (await tagReader.ReadAsync())
            {
                var code = tagReader.GetString(0);
                tagCache[code] = new UniversityTag
                {
                    Level985 = !tagReader.IsDBNull(1) && tagReader.GetInt32(1) == 1,
                    Level211 = !tagReader.IsDBNull(2) && tagReader.GetInt32(2) == 1,
                    DoubleFirstClass = !tagReader.IsDBNull(3) && tagReader.GetInt32(3) == 1
                };
            }
        }

        foreach (var m in majors)
        {
            var key = $"{m.UniversityCode}|{m.GroupCode}";
            if (!admissionLines.TryGetValue(key, out var line)) continue;

            tagCache.TryGetValue(m.UniversityCode, out var tag);
            var (totalScore, level, prob) = CalculateScore(studentLineDiff, line.Score, controlLine, tag);

            candidates.Add(new CandidateInfo
            {
                Code = m.UniversityCode,
                Name = line.Name,
                Major = m.MajorName,
                AdmissionScore = line.Score,
                PlanCount = m.PlanCount,
                Tuition = m.Tuition,
                SubjectRequirement = m.SubjectRequirement,
                TotalScore = totalScore,
                Level = level,
                Probability = prob
            });
        }

        return candidates.OrderByDescending(c => c.TotalScore).ToList();
    }

    private (List<CandidateInfo> Rush, List<CandidateInfo> Stable, List<CandidateInfo> Safe)
        PartitionCandidates(List<CandidateInfo> sorted)
    {
        var (rushC, stableC, safeC) = GetLayerCounts(SelectedRiskPreference);

        return (
            sorted.Take(rushC).Select(SetLevel("冲")).ToList(),
            sorted.Skip(rushC).Take(stableC).Select(SetLevel("稳")).ToList(),
            sorted.Skip(rushC + stableC).Take(safeC).Select(SetLevel("保")).ToList()
        );
    }

    private static Func<CandidateInfo, CandidateInfo> SetLevel(string level) => c =>
    {
        c.Level = level;
        return c;
    };

    private void PopulateResults(List<CandidateInfo> rush, List<CandidateInfo> stable, List<CandidateInfo> safe)
    {
        foreach (var c in rush) { var r = ToResult(c); Recommendations.Add(r); _allRushUniversities.Add(r); }
        foreach (var c in stable) { var r = ToResult(c); Recommendations.Add(r); _allStableUniversities.Add(r); }
        foreach (var c in safe) { var r = ToResult(c); Recommendations.Add(r); _allSafeUniversities.Add(r); }
        ApplyFilter();
    }

    private static RecommendationResult ToResult(CandidateInfo c) => new()
    {
        Level = c.Level,
        UniversityCode = c.Code,
        UniversityName = c.Name,
        MajorName = c.Major,
        AdmissionScore = c.AdmissionScore,
        Probability = c.Probability,
        PlanCount = c.PlanCount,
        Tuition = c.Tuition,
        SubjectRequirement = c.SubjectRequirement
    };

    private static (double total, string level, double prob) CalculateScore(
        int studentDiff, int admScore, int controlLine, UniversityTag? tag)
    {
        var uniDiff = admScore - controlLine;
        var diff = studentDiff - uniDiff;

        var (prob, probScore) = diff switch
        {
            < -15 => (0.25, 20.0),
            < -5 => (0.4, 40.0),
            <= 10 => (0.65, 70.0),
            <= 30 => (0.85, 90.0),
            _ => (0.95, 100.0)
        };

        var tierScore = tag?.Level985 == true ? 100 : tag?.Level211 == true ? 80 : 60;
        var total = probScore * 0.5 + tierScore * 0.3 + 60 * 0.2;
        var level = prob < 0.5 ? "冲" : prob < 0.8 ? "稳" : "保";

        return (total, level, prob);
    }

    private static (int rush, int stable, int safe) GetLayerCounts(string risk) => risk switch
    {
        "激进" => (8, 12, 5),
        "保守" => (4, 10, 11),
        _ => (6, 14, 5)
    };

    #endregion

    #region 跨年等位分匹配

    [RelayCommand]
    private async Task GenerateCrossYearMatching()
    {
        if (Score <= 0) { MessageBox.Show("请输入有效的高考分数！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning); return; }

        var years = SelectedCrossYears.ToList();
        if (years.Count == 0) { CrossYearSummary = "请选择对比年份"; return; }

        IsGenerating = true;
        CrossYearResults.Clear();

        try
        {
            if (_recommendationService is RecommendationServiceV2 v2)
            {
                var results = await v2.GenerateCrossYearRecommendationsAsync(
                    Score, Rank, SelectedSubject, SelectedProvince, years);

                var byYear = results.GroupBy(r => r.SourceYear)
                    .ToDictionary(g => g.Key, g => g.ToList());

                var parts = new List<string>();
                foreach (var y in years.OrderByDescending(y => y))
                {
                    if (byYear.TryGetValue(y, out var yr))
                        parts.Add($"{y}年:{yr.Count}个");
                }
                CrossYearSummary = $"共 {results.Count} 条推荐 | {string.Join(" | ", parts)}";

                foreach (var r in results.OrderByDescending(r => r.SourceYear).ThenByDescending(r => r.Probability))
                    CrossYearResults.Add(r);
            }
            else
            {
                MessageBox.Show("当前服务不支持跨年等位分匹配", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"跨年等位分匹配失败: {ex.Message}");
            MessageBox.Show($"跨年匹配失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
        finally
        {
            IsGenerating = false;
        }
    }

    #endregion

    #region 多年对比

    [RelayCommand]
    private async Task GenerateComparison()
    {
        if (Score <= 0) { MessageBox.Show("请输入有效的高考分数！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning); return; }
        if (Rank <= 0) { MessageBox.Show("请先查询位次信息！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning); return; }

        var years = SelectedComparisonMode switch
        {
            "近3年对比" => AvailableYears.OrderByDescending(y => y).Take(3).OrderBy(y => y).ToList(),
            "近5年对比" => AvailableYears.OrderByDescending(y => y).Take(5).OrderBy(y => y).ToList(),
            "自选年份" => SelectedComparisonYear > 0 ? new List<int> { SelectedComparisonYear } : new(),
            _ => new List<int>()
        };

        if (years.Count == 0) { ComparisonSummary = "请选择对比年份"; return; }

        IsGenerating = true;
        ComparisonResults.Clear();

        try
        {
            var results = await _recommendationService.GenerateYearComparisonAsync(Score, Rank, SelectedSubject, years);
            foreach (var r in results) ComparisonResults.Add(r);

            ComparisonSummary = $"共 {results.Count} 个专业组 | 年份：{string.Join(", ", years)} | 分数：{Score}分";
        }
        finally
        {
            IsGenerating = false;
        }
    }

    partial void OnSelectedComparisonModeChanged(string value)
    {
        CustomYearVisibility = value == "自选年份" ? Visibility.Visible : Visibility.Collapsed;
        ComparisonHint = value switch
        {
            "近3年对比" => "对比最近3年投档线数据",
            "近5年对比" => "对比最近5年投档线数据",
            _ => "选择对比模式"
        };
    }

    #endregion

    #region 风险校验

    [RelayCommand]
    private async Task CheckRisk()
    {
        if (Recommendations.Count == 0)
        {
            MessageBox.Show("请先生成推荐方案！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        try
        {
            var result = await _riskCheckService.CheckVolunteerSchemeAsync(
                Score, Rank, SelectedSubject, Recommendations.ToList());

            var message = $"【{result.Summary}】\n\n";
            if (result.Warnings.Count > 0)
                message += "风险提示：\n" + string.Join("\n", result.Warnings);
            if (result.Infos.Count > 0)
                message += "\n\n信息：\n" + string.Join("\n", result.Infos);

            RiskCheckResult = message;

            var icon = result.RiskLevel switch
            {
                RiskLevel.High => MessageBoxImage.Error,
                RiskLevel.Medium => MessageBoxImage.Warning,
                _ => MessageBoxImage.Information
            };

            MessageBox.Show(message, "风险校验结果", MessageBoxButton.OK, icon);
        }
        catch (Exception ex)
        {
            MessageBox.Show($"风险校验失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    #endregion

    #region 导出/另存为

    [RelayCommand]
    private async Task SaveAsTxt()
    {
        var visibleItems = RushUniversities.Concat(StableUniversities)
            .Concat(SafeUniversities).Concat(CushionUniversities).ToList();

        if (visibleItems.Count == 0)
        {
            MessageBox.Show("当前没有可导出的推荐结果。\n请先生成推荐方案。", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        var dialog = new Microsoft.Win32.SaveFileDialog
        {
            Title = "另存为文本文件",
            Filter = "文本文件|*.txt",
            FileName = $"志愿方案_{DateTime.Now:yyyyMMdd_HHmm}"
        };

        if (dialog.ShowDialog() != true) return;

        try
        {
            var content = _schemeService.GenerateTextReport(
                Score, Rank, SelectedSubject, SelectedProvince, visibleItems);
            await _schemeService.ExportToFileAsync(dialog.FileName, content);
            MessageBox.Show($"导出成功！\n\n文件：{dialog.FileName}", "导出完成", MessageBoxButton.OK, MessageBoxImage.Information);
        }
        catch (Exception ex)
        {
            MessageBox.Show($"导出失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    [RelayCommand]
    private async Task ExportScheme()
    {
        if (Recommendations.Count == 0)
        {
            MessageBox.Show("请先生成推荐方案！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        var dialog = new Microsoft.Win32.SaveFileDialog
        {
            Title = "导出志愿表",
            Filter = "文本文件|*.txt|CSV文件|*.csv|Markdown文件|*.md",
            FileName = $"志愿方案_{DateTime.Now:yyyyMMdd_HHmm}"
        };

        if (dialog.ShowDialog() != true) return;

        try
        {
            var content = System.IO.Path.GetExtension(dialog.FileName) switch
            {
                ".csv" => _schemeService.GenerateCsv(Score, Rank, SelectedSubject, SelectedProvince, Recommendations.ToList()),
                ".md" => _schemeService.GenerateMarkdown(Score, Rank, SelectedSubject, SelectedProvince, Recommendations.ToList()),
                _ => _schemeService.GenerateTextReport(Score, Rank, SelectedSubject, SelectedProvince, Recommendations.ToList())
            };

            await _schemeService.ExportToFileAsync(dialog.FileName, content);
            MessageBox.Show($"导出成功！\n\n文件：{dialog.FileName}", "导出完成", MessageBoxButton.OK, MessageBoxImage.Information);
        }
        catch (Exception ex)
        {
            MessageBox.Show($"导出失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    [RelayCommand]
    private void PrintRecommendations()
    {
        if (Recommendations.Count == 0)
        {
            MessageBox.Show("请先生成推荐方案！", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        try
        {
            var doc = new FlowDocument { PagePadding = new Thickness(50), ColumnGap = 0, FontFamily = new System.Windows.Media.FontFamily("Microsoft YaHei") };

            doc.Blocks.Add(new Paragraph(new Run($"🎯 志愿推荐方案 ({SelectedFillingPlan}·{SelectedFillingBatch})") { FontSize = 20, FontWeight = FontWeights.Bold }) { TextAlignment = TextAlignment.Center });
            doc.Blocks.Add(new Paragraph(new Run($"考生信息：{Score}分 | {Rank}名 | {SelectedSubject} | {SelectedProvince}")) { FontSize = 13, TextAlignment = TextAlignment.Center });
            doc.Blocks.Add(new Paragraph(new Run($"生成时间：{DateTime.Now:yyyy-MM-dd HH:mm:ss}") { FontSize = 11 }) { TextAlignment = TextAlignment.Center });

            var allItems = new[] {
                ("🚀 冲一冲", RushUniversities),
                ("✅ 稳一稳", StableUniversities),
                ("🛡️ 保一保", SafeUniversities),
                ("🧱 垫一垫", CushionUniversities)
            };

            var table = new Table { CellSpacing = 0, FontSize = 11 };
            table.Columns.Add(new TableColumn { Width = new GridLength(40) });
            table.Columns.Add(new TableColumn { Width = new GridLength(180) });
            table.Columns.Add(new TableColumn { Width = new GridLength(140) });
            table.Columns.Add(new TableColumn { Width = new GridLength(60) });
            table.Columns.Add(new TableColumn { Width = new GridLength(60) });
            table.Columns.Add(new TableColumn { Width = new GridLength(70) });
            table.Columns.Add(new TableColumn { Width = new GridLength(60) });
            table.Columns.Add(new TableColumn { Width = new GridLength(60) });

            var headerRow = new TableRow();
            foreach (var h in new[] { "层次", "院校名称", "专业", "投档线", "计划数", "学费", "概率", "选科" })
                headerRow.Cells.Add(new TableCell(new Paragraph(new Run(h) { FontWeight = FontWeights.Bold })) { Padding = new Thickness(4, 3, 4, 3), Background = System.Windows.Media.Brushes.LightGray });

            table.RowGroups.Add(new TableRowGroup());
            table.RowGroups[0].Rows.Add(headerRow);

            int order = 0;
            foreach (var (label, items) in allItems)
            {
                if (items.Count == 0) continue;
                foreach (var r in items)
                {
                    order++;
                    var row = new TableRow();
                    row.Cells.Add(new TableCell(new Paragraph(new Run(label[..1])) { TextAlignment = TextAlignment.Center }) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run(r.UniversityName))) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run(r.MajorName))) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run(r.AdmissionScore.ToString())) { TextAlignment = TextAlignment.Center }) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run(r.PlanCount)) { TextAlignment = TextAlignment.Center }) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run(r.Tuition)) { TextAlignment = TextAlignment.Center }) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run($"{r.Probability:P0}")) { TextAlignment = TextAlignment.Center }) { Padding = new Thickness(4, 2, 4, 2) });
                    row.Cells.Add(new TableCell(new Paragraph(new Run(r.SubjectRequirement))) { Padding = new Thickness(4, 2, 4, 2) });
                    table.RowGroups[0].Rows.Add(row);
                }
                // 层次分隔行
                var sep = new TableRow();
                var sepCell = new TableCell(new Paragraph(new Run($"—— {label}（{items.Count} 个）——") { FontWeight = FontWeights.SemiBold, FontSize = 10 }) { TextAlignment = TextAlignment.Center })
                {
                    Padding = new Thickness(4), Background = System.Windows.Media.Brushes.LightYellow,
                    ColumnSpan = 8
                };
                sep.Cells.Add(sepCell);
                table.RowGroups[0].Rows.Add(sep);
            }

            doc.Blocks.Add(table);
            doc.Blocks.Add(new Paragraph(new Run($"合计：{Recommendations.Count} 个志愿")) { FontSize = 11, TextAlignment = TextAlignment.Center });

            var pd = new PrintDialog();
            if (pd.ShowDialog() == true)
            {
                var paginator = ((IDocumentPaginatorSource)doc).DocumentPaginator;
                pd.PrintDocument(paginator, $"志愿推荐方案_{DateTime.Now:yyyyMMdd_HHmmss}");
            }
        }
        catch (Exception ex)
        {
            MessageBox.Show($"打印失败：{ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    #endregion

    #region 辅助方法

    private async Task LoadAvailableYearsAsync()
    {
        try
        {
            var years = await _recommendationService.GetAvailableAdmissionYearsAsync();
            AvailableYears.Clear();
            foreach (var y in years) AvailableYears.Add(y);
            if (years.Count > 0) SelectedComparisonYear = years.First();
        }
        catch (Exception ex) { System.Diagnostics.Trace.TraceWarning($"加载可用年份失败: {ex.Message}"); }
    }

    partial void OnScoreChanged(int value)
    {
        if (value > 0) _ = CalculateRankAsync();
    }

    private async Task CalculateRankAsync()
    {
        try
        {
            using var connection = _databaseInitializer.CreateConnection();
            await connection.OpenAsync();

            var year = await GetLatestYearWithDataAsync(connection);
            var subjectAlt = SelectedSubject == "物理类" ? "理科" : "文科";

            using var cmd = new SqliteCommand(@"
                SELECT CumulativeRank FROM ScoreSegments
                WHERE Year = @y
                  AND Province LIKE '黑龙江%'
                  AND (SubjectType = @s OR SubjectType = @s2)
                  AND Score <= @score
                ORDER BY Score DESC LIMIT 1", connection);
            cmd.Parameters.AddWithValue("@y", year);
            cmd.Parameters.AddWithValue("@s", SelectedSubject);
            cmd.Parameters.AddWithValue("@s2", subjectAlt);
            cmd.Parameters.AddWithValue("@score", Score);

            var result = await cmd.ExecuteScalarAsync();
            if (result != null) Rank = Convert.ToInt32(result);
        }
        catch (Exception ex) { System.Diagnostics.Trace.TraceWarning($"自动位次查询失败: {ex.Message}"); }
    }

    private static async Task<int> GetLatestYearWithDataAsync(SqliteConnection conn)
    {
        try
        {
            using var cmd = new SqliteCommand(
                "SELECT MAX(Year) FROM ScoreSegments WHERE Province LIKE '黑龙江%' AND SubjectType IN ('物理类','历史类','理科','文科')", conn);
            var r = await cmd.ExecuteScalarAsync();
            return r != null && r != DBNull.Value ? Convert.ToInt32(r) : DateTime.Now.Year;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"获取最新年份失败: {ex.Message}");
            return DateTime.Now.Year;
        }
    }

    private async Task<int> GetControlLineAsync(SqliteConnection conn, int year, string subject)
    {
        using var cmd = new SqliteCommand("SELECT ControlScore FROM ProvinceControlLines WHERE Year = @y AND SubjectType = @s AND BatchType = '本科批'", conn);
        cmd.Parameters.AddWithValue("@y", year);
        cmd.Parameters.AddWithValue("@s", subject);
        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : (subject == "物理类" ? 360 : 410);
    }

    private async Task<Dictionary<string, (string Name, int Score)>> LoadAdmissionLinesAsync(SqliteConnection conn, string subject)
    {
        var dict = new Dictionary<string, (string, int)>();
        using var cmd = new SqliteCommand("SELECT UniversityCode, UniversityName, GroupCode, AdmissionScore FROM AdmissionLines WHERE Year = (SELECT MAX(Year) FROM AdmissionLines WHERE SubjectType = @s) AND SubjectType = @s", conn);
        cmd.Parameters.AddWithValue("@s", subject);
        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            var key = $"{reader.GetString(0)}|{reader.GetString(2)}";
            dict[key] = (reader.GetString(1), reader.IsDBNull(3) ? 0 : reader.GetInt32(3));
        }
        return dict;
    }

    private async Task<List<(string UniversityCode, string GroupCode, string MajorName, string PlanCount, string Tuition, string SubjectRequirement)>> LoadMajorsAsync(SqliteConnection conn, string subject, string majorCat, string city)
    {
        var list = new List<(string, string, string, string, string, string)>();
        var source = subject.Contains("历史") ? "%history%" : "%physics%";

        using var cmd = new SqliteCommand("SELECT university_code, group_code, major_name, plan_count, tuition, subjects FROM heilongjiang_majors WHERE major_name IS NOT NULL AND major_name != '' AND plan_count != '0' AND source LIKE @src UNION ALL SELECT university_code, group_code, major_name, plan_count, tuition, subjects FROM heilongjiang_majors_bak WHERE major_name IS NOT NULL AND major_name != '' AND plan_count != '0' AND source LIKE @src", conn);
        cmd.Parameters.AddWithValue("@src", source);
        using var reader = await cmd.ExecuteReaderAsync();

        while (await reader.ReadAsync())
        {
            var major = reader.IsDBNull(2) ? "" : reader.GetString(2);
            if (majorCat != "不限" && !MatchMajor(major, majorCat)) continue;
            list.Add((reader.IsDBNull(0) ? "" : reader.GetString(0), reader.IsDBNull(1) ? "" : reader.GetString(1), major, reader.IsDBNull(3) ? "0" : reader.GetString(3), reader.IsDBNull(4) ? "-" : reader.GetString(4), reader.IsDBNull(5) ? "" : reader.GetString(5)));
        }
        return list;
    }

    private bool MatchMajor(string major, string cat)
    {
        if (cat == "不限" || !MajorCategoryKeywords.TryGetValue(cat, out var keywords))
            return true;

        return keywords.Any(major.Contains);
    }

    #endregion
}
