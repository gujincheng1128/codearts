using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using System.Collections.ObjectModel;
using LiveChartsCore;
using LiveChartsCore.SkiaSharpView;
using LiveChartsCore.SkiaSharpView.Painting;
using SkiaSharp;
using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Services;

namespace GaokaoVolunteer.WPF.ViewModels;

/// <summary>
/// 数据分析视图模型 - 单年/多年对比、数据分布、院校统计
/// </summary>
public partial class DataAnalysisViewModel : ViewModelBase
{
    private readonly DatabaseInitializer _databaseInitializer;

    #region 常量

    private static readonly SKColor[] ChartColors = new[]
    {
        new SKColor(33, 150, 243),   // 蓝
        new SKColor(76, 175, 80),    // 绿
        new SKColor(255, 152, 0),    // 橙
        new SKColor(156, 39, 176),   // 紫
        new SKColor(244, 67, 54),    // 红
        new SKColor(96, 125, 139)    // 灰
    };

    private const int SCORE_MIN = 300;
    private const int SCORE_MAX = 700;
    private const int BUCKET_SIZE = 50;
    private const int HIGH_SCORE_THRESHOLD = 600;

    #endregion

    #region 属性

    [ObservableProperty] private ObservableCollection<string> _comparisonModes = new() { "单年数据", "3年对比", "5年对比" };
    [ObservableProperty] private string _selectedComparisonMode = "单年数据";
    [ObservableProperty] private ObservableCollection<int> _availableYears = new();
    [ObservableProperty] private int _selectedYear = DateTime.Now.Year;
    [ObservableProperty] private string _selectedSubjectType = "物理类";
    [ObservableProperty] private ObservableCollection<string> _subjectTypes = new() { "物理类", "历史类" };

    // 图表数据
    [ObservableProperty] private ObservableCollection<ISeries> _scoreDistributionSeries = new();
    [ObservableProperty] private ObservableCollection<ISeries> _admissionLineSeries = new();
    [ObservableProperty] private ObservableCollection<ISeries> _yearComparisonSeries = new();
    [ObservableProperty] private ObservableCollection<ISeries> _universityTypeSeries = new();
    [ObservableProperty] private ObservableCollection<ISeries> _scoreSegmentTrendSeries = new();

    // 坐标轴
    [ObservableProperty] private Axis[] _xAxes = { new Axis { Name = "分数/年份" } };
    [ObservableProperty] private Axis[] _yAxes = { new Axis { Name = "人数/分数" } };

    // 统计数据
    [ObservableProperty] private int _totalUniversities;
    [ObservableProperty] private int _totalAdmissionLines;
    [ObservableProperty] private double _avgAdmissionScore;
    [ObservableProperty] private int _maxAdmissionScore;
    [ObservableProperty] private int _minAdmissionScore;
    [ObservableProperty] private string _analysisSummary = "";

    #endregion

    public DataAnalysisViewModel(DatabaseInitializer databaseInitializer)
    {
        _databaseInitializer = databaseInitializer ?? throw new ArgumentNullException(nameof(databaseInitializer));

        for (int y = DateTime.Now.Year; y >= 2015; y--)
            AvailableYears.Add(y);

        _ = InitializeAsync();
    }

    private async Task InitializeAsync()
    {
        try { await LoadAllChartsAsync(); }
        catch (Exception ex) { System.Diagnostics.Trace.TraceError($"DataAnalysisVM初始化失败: {ex.Message}"); }
    }

    partial void OnSelectedComparisonModeChanged(string value) => _ = LoadAllChartsAsync();
    partial void OnSelectedYearChanged(int value) => _ = LoadAllChartsAsync();
    partial void OnSelectedSubjectTypeChanged(string value) => _ = LoadAllChartsAsync();

    [RelayCommand]
    private async Task RefreshAnalysis() => await LoadAllChartsAsync();

    /// <summary>
    /// 获取科类过滤条件
    /// </summary>
    private string GetSubjectTypeFilter(bool forScoreSegments = false) =>
        SelectedSubjectType == "物理类"
            ? forScoreSegments ? "IN ('物理类','理科')" : "='物理类'"
            : forScoreSegments ? "IN ('历史类','文科')" : "='历史类'";

    /// <summary>
    /// 获取科类对应的主色调
    /// </summary>
    private SKColor GetSubjectColor() =>
        SelectedSubjectType == "物理类" ? ChartColors[0] : ChartColors[4];

    /// <summary>
    /// 加载所有图表数据
    /// </summary>
    private async Task LoadAllChartsAsync()
    {
        try
        {
            await Task.WhenAll(
                LoadScoreDistributionAsync(),
                LoadAdmissionLineDistributionAsync(),
                LoadYearComparisonAsync(),
                LoadUniversityTypeStatsAsync(),
                LoadScoreSegmentTrendAsync(),
                LoadStatisticsAsync()
            );
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"数据加载失败: {ex.Message}");
            AnalysisSummary = $"数据加载失败: {ex.Message}";
        }
    }

    /// <summary>
    /// 加载一分段分数分布（柱状图）
    /// </summary>
    private async Task LoadScoreDistributionAsync()
    {
        var data = await QueryScoreDistributionAsync();

        if (data.Count == 0) return;

        var buckets = AggregateToBuckets(data);
        var series = CreateColumnSeries(buckets);

        ScoreDistributionSeries = series;
        XAxes = new[]
        {
            new Axis
            {
                Name = "分数段",
                Labels = buckets.Keys.ToArray(),
                LabelsRotation = -45,
                TextSize = 10
            }
        };
    }

    private async Task<List<(int Score, int Count)>> QueryScoreDistributionAsync()
    {
        var data = new List<(int Score, int Count)>();
        var subjectFilter = GetSubjectTypeFilter(forScoreSegments: true);

        await using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = $@"
            SELECT Score, SegmentCount 
            FROM ScoreSegments 
            WHERE SubjectType {subjectFilter} 
              AND Year = @Year
              AND Score BETWEEN @MinScore AND @MaxScore
            ORDER BY Score";

        await using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", SelectedYear);
        cmd.Parameters.AddWithValue("@MinScore", SCORE_MIN);
        cmd.Parameters.AddWithValue("@MaxScore", SCORE_MAX);

        await using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
            data.Add((reader.GetInt32(0), reader.GetInt32(1)));

        return data;
    }

    private static Dictionary<string, int> AggregateToBuckets(List<(int Score, int Count)> data)
    {
        var buckets = new Dictionary<string, int>();

        for (int i = SCORE_MIN; i < SCORE_MAX; i += BUCKET_SIZE)
            buckets[$"{i}-{i + BUCKET_SIZE - 1}"] = 0;

        foreach (var (score, count) in data)
        {
            var bucketStart = (score / BUCKET_SIZE) * BUCKET_SIZE;
            var key = $"{bucketStart}-{bucketStart + BUCKET_SIZE - 1}";
            if (buckets.ContainsKey(key))
                buckets[key] += count;
        }

        return buckets;
    }

    private ObservableCollection<ISeries> CreateColumnSeries(Dictionary<string, int> buckets) =>
        new()
        {
            new ColumnSeries<int>
            {
                Name = $"{SelectedYear}年{SelectedSubjectType}分数分布",
                Values = buckets.Values.ToArray(),
                Fill = new SolidColorPaint(GetSubjectColor()),
                Padding = 2
            }
        };

    /// <summary>
    /// 加载投档线分布
    /// </summary>
    private async Task LoadAdmissionLineDistributionAsync()
    {
        var (scores, counts) = await QueryAdmissionLineDistributionAsync();

        if (scores.Count == 0) return;

        AdmissionLineSeries = new ObservableCollection<ISeries>
        {
            new LineSeries<int>
            {
                Name = "院校数量",
                Values = counts.ToArray(),
                Fill = null,
                Stroke = new SolidColorPaint(ChartColors[1]),
                GeometrySize = 3
            }
        };
    }

    private async Task<(List<int> Scores, List<int> Counts)> QueryAdmissionLineDistributionAsync()
    {
        var scores = new List<int>();
        var counts = new List<int>();

        await using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = @"
            SELECT AdmissionScore, COUNT(*) as cnt
            FROM AdmissionLines
            WHERE SubjectType = @SubjectType
              AND Year = @Year
              AND AdmissionScore IS NOT NULL
            GROUP BY AdmissionScore
            ORDER BY AdmissionScore";

        await using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@SubjectType", SelectedSubjectType);
        cmd.Parameters.AddWithValue("@Year", SelectedYear);

        await using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            scores.Add(reader.GetInt32(0));
            counts.Add(reader.GetInt32(1));
        }

        return (scores, counts);
    }

    /// <summary>
    /// 加载多年对比数据
    /// </summary>
    private async Task LoadYearComparisonAsync()
    {
        int yearCount = SelectedComparisonMode switch
        {
            "3年对比" => 3,
            "5年对比" => 5,
            _ => 1
        };

        var (years, avgScores, maxScores, minScores) = await QueryYearComparisonAsync(yearCount);

        if (years.Count == 0) return;

        YearComparisonSeries = new ObservableCollection<ISeries>
        {
            new LineSeries<double>
            {
                Name = "平均投档分",
                Values = avgScores.ToArray(),
                Fill = null,
                Stroke = new SolidColorPaint(ChartColors[0]),
                GeometrySize = 6
            },
            new LineSeries<int>
            {
                Name = "最高分",
                Values = maxScores.ToArray(),
                Fill = null,
                Stroke = new SolidColorPaint(ChartColors[1]) { StrokeThickness = 1 },
                GeometrySize = 4
            },
            new LineSeries<int>
            {
                Name = "最低分",
                Values = minScores.ToArray(),
                Fill = null,
                Stroke = new SolidColorPaint(ChartColors[2]) { StrokeThickness = 1 },
                GeometrySize = 4
            }
        };
    }

    private async Task<(List<int> Years, List<double> AvgScores, List<int> MaxScores, List<int> MinScores)>
        QueryYearComparisonAsync(int yearCount)
    {
        var years = new List<int>();
        var avgScores = new List<double>();
        var maxScores = new List<int>();
        var minScores = new List<int>();

        await using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        // 查询最近N年
        var availableYears = new List<int>();
        var yearSql = @"
            SELECT DISTINCT Year 
            FROM AdmissionLines 
            WHERE SubjectType = @SubjectType
              AND AdmissionScore IS NOT NULL
            ORDER BY Year DESC 
            LIMIT @Limit";

        await using (var yearCmd = new SqliteCommand(yearSql, conn))
        {
            yearCmd.Parameters.AddWithValue("@SubjectType", SelectedSubjectType);
            yearCmd.Parameters.AddWithValue("@Limit", yearCount);

            await using var yearReader = await yearCmd.ExecuteReaderAsync();
            while (await yearReader.ReadAsync())
                availableYears.Add(yearReader.GetInt32(0));
        }

        availableYears.Sort();

        foreach (var year in availableYears)
        {
            var sql = @"
                SELECT AVG(AdmissionScore), MAX(AdmissionScore), MIN(AdmissionScore)
                FROM AdmissionLines
                WHERE SubjectType = @SubjectType
                  AND Year = @Year
                  AND AdmissionScore IS NOT NULL";

            await using var cmd = new SqliteCommand(sql, conn);
            cmd.Parameters.AddWithValue("@SubjectType", SelectedSubjectType);
            cmd.Parameters.AddWithValue("@Year", year);

            await using var reader = await cmd.ExecuteReaderAsync();
            if (await reader.ReadAsync() && !reader.IsDBNull(0))
            {
                years.Add(year);
                avgScores.Add(Math.Round(reader.GetDouble(0), 1));
                maxScores.Add(reader.GetInt32(1));
                minScores.Add(reader.GetInt32(2));
            }
        }

        return (years, avgScores, maxScores, minScores);
    }

    /// <summary>
    /// 加载院校类型统计（饼图）
    /// </summary>
    private async Task LoadUniversityTypeStatsAsync()
    {
        var typeCounts = await QueryUniversityTypeStatsAsync();
        var series = new ObservableCollection<ISeries>();

        int colorIdx = 0;
        foreach (var kvp in typeCounts)
        {
            series.Add(new PieSeries<int>
            {
                Name = kvp.Key,
                Values = new[] { kvp.Value },
                Fill = new SolidColorPaint(ChartColors[colorIdx % ChartColors.Length]),
                DataLabelsPaint = new SolidColorPaint(SKColors.White),
                DataLabelsSize = 12,
                DataLabelsPosition = LiveChartsCore.Measure.PolarLabelsPosition.Middle,
                DataLabelsFormatter = point => $"{point.Coordinate.PrimaryValue}所"
            });
            colorIdx++;
        }

        UniversityTypeSeries = series;
    }

    private static readonly string UniversityTypeSql = @"
        SELECT 
            CASE 
                WHEN Level LIKE '%985%' THEN '985院校'
                WHEN Level LIKE '%211%' THEN '211院校'
                WHEN Level LIKE '%双一流%' THEN '双一流'
                WHEN Level LIKE '%本科%' THEN '普通本科'
                ELSE '其他'
            END as type,
            COUNT(*) as cnt
        FROM universities
        GROUP BY type
        ORDER BY cnt DESC";

    private async Task<Dictionary<string, int>> QueryUniversityTypeStatsAsync()
    {
        var typeCounts = new Dictionary<string, int>();

        await using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        await using var cmd = new SqliteCommand(UniversityTypeSql, conn);
        await using var reader = await cmd.ExecuteReaderAsync();

        while (await reader.ReadAsync())
        {
            var type = reader.IsDBNull(0) ? "未知" : reader.GetString(0);
            typeCounts[type] = reader.GetInt32(1);
        }

        return typeCounts;
    }

    /// <summary>
    /// 加载一分段趋势（多年高分段人数）
    /// </summary>
    private async Task LoadScoreSegmentTrendAsync()
    {
        var (years, counts) = await QueryHighScoreTrendAsync();

        if (years.Count == 0) return;

        ScoreSegmentTrendSeries = new ObservableCollection<ISeries>
        {
            new ColumnSeries<int>
            {
                Name = "600分以上人数",
                Values = counts.ToArray(),
                Fill = new SolidColorPaint(ChartColors[3]),
                DataLabelsPaint = new SolidColorPaint(SKColors.White),
                DataLabelsSize = 12,
                DataLabelsPosition = LiveChartsCore.Measure.DataLabelsPosition.Top
            }
        };
    }

    private async Task<(List<int> Years, List<int> Counts)> QueryHighScoreTrendAsync()
    {
        var years = new List<int>();
        var counts = new List<int>();
        var subjectFilter = GetSubjectTypeFilter(forScoreSegments: true);

        await using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        using var yearCmd = new SqliteCommand(
            "SELECT MIN(Year), MAX(Year) FROM ScoreSegments WHERE SubjectType " + subjectFilter, conn);
        using var yearReader = await yearCmd.ExecuteReaderAsync();
        int startYear = await yearReader.ReadAsync() ? Math.Max(2021, yearReader.GetInt32(0)) : 2021;
        int endYear = yearReader.IsDBNull(1) ? DateTime.Now.Year : yearReader.GetInt32(1);

        for (int year = startYear; year <= endYear; year++)
        {
            var sql = $@"
                SELECT SUM(SegmentCount)
                FROM ScoreSegments
                WHERE SubjectType {subjectFilter}
                  AND Year = @Year
                  AND Score >= @Threshold";

            await using var cmd = new SqliteCommand(sql, conn);
            cmd.Parameters.AddWithValue("@Year", year);
            cmd.Parameters.AddWithValue("@Threshold", HIGH_SCORE_THRESHOLD);

            var result = await cmd.ExecuteScalarAsync();
            if (result != null && result != DBNull.Value)
            {
                years.Add(year);
                counts.Add(Convert.ToInt32(result));
            }
        }

        return (years, counts);
    }

    /// <summary>
    /// 加载综合统计数据
    /// </summary>
    private async Task LoadStatisticsAsync()
    {
        await using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        TotalUniversities = await QueryCountAsync(conn, "SELECT COUNT(*) FROM universities");

        var (count, avg, max, min) = await QueryAdmissionStatsAsync(conn);

        TotalAdmissionLines = count;
        AvgAdmissionScore = avg;
        MaxAdmissionScore = max;
        MinAdmissionScore = min;

        AnalysisSummary = $"""
            {SelectedYear}年{SelectedSubjectType}数据分析：
            • 投档线记录：{TotalAdmissionLines}条
            • 平均投档分：{AvgAdmissionScore}分
            • 分数区间：{MinAdmissionScore} - {MaxAdmissionScore}分
            • 院校总数：{TotalUniversities}所
            """;
    }

    private async Task<(int Count, double Avg, int Max, int Min)> QueryAdmissionStatsAsync(SqliteConnection conn)
    {
        var sql = @"
            SELECT COUNT(*), AVG(AdmissionScore), MAX(AdmissionScore), MIN(AdmissionScore)
            FROM AdmissionLines
            WHERE SubjectType = @SubjectType
              AND Year = @Year
              AND AdmissionScore IS NOT NULL";

        await using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@SubjectType", SelectedSubjectType);
        cmd.Parameters.AddWithValue("@Year", SelectedYear);

        await using var reader = await cmd.ExecuteReaderAsync();
        if (await reader.ReadAsync())
        {
            return (
                reader.GetInt32(0),
                reader.IsDBNull(1) ? 0 : Math.Round(reader.GetDouble(1), 1),
                reader.IsDBNull(2) ? 0 : reader.GetInt32(2),
                reader.IsDBNull(3) ? 0 : reader.GetInt32(3)
            );
        }

        return (0, 0, 0, 0);
    }
}
