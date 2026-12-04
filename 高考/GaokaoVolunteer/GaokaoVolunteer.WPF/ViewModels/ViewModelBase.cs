using CommunityToolkit.Mvvm.ComponentModel;
using Microsoft.Data.Sqlite;

namespace GaokaoVolunteer.WPF.ViewModels;

public abstract class ViewModelBase : ObservableObject
{
    protected static async Task<int> QueryCountAsync(SqliteConnection conn, string sql)
    {
        using var cmd = new SqliteCommand(sql, conn);
        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : 0;
    }
}
