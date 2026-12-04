// ============================================================================
// 数据管理视图模型
// 功能：数据查看、Excel导入、统计信息
// ============================================================================

using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using System.Collections.ObjectModel;
using System.Data;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using ExcelDataReader;
using GaokaoVolunteer.Services;
using GaokaoVolunteer.WPF.Views;

namespace GaokaoVolunteer.WPF.ViewModels;

public partial class DataManagementViewModel : ViewModelBase
{
    private readonly DatabaseInitializer _db;

    #region 常量

    private const int MAX_DISPLAY_ROWS = 500;
    private const int START_YEAR = 2014;

    #endregion

    #region 属性

    [ObservableProperty] private double _importProgress;
    [ObservableProperty] private string _importStatus = "就绪";
    [ObservableProperty] private int _universitiesCount;
    [ObservableProperty] private int _majorGroupsCount;
    [ObservableProperty] private int _majorsCount;
    [ObservableProperty] private int _scoreSegmentsCount;
    [ObservableProperty] private int _physicsScoreSegmentsCount;
    [ObservableProperty] private int _historyScoreSegmentsCount;
    [ObservableProperty] private bool _isImporting;
    [ObservableProperty] private bool _isFetching;
    [ObservableProperty] private string _fetchStatus = "就绪";
    [ObservableProperty] private int _selectedYear;
    [ObservableProperty] private ObservableCollection<int> _availableYears = new();
    [ObservableProperty] private DataTable _dataOverview = new();

    #endregion

    public DataManagementViewModel(DatabaseInitializer db)
    {
        _db = db ?? throw new ArgumentNullException(nameof(db));
        SelectedYear = DateTime.Now.Year;

        for (int y = DateTime.Now.Year; y >= START_YEAR; y--)
            AvailableYears.Add(y);

        _ = InitializeAsync();
    }

    private async Task InitializeAsync()
    {
        try { await LoadStatsAsync(); }
        catch (Exception ex) { System.Diagnostics.Trace.TraceError($"DataManagementVM初始化失败: {ex.Message}"); }
    }

    #region 数据查看

    [RelayCommand]
    private async Task ShowUniversities()
    {
        var data = await QueryToDataTableAsync("SELECT * FROM universities LIMIT @Limit",
            new SqliteParameter[] { new("@Limit", MAX_DISPLAY_ROWS) },
            new[] { "ID", "代码", "名称", "省份", "类型" });
        if (data != null)
            ShowDataWindow("院校数据", data);
    }

    [RelayCommand]
    private async Task ShowAdmissionLines()
    {
        var year = SelectedYear;
        var (sql1, par1) = BuildAdmissionLineSql(year, "物理");
        var (sql2, par2) = BuildAdmissionLineSql(year, "历史");
        await ShowTabbedWindowAsync($"投档线 ({year}年)",
            ("物理类", sql1, par1),
            ("历史类", sql2, par2));
    }

    [RelayCommand]
    private async Task ShowScoreSegments()
    {
        var year = SelectedYear;
        var (sql1, par1) = BuildScoreSegmentSql(year, "物理类", "理科");
        var (sql2, par2) = BuildScoreSegmentSql(year, "历史类", "文科");
        await ShowTabbedWindowAsync($"一分一段表 ({year}年)",
            ("物理类", sql1, par1),
            ("历史类", sql2, par2));
    }

    [RelayCommand]
    private async Task ShowAdmissionPlan2026()
    {
        var (sql1, par1) = BuildAdmissionPlanSql("物理类");
        var (sql2, par2) = BuildAdmissionPlanSql("历史类");
        await ShowTabbedWindowAsync("2026招生计划",
            ("物理类", sql1, par1),
            ("历史类", sql2, par2));
    }

    [RelayCommand]
    private async Task ShowMajorGroups()
    {
        var data = await QueryToDataTableAsync(
            "SELECT DISTINCT university_code, university_name, group_code, group_name FROM (SELECT university_code, university_name, group_code, group_name FROM heilongjiang_majors UNION ALL SELECT university_code, university_name, group_code, group_name FROM heilongjiang_majors_bak) " +
            "WHERE group_code IS NOT NULL AND group_code != '' " +
            "ORDER BY university_code, group_code LIMIT @Limit",
            new SqliteParameter[] { new("@Limit", MAX_DISPLAY_ROWS) },
            new[] { "院校代码", "院校名称", "专业组代码", "专业组名称" });
        if (data != null)
            ShowDataWindow("专业组数据", data);
    }

    [RelayCommand]
    private async Task ShowMajors()
    {
        var data = await QueryToDataTableAsync(
            "SELECT university_code, university_name, group_code, major_code, major_name, plan_count, tuition " +
            "FROM heilongjiang_majors " +
            "WHERE major_name IS NOT NULL AND major_name != '' " +
            "UNION ALL " +
            "SELECT university_code, university_name, group_code, major_code, major_name, plan_count, tuition " +
            "FROM heilongjiang_majors_bak " +
            "WHERE major_name IS NOT NULL AND major_name != '' " +
            "ORDER BY university_code, group_code LIMIT @Limit",
            new SqliteParameter[] { new("@Limit", MAX_DISPLAY_ROWS) },
            new[] { "院校代码", "院校名称", "专业组", "专业代码", "专业名称", "计划数", "学费" });
        if (data != null)
            ShowDataWindow("专业(招生计划)", data);
    }

    [RelayCommand]
    private void OpenVisualization(string view)
    {
        try
        {
            var viewName = view switch
            {
                "University" => "院校分布",
                "ScoreSegment" => "一分段趋势",
                "AdmissionLine" => "投档线分布",
                _ => "数据可视化"
            };
            var visView = App.ServiceProvider.GetRequiredService<VisualizationView>();
            var visVm = App.ServiceProvider.GetRequiredService<VisualizationViewModel>();
            visView.DataContext = visVm;
            var win = new Window
            {
                Title = viewName,
                Width = 1000,
                Height = 700,
                WindowStartupLocation = WindowStartupLocation.CenterOwner,
                Owner = Application.Current.MainWindow,
                Content = visView
            };
            win.Show();
        }
        catch (Exception ex)
        {
            MessageBox.Show($"打开可视化窗口失败：{ex.Message}", "错误",
                MessageBoxButton.OK, MessageBoxImage.Warning);
        }
    }

    [RelayCommand]
    private async Task FetchFromWeb()
    {
        IsFetching = true;
        try
        {
            await Task.Delay(500);
            FetchStatus = "网上抓取功能依赖 Python 后端服务，请参考部署文档。";
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"FetchFromWeb 失败: {ex.Message}");
            FetchStatus = $"抓取失败：{ex.Message}";
        }
        finally
        {
            IsFetching = false;
        }
    }

    [RelayCommand]
    private async Task ShowVocationalLines()
    {
        var year = SelectedYear;
        var (sql1, par1) = BuildVocationalLineSql(year, "物理类");
        var (sql2, par2) = BuildVocationalLineSql(year, "历史类");
        await ShowTabbedWindowAsync($"专科投档线 ({year}年)",
            ("物理类", sql1, par1),
            ("历史类", sql2, par2));
    }

    private static (string Sql, SqliteParameter[] Params) BuildVocationalLineSql(int year, string subjectType) =>
        ("SELECT UniversityName, GroupCode, GroupName, AdmissionScore FROM VocationalAdmissionLines WHERE Year=@year AND SubjectType=@subjectType ORDER BY AdmissionScore DESC LIMIT " + MAX_DISPLAY_ROWS,
         new SqliteParameter[] { new("@year", year), new("@subjectType", subjectType) });

    private static (string Sql, SqliteParameter[] Params) BuildAdmissionLineSql(int year, string subjectType) =>
        ("SELECT UniversityName, GroupCode, GroupName, AdmissionScore FROM AdmissionLines WHERE Year=@year AND SubjectType LIKE @pattern ORDER BY AdmissionScore DESC LIMIT " + MAX_DISPLAY_ROWS,
         new SqliteParameter[] { new("@year", year), new("@pattern", $"%{subjectType}%") });

    private static (string Sql, SqliteParameter[] Params) BuildScoreSegmentSql(int year, params string[] subjectTypes)
    {
        var parList = new List<SqliteParameter> { new("@year", year) };
        var placeholders = new List<string>();
        for (int i = 0; i < subjectTypes.Length; i++)
        {
            placeholders.Add($"@st{i}");
            parList.Add(new SqliteParameter($"@st{i}", subjectTypes[i]));
        }
        var sql = $"SELECT Score, SegmentCount, CumulativeRank FROM ScoreSegments WHERE Year=@year AND SubjectType IN ({string.Join(",", placeholders)}) ORDER BY Score DESC";
        return (sql, parList.ToArray());
    }

    private static (string Sql, SqliteParameter[] Params) BuildAdmissionPlanSql(string category) =>
        ("SELECT university_code, university_name, group_code, major_name, plan_count, tuition, subjects FROM heilongjiang_majors WHERE source=@src AND major_name!='' UNION ALL SELECT university_code, university_name, group_code, major_name, plan_count, tuition, subjects FROM heilongjiang_majors_bak WHERE source=@src AND major_name!='' ORDER BY university_code LIMIT " + MAX_DISPLAY_ROWS,
         new SqliteParameter[] { new("@src", category == "物理类" ? "physics" : "history") });

    #endregion

    #region Excel导入

    [RelayCommand]
    private async Task ImportExcel()
    {
        var dialog = new OpenFileDialog { Filter = "Excel文件|*.xlsx;*.xls", Title = "选择Excel文件" };
        if (dialog.ShowDialog() != true) return;

        try
        {
            IsImporting = true;
            ImportProgress = 0;
            ImportStatus = "读取中...";

            var result = await Task.Run(() => ProcessExcel(dialog.FileName));

            ImportProgress = 100;
            ImportStatus = result.Success ? $"✅ {result.Message}" : $"❌ {result.Message}";

            if (result.Success) await LoadStatsAsync();
        }
        catch (Exception ex)
        {
            ImportStatus = $"❌ 错误: {ex.Message}";
        }
        finally
        {
            IsImporting = false;
        }
    }

    private (bool Success, string Message) ProcessExcel(string path)
    {
        using var stream = File.OpenRead(path);
        using var reader = ExcelReaderFactory.CreateReader(stream);
        var ds = reader.AsDataSet();

        if (ds.Tables.Count == 0) return (false, "文件为空");

        var table = ds.Tables[0];
        var type = DetectFileType(Path.GetFileName(path));

        return type switch
        {
            "ScoreSegment" => ImportScoreSegment(table),
            "AdmissionLine" => ImportAdmissionLine(table),
            _ => (false, "无法识别文件类型")
        };
    }

    private static string DetectFileType(string fileName)
    {
        var fn = fileName.ToLower();
        if (fn.Contains("一分段") || fn.Contains("一分一段")) return "ScoreSegment";
        if (fn.Contains("投档线") || fn.Contains("投档分数")) return "AdmissionLine";
        return "Unknown";
    }

    private (bool Success, string Message) ImportScoreSegment(DataTable table)
    {
        var year = DateTime.Now.Year;
        var count = 0;

        using var conn = _db.CreateConnection();
        conn.Open();
        using var tx = conn.BeginTransaction();
        using var cmd = new SqliteCommand(
            "INSERT INTO ScoreSegments (Year, Province, SubjectType, Score, SegmentCount, CumulativeRank) " +
            "VALUES (@y, @p, @s, @sc, @seg, @cum)", conn);
        var pY = cmd.Parameters.Add("@y", SqliteType.Integer);
        var pP = cmd.Parameters.Add("@p", SqliteType.Text);
        var pS = cmd.Parameters.Add("@s", SqliteType.Text);
        var pSc = cmd.Parameters.Add("@sc", SqliteType.Integer);
        var pSeg = cmd.Parameters.Add("@seg", SqliteType.Integer);
        var pCum = cmd.Parameters.Add("@cum", SqliteType.Integer);

        for (int i = 1; i < table.Rows.Count; i++)
        {
            var row = table.Rows[i];
            if (!TryParseInt(row[0], out int score)) continue;
            if (!TryParseInt(row[1], out int segCount)) continue;
            if (!TryParseInt(row[2], out int cumRank)) continue;

            pY.Value = year;
            pP.Value = "黑龙江省";
            pS.Value = "物理类";
            pSc.Value = score;
            pSeg.Value = segCount;
            pCum.Value = cumRank;
            cmd.ExecuteNonQuery();
            count++;
        }

        tx.Commit();
        return (true, $"导入 {count} 条一分一段数据");
    }

    private (bool Success, string Message) ImportAdmissionLine(DataTable table)
    {
        var year = DateTime.Now.Year;
        var count = 0;

        using var conn = _db.CreateConnection();
        conn.Open();
        using var tx = conn.BeginTransaction();
        using var cmd = new SqliteCommand(
            "INSERT INTO AdmissionLines (Year, Province, SubjectType, UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore) " +
            "VALUES (@y, '黑龙江省', '物理类', @uc, @un, @gc, @gn, @s)", conn);
        var pY = cmd.Parameters.Add("@y", SqliteType.Integer);
        var pUc = cmd.Parameters.Add("@uc", SqliteType.Text);
        var pUn = cmd.Parameters.Add("@un", SqliteType.Text);
        var pGc = cmd.Parameters.Add("@gc", SqliteType.Text);
        var pGn = cmd.Parameters.Add("@gn", SqliteType.Text);
        var pS = cmd.Parameters.Add("@s", SqliteType.Integer);

        for (int i = 1; i < table.Rows.Count; i++)
        {
            var row = table.Rows[i];
            var uniCode = row[0]?.ToString()?.Trim() ?? "";
            var uniName = row[1]?.ToString()?.Trim() ?? "";
            var groupCode = row[2]?.ToString()?.Trim() ?? "";
            var groupName = row[3]?.ToString()?.Trim() ?? "";

            if (!TryParseInt(row[4], out int score)) continue;

            pY.Value = year;
            pUc.Value = uniCode;
            pUn.Value = uniName;
            pGc.Value = groupCode;
            pGn.Value = groupName;
            pS.Value = score;
            cmd.ExecuteNonQuery();
            count++;
        }

        tx.Commit();
        return (true, $"导入 {count} 条投档线数据");
    }

    private static bool TryParseInt(object? value, out int result)
    {
        result = 0;
        return value != null && int.TryParse(value.ToString(), out result);
    }

    #endregion

    #region 统计信息

    [RelayCommand]
    private async Task LoadStatsAsync()
    {
        try
        {
            using var conn = _db.CreateConnection();
            await conn.OpenAsync();

            UniversitiesCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM universities");
            MajorGroupsCount = await QueryCountAsync(conn, "SELECT COUNT(DISTINCT university_code || '|' || group_code) FROM (SELECT university_code, group_code FROM heilongjiang_majors WHERE group_code IS NOT NULL AND group_code != '' UNION ALL SELECT university_code, group_code FROM heilongjiang_majors_bak WHERE group_code IS NOT NULL AND group_code != '')");
            MajorsCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM (SELECT 1 FROM heilongjiang_majors UNION ALL SELECT 1 FROM heilongjiang_majors_bak)");
            PhysicsScoreSegmentsCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM ScoreSegments WHERE SubjectType IN ('物理类','理科')");
            HistoryScoreSegmentsCount = await QueryCountAsync(conn, "SELECT COUNT(*) FROM ScoreSegments WHERE SubjectType IN ('历史类','文科')");
            ScoreSegmentsCount = PhysicsScoreSegmentsCount + HistoryScoreSegmentsCount;

            RefreshDataOverview(conn);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"LoadStatsAsync 失败: {ex.Message}");
            ImportStatus = $"❌ 统计加载失败: {ex.Message}";
        }
    }

    private void RefreshDataOverview(SqliteConnection conn)
    {
        var data = new DataTable();
        data.Columns.Add("数据表", typeof(string));
        data.Columns.Add("科类", typeof(string));

        // 从数据库动态获取年份范围
        using var yearCmd = new SqliteCommand(
            "SELECT MIN(Year), MAX(Year) FROM ScoreSegments", conn);
        using var yearReader = yearCmd.ExecuteReader();
        int minYear = yearReader.Read() && !yearReader.IsDBNull(0) ? yearReader.GetInt32(0) : 2020;
        int maxYear = yearReader.IsDBNull(1) ? DateTime.Now.Year : yearReader.GetInt32(1);
        var years = Enumerable.Range(minYear, maxYear - minYear + 1).ToArray();
        foreach (var y in years)
            data.Columns.Add($"{y}年", typeof(string));

        // ScoreSegments (no subject split needed)
        AddTableRows(data, conn, "一分段", "ScoreSegments", years, null);

        // AdmissionLines by subject
        AddTableRows(data, conn, "本科投档线", "AdmissionLines", years, null);
        AddTableRows(data, conn, "  历史类", "AdmissionLines", years, "历史类");
        AddTableRows(data, conn, "  物理类", "AdmissionLines", years, "物理类");

        // ProvinceControlLines (no subject split)
        AddTableRows(data, conn, "省控线", "ProvinceControlLines", years, null);

        // MajorAdmissionLines (no subject split, 2020 only)
        AddTableRows(data, conn, "专业投档线", "MajorAdmissionLines", years, null);

        // VocationalAdmissionLines by subject
        AddTableRows(data, conn, "专科投档线", "VocationalAdmissionLines", years, null);
        AddTableRows(data, conn, "  历史类", "VocationalAdmissionLines", years, "历史类");
        AddTableRows(data, conn, "  物理类", "VocationalAdmissionLines", years, "物理类");

        // VocationalMajors (2025 only)
        AddTableRows(data, conn, "专科专业计划", "VocationalMajors", years, null);

        // Zero-score warning
        using (var cmd = new SqliteCommand("SELECT Year, COUNT(*) FROM VocationalAdmissionLines WHERE AdmissionScore=0 GROUP BY Year ORDER BY Year", conn))
        using (var reader = cmd.ExecuteReader())
        {
            var zeroYears = new Dictionary<int, int>();
            while (reader.Read())
                zeroYears[reader.GetInt32(0)] = reader.GetInt32(1);
            if (zeroYears.Count > 0)
            {
                var row = data.NewRow();
                row["数据表"] = "⚠️ 专科0分";
                row["科类"] = "";
                for (int i = 0; i < years.Length; i++)
                    row[$"{years[i]}年"] = zeroYears.TryGetValue(years[i], out int z) ? $"{z}条" : "";
                data.Rows.Add(row);
            }
        }

        DataOverview = data;
    }

    private static readonly HashSet<string> SafeTableNames = new(StringComparer.OrdinalIgnoreCase)
    {
        "ScoreSegments", "AdmissionLines", "ProvinceControlLines",
        "UniversityTags", "MajorAdmissionLines",
        "VocationalAdmissionLines", "VocationalMajors", "universities"
    };

    private static void AddTableRows(DataTable data, SqliteConnection conn, string label, string table, int[] years, string? subjectFilter)
    {
        if (!SafeTableNames.Contains(table))
            throw new ArgumentException($"Table '{table}' is not allowed for query.", nameof(table));

        var row = data.NewRow();
        row["数据表"] = label;

        string sql = subjectFilter != null
            ? $"SELECT Year, COUNT(*) FROM {table} WHERE SubjectType=@subject GROUP BY Year ORDER BY Year"
            : $"SELECT Year, COUNT(*) FROM {table} GROUP BY Year ORDER BY Year";

        using var cmd = new SqliteCommand(sql, conn);
        if (subjectFilter != null)
            cmd.Parameters.AddWithValue("@subject", subjectFilter);
        using var reader = cmd.ExecuteReader();
        var yearCounts = new Dictionary<int, int>();
        while (reader.Read())
            yearCounts[reader.GetInt32(0)] = reader.GetInt32(1);

        row["科类"] = subjectFilter ?? "";
        for (int i = 0; i < years.Length; i++)
        {
            int y = years[i];
            var col = $"{y}年";
            row[col] = yearCounts.TryGetValue(y, out int cnt) ? cnt.ToString("N0") : "—";
        }
        data.Rows.Add(row);
    }

    #endregion

    #region 辅助方法

    private void ShowDataWindow(string title, DataTable data)
    {
        var win = new Window
        {
            Title = title,
            Width = 1000,
            Height = 700,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = Application.Current.MainWindow
        };

        var grid = CreateDataGrid(data);
        var status = new TextBlock
        {
            Text = $"共 {data.Rows.Count} 条",
            Margin = new Thickness(8),
            Foreground = Brushes.Gray
        };

        win.Content = new StackPanel { Children = { grid, status } };
        win.Show();
    }

    private async Task ShowDataWindowAsync(string title, string sql, params string[] headers)
    {
        var data = await QueryToDataTableAsync(sql, null, headers);
        if (data == null) return;
        ShowDataWindow(title, data);
    }

    private async Task ShowTabbedWindowAsync(string title, (string Tab, string Sql, SqliteParameter[]? Params) tab1, (string Tab, string Sql, SqliteParameter[]? Params) tab2)
    {
        var win = new Window
        {
            Title = title,
            Width = 1000,
            Height = 750,
            WindowStartupLocation = WindowStartupLocation.CenterOwner,
            Owner = Application.Current.MainWindow
        };

        win.Content = new TextBlock
        {
            Text = "⏳ 加载中...",
            FontSize = 16,
            HorizontalAlignment = System.Windows.HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center
        };
        win.Show();

        var data1Task = QueryToDataTableAsync(tab1.Sql, tab1.Params);
        var data2Task = QueryToDataTableAsync(tab2.Sql, tab2.Params);
        await Task.WhenAll(data1Task, data2Task);

        var tabs = new TabControl();
        tabs.Items.Add(CreateTab(tab1.Tab, await data1Task));
        tabs.Items.Add(CreateTab(tab2.Tab, await data2Task));
        win.Content = tabs;
    }

    private async Task<DataTable?> QueryToDataTableAsync(string sql, SqliteParameter[]? parameters = null, string[]? headers = null)
    {
        var data = new DataTable();

        try
        {
            using var conn = _db.CreateConnection();
            await conn.OpenAsync();
            using var cmd = new SqliteCommand(sql, conn);
            if (parameters != null)
                cmd.Parameters.AddRange(parameters);
            using var reader = await cmd.ExecuteReaderAsync();

            for (int i = 0; i < reader.FieldCount; i++)
                data.Columns.Add(headers != null && i < headers.Length ? headers[i] : reader.GetName(i));

            while (await reader.ReadAsync())
            {
                var row = data.NewRow();
                for (int i = 0; i < reader.FieldCount; i++)
                    row[i] = reader.IsDBNull(i) ? "" : reader.GetValue(i);
                data.Rows.Add(row);
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"QueryToDataTableAsync 失败: {ex.Message}");
            return null;
        }

        return data;
    }

    private TabItem CreateTab(string title, DataTable? data)
    {
        data ??= new DataTable();
        var countText = data.Rows.Count >= MAX_DISPLAY_ROWS ? $"显示前{MAX_DISPLAY_ROWS}条" : $"共{data.Rows.Count}条";

        return new TabItem
        {
            Header = title,
            Content = new StackPanel
            {
                Children =
                {
                    CreateDataGrid(data),
                    new TextBlock { Text = countText, Margin = new Thickness(8), Foreground = Brushes.Gray }
                }
            }
        };
    }

    private DataGrid CreateDataGrid(DataTable data)
    {
        var grid = new DataGrid
        {
            IsReadOnly = true,
            AutoGenerateColumns = false,
            FontSize = 14,
            RowHeight = 36,
            ItemsSource = data.DefaultView,
            EnableRowVirtualization = true,
            EnableColumnVirtualization = true,
            AlternatingRowBackground = new SolidColorBrush(Color.FromArgb(15, 0, 0, 0)),
            CanUserSortColumns = true
        };

        foreach (DataColumn col in data.Columns)
        {
            grid.Columns.Add(new DataGridTextColumn
            {
                Header = col.ColumnName,
                Binding = new System.Windows.Data.Binding(col.ColumnName),
                Width = DataGridLength.Auto
            });
        }

        return grid;
    }

    #endregion
}
