using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 志愿服务 - 志愿方案创建、查询、保存
/// </summary>
public class VolunteerService : IVolunteerService
{
    private readonly DatabaseInitializer _dbInitializer;

    public VolunteerService(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
    }

    /// <summary>
    /// 创建志愿方案
    /// </summary>
    public async Task<VolunteerScheme> CreateSchemeAsync(int userId, string name)
    {
        if (userId <= 0) throw new ArgumentException("用户ID无效", nameof(userId));
        ArgumentException.ThrowIfNullOrEmpty(name);

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = @"
                INSERT INTO volunteer_schemes (user_id, scheme_name)
                VALUES (@UserId, @SchemeName);
                SELECT last_insert_rowid();
            ";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@UserId", userId);
            cmd.Parameters.AddWithValue("@SchemeName", name);

            var id = Convert.ToInt32(await cmd.ExecuteScalarAsync());

            return new VolunteerScheme
            {
                Id = id,
                UserId = userId,
                SchemeName = name,
                CreatedAt = DateTime.Now
            };
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"CreateSchemeAsync 失败: {ex.Message}");
            throw new InvalidOperationException($"创建志愿方案失败：{ex.Message}", ex);
        }
    }

    /// <summary>
    /// 获取用户的志愿方案列表
    /// </summary>
    public async Task<List<VolunteerScheme>> GetUserSchemesAsync(int userId)
    {
        if (userId <= 0) return new List<VolunteerScheme>();

        var results = new List<VolunteerScheme>();

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = "SELECT * FROM volunteer_schemes WHERE user_id = @UserId ORDER BY created_at DESC";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@UserId", userId);

            using var reader = await cmd.ExecuteReaderAsync();
            while (await reader.ReadAsync())
            {
                results.Add(new VolunteerScheme
                {
                    Id = reader.GetInt32(0),
                    UserId = reader.GetInt32(1),
                    SchemeName = reader.GetString(2),
                    CreatedAt = reader.GetDateTime(3)
                });
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"GetUserSchemesAsync 失败: {ex.Message}");
        }

        return results;
    }

    /// <summary>
    /// 保存志愿条目
    /// </summary>
    public async Task SaveVolunteerItemAsync(VolunteerItem item)
    {
        ArgumentNullException.ThrowIfNull(item);

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = @"
                INSERT INTO volunteer_items
                (scheme_id, priority, college_code, college_name, major_code, major_name, level, probability)
                VALUES
                (@SchemeId, @Priority, @CollegeCode, @CollegeName, @MajorCode, @MajorName, @Level, @Probability)
            ";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@SchemeId", item.SchemeId);
            cmd.Parameters.AddWithValue("@Priority", item.Priority);
            cmd.Parameters.AddWithValue("@CollegeCode", item.CollegeCode ?? "");
            cmd.Parameters.AddWithValue("@CollegeName", item.CollegeName ?? "");
            cmd.Parameters.AddWithValue("@MajorCode", item.MajorCode ?? "");
            cmd.Parameters.AddWithValue("@MajorName", item.MajorName ?? "");
            cmd.Parameters.AddWithValue("@Level", item.Level ?? "");
            cmd.Parameters.AddWithValue("@Probability", item.Probability);

            await cmd.ExecuteNonQueryAsync();
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"SaveVolunteerItemAsync 失败: {ex.Message}");
            throw new InvalidOperationException($"保存志愿条目失败：{ex.Message}", ex);
        }
    }
}
