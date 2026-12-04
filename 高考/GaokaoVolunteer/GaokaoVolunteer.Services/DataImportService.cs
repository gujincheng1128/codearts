using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 数据导入服务 - 院校/专业计数、分数位次查询
/// </summary>
public class DataImportService : IDataImportService
{
    private readonly DatabaseInitializer _dbInitializer;

    public DataImportService(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
    }

    /// <summary>
    /// 获取院校总数
    /// </summary>
    public async Task<int> GetUniversityCountAsync()
    {
        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            using var cmd = new SqliteCommand("SELECT COUNT(*) FROM UniversityTags", connection);
            var result = await cmd.ExecuteScalarAsync();
            return Convert.ToInt32(result);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"GetUniversityCountAsync 失败: {ex.Message}");
            return 0;
        }
    }

    /// <summary>
    /// 获取专业总数
    /// </summary>
    public async Task<int> GetMajorCountAsync()
    {
        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            using var cmd = new SqliteCommand("SELECT COUNT(*) FROM (SELECT 1 FROM heilongjiang_majors UNION ALL SELECT 1 FROM heilongjiang_majors_bak)", connection);
            var result = await cmd.ExecuteScalarAsync();
            return Convert.ToInt32(result);
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"GetMajorCountAsync 失败: {ex.Message}");
            return 0;
        }
    }

    /// <summary>
    /// 根据分数查询位次信息
    /// </summary>
    public async Task<ScoreSegment?> GetRankByScoreAsync(int score, string province, string subject)
    {
        if (score <= 0) return null;
        if (string.IsNullOrWhiteSpace(province)) province = "黑龙江省";
        if (string.IsNullOrWhiteSpace(subject)) subject = "物理类";

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = @"
                SELECT Score, SegmentCount, CumulativeRank
                FROM ScoreSegments
                WHERE Year = (SELECT MAX(Year) FROM ScoreSegments WHERE Province = @Province AND SubjectType = @Subject) AND Province = @Province AND SubjectType = @Subject AND Score = @Score
                LIMIT 1
            ";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@Province", province);
            cmd.Parameters.AddWithValue("@Subject", subject);
            cmd.Parameters.AddWithValue("@Score", score);

            using var reader = await cmd.ExecuteReaderAsync();
            if (await reader.ReadAsync())
            {
                return new ScoreSegment
                {
                    Score = reader.GetInt32(0),
                    SegmentCount = reader.GetInt32(1),
                    CumulativeRank = reader.GetInt32(2)
                };
            }

            return null;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"GetRankByScoreAsync 失败: {ex.Message}");
            return null;
        }
    }

    /// <summary>
    /// 获取一分一段表数据
    /// </summary>
    public async Task<List<ScoreSegment>> GetScoreSegmentsAsync(string province, string subject)
    {
        if (string.IsNullOrWhiteSpace(province)) province = "黑龙江省";
        if (string.IsNullOrWhiteSpace(subject)) subject = "物理类";

        var results = new List<ScoreSegment>();

        try
        {
            using var connection = _dbInitializer.CreateConnection();
            await connection.OpenAsync();

            var sql = @"
                SELECT Score, SegmentCount, CumulativeRank
                FROM ScoreSegments
                WHERE Year = (SELECT MAX(Year) FROM ScoreSegments WHERE Province = @Province AND SubjectType = @Subject) AND Province = @Province AND SubjectType = @Subject
                ORDER BY Score DESC
            ";

            using var cmd = new SqliteCommand(sql, connection);
            cmd.Parameters.AddWithValue("@Province", province);
            cmd.Parameters.AddWithValue("@Subject", subject);

            using var reader = await cmd.ExecuteReaderAsync();
            while (await reader.ReadAsync())
            {
                results.Add(new ScoreSegment
                {
                    Score = reader.GetInt32(0),
                    SegmentCount = reader.GetInt32(1),
                    CumulativeRank = reader.GetInt32(2)
                });
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceWarning($"GetScoreSegmentsAsync 失败: {ex.Message}");
        }

        return results;
    }
}
