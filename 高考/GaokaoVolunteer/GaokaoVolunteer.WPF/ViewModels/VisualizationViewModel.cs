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

public partial class VisualizationViewModel : ObservableObject
{
    private readonly DatabaseInitializer _dbInitializer;

    [ObservableProperty]
    private string _selectedChartType = "分数分布";

    [ObservableProperty]
    private string _selectedProvince = "黑龙江省";

    [ObservableProperty]
    private string _selectedYear = "2025";

    // LiveCharts2 Axes
    [ObservableProperty] private Axis[] _xAxes =
    {
        new Axis { Name = "分数", LabelsRotation = -45, TextSize = 10 }
    };

    [ObservableProperty] private Axis[] _yAxes =
    {
        new Axis { Name = "人数", TextSize = 12 }
    };

    [ObservableProperty]
    private ObservableCollection<ISeries> _scoreDistributionSeries = new();

    [ObservableProperty]
    private ObservableCollection<ISeries> _universityStatsSeries = new();

    public VisualizationViewModel(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
        _ = InitializeAsync();
    }

    private async Task InitializeAsync()
    {
        try { await LoadChartDataAsync(); }
        catch (Exception ex) { System.Diagnostics.Trace.TraceError($"VisualizationVM初始化失败: {ex.Message}"); }
    }

    private async Task LoadChartDataAsync()
    {
        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            // 加载物理类一分一段数据
            var physicsData = new List<(int Score, int Count)>();
            try
            {
                using var cmd = new SqliteCommand(
                    "SELECT Score, SegmentCount FROM ScoreSegments WHERE SubjectType IN ('物理类','理科') AND Year = @Year ORDER BY Score", connection);
                cmd.Parameters.AddWithValue("@Year", int.TryParse(SelectedYear, out var y) ? y : DateTime.Now.Year);
                using var reader = await cmd.ExecuteReaderAsync();
                while (await reader.ReadAsync())
                    physicsData.Add((reader.GetInt32(0), reader.GetInt32(1)));
            }
            catch (Exception ex) { System.Diagnostics.Trace.TraceWarning($"加载物理类数据失败: {ex.Message}"); }

            // 加载历史类一分一段数据
            var historyData = new List<(int Score, int Count)>();
            try
            {
                using var cmd = new SqliteCommand(
                    "SELECT Score, SegmentCount FROM ScoreSegments WHERE SubjectType IN ('历史类','文科') AND Year = @Year ORDER BY Score", connection);
                cmd.Parameters.AddWithValue("@Year", int.TryParse(SelectedYear, out var y) ? y : DateTime.Now.Year);
                using var reader = await cmd.ExecuteReaderAsync();
                while (await reader.ReadAsync())
                    historyData.Add((reader.GetInt32(0), reader.GetInt32(1)));
            }
            catch (Exception ex) { System.Diagnostics.Trace.TraceWarning($"加载历史类数据失败: {ex.Message}"); }

            var series = new ObservableCollection<ISeries>();

            if (physicsData.Count > 0)
            {
                series.Add(new LineSeries<int>
                {
                    Name = "物理类",
                    Values = physicsData.Select(d => d.Count).ToArray(),
                    Fill = null,
                    Stroke = new SolidColorPaint(new SKColor(33, 150, 243)),
                    GeometrySize = 0
                });
            }

            if (historyData.Count > 0)
            {
                series.Add(new LineSeries<int>
                {
                    Name = "历史类",
                    Values = historyData.Select(d => d.Count).ToArray(),
                    Fill = null,
                    Stroke = new SolidColorPaint(new SKColor(233, 30, 99)),
                    GeometrySize = 0
                });
            }

            if (series.Count > 0)
            {
                var allScores = physicsData.Count > 0 ? physicsData : historyData;
                XAxes = new Axis[]
                {
                    new Axis
                    {
                        Name = "分数",
                        Labels = allScores.Select(d => d.Score.ToString()).ToArray(),
                        LabelsRotation = -45,
                        TextSize = 10,
                        SeparatorsPaint = new SolidColorPaint(new SKColor(200, 200, 200))
                    }
                };
            }

            ScoreDistributionSeries = series;

            // 院校统计饼图
            var pieSeries = new ObservableCollection<ISeries>();
            var typeCounts = new Dictionary<string, int>();
            try
            {
                using var cmd = new SqliteCommand(
                    "SELECT Level, COUNT(*) FROM universities GROUP BY Level", connection);
                using var reader = await cmd.ExecuteReaderAsync();
                while (await reader.ReadAsync())
                {
                    var level = reader.IsDBNull(0) ? "未知" : reader.GetString(0);
                    if (string.IsNullOrWhiteSpace(level)) level = "未知";
                    typeCounts[level] = reader.GetInt32(1);
                }
            }
            catch (Exception ex) { System.Diagnostics.Trace.TraceWarning($"加载院校类型统计失败: {ex.Message}"); }

            var colors = new[]
            {
                new SKColor(33, 150, 243), new SKColor(76, 175, 80),
                new SKColor(255, 152, 0), new SKColor(156, 39, 176), new SKColor(244, 67, 54)
            };
            int colorIdx = 0;
            foreach (var kvp in typeCounts)
            {
                pieSeries.Add(new PieSeries<int>
                {
                    Name = kvp.Key,
                    Values = new[] { kvp.Value },
                    Fill = new SolidColorPaint(new SKColor(colors[colorIdx % colors.Length].Red, colors[colorIdx % colors.Length].Green, colors[colorIdx % colors.Length].Blue))
                });
                colorIdx++;
            }

            UniversityStatsSeries = pieSeries;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"加载图表数据失败: {ex.Message}");
            System.Windows.MessageBox.Show($"加载图表数据失败：{ex.Message}", "错误",
                System.Windows.MessageBoxButton.OK, System.Windows.MessageBoxImage.Warning);
        }
    }

    [RelayCommand]
    private async Task RefreshChart()
    {
        await LoadChartDataAsync();
    }

    [RelayCommand]
    private void ExportChart()
    {
        try
        {
            var dialog = new Microsoft.Win32.SaveFileDialog
            {
                Filter = "PNG 图片|*.png",
                FileName = $"分数分布_{DateTime.Now:yyyyMMdd_HHmmss}.png",
                Title = "导出图表"
            };
            if (dialog.ShowDialog() != true) return;

            ExportChartToFile(dialog.FileName);
        }
        catch (Exception ex)
        {
            System.Windows.MessageBox.Show($"导出失败：{ex.Message}",
                "错误", System.Windows.MessageBoxButton.OK, System.Windows.MessageBoxImage.Warning);
        }
    }

    private void ExportChartToFile(string filePath)
    {
        int width = 1200, height = 600;
        using var bitmap = new SKBitmap(width, height);
        using var canvas = new SKCanvas(bitmap);
        canvas.Clear(SKColors.White);

        using var titlePaint = new SKPaint
        {
            Color = SKColors.Black,
            TextSize = 20,
            IsAntialias = true,
            Typeface = SKTypeface.FromFamilyName("Microsoft YaHei")
        };
        canvas.DrawText("分数分布图（物理类 vs 历史类）", 20, 30, titlePaint);

        using var axisPaint = new SKPaint
        {
            Color = SKColors.Gray,
            StrokeWidth = 1,
            IsAntialias = true
        };
        using var labelPaint = new SKPaint
        {
            Color = SKColors.DarkGray,
            TextSize = 10,
            IsAntialias = true
        };

        int chartLeft = 60, chartRight = width - 20;
        int chartTop = 60, chartBottom = height - 40;
        canvas.DrawLine(chartLeft, chartBottom, chartRight, chartBottom, axisPaint);
        canvas.DrawLine(chartLeft, chartTop, chartLeft, chartBottom, axisPaint);

        int seriesIdx = 0;
        var palette = new[] { SKColors.Blue, SKColors.DeepPink, SKColors.Orange, SKColors.Green };
        foreach (var series in ScoreDistributionSeries)
        {
            if (series is not LineSeries<int> line || line.Values == null) continue;
            var color = palette[seriesIdx % palette.Length];

            using var linePaint = new SKPaint
            {
                Color = color,
                StrokeWidth = 2,
                IsAntialias = true,
                Style = SKPaintStyle.Stroke
            };
            using var dotPaint = new SKPaint
            {
                Color = color,
                IsAntialias = true
            };

            var values = line.Values?.Select(v => v is int i ? i : Convert.ToInt32(v)).ToList() ?? new List<int>();
            if (values.Count == 0) { seriesIdx++; continue; }
            int maxVal = Math.Max(1, values.Max());
            int stepX = values.Count > 1 ? (chartRight - chartLeft) / (values.Count - 1) : 0;

            SKPoint? prev = null;
            for (int i = 0; i < values.Count; i++)
            {
                float x = chartLeft + i * stepX;
                float y = chartBottom - (values[i] / (float)maxVal) * (chartBottom - chartTop);
                var pt = new SKPoint(x, y);
                if (prev.HasValue) canvas.DrawLine(prev.Value, pt, linePaint);
                canvas.DrawCircle(pt, 3, dotPaint);
                prev = pt;
            }
            canvas.DrawText(line.Name ?? $"系列{seriesIdx + 1}",
                chartLeft + 10, chartTop + 20 + seriesIdx * 18, labelPaint);
            seriesIdx++;
        }

        using var image = SKImage.FromBitmap(bitmap);
        using var data = image.Encode(SKEncodedImageFormat.Png, 100);
        using var stream = System.IO.File.Create(filePath);
        data.SaveTo(stream);

        System.Windows.MessageBox.Show($"图表已导出到：\n{filePath}",
            "导出成功", System.Windows.MessageBoxButton.OK, System.Windows.MessageBoxImage.Information);
    }
}
