using Dapper;
using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// Dapper 数据访问层 - 简化数据库操作
/// </summary>
public class DataAccess
{
    private readonly DatabaseInitializer _dbInitializer;

    public DataAccess(DatabaseInitializer dbInitializer)
    {
        _dbInitializer = dbInitializer ?? throw new ArgumentNullException(nameof(dbInitializer));
    }

    private SqliteConnection CreateConnection() => _dbInitializer.CreateConnection();

    #region 通用查询

    /// <summary>
    /// 执行查询并返回动态列表
    /// </summary>
    public async Task<IEnumerable<T>> QueryAsync<T>(string sql, object? param = null)
    {
        await using var conn = CreateConnection();
        await conn.OpenAsync();
        return await conn.QueryAsync<T>(sql, param);
    }

    /// <summary>
    /// 执行查询返回单条记录
    /// </summary>
    public async Task<T?> QueryFirstOrDefaultAsync<T>(string sql, object? param = null)
    {
        await using var conn = CreateConnection();
        await conn.OpenAsync();
        return await conn.QueryFirstOrDefaultAsync<T>(sql, param);
    }

    /// <summary>
    /// 执行非查询命令
    /// </summary>
    public async Task<int> ExecuteAsync(string sql, object? param = null)
    {
        await using var conn = CreateConnection();
        await conn.OpenAsync();
        return await conn.ExecuteAsync(sql, param);
    }

    /// <summary>
    /// 批量插入
    /// </summary>
    public async Task<int> BulkInsertAsync<T>(string sql, IEnumerable<T> items)
    {
        await using var conn = CreateConnection();
        await conn.OpenAsync();
        return await conn.ExecuteAsync(sql, items);
    }

    #endregion

    #region 投档线查询

    /// <summary>
    /// 获取投档线数据
    /// </summary>
    public async Task<List<AdmissionLineData>> GetAdmissionLinesAsync(int year, string subjectType, string province = "黑龙江")
    {
        const string sql = @"
            SELECT 
                UniversityCode AS UniversityCode,
                UniversityName AS UniversityName,
                GroupCode AS GroupCode,
                GroupName AS GroupName,
                AdmissionScore AS AdmissionScore,
                0 AS ChineseMathSum,
                0 AS FirstSubject
            FROM AdmissionLines
            WHERE Year = @Year
              AND SubjectType = @SubjectType
              AND Province LIKE @Province";

        var result = await QueryAsync<AdmissionLineData>(sql, new { Year = year, SubjectType = subjectType, Province = $"{province}%" });
        return result.ToList();
    }

    #endregion

    #region 专业查询

    /// <summary>
    /// 获取招生计划数据
    /// </summary>
    public async Task<List<MajorData>> GetMajorsAsync(string subjectType)
    {
        var sourcePattern = subjectType.Contains("历史") ? "%history%" : "%physics%";

        const string sql = @"
            SELECT 
                university_code AS UniversityCode,
                university_name AS UniversityName,
                group_code AS GroupCode,
                major_code AS MajorCode,
                major_name AS MajorName,
                COALESCE(plan_count, '0') AS PlanCount,
                COALESCE(tuition, '—') AS Tuition,
                COALESCE(subjects, '') AS SubjectRequirement
            FROM heilongjiang_majors
            WHERE major_name IS NOT NULL
              AND major_name != ''
              AND length(major_name) BETWEEN 2 AND 60
              AND plan_count != '0'
              AND plan_count != ''
              AND source LIKE @Source
            UNION ALL
            SELECT
                university_code AS UniversityCode,
                university_name AS UniversityName,
                group_code AS GroupCode,
                major_code AS MajorCode,
                major_name AS MajorName,
                COALESCE(plan_count, '0') AS PlanCount,
                COALESCE(tuition, '—') AS Tuition,
                COALESCE(subjects, '') AS SubjectRequirement
            FROM heilongjiang_majors_bak
            WHERE major_name IS NOT NULL
              AND major_name != ''
              AND length(major_name) BETWEEN 2 AND 60
              AND plan_count != '0'
              AND plan_count != ''
              AND source LIKE @Source";

        var result = await QueryAsync<MajorData>(sql, new { Source = sourcePattern });
        return result.ToList();
    }

    #endregion

    #region 一分一段查询

    /// <summary>
    /// 根据分数获取位次
    /// </summary>
    public async Task<int> GetRankByScoreAsync(int year, string province, string subjectType, int score)
    {
        const string sql = @"
            SELECT CumulativeRank
            FROM ScoreSegments
            WHERE Year = @Year
              AND Province = @Province
              AND SubjectType = @SubjectType
              AND Score <= @Score
            ORDER BY Score DESC
            LIMIT 1";

        return await QueryFirstOrDefaultAsync<int>(sql, new { Year = year, Province = province, SubjectType = subjectType, Score = score });
    }

    /// <summary>
    /// 获取高分段人数
    /// </summary>
    public async Task<int> GetHighScoreCountAsync(int year, string subjectType, int threshold = 600)
    {
        var subjectTypes = subjectType.Contains("物理")
            ? new[] { "物理类", "理科" }
            : new[] { "历史类", "文科" };

        var sql = @"
            SELECT SUM(SegmentCount)
            FROM ScoreSegments
            WHERE Year = @Year
              AND SubjectType IN @SubjectTypes
              AND Score >= @Threshold";

        await using var conn = CreateConnection();
        await conn.OpenAsync();
        var result = await conn.ExecuteScalarAsync<int?>(sql, new { Year = year, SubjectTypes = subjectTypes, Threshold = threshold });
        return result ?? 0;
    }

    #endregion

    #region 省控线查询

    /// <summary>
    /// 获取省控线
    /// </summary>
    public async Task<int> GetControlLineAsync(int year, string subjectType, string batchType = "本科批")
    {
        const string sql = @"
            SELECT ControlScore
            FROM ProvinceControlLines
            WHERE Year = @Year
              AND SubjectType = @SubjectType
              AND BatchType = @BatchType";

        var result = await QueryFirstOrDefaultAsync<int?>(sql, new { Year = year, SubjectType = subjectType, BatchType = batchType });
        return result ?? (subjectType == "物理类" ? 360 : 410);
    }

    #endregion

    #region 院校标签查询

    /// <summary>
    /// 获取院校标签
    /// </summary>
    public async Task<UniversityTagInfo?> GetUniversityTagAsync(string universityCode)
    {
        const string sql = @"
            SELECT 
                UniversityCode,
                Level985,
                Level211,
                DoubleFirstClass
            FROM UniversityTags
            WHERE UniversityCode = @Code";

        return await QueryFirstOrDefaultAsync<UniversityTagInfo>(sql, new { Code = universityCode });
    }

    #endregion

    #region 统计查询

    private static readonly HashSet<string> AllowedTables = new(StringComparer.OrdinalIgnoreCase)
    {
        "AdmissionLines", "ScoreSegments", "ProvinceControlLines",
        "UniversityTags", "AdmissionPlans", "Users", "StudentProfiles",
        "VocationalTests", "VolunteerSchemes", "VolunteerItems"
    };

    public async Task<int> GetCountAsync(string tableName, string? whereClause = null)
    {
        if (!AllowedTables.Contains(tableName))
            throw new ArgumentException($"Table '{tableName}' is not allowed.", nameof(tableName));

        if (!string.IsNullOrEmpty(whereClause))
        {
            if (whereClause.Contains(';', StringComparison.OrdinalIgnoreCase) ||
                whereClause.Contains("--", StringComparison.OrdinalIgnoreCase) ||
                whereClause.Contains("/*", StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException("whereClause contains disallowed characters.", nameof(whereClause));
        }

        var sql = $"SELECT COUNT(*) FROM [{tableName}]";
        if (!string.IsNullOrEmpty(whereClause))
            sql += $" WHERE {whereClause}";

        return await QueryFirstOrDefaultAsync<int>(sql);
    }

    #endregion
}

/// <summary>
/// 院校标签信息
/// </summary>
public class UniversityTagInfo
{
    public string UniversityCode { get; set; } = "";
    public bool Level985 { get; set; }
    public bool Level211 { get; set; }
    public bool DoubleFirstClass { get; set; }
}
