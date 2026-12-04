// ============================================================================
// 首页视图模型
// 功能：统计数据展示、快速导航
// ============================================================================

using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using System.Collections.ObjectModel;
using GaokaoVolunteer.Services;
using GaokaoVolunteer.WPF.Views;
using Microsoft.Data.Sqlite;

namespace GaokaoVolunteer.WPF.ViewModels;

public partial class DashboardViewModel : ViewModelBase
{
    private readonly DatabaseInitializer _db;

    #region 属性

    [ObservableProperty] private int _universityCount;
    [ObservableProperty] private int _majorCount;
    [ObservableProperty] private int _studentCount;
    [ObservableProperty] private int _planCount;
    [ObservableProperty] private int _physicsCount;
    [ObservableProperty] private int _historyCount;
    [ObservableProperty] private int _physicsUniversityCount;
    [ObservableProperty] private int _historyUniversityCount;
    [ObservableProperty] private int _admissionLineCount;
    [ObservableProperty] private ObservableCollection<RecentActivity> _recentActivities = new();

    public Action<string>? Navigate { get; set; }

    #endregion

    #region 构造函数

    public DashboardViewModel(DatabaseInitializer db)
    {
        _db = db ?? throw new ArgumentNullException(nameof(db));
        _ = LoadDataAsync();
    }

    #endregion

    #region 导航命令

    [RelayCommand] private void NavigateToScoreQuery() => Navigate?.Invoke("ScoreQuery");
    [RelayCommand] private void NavigateToRecommendation() => Navigate?.Invoke("Recommendation");
    [RelayCommand] private void NavigateToDataManagement() => Navigate?.Invoke("DataManagement");

    [RelayCommand]
    private void OpenMbtiTest()
    {
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo
            {
                FileName = "https://www.16personalities.com/ch",
                UseShellExecute = true
            });
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"打开 MBTI 链接失败: {ex.Message}");
        }
    }

    [RelayCommand]
    private void OpenUniversityBrowser() => new UniversityBrowserWindow().Show();

    #endregion

    #region 数据加载

    [RelayCommand]
    private async Task RefreshData() => await LoadDataAsync();

    private async Task LoadDataAsync()
    {
        try
        {
            using var conn = _db.CreateConnection();
            await conn.OpenAsync();

            // 批量查询统计数据
            UniversityCount = await QueryCountAsync(conn, "SELECT COUNT(DISTINCT university_code) FROM (SELECT university_code FROM heilongjiang_majors UNION ALL SELECT university_code FROM heilongjiang_majors_bak)");
            MajorCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM (SELECT 1 FROM heilongjiang_majors UNION ALL SELECT 1 FROM heilongjiang_majors_bak)");
            PhysicsCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM (SELECT 1 FROM heilongjiang_majors WHERE source LIKE '%physics%' UNION ALL SELECT 1 FROM heilongjiang_majors_bak WHERE source LIKE '%physics%')");
            HistoryCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM (SELECT 1 FROM heilongjiang_majors WHERE source LIKE '%history%' UNION ALL SELECT 1 FROM heilongjiang_majors_bak WHERE source LIKE '%history%')");
            PhysicsUniversityCount = await QueryCountAsync(conn, "SELECT COUNT(DISTINCT university_code) FROM (SELECT university_code FROM heilongjiang_majors WHERE source LIKE '%physics%' UNION ALL SELECT university_code FROM heilongjiang_majors_bak WHERE source LIKE '%physics%')");
            HistoryUniversityCount = await QueryCountAsync(conn, "SELECT COUNT(DISTINCT university_code) FROM (SELECT university_code FROM heilongjiang_majors WHERE source LIKE '%history%' UNION ALL SELECT university_code FROM heilongjiang_majors_bak WHERE source LIKE '%history%')");
            AdmissionLineCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM AdmissionLines");
            StudentCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM users");
            PlanCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM volunteer_schemes");

            // 加载最近活动
            await LoadRecentActivitiesAsync(conn);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"Dashboard 数据加载失败: {ex.Message}");
            SetDefaultValues();
        }
    }

    private async Task LoadRecentActivitiesAsync(SqliteConnection conn)
    {
        try
        {
            using var cmd = new SqliteCommand(
                "SELECT Year FROM ScoreSegments GROUP BY Year ORDER BY Year DESC LIMIT 3", conn);
            using var reader = await cmd.ExecuteReaderAsync();

            while (await reader.ReadAsync())
            {
                RecentActivities.Add(new RecentActivity
                {
                    Description = $"导入 {reader.GetInt32(0)} 年一分一段表",
                    Type = "数据导入"
                });
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"加载最近活动失败: {ex.Message}");
            RecentActivities.Add(new RecentActivity { Description = "系统初始化完成", Type = "系统" });
        }
    }

    private void SetDefaultValues()
    {
        UniversityCount = 0;
        MajorCount = 0;
        PhysicsCount = 0;
        HistoryCount = 0;
    }

    #endregion
}

public class RecentActivity
{
    public string Description { get; set; } = "";
    public string Type { get; set; } = "";
}
