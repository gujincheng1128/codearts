// ============================================================================
// 专科数据分析服务 - Vocational College Data Analysis Service
// 功能：专科投档线查询、专业计划分析、推荐生成
// ============================================================================

using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 专科数据分析服务
/// </summary>
public class VocationalDataService
{
    private readonly DatabaseInitializer _dbInitializer;

    public VocationalDataService(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
    }

    #region 投档线查询

    /// <summary>
    /// 获取专科投档线数据
    /// </summary>
    public async Task<List<VocationalAdmissionLine>> GetAdmissionLinesAsync(
        int year, string subjectType, string province = "黑龙江")
    {
        var results = new List<VocationalAdmissionLine>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        try
        {
            var sql = @"
                SELECT Id, Year, Province, SubjectType, UniversityCode, UniversityName,
                       GroupCode, GroupName, AdmissionScore
                FROM VocationalAdmissionLines
                WHERE Year = @Year AND SubjectType = @Subject AND Province LIKE @Province
                ORDER BY AdmissionScore DESC";

            using var cmd = new SqliteCommand(sql, conn);
            cmd.Parameters.AddWithValue("@Year", year);
            cmd.Parameters.AddWithValue("@Subject", subjectType);
            cmd.Parameters.AddWithValue("@Province", $"%{province}%");

            using var reader = await cmd.ExecuteReaderAsync();
            while (await reader.ReadAsync())
            {
                results.Add(new VocationalAdmissionLine
                {
                    Id = reader.IsDBNull(0) ? 0 : reader.GetInt32(0),
                    Year = reader.IsDBNull(1) ? 0 : reader.GetInt32(1),
                    Province = reader.IsDBNull(2) ? "" : reader.GetString(2),
                    SubjectType = reader.IsDBNull(3) ? "" : reader.GetString(3),
                    UniversityCode = reader.IsDBNull(4) ? "" : reader.GetString(4),
                    UniversityName = reader.IsDBNull(5) ? "" : reader.GetString(5),
                    GroupCode = reader.GetString(6),
                    GroupName = reader.IsDBNull(7) ? "" : reader.GetString(7),
                    AdmissionScore = reader.IsDBNull(8) ? 0 : reader.GetInt32(8)
                });
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"GetAdmissionLinesAsync 失败: {ex.Message}");
            throw;
        }

        return results;
    }

    /// <summary>
    /// 获取院校历年投档线趋势
    /// </summary>
    public async Task<List<YearScoreTrend>> GetUniversityTrendAsync(
        string universityCode, string groupCode, string subjectType)
    {
        var results = new List<YearScoreTrend>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = @"
            SELECT Year, AdmissionScore
            FROM VocationalAdmissionLines
            WHERE UniversityCode = @Code AND GroupCode = @Group AND SubjectType = @Subject
            ORDER BY Year";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Code", universityCode);
        cmd.Parameters.AddWithValue("@Group", groupCode);
        cmd.Parameters.AddWithValue("@Subject", subjectType);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            results.Add(new YearScoreTrend
            {
                Year = reader.GetInt32(0),
                Score = reader.IsDBNull(1) ? 0 : reader.GetInt32(1)
            });
        }

        return results;
    }

    #endregion

    #region 专业计划查询

    /// <summary>
    /// 获取专科专业计划
    /// </summary>
    public async Task<List<VocationalMajor>> GetMajorsAsync(
        int year, string subjectType, string province = "黑龙江")
    {
        var results = new List<VocationalMajor>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        try
        {
            var sql = @"
                SELECT Id, Year, Province, UniversityCode, UniversityName, GroupCode,
                       MajorCode, MajorName, Duration, PlanCount, Tuition, SubjectRequirement, Remarks
                FROM VocationalMajors
                WHERE Year = @Year AND Province LIKE @Province
                ORDER BY UniversityName, GroupCode";

            using var cmd = new SqliteCommand(sql, conn);
            cmd.Parameters.AddWithValue("@Year", year);
            cmd.Parameters.AddWithValue("@Province", $"%{province}%");

            using var reader = await cmd.ExecuteReaderAsync();
            while (await reader.ReadAsync())
            {
                results.Add(new VocationalMajor
                {
                    Id = reader.GetInt32(0),
                    Year = reader.GetInt32(1),
                    Province = reader.GetString(2),
                    UniversityCode = reader.GetString(3),
                    UniversityName = reader.GetString(4),
                    GroupCode = reader.GetString(5),
                    MajorCode = reader.IsDBNull(6) ? "" : reader.GetString(6),
                    MajorName = reader.GetString(7),
                    Duration = reader.IsDBNull(8) ? "" : reader.GetString(8),
                    PlanCount = reader.IsDBNull(9) ? 0 : reader.GetInt32(9),
                    Tuition = reader.IsDBNull(10) ? "" : reader.GetString(10),
                    SubjectRequirement = reader.IsDBNull(11) ? "" : reader.GetString(11),
                    Remarks = reader.IsDBNull(12) ? "" : reader.GetString(12)
                });
            }
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"GetMajorsAsync 失败: {ex.Message}");
            throw;
        }

        return results;
    }

    /// <summary>
    /// 按院校分组统计专业计划
    /// </summary>
    public async Task<List<UniversityMajorStats>> GetUniversityStatsAsync(
        int year, string subjectType, string province = "黑龙江")
    {
        var results = new List<UniversityMajorStats>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = @"
            SELECT UniversityCode, UniversityName, 
                   COUNT(DISTINCT GroupCode) as GroupCount,
                   COUNT(*) as MajorCount,
                   SUM(PlanCount) as TotalPlan
            FROM VocationalMajors
            WHERE Year = @Year AND Province LIKE @Province
            GROUP BY UniversityCode, UniversityName
            ORDER BY TotalPlan DESC";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", year);
        cmd.Parameters.AddWithValue("@Province", $"%{province}%");

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            results.Add(new UniversityMajorStats
            {
                UniversityCode = reader.GetString(0),
                UniversityName = reader.GetString(1),
                GroupCount = reader.GetInt32(2),
                MajorCount = reader.GetInt32(3),
                TotalPlan = reader.IsDBNull(4) ? 0 : reader.GetInt32(4)
            });
        }

        return results;
    }

    #endregion

    #region 数据导入

    /// <summary>
    /// 批量导入专科投档线
    /// </summary>
    public async Task<int> ImportAdmissionLinesAsync(List<VocationalAdmissionLine> lines)
    {
        if (lines == null || lines.Count == 0) return 0;

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        using var transaction = (SqliteTransaction)await conn.BeginTransactionAsync();

        try
        {
            var sql = @"
                INSERT INTO VocationalAdmissionLines 
                (Year, Province, SubjectType, UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore)
                VALUES (@Year, @Province, @Subject, @Code, @Name, @Group, @GroupName, @Score)";

            int count = 0;
            foreach (var line in lines)
            {
                using var cmd = new SqliteCommand(sql, conn, transaction);
                cmd.Parameters.AddWithValue("@Year", line.Year);
                cmd.Parameters.AddWithValue("@Province", line.Province);
                cmd.Parameters.AddWithValue("@Subject", line.SubjectType);
                cmd.Parameters.AddWithValue("@Code", line.UniversityCode);
                cmd.Parameters.AddWithValue("@Name", line.UniversityName);
                cmd.Parameters.AddWithValue("@Group", line.GroupCode);
                cmd.Parameters.AddWithValue("@GroupName", line.GroupName ?? "");
                cmd.Parameters.AddWithValue("@Score", line.AdmissionScore);

                count += await cmd.ExecuteNonQueryAsync();
            }

            await transaction.CommitAsync();
            return count;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"ImportAdmissionLinesAsync 失败: {ex.Message}");
            try { await transaction.RollbackAsync(); } catch { }
            throw;
        }
    }

    /// <summary>
    /// 批量导入专科专业计划
    /// </summary>
    public async Task<int> ImportMajorsAsync(List<VocationalMajor> majors)
    {
        if (majors == null || majors.Count == 0) return 0;

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        using var transaction = (SqliteTransaction)await conn.BeginTransactionAsync();

        try
        {
            var sql = @"
                INSERT INTO VocationalMajors 
                (Year, Province, UniversityCode, UniversityName, GroupCode, MajorCode, 
                 MajorName, Duration, PlanCount, Tuition, SubjectRequirement, Remarks)
                VALUES (@Year, @Province, @Code, @Name, @Group, @MajorCode, 
                        @MajorName, @Duration, @Plan, @Tuition, @SubjectReq, @Remarks)";

            int count = 0;
            foreach (var major in majors)
            {
                using var cmd = new SqliteCommand(sql, conn, transaction);
                cmd.Parameters.AddWithValue("@Year", major.Year);
                cmd.Parameters.AddWithValue("@Province", major.Province);
                cmd.Parameters.AddWithValue("@Code", major.UniversityCode);
                cmd.Parameters.AddWithValue("@Name", major.UniversityName);
                cmd.Parameters.AddWithValue("@Group", major.GroupCode);
                cmd.Parameters.AddWithValue("@MajorCode", major.MajorCode ?? "");
                cmd.Parameters.AddWithValue("@MajorName", major.MajorName);
                cmd.Parameters.AddWithValue("@Duration", major.Duration ?? "");
                cmd.Parameters.AddWithValue("@Plan", major.PlanCount);
                cmd.Parameters.AddWithValue("@Tuition", major.Tuition ?? "");
                cmd.Parameters.AddWithValue("@SubjectReq", major.SubjectRequirement ?? "");
                cmd.Parameters.AddWithValue("@Remarks", major.Remarks ?? "");

                count += await cmd.ExecuteNonQueryAsync();
            }

            await transaction.CommitAsync();
            return count;
        }
        catch (Exception ex)
        {
            System.Diagnostics.Trace.TraceError($"ImportMajorsAsync 失败: {ex.Message}");
            try { await transaction.RollbackAsync(); } catch { }
            throw;
        }
    }

    #endregion

    #region 统计分析

    /// <summary>
    /// 获取专科省控线
    /// </summary>
    public async Task<int> GetControlLineAsync(int year, string subjectType, string province = "黑龙江")
    {
        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = @"
            SELECT ControlScore FROM ProvinceControlLines 
            WHERE Year = @Year AND SubjectType = @Subject 
              AND Province LIKE @Province AND BatchType = '高职专科批'";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", year);
        cmd.Parameters.AddWithValue("@Subject", subjectType);
        cmd.Parameters.AddWithValue("@Province", $"%{province}%");

        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : 0;
    }

    /// <summary>
    /// 获取分数段院校分布
    /// </summary>
    public async Task<List<ScoreDistribution>> GetScoreDistributionAsync(
        int year, string subjectType, string province = "黑龙江")
    {
        var results = new List<ScoreDistribution>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        var sql = @"
            SELECT 
                CASE 
                    WHEN AdmissionScore >= 400 THEN '400分以上'
                    WHEN AdmissionScore >= 350 THEN '350-399分'
                    WHEN AdmissionScore >= 300 THEN '300-349分'
                    WHEN AdmissionScore >= 250 THEN '250-299分'
                    ELSE '250分以下'
                END as ScoreRange,
                COUNT(*) as UniversityCount
            FROM VocationalAdmissionLines
            WHERE Year = @Year AND SubjectType = @Subject AND Province LIKE @Province
            GROUP BY ScoreRange
            ORDER BY MIN(AdmissionScore) DESC";

        using var cmd = new SqliteCommand(sql, conn);
        cmd.Parameters.AddWithValue("@Year", year);
        cmd.Parameters.AddWithValue("@Subject", subjectType);
        cmd.Parameters.AddWithValue("@Province", $"%{province}%");

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            results.Add(new ScoreDistribution
            {
                ScoreRange = reader.GetString(0),
                Count = reader.GetInt32(1)
            });
        }

        return results;
    }

    #endregion

    #region 可用年份查询

    /// <summary>
    /// 获取专科投档线可用年份
    /// </summary>
    public async Task<List<int>> GetAvailableYearsAsync()
    {
        var years = new List<int>();

        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        using var cmd = new SqliteCommand(
            "SELECT DISTINCT Year FROM VocationalAdmissionLines ORDER BY Year DESC", conn);

        using var reader = await cmd.ExecuteReaderAsync();
        while (await reader.ReadAsync())
        {
            years.Add(reader.GetInt32(0));
        }

        return years;
    }

    /// <summary>
    /// 检查专科数据是否存在
    /// </summary>
    public async Task<bool> HasVocationalDataAsync()
    {
        using var conn = _dbInitializer.CreateConnection();
        await conn.OpenAsync();

        using var cmd = new SqliteCommand(
            "SELECT COUNT(*) FROM VocationalAdmissionLines LIMIT 1", conn);

        var result = await cmd.ExecuteScalarAsync();
        return Convert.ToInt32(result) > 0;
    }

    #endregion
}

#region 数据模型

/// <summary>
/// 专科投档线
/// </summary>
public class VocationalAdmissionLine
{
    public int Id { get; set; }
    public int Year { get; set; }
    public string Province { get; set; } = "";
    public string SubjectType { get; set; } = "";
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public string GroupCode { get; set; } = "";
    public string? GroupName { get; set; }
    public int AdmissionScore { get; set; }
}

/// <summary>
/// 专科专业计划
/// </summary>
public class VocationalMajor
{
    public int Id { get; set; }
    public int Year { get; set; }
    public string Province { get; set; } = "";
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public string GroupCode { get; set; } = "";
    public string? MajorCode { get; set; }
    public string MajorName { get; set; } = "";
    public string? Duration { get; set; }
    public int PlanCount { get; set; }
    public string? Tuition { get; set; }
    public string? SubjectRequirement { get; set; }
    public string? Remarks { get; set; }
}

/// <summary>
/// 年份分数趋势
/// </summary>
public class YearScoreTrend
{
    public int Year { get; set; }
    public int Score { get; set; }
}

/// <summary>
/// 院校专业统计
/// </summary>
public class UniversityMajorStats
{
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public int GroupCount { get; set; }
    public int MajorCount { get; set; }
    public int TotalPlan { get; set; }
}

/// <summary>
/// 分数分布
/// </summary>
public class ScoreDistribution
{
    public string ScoreRange { get; set; } = "";
    public int Count { get; set; }
}

#endregion
