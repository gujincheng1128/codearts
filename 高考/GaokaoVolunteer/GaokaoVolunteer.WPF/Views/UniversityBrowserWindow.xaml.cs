using System.Collections.ObjectModel;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using GaokaoVolunteer.Services;

namespace GaokaoVolunteer.WPF.Views;

public partial class UniversityBrowserWindow : Window
{
    private readonly DatabaseInitializer _db;
    private readonly ObservableCollection<UniversityRow> _all = new();
    private readonly ObservableCollection<UniversityRow> _view = new();

    public UniversityBrowserWindow()
    {
        InitializeComponent();
        _db = App.ServiceProvider.GetRequiredService<DatabaseInitializer>();
        UniversityGrid.ItemsSource = _view;
        Loaded += async (_, _) => await LoadAsync();
    }

    private async Task LoadAsync()
    {
        try
        {
            await using var conn = _db.CreateConnection();
            await conn.OpenAsync();

            const string sql = @"
                SELECT university_code, university_name,
                       COUNT(DISTINCT group_code) AS group_count,
                       COUNT(*) AS major_count,
                       SUM(CAST(plan_count AS INTEGER)) AS plan_count
                 FROM heilongjiang_majors
                 WHERE university_code IS NOT NULL AND university_code != ''
                 GROUP BY university_code, university_name
                 UNION ALL
                 SELECT university_code, university_name,
                        COUNT(DISTINCT group_code) AS group_count,
                        COUNT(*) AS major_count,
                        SUM(CAST(plan_count AS INTEGER)) AS plan_count
                 FROM heilongjiang_majors_bak
                 WHERE university_code IS NOT NULL AND university_code != ''
                 GROUP BY university_code, university_name
                 ORDER BY university_code";

            using var cmd = new SqliteCommand(sql, conn);
            using var reader = await cmd.ExecuteReaderAsync();
            _all.Clear();
            while (await reader.ReadAsync())
            {
                _all.Add(new UniversityRow
                {
                    UniversityCode = reader.GetString(0),
                    UniversityName = reader.GetString(1),
                    GroupCount = reader.GetInt32(2),
                    MajorCount = reader.GetInt32(3),
                    PlanCount = reader.IsDBNull(4) ? 0 : reader.GetInt32(4)
                });
            }
            ApplyFilter();
        }
        catch (Exception ex)
        {
            MessageBox.Show($"加载院校数据失败：{ex.Message}", "错误",
                MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    private void SearchBox_TextChanged(object sender, TextChangedEventArgs e) => ApplyFilter();
    private void SubjectFilter_SelectionChanged(object sender, SelectionChangedEventArgs e) => ApplyFilter();

    private void ApplyFilter()
    {
        var keyword = (SearchBox?.Text ?? "").Trim();
        var subject = (SubjectFilter?.SelectedItem as ComboBoxItem)?.Content?.ToString() ?? "全部";

        var query = _all.Where(u =>
            string.IsNullOrEmpty(keyword) ||
            u.UniversityName.Contains(keyword, StringComparison.OrdinalIgnoreCase) ||
            u.UniversityCode.Contains(keyword, StringComparison.OrdinalIgnoreCase));

        _view.Clear();
        foreach (var u in query) _view.Add(u);
        if (CountLabel != null)
            CountLabel.Text = $"共 {_view.Count} 所院校（科类：{subject}）";
    }

    private void CloseBtn_Click(object sender, RoutedEventArgs e) => Close();
}

public class UniversityRow
{
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public int GroupCount { get; set; }
    public int MajorCount { get; set; }
    public int PlanCount { get; set; }
    public string Province { get; set; } = "黑龙江";
}
