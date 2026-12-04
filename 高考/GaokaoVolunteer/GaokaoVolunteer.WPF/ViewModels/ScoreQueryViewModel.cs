using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using System.Collections.ObjectModel;
using System.Data;
using System.Threading.Tasks;
using GaokaoVolunteer.Models;
using GaokaoVolunteer.Services;
using Microsoft.Data.Sqlite;

namespace GaokaoVolunteer.WPF.ViewModels;

public partial class ScoreQueryViewModel : ObservableObject
{
    private readonly IDataImportService _dataImportService;
    private readonly DatabaseInitializer _databaseInitializer;

    [ObservableProperty]
    private int _queryScore;

    [ObservableProperty]
    private string _queryProvince = "黑龙江省";

    [ObservableProperty]
    private string _selectedYear = "2025";

    [ObservableProperty]
    private string _querySubject = "物理类";

    // 当分数改变时自动查询
    partial void OnQueryScoreChanged(int value)
    {
        if (value > 0)
        {
            _ = QueryRankAsync();
        }
    }

    [ObservableProperty]
    private int _calculatedRank;

    [ObservableProperty]
    private int _sameScoreCount;

    /// <summary>
    /// 位次区间起始（同分段最高位次）
    /// </summary>
    [ObservableProperty]
    private int _rankStart;

    /// <summary>
    /// 位次区间结束（同分段最低位次）
    /// </summary>
    [ObservableProperty]
    private int _rankEnd;

    /// <summary>
    /// 位次百分比（前X%）
    /// </summary>
    [ObservableProperty]
    private double _rankPercentile;

    /// <summary>
    /// 全省总人数
    /// </summary>
    [ObservableProperty]
    private int _totalStudents;

    /// <summary>
    /// 分数线差（与省控线差值）
    /// </summary>
    [ObservableProperty]
    private int _lineDifference;

    /// <summary>
    /// 省控线
    /// </summary>
    [ObservableProperty]
    private int _controlLine;

    /// <summary>
    /// 查询结果描述
    /// </summary>
    [ObservableProperty]
    private string _resultDescription = "";

    [ObservableProperty]
    private ObservableCollection<ScoreSegment> _scoreSegments = new();

    [ObservableProperty]
    private bool _isQuerying;

    // 年份列表（从数据库动态加载）
    [ObservableProperty]
    private ObservableCollection<string> _availableYears = new();

    // 科类列表
    [ObservableProperty]
    private ObservableCollection<string> _subjects = new() { "物理类", "历史类" };

    public ScoreQueryViewModel(
        IDataImportService dataImportService,
        DatabaseInitializer databaseInitializer)
    {
        _dataImportService = dataImportService ?? throw new ArgumentNullException(nameof(dataImportService));
        _databaseInitializer = databaseInitializer ?? throw new ArgumentNullException(nameof(databaseInitializer));

        // 初始化时加载年份列表
        _ = LoadAvailableYearsAsync();
    }

    /// <summary>
    /// 从数据库加载可用年份列表
    /// </summary>
    private async Task LoadAvailableYearsAsync()
    {
        try
        {
            using var conn = _databaseInitializer.CreateConnection();
            await conn.OpenAsync();

            var sql = "SELECT DISTINCT Year FROM ScoreSegments ORDER BY Year DESC";
            using var cmd = new SqliteCommand(sql, conn);
            using var reader = await cmd.ExecuteReaderAsync();

            AvailableYears.Clear();
            while (await reader.ReadAsync())
            {
                AvailableYears.Add(reader.GetInt32(0).ToString());
            }

            // 默认选择最新年份
            if (AvailableYears.Count > 0)
            {
                SelectedYear = AvailableYears[0];
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"加载年份列表失败: {ex.Message}");
            AvailableYears = new ObservableCollection<string> { "2025", "2024", "2023", "2022", "2021" };
            SelectedYear = "2025";
        }
    }

    [RelayCommand]
    private async Task QueryRank()
    {
        if (QueryScore <= 0)
        {
            ClearResults();
            return;
        }

        await QueryRankAsync();
    }

    private async Task QueryRankAsync()
    {
        if (QueryScore <= 0) return;

        IsQuerying = true;
        ScoreSegments.Clear();

        try
        {
            using var conn = _databaseInitializer.CreateConnection();
            await conn.OpenAsync();

            // 1. 查询该分数的位次信息
            var rankInfo = await QueryRankInfoAsync(conn);
            if (rankInfo != null)
            {
                CalculatedRank = rankInfo.Value.CumulativeRank;
                SameScoreCount = rankInfo.Value.SegmentCount;
            }
            else
            {
                // 尝试不带科类查询
                rankInfo = await QueryRankInfoWithoutSubjectAsync(conn);
                if (rankInfo != null)
                {
                    CalculatedRank = rankInfo.Value.CumulativeRank;
                    SameScoreCount = rankInfo.Value.SegmentCount;
                }
                else
                {
                    ClearResults();
                    ResultDescription = $"未找到 {QueryScore} 分的位次数据";
                    return;
                }
            }

            // 2. 计算位次区间
            RankStart = CalculatedRank - SameScoreCount + 1;
            RankEnd = CalculatedRank;

            // 3. 查询全省总人数
            TotalStudents = await QueryTotalStudentsAsync(conn);

            // 4. 计算位次百分比
            if (TotalStudents > 0)
            {
                RankPercentile = (double)CalculatedRank / TotalStudents * 100;
            }

            // 5. 查询省控线
            ControlLine = await QueryControlLineAsync(conn);
            LineDifference = QueryScore - ControlLine;

            // 6. 生成结果描述
            GenerateResultDescription();

            // 7. 加载附近分数段（前后5分）
            await LoadNearbyScoresAsync(conn);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"位次查询失败: {ex.Message}");
            ClearResults();
            ResultDescription = $"查询失败：{ex.Message}";
        }
        finally
        {
            IsQuerying = false;
        }
    }

    private void ClearResults()
    {
        CalculatedRank = 0;
        SameScoreCount = 0;
        RankStart = 0;
        RankEnd = 0;
        RankPercentile = 0;
        TotalStudents = 0;
        LineDifference = 0;
        ControlLine = 0;
        ResultDescription = "";
    }

    private async Task<(int CumulativeRank, int SegmentCount)?> QueryRankInfoAsync(SqliteConnection conn)
    {
        var sql = @"
            SELECT CumulativeRank, SegmentCount 
            FROM ScoreSegments 
            WHERE Year = @Year 
              AND (SubjectType = @SubjectType OR SubjectType = @SubjectTypeAlt)
              AND Score = @Score
            LIMIT 1";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", int.Parse(SelectedYear));
        cmd.Parameters.AddWithValue("@SubjectType", QuerySubject);
        cmd.Parameters.AddWithValue("@SubjectTypeAlt", QuerySubject == "物理类" ? "理科" : "文科");
        cmd.Parameters.AddWithValue("@Score", QueryScore);

        using var reader = await cmd.ExecuteReaderAsync();
        if (await reader.ReadAsync())
        {
            return (reader.GetInt32(0), reader.GetInt32(1));
        }
        return null;
    }

    private async Task<(int CumulativeRank, int SegmentCount)?> QueryRankInfoWithoutSubjectAsync(SqliteConnection conn)
    {
        var sql = @"
            SELECT CumulativeRank, SegmentCount 
            FROM ScoreSegments 
            WHERE Year = @Year AND Score = @Score
            LIMIT 1";
        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", int.Parse(SelectedYear));
        cmd.Parameters.AddWithValue("@Score", QueryScore);
        using var reader = await cmd.ExecuteReaderAsync();
        if (await reader.ReadAsync())
        {
            return (reader.GetInt32(0), reader.GetInt32(1));
        }
        return null;
    }

    private async Task<int> QueryTotalStudentsAsync(SqliteConnection conn)
    {
        var sql = @"
            SELECT MAX(CumulativeRank) 
            FROM ScoreSegments 
            WHERE Year = @Year 
              AND (SubjectType = @SubjectType OR SubjectType = @SubjectTypeAlt)";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", int.Parse(SelectedYear));
        cmd.Parameters.AddWithValue("@SubjectType", QuerySubject);
        cmd.Parameters.AddWithValue("@SubjectTypeAlt", QuerySubject == "物理类" ? "理科" : "文科");

        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : 0;
    }

    private async Task<int> QueryControlLineAsync(SqliteConnection conn)
    {
        var sql = @"
            SELECT ControlScore 
            FROM ProvinceControlLines 
            WHERE Year = @Year 
              AND SubjectType = @SubjectType 
              AND BatchType = '本科批'
            LIMIT 1";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", int.Parse(SelectedYear));
        cmd.Parameters.AddWithValue("@SubjectType", QuerySubject);

        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : (QuerySubject == "物理类" ? 360 : 410);
    }

    private void GenerateResultDescription()
    {
        var descriptions = new List<string>();

        // 位次描述
        if (SameScoreCount > 1)
        {
            descriptions.Add($"分数 {QueryScore} 分，全省位次 {RankStart:N0} ~ {RankEnd:N0} 名");
            descriptions.Add($"同分共 {SameScoreCount} 人");
        }
        else if (CalculatedRank > 0)
        {
            descriptions.Add($"分数 {QueryScore} 分，全省位次第 {CalculatedRank:N0} 名");
        }

        // 百分比描述
        if (RankPercentile > 0)
        {
            if (RankPercentile <= 5)
                descriptions.Add($"位次前 {RankPercentile:F2}%（顶尖层次）");
            else if (RankPercentile <= 20)
                descriptions.Add($"位次前 {RankPercentile:F1}%（优秀层次）");
            else if (RankPercentile <= 50)
                descriptions.Add($"位次前 {RankPercentile:F1}%（中上层次）");
            else
                descriptions.Add($"位次前 {RankPercentile:F1}%");
        }

        // 线差描述
        if (LineDifference > 0)
        {
            descriptions.Add($"超本科线 {LineDifference} 分");
        }
        else if (LineDifference < 0)
        {
            descriptions.Add($"低于本科线 {Math.Abs(LineDifference)} 分");
        }
        else if (LineDifference == 0 && ControlLine > 0)
        {
            descriptions.Add("刚好达到本科线");
        }

        ResultDescription = string.Join("\n", descriptions);
    }

    /// <summary>
    /// 加载附近分数段（前后5分）
    /// </summary>
    private async Task LoadNearbyScoresAsync(SqliteConnection conn)
    {
        var sql = @"
            SELECT Year, Score, SegmentCount, CumulativeRank 
            FROM ScoreSegments 
            WHERE Year = @Year 
              AND (SubjectType = @SubjectType OR SubjectType = @SubjectTypeAlt)
              AND Score BETWEEN @MinScore AND @MaxScore
            ORDER BY Score DESC";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", int.Parse(SelectedYear));
        cmd.Parameters.AddWithValue("@SubjectType", QuerySubject);
        cmd.Parameters.AddWithValue("@SubjectTypeAlt", QuerySubject == "物理类" ? "理科" : "文科");
        cmd.Parameters.AddWithValue("@MinScore", QueryScore - 5);
        cmd.Parameters.AddWithValue("@MaxScore", QueryScore + 5);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            ScoreSegments.Add(new ScoreSegment
            {
                Year = reader.GetInt32(0),
                Score = reader.GetInt32(1),
                SegmentCount = reader.GetInt32(2),
                CumulativeRank = reader.GetInt32(3)
            });
        }
    }

    /// <summary>
    /// 加载完整一分段表（单独按钮触发）
    /// </summary>
    [RelayCommand]
    private async Task LoadFullTable()
    {
        ScoreSegments.Clear();

        using var conn = _databaseInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = @"
            SELECT Year, Score, SegmentCount, CumulativeRank 
            FROM ScoreSegments 
            WHERE Year = @Year AND (SubjectType = @SubjectType OR SubjectType = @SubjectTypeAlt)
            ORDER BY Score DESC";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", int.Parse(SelectedYear));
        cmd.Parameters.AddWithValue("@SubjectType", QuerySubject);
        cmd.Parameters.AddWithValue("@SubjectTypeAlt", QuerySubject == "物理类" ? "理科" : "文科");

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            ScoreSegments.Add(new ScoreSegment
            {
                Year = reader.GetInt32(0),
                Score = reader.GetInt32(1),
                SegmentCount = reader.GetInt32(2),
                CumulativeRank = reader.GetInt32(3)
            });
        }
    }


}
