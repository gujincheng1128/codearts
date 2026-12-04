using System.Windows;
using GaokaoVolunteer.WPF.ViewModels;

namespace GaokaoVolunteer.WPF;

public partial class MainWindow : Window
{
    public MainWindow(MainViewModel viewModel)
    {
        InitializeComponent();
        DataContext = viewModel;
    }
}
