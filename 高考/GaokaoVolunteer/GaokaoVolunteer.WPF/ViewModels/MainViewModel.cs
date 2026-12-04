using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using System.Collections.ObjectModel;
using System.Reflection;
using GaokaoVolunteer.WPF.Views;

namespace GaokaoVolunteer.WPF.ViewModels;

public partial class MainViewModel : ObservableObject
{
    [ObservableProperty]
    private object? _currentView;

    [ObservableProperty]
    private string _currentUserName = "管理员";

    [ObservableProperty]
    private bool _isDrawerOpen = true;

    public string AppVersion { get; } = Assembly.GetExecutingAssembly().GetName().Version?.ToString(2) ?? "4.8";

    public ObservableCollection<NavigationItem> NavigationItems { get; } = new();

    // DashboardViewModel 引用（用于导航订阅）
    private DashboardViewModel _dashboardViewModel = null!;

    // View 实例（由构造器注入）
    private readonly DashboardView _dashboardView;
    private readonly ScoreQueryView _scoreQueryView;
    private readonly RecommendationView _recommendationView;
    private readonly DataManagementView _dataManagementView;
    private readonly VisualizationView _visualizationView;
    private readonly DataAnalysisView _dataAnalysisView;
    private readonly SettingsView _settingsView;

    public MainViewModel(
        DashboardView dashboardView,
        ScoreQueryView scoreQueryView,
        RecommendationView recommendationView,
        DataManagementView dataManagementView,
        VisualizationView visualizationView,
        DataAnalysisView dataAnalysisView,
        SettingsView settingsView,
        DashboardViewModel dashboardVm,
        ScoreQueryViewModel scoreQueryVm,
        RecommendationViewModel recommendationVm,
        DataManagementViewModel dataManagementVm,
        VisualizationViewModel visualizationVm,
        DataAnalysisViewModel dataAnalysisVm,
        SettingsViewModel settingsVm)
    {
        // 先保存所有 View 实例（必须在设置回调之前完成）
        _dashboardView = dashboardView;
        _scoreQueryView = scoreQueryView;
        _recommendationView = recommendationView;
        _dataManagementView = dataManagementView;
        _visualizationView = visualizationView;
        _dataAnalysisView = dataAnalysisView;
        _settingsView = settingsView;

        // 设置各 View 的 DataContext
        _dashboardViewModel = dashboardVm;
        _dashboardView.DataContext = dashboardVm;
        _scoreQueryView.DataContext = scoreQueryVm;
        _recommendationView.DataContext = recommendationVm;
        _dataManagementView.DataContext = dataManagementVm;
        _visualizationView.DataContext = visualizationVm;
        _dataAnalysisView.DataContext = dataAnalysisVm;
        _settingsView.DataContext = settingsVm;

        // 订阅 Dashboard 导航请求（必须在所有 View 实例赋值之后）
        _dashboardViewModel.Navigate = viewName =>
        {
            CurrentView = viewName switch
            {
                "ScoreQuery" => _scoreQueryView,
                "Recommendation" => _recommendationView,
                "DataManagement" => _dataManagementView,
                _ => CurrentView
            };
        };

        // 导航项存储 View 实例
        NavigationItems.Add(new NavigationItem("首页", "Home", _dashboardView));
        NavigationItems.Add(new NavigationItem("分数查询", "Magnify", _scoreQueryView));
        NavigationItems.Add(new NavigationItem("智能推荐", "Brain", _recommendationView));
        NavigationItems.Add(new NavigationItem("数据管理", "Database", _dataManagementView));
        NavigationItems.Add(new NavigationItem("数据分析", "ChartBar", _dataAnalysisView));
        NavigationItems.Add(new NavigationItem("系统设置", "Cog", _settingsView));

        CurrentView = _dashboardView;
    }

    [RelayCommand]
    private void NavigateTo(object view)
    {
        CurrentView = view;
    }

    [RelayCommand]
    private void ToggleDrawer()
    {
        IsDrawerOpen = !IsDrawerOpen;
    }

    [RelayCommand]
    private void Logout()
    {
        System.Windows.Application.Current.Shutdown();
    }
}

public class NavigationItem
{
    public string Title { get; }
    public string Icon { get; }
    public object View { get; }

    public NavigationItem(string title, string icon, object view)
    {
        Title = title;
        Icon = icon;
        View = view;
    }
}
