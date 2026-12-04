// ============================================================================
// 志愿风险校验服务
// 功能：滑档风险、退档风险、扎堆风险检测
// ============================================================================

using Microsoft.Data.Sqlite;
using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 志愿风险校验服务
/// </summary>
public class RiskCheckService
{
    private readonly DatabaseInitializer _db;

    public RiskCheckService(DatabaseInitializer db)
    {
        _db = db ?? throw new ArgumentNullException(nameof(db));
    }

    /// <summary>
    /// 校验志愿方案风险
    /// </summary>
    public async Task<RiskCheckResult> CheckVolunteerSchemeAsync(
        int score, int rank, string subjectType, List<RecommendationResult> recommendations)
    {
        var result = new RiskCheckResult();

        if (recommendations == null || recommendations.Count == 0)
        {
            result.Warnings.Add("未添加任何志愿，请先生成推荐方案");
            return result;
        }

        using var conn = _db.CreateConnection();
        await conn.OpenAsync();

        // 1. 滑档风险检测
        await CheckSlidingRiskAsync(score, rank, subjectType, recommendations, result, conn);

        // 2. 退档风险检测
        CheckWithdrawalRisk(recommendations, result);

        // 3. 扎堆风险检测
        await CheckCrowdingRiskAsync(score, subjectType, recommendations, result, conn);

        // 4. 梯度风险检测
        CheckGradientRisk(recommendations, result);

        // 5. 志愿数量检测
        CheckVolunteerCount(recommendations, result);

        return result;
    }

    /// <summary>
    /// 滑档风险：所有志愿都录取不了
    /// </summary>
    private async Task CheckSlidingRiskAsync(
        int score, int rank, string subjectType, 
        List<RecommendationResult> recommendations, RiskCheckResult result, SqliteConnection conn)
    {
        // 获取省控线
        var controlLine = await GetControlLineAsync(conn, DateTime.Now.Year, subjectType);
        
        // 检查是否过线
        if (score < controlLine)
        {
            result.Warnings.Add($"⚠️ 高风险：分数{score}分低于本科线{controlLine}分，存在滑档风险");
            result.RiskLevel = RiskLevel.High;
            return;
        }

        // 检查保底志愿
        var safeCount = recommendations.Count(r => r.Level.Contains("保"));
        if (safeCount == 0)
        {
            result.Warnings.Add("⚠️ 中风险：没有保底志愿，建议至少添加3-5所保底院校");
            if (result.RiskLevel < RiskLevel.Medium) result.RiskLevel = RiskLevel.Medium;
        }
        else if (safeCount < 3)
        {
            result.Warnings.Add($"⚠️ 低风险：保底志愿仅{safeCount}所，建议增加到5所以上");
            if (result.RiskLevel < RiskLevel.Low) result.RiskLevel = RiskLevel.Low;
        }

        // 检查保底院校录取概率
        var safeUniversities = recommendations.Where(r => r.Level.Contains("保")).ToList();
        foreach (var uni in safeUniversities)
        {
            if (uni.Probability < 0.85)
            {
                result.Warnings.Add($"⚠️ 保底院校{uni.UniversityName}录取概率仅{uni.Probability:P0}，建议更换更稳妥的保底院校");
            }
        }
    }

    /// <summary>
    /// 退档风险：专业不服从调剂、身体条件不符等
    /// </summary>
    private void CheckWithdrawalRisk(List<RecommendationResult> recommendations, RiskCheckResult result)
    {
        // 检查是否有特殊要求专业
        var specialMajors = recommendations.Where(r => 
            r.SubjectRequirement.Contains("不招") || 
            r.SubjectRequirement.Contains("限招") ||
            r.SubjectRequirement.Contains("色盲") ||
            r.SubjectRequirement.Contains("色弱")).ToList();

        foreach (var major in specialMajors)
        {
            result.Warnings.Add($"⚠️ 退档风险：{major.UniversityName}({major.MajorName})有特殊要求：{major.SubjectRequirement}");
        }

        // 检查冲的院校数量
        var rushCount = recommendations.Count(r => r.Level.Contains("冲"));
        if (rushCount > 8)
        {
            result.Warnings.Add($"⚠️ 冲刺院校{rushCount}所过多，可能造成滑档，建议控制在6所以内");
        }
    }

    /// <summary>
    /// 扎堆风险：同分考生过多
    /// </summary>
    private async Task CheckCrowdingRiskAsync(
        int score, string subjectType, 
        List<RecommendationResult> recommendations, RiskCheckResult result, SqliteConnection conn)
    {
        // 查询同分人数
        var sameScoreCount = await GetSameScoreCountAsync(conn, DateTime.Now.Year, subjectType, score);
        
        if (sameScoreCount > 500)
        {
            result.Warnings.Add($"⚠️ 扎堆风险：{score}分同分考生{sameScoreCount}人，竞争激烈，建议适当降低目标院校层次");
            if (result.RiskLevel < RiskLevel.Medium) result.RiskLevel = RiskLevel.Medium;
        }
        else if (sameScoreCount > 200)
        {
            result.Warnings.Add($"⚠️ 注意：{score}分同分考生{sameScoreCount}人，需关注竞争情况");
        }

        // 批量预加载院校标签，避免 N+1 查询
        var universityCodes = recommendations
            .Select(r => r.UniversityCode)
            .Where(code => !string.IsNullOrEmpty(code))
            .Distinct()
            .ToList();

        var tagCache = new Dictionary<string, UniversityTagInfo>(StringComparer.OrdinalIgnoreCase);
        if (universityCodes.Count > 0)
        {
            var placeholders = string.Join(",", universityCodes.Select((_, i) => $"@c{i}"));
            using var tagCmd = new SqliteCommand(
                $"SELECT UniversityCode, Level985, Level211, DoubleFirstClass FROM UniversityTags WHERE UniversityCode IN ({placeholders})", conn);
            for (int i = 0; i < universityCodes.Count; i++)
                tagCmd.Parameters.AddWithValue($"@c{i}", universityCodes[i]);

            using var tagReader = await tagCmd.ExecuteReaderAsync();
            while (await tagReader.ReadAsync())
            {
                tagCache[tagReader.GetString(0)] = new UniversityTagInfo
                {
                    UniversityCode = tagReader.GetString(0),
                    Level985 = tagReader.GetBoolean(tagReader.GetOrdinal("Level985")),
                    Level211 = tagReader.GetBoolean(tagReader.GetOrdinal("Level211")),
                    DoubleFirstClass = tagReader.GetBoolean(tagReader.GetOrdinal("DoubleFirstClass"))
                };
            }
        }

        // 检查热门院校集中度
        var hotUniversities = recommendations
            .Where(r => tagCache.TryGetValue(r.UniversityCode, out var tag) && (tag.Level985 || tag.Level211))
            .ToList();
        
        if (hotUniversities.Count > recommendations.Count * 0.6)
        {
            result.Warnings.Add("⚠️ 热门院校占比过高，建议增加普通院校作为保底");
        }
    }

    /// <summary>
    /// 梯度风险：志愿之间分数差距不合理
    /// </summary>
    private void CheckGradientRisk(List<RecommendationResult> recommendations, RiskCheckResult result)
    {
        if (recommendations.Count < 3) return;

        var sorted = recommendations.OrderByDescending(r => r.AdmissionScore).ToList();
        
        for (int i = 1; i < sorted.Count; i++)
        {
            var gap = sorted[i - 1].AdmissionScore - sorted[i].AdmissionScore;
            if (gap > 30)
            {
                result.Warnings.Add($"⚠️ 梯度断层：{sorted[i - 1].UniversityName}与{sorted[i].UniversityName}分数差距{gap}分过大，建议补充中间档次院校");
            }
        }
    }

    /// <summary>
    /// 志愿数量检测
    /// </summary>
    private void CheckVolunteerCount(List<RecommendationResult> recommendations, RiskCheckResult result)
    {
        if (recommendations.Count < 10)
        {
            result.Warnings.Add($"⚠️ 志愿数量不足：当前{recommendations.Count}个志愿，建议至少填报10个以上志愿");
        }
        else if (recommendations.Count > 45)
        {
            result.Warnings.Add($"提示：当前{recommendations.Count}个志愿，黑龙江本科批最多可填45个志愿");
        }
        else
        {
            result.Infos.Add($"志愿数量：{recommendations.Count}个，符合填报要求");
        }
    }

    private async Task<int> GetControlLineAsync(SqliteConnection conn, int year, string subjectType)
    {
        using var cmd = new SqliteCommand(
            "SELECT ControlScore FROM ProvinceControlLines WHERE Year = @y AND SubjectType = @s AND BatchType = '本科批'", conn);
        cmd.Parameters.AddWithValue("@y", year);
        cmd.Parameters.AddWithValue("@s", subjectType);
        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : (subjectType == "物理类" ? 360 : 410);
    }

    private async Task<int> GetSameScoreCountAsync(SqliteConnection conn, int year, string subjectType, int score)
    {
        using var cmd = new SqliteCommand(
            "SELECT SegmentCount FROM ScoreSegments WHERE Year = @y AND SubjectType = @s AND Score = @score", conn);
        cmd.Parameters.AddWithValue("@y", year);
        cmd.Parameters.AddWithValue("@s", subjectType);
        cmd.Parameters.AddWithValue("@score", score);
        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : 0;
    }


}

/// <summary>
/// 风险校验结果
/// </summary>
public class RiskCheckResult
{
    public RiskLevel RiskLevel { get; set; } = RiskLevel.Safe;
    public List<string> Warnings { get; set; } = new();
    public List<string> Infos { get; set; } = new();

    public string Summary => RiskLevel switch
    {
        RiskLevel.High => "高风险：存在严重问题，请立即调整",
        RiskLevel.Medium => "中风险：存在问题，建议优化",
        RiskLevel.Low => "低风险：基本合理，可适当优化",
        _ => "安全：志愿方案合理"
    };
}
