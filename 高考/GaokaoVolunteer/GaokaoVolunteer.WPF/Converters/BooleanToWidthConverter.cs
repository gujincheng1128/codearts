using System;
using System.Globalization;
using System.Windows.Data;

namespace GaokaoVolunteer.WPF.Converters;

public class BooleanToWidthConverter : IValueConverter
{
    public object Convert(object value, Type targetType, object parameter, CultureInfo culture)
    {
        if (value is bool isOpen && parameter is string widths)
        {
            var parts = widths.Split('|');
            if (parts.Length == 2 && double.TryParse(parts[0], out double openWidth) && double.TryParse(parts[1], out double closedWidth))
            {
                return isOpen ? openWidth : closedWidth;
            }
        }
        return 260.0; // 默认宽度
    }

    public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture)
    {
        throw new NotImplementedException();
    }
}

public class BooleanToVisibilityConverter : IValueConverter
{
    public object Convert(object value, Type targetType, object parameter, CultureInfo culture)
    {
        if (value is bool isVisible)
        {
            return isVisible ? System.Windows.Visibility.Visible : System.Windows.Visibility.Collapsed;
        }
        return System.Windows.Visibility.Collapsed;
    }

    public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture)
    {
        if (value is System.Windows.Visibility visibility)
        {
            return visibility == System.Windows.Visibility.Visible;
        }
        return false;
    }
}
