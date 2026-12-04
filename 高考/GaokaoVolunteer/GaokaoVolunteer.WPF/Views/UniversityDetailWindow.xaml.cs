using System.Collections.ObjectModel;
using System.Windows;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using GaokaoVolunteer.Services;

namespace GaokaoVolunteer.WPF.Views;

public partial class UniversityDetailWindow : Window
{
    private readonly DatabaseInitializer _db;
    private readonly string _universityCode;
    private readonly string _universityName;

    public UniversityDetailWindow(string universityCode, string universityName)
    {
        InitializeComponent();
        _db = App.ServiceProvider.GetRequiredService<DatabaseInitializer>();
        _universityCode = universityCode;
        _universityName = universityName;
        Title = $"院校详情 - {universityName}";
        Loaded += async (_, _) => await LoadDataAsync();
    }

    /// <summary>加载院校详情数据（标签、历年分数、专业）</summary>
    private async Task LoadDataAsync()
    {
        try
        {
            await using var conn = _db.CreateConnection();
            await conn.OpenAsync();

            UniversityNameText.Text = _universityName;
            UniversityCodeText.Text = $"（代码：{_universityCode}）";

            await LoadTagsAsync(conn);
            await LoadScoresAsync(conn);
            await LoadMajorsAsync(conn);
        }
        catch (Exception ex)
        {
            MessageBox.Show($"加载院校详情失败：{ex.Message}", "错误",
                MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    /// <summary>加载院校标签（985/211/双一流、所在地、排名）</summary>
    private async Task LoadTagsAsync(SqliteConnection conn)
    {
        using var cmd = new SqliteCommand(
            "SELECT Level985, Level211, DoubleFirstClass, Province, City, UniversityType, SoftRank FROM UniversityTags WHERE UniversityCode = @code", conn);
        cmd.Parameters.AddWithValue("@code", _universityCode);

        using var reader = await cmd.ExecuteReaderAsync();
        if (await reader.ReadAsync())
        {
            var is985 = !reader.IsDBNull(0) && reader.GetInt32(0) == 1;
            var is211 = !reader.IsDBNull(1) && reader.GetInt32(1) == 1;
            var isDfc = !reader.IsDBNull(2) && reader.GetInt32(2) == 1;
            var province = reader.IsDBNull(3) ? "" : reader.GetString(3);
            var city = reader.IsDBNull(4) ? "" : reader.GetString(4);
            var type = reader.IsDBNull(5) ? "" : reader.GetString(5);
            var rank = reader.IsDBNull(6) ? 0 : reader.GetInt32(6);

            Tag985.Visibility = is985 ? Visibility.Visible : Visibility.Collapsed;
            Tag211.Visibility = is211 ? Visibility.Visible : Visibility.Collapsed;
            TagDoubleFirstClass.Visibility = isDfc ? Visibility.Visible : Visibility.Collapsed;

            var parts = new List<string>();
            if (!string.IsNullOrEmpty(province)) parts.Add(province);
            if (!string.IsNullOrEmpty(city)) parts.Add(city);
            if (!string.IsNullOrEmpty(type)) parts.Add(type);
            if (rank > 0) parts.Add($"软科排名 #{rank}");
            InfoText.Text = string.Join(" · ", parts);
        }
    }

    /// <summary>加载历年投档线数据</summary>
    private async Task LoadScoresAsync(SqliteConnection conn)
    {
        var scores = new List<(int Year, int Score)>();

        using var cmd = new SqliteCommand(
            "SELECT Year, AdmissionScore FROM AdmissionLines WHERE UniversityCode = @code AND AdmissionScore > 0 ORDER BY Year", conn);
        cmd.Parameters.AddWithValue("@code", _universityCode);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
            scores.Add((reader.GetInt32(0), reader.GetInt32(1)));

        if (scores.Count > 0)
        {
            ScoreList.ItemsSource = scores;
            NoScoreText.Visibility = Visibility.Collapsed;
        }
        else
        {
            NoScoreText.Visibility = Visibility.Visible;
        }
    }

    /// <summary>加载该院校可选专业列表</summary>
    private async Task LoadMajorsAsync(SqliteConnection conn)
    {
        var majors = new ObservableCollection<MajorDetail>();

        using var cmd = new SqliteCommand(
            "SELECT group_code, group_name, major_code, major_name, plan_count, tuition FROM heilongjiang_majors WHERE university_code = @code AND major_name IS NOT NULL AND major_name != '' UNION ALL SELECT group_code, group_name, major_code, major_name, plan_count, tuition FROM heilongjiang_majors_bak WHERE university_code = @code AND major_name IS NOT NULL AND major_name != '' ORDER BY group_code, major_code", conn);
        cmd.Parameters.AddWithValue("@code", _universityCode);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            majors.Add(new MajorDetail
            {
                GroupName = reader.IsDBNull(1) ? (reader.IsDBNull(0) ? "" : reader.GetString(0)) : reader.GetString(1),
                MajorCode = reader.IsDBNull(2) ? "" : reader.GetString(2),
                MajorName = reader.IsDBNull(3) ? "" : reader.GetString(3),
                PlanCount = reader.IsDBNull(4) ? "0" : reader.GetString(4),
                Tuition = reader.IsDBNull(5) ? "-" : reader.GetString(5)
            });
        }

        MajorsGrid.ItemsSource = majors;
    }

    private void CloseBtn_Click(object sender, RoutedEventArgs e) => Close();
}

public class MajorDetail
{
    public string GroupName { get; set; } = "";
    public string MajorCode { get; set; } = "";
    public string MajorName { get; set; } = "";
    public string PlanCount { get; set; } = "";
    public string Tuition { get; set; } = "";
}
