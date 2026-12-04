using System.Text;
using System.Windows;
using Microsoft.Extensions.DependencyInjection;
using GaokaoVolunteer.WPF.ViewModels;
using GaokaoVolunteer.WPF.Views;
using GaokaoVolunteer.Services;
using GaokaoVolunteer.Core.Repositories;

namespace GaokaoVolunteer.WPF;

public partial class App : Application
{
    public static IServiceProvider ServiceProvider { get; private set; } = null!;

    public App()
    {
        DispatcherUnhandledException += OnDispatcherUnhandledException;
        AppDomain.CurrentDomain.UnhandledException += OnDomainUnhandledException;
        TaskScheduler.UnobservedTaskException += OnUnobservedTaskException;
    }

    private static void OnDispatcherUnhandledException(object sender, System.Windows.Threading.DispatcherUnhandledExceptionEventArgs e)
    {
        System.Diagnostics.Trace.TraceError($"UI未捕获异常: {e.Exception}");
        MessageBox.Show($"发生未预期的错误：\n{e.Exception.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        e.Handled = true;
    }

    private static void OnDomainUnhandledException(object sender, UnhandledExceptionEventArgs e)
    {
        if (e.ExceptionObject is Exception ex)
            System.Diagnostics.Trace.TraceError($"域未捕获异常: {ex}");
    }

    private static void OnUnobservedTaskException(object? sender, UnobservedTaskExceptionEventArgs e)
    {
        System.Diagnostics.Trace.TraceError($"未观察的任务异常: {e.Exception}");
        e.SetObserved();
    }

    protected override async void OnStartup(StartupEventArgs e)
    {
        Encoding.RegisterProvider(CodePagesEncodingProvider.Instance);
        var services = new ServiceCollection();
        ConfigureServices(services);
        ServiceProvider = services.BuildServiceProvider();

        try
        {
            var dbInitializer = ServiceProvider.GetRequiredService<DatabaseInitializer>();
            await dbInitializer.InitializeAsync();
        }
        catch (Exception ex)
        {
            MessageBox.Show($"数据库初始化失败: {ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
            Shutdown();
            return;
        }

        var mainWindow = ServiceProvider.GetRequiredService<MainWindow>();
        mainWindow.Show();

        base.OnStartup(e);
    }

    private void ConfigureServices(IServiceCollection services)
    {
        // Services
        services.AddSingleton<DatabaseInitializer>();
        services.AddSingleton<IPdfParserService, PdfParserService>();
        services.AddSingleton<IDataImportService, DataImportService>();
        services.AddSingleton<IRecommendationService, RecommendationServiceV2>();
        services.AddSingleton<IVolunteerService, VolunteerService>();
        services.AddSingleton<IUserService, UserService>();
        services.AddSingleton<RiskCheckService>();
        services.AddSingleton<VolunteerSchemeService>();
        services.AddSingleton<VocationalDataService>();
        services.AddSingleton<DataSeedService>();
        services.AddSingleton<DataAccess>();
        services.AddHttpClient();

        // ViewModels
        services.AddTransient<MainViewModel>();
        services.AddTransient<DashboardViewModel>();
        services.AddTransient<ScoreQueryViewModel>();
        services.AddTransient<RecommendationViewModel>();
        services.AddTransient<DataManagementViewModel>();
        services.AddTransient<VisualizationViewModel>();
        services.AddTransient<DataAnalysisViewModel>();
        services.AddTransient<SettingsViewModel>();

        // Views (transient so MainViewModel can receive them)
        services.AddTransient<DashboardView>();
        services.AddTransient<ScoreQueryView>();
        services.AddTransient<RecommendationView>();
        services.AddTransient<DataManagementView>();
        services.AddTransient<VisualizationView>();
        services.AddTransient<DataAnalysisView>();
        services.AddTransient<SettingsView>();

        // MainWindow needs all views + viewmodels
        services.AddTransient<MainWindow>();
    }
}
