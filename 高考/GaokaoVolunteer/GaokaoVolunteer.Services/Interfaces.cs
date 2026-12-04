using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

public interface IRecommendationService
{
    Task<List<RecommendationResult>> GenerateRecommendationsAsync(int score, int rank, string subject, string province);
    Task<List<RecommendationResult>> GenerateLineDiffRecommendationsAsync(int score, string subject, string province);
    Task<int> GetRecommendationCountAsync();
    Task<List<YearComparisonResult>> GenerateYearComparisonAsync(int score, int rank, string subject, List<int> compareYears);
    Task<List<int>> GetAvailableAdmissionYearsAsync();
    
    /// <summary>
    /// 根据新标准生成推荐（支持双方案模式）
    /// </summary>
    /// <param name="score">高考分数</param>
    /// <param name="rank">高考位次</param>
    /// <param name="subject">科类：物理类/历史类</param>
    /// <param name="province">省份</param>
    /// <param name="schemeType">方案类型：稳妥型/冲刺型</param>
    /// <returns>推荐结果列表（最多55个）</returns>
    Task<List<RecommendationResult>> GenerateRecommendationsByStandardAsync(
        int score, int rank, string subject, string province, string schemeType = "稳妥型");
    
    /// <summary>
    /// 跨年等位分匹配推荐 — 将当年位次映射到对比年份，查找对应录取院校
    /// 流程：当年分数→位次→对比年等效分→对比年投档线筛选
    /// </summary>
    Task<List<RecommendationResult>> GenerateCrossYearRecommendationsAsync(
        int score, int rank, string subject, string province, List<int> comparisonYears);
}

public interface IDataImportService
{
    Task<int> GetUniversityCountAsync();
    Task<int> GetMajorCountAsync();
    Task<ScoreSegment?> GetRankByScoreAsync(int score, string province, string subject);
    Task<List<ScoreSegment>> GetScoreSegmentsAsync(string province, string subject);
}

public interface IPdfParserService
{
    Task<ParseResult> ParseAdmissionPlanPdfAsync(string filePath);
}

public interface IVolunteerService
{
    Task<VolunteerScheme> CreateSchemeAsync(int userId, string name);
    Task<List<VolunteerScheme>> GetUserSchemesAsync(int userId);
    Task SaveVolunteerItemAsync(VolunteerItem item);
}

public interface IUserService
{
    Task<User?> LoginAsync(string username, string password);
    Task<User> RegisterAsync(User user);
    Task<StudentProfile?> GetStudentProfileAsync(int userId);
    Task SaveStudentProfileAsync(StudentProfile profile);
}

public class RecommendationResult
{
    public string Level { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public string UniversityCode { get; set; } = "";
    public string MajorName { get; set; } = "";
    public string MajorCode { get; set; } = "";
    public int AdmissionScore { get; set; }
    public int AdmissionRank { get; set; }
    public double Probability { get; set; }
    public string PlanCount { get; set; } = "";
    public string Tuition { get; set; } = "";
    public string SubjectRequirement { get; set; } = "";
    public string Remark { get; set; } = "";
    /// <summary>该院校下所有可选专业（用于可视化展示）</summary>
    public List<AvailableMajorInfo> AvailableMajors { get; set; } = new();
    
    /// <summary>位次差百分比（新标准核心指标）</summary>
    public double RankGapPercent { get; set; }
    
    /// <summary>志愿序号（1-55）</summary>
    public int VolunteerOrder { get; set; }
    
    /// <summary>方案类型：稳妥型/冲刺型</summary>
    public string SchemeType { get; set; } = "";
    
    /// <summary>风险警告列表</summary>
    public List<string> RiskWarnings { get; set; } = new();
    
    /// <summary>数据来源年份（跨年匹配用）</summary>
    public int SourceYear { get; set; }
}

/// <summary>
/// 院校下可选专业信息（用于推荐结果可视化）
/// </summary>
public class AvailableMajorInfo
{
    public string MajorName { get; set; } = "";
    public string MajorCode { get; set; } = "";
    public string PlanCount { get; set; } = "";
    public string Tuition { get; set; } = "";
    public string SubjectRequirement { get; set; } = "";
}

public class ParseResult
{
    public bool Success { get; set; }
    public string Message { get; set; } = "";
    public List<AdmissionPlan> Plans { get; set; } = new();
}

/// <summary>
/// 多年投档线对比结果（用于智能推荐页面的多年对比分析）
/// </summary>
public class YearComparisonResult
{
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public string GroupCode { get; set; } = "";
    public string GroupName { get; set; } = "";
    public string SubjectType { get; set; } = "";
    public int StudentScore { get; set; }

    /// <summary>各年投档线，key=年份</summary>
    public Dictionary<int, int> YearScores { get; set; } = new();

    // 动态展示用（有数据显示分数，无数据显示"—"）
    public string Score2025 { get; set; } = "—";
    public string Score2024 { get; set; } = "—";
    public string Score2023 { get; set; } = "—";
    public string Score2022 { get; set; } = "—";
    public string Score2021 { get; set; } = "—";

    /// <summary>有数据的年份中投档线平均值</summary>
    public double AvgScore { get; set; }

    /// <summary>趋势：上升/下降/稳定</summary>
    public string Trend { get; set; } = "";

    /// <summary>建议：冲/稳/保/风险/建议</summary>
    public string Suggestion { get; set; } = "";
}
