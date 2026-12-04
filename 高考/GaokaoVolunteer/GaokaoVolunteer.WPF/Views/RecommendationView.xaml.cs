using System.Windows.Controls;
using System.Windows.Input;
using GaokaoVolunteer.Services;

namespace GaokaoVolunteer.WPF.Views;

public partial class RecommendationView : UserControl
{
    public RecommendationView()
    {
        InitializeComponent();
    }

    private void DataGridRow_MouseDoubleClick(object sender, MouseButtonEventArgs e)
    {
        if (sender is DataGridRow row && row.DataContext is RecommendationResult result)
        {
            var win = new UniversityDetailWindow(result.UniversityCode, result.UniversityName);
            win.ShowDialog();
        }
    }
}
