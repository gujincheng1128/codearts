using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using GaokaoVolunteer.Services;

namespace GaokaoVolunteer.WPF.ViewModels;

public partial class SettingsViewModel : ObservableObject
{
    private readonly DatabaseInitializer _dbInitializer;

    [ObservableProperty]
    private string _databasePath = DatabaseInitializer.GetDefaultDatabasePath();

    [ObservableProperty]
    private string _pythonApiUrl = "http://localhost:8000";

    [ObservableProperty]
    private bool _autoUpdate = true;

    [ObservableProperty]
    private string _theme = "Light";

    [ObservableProperty]
    private string _connectionStatus = "未测试";

    public SettingsViewModel(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
        _ = LoadSettingsAsync();
    }

    [RelayCommand]
    private async Task LoadSettingsAsync()
    {
        try
        {
            var configDir = AppContext.BaseDirectory;
            var configPath = System.IO.Path.Combine(configDir, "settings.json");
            if (!System.IO.File.Exists(configPath)) return;

            var json = await System.IO.File.ReadAllTextAsync(configPath);
            var settings = System.Text.Json.JsonSerializer.Deserialize<SettingsData>(json);
            if (settings == null) return;

            DatabasePath = settings.DatabasePath ?? DatabaseInitializer.GetDefaultDatabasePath();
            PythonApiUrl = settings.PythonApiUrl ?? "http://localhost:8000";
            AutoUpdate = settings.AutoUpdate;
            Theme = settings.Theme ?? "Light";
            ConnectionStatus = "✅ 设置已加载";
        }
        catch (Exception ex)
        {
            ConnectionStatus = $"⚠️ 加载设置失败: {ex.Message}";
        }
    }

    private class SettingsData
    {
        public string? DatabasePath { get; set; }
        public string? PythonApiUrl { get; set; }
        public bool AutoUpdate { get; set; }
        public string? Theme { get; set; }
    }

    [RelayCommand]
    private async Task InitializeDatabase()
    {
        try
        {
            await _dbInitializer.InitializeAsync();
            ConnectionStatus = "✅ 数据库初始化成功";
        }
        catch (Exception ex)
        {
            ConnectionStatus = $"❌ 初始化失败: {ex.Message}";
        }
    }

    [RelayCommand]
    private async Task SaveSettings()
    {
        try
        {
            var json = System.Text.Json.JsonSerializer.Serialize(new
            {
                DatabasePath,
                PythonApiUrl,
                AutoUpdate,
                Theme
            });
            var configDir = AppContext.BaseDirectory;
            var configPath = System.IO.Path.Combine(configDir, "settings.json");
            await System.IO.File.WriteAllTextAsync(configPath, json);
            ConnectionStatus = "✅ 设置已保存";
        }
        catch (Exception ex)
        {
            ConnectionStatus = $"❌ 保存失败: {ex.Message}";
        }
    }

    [RelayCommand]
    private async Task TestConnection()
    {
        try
        {
            using var httpClient = new System.Net.Http.HttpClient { Timeout = TimeSpan.FromSeconds(5) };
            var response = await httpClient.GetAsync($"{PythonApiUrl}/health");
            ConnectionStatus = response.IsSuccessStatusCode ? "✅ 连接成功" : $"❌ 状态码: {response.StatusCode}";
        }
        catch (Exception ex)
        {
            ConnectionStatus = $"❌ 连接失败: {ex.Message}";
        }
    }

    [RelayCommand]
    private async Task BackupDatabase()
    {
        try
        {
            var src = _dbInitializer.GetDatabasePath();
            if (!System.IO.File.Exists(src))
            {
                ConnectionStatus = "❌ 数据库文件不存在";
                return;
            }
            var backupDir = System.IO.Path.Combine(
                System.IO.Path.GetDirectoryName(src)!,
                "backup");
            System.IO.Directory.CreateDirectory(backupDir);
            var dest = System.IO.Path.Combine(backupDir,
                $"gaokao_backup_{DateTime.Now:yyyyMMdd_HHmmss}.db");
            await Task.Run(() => System.IO.File.Copy(src, dest, true));
            ConnectionStatus = $"✅ 备份成功: {dest}";
        }
        catch (Exception ex)
        {
            ConnectionStatus = $"❌ 备份失败: {ex.Message}";
        }
    }
}
