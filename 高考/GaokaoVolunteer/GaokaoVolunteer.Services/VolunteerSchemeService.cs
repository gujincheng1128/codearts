// ============================================================================
// 志愿表生成服务
// 功能：生成标准志愿填报表，支持导出Excel
// ============================================================================

using GaokaoVolunteer.Models;
using System.Text;

namespace GaokaoVolunteer.Services;

/// <summary>
/// 志愿表生成服务
/// </summary>
public class VolunteerSchemeService
{
    /// <summary>
    /// 生成志愿表文本报告
    /// </summary>
    public string GenerateTextReport(
        int score, int rank, string subjectType, string province,
        List<RecommendationResult> recommendations, string schemeName = "我的志愿方案")
    {
        var sb = new StringBuilder();
        
        sb.AppendLine("═══════════════════════════════════════════════════════════════");
        sb.AppendLine($"                    高考志愿填报表");
        sb.AppendLine("═══════════════════════════════════════════════════════════════");
        sb.AppendLine();
        sb.AppendLine($"方案名称：{schemeName}");
        sb.AppendLine($"生成时间：{DateTime.Now:yyyy-MM-dd HH:mm}");
        sb.AppendLine();
        sb.AppendLine($"【考生信息】");
        sb.AppendLine($"  高考分数：{score}分");
        sb.AppendLine($"  全省位次：{rank}名");
        sb.AppendLine($"  科类：{subjectType}");
        sb.AppendLine($"  省份：{province}");
        sb.AppendLine();
        sb.AppendLine("───────────────────────────────────────────────────────────────");
        sb.AppendLine();

        // 冲一冲
        var rush = recommendations.Where(r => r.Level.Contains("冲")).ToList();
        if (rush.Count > 0)
        {
            sb.AppendLine($"【冲一冲】({rush.Count}所)");
            sb.AppendLine("序号  院校代号  院校名称              专业名称              投档分  录取概率");
            sb.AppendLine("───────────────────────────────────────────────────────────────");
            for (int i = 0; i < rush.Count; i++)
            {
                var r = rush[i];
                sb.AppendLine($"{i + 1,3}   {r.UniversityCode,-8} {CutString(r.UniversityName, 18),-18} {CutString(r.MajorName, 18),-18} {r.AdmissionScore,5}   {r.Probability:P0}");
            }
            sb.AppendLine();
        }

        // 稳一稳
        var stable = recommendations.Where(r => r.Level.Contains("稳")).ToList();
        if (stable.Count > 0)
        {
            sb.AppendLine($"【稳一稳】({stable.Count}所)");
            sb.AppendLine("序号  院校代号  院校名称              专业名称              投档分  录取概率");
            sb.AppendLine("───────────────────────────────────────────────────────────────");
            for (int i = 0; i < stable.Count; i++)
            {
                var r = stable[i];
                sb.AppendLine($"{i + 1,3}   {r.UniversityCode,-8} {CutString(r.UniversityName, 18),-18} {CutString(r.MajorName, 18),-18} {r.AdmissionScore,5}   {r.Probability:P0}");
            }
            sb.AppendLine();
        }

        // 保一保
        var safe = recommendations.Where(r => r.Level.Contains("保")).ToList();
        if (safe.Count > 0)
        {
            sb.AppendLine($"【保一保】({safe.Count}所)");
            sb.AppendLine("序号  院校代号  院校名称              专业名称              投档分  录取概率");
            sb.AppendLine("───────────────────────────────────────────────────────────────");
            for (int i = 0; i < safe.Count; i++)
            {
                var r = safe[i];
                sb.AppendLine($"{i + 1,3}   {r.UniversityCode,-8} {CutString(r.UniversityName, 18),-18} {CutString(r.MajorName, 18),-18} {r.AdmissionScore,5}   {r.Probability:P0}");
            }
            sb.AppendLine();
        }

        // 垫一垫
        var cushion = recommendations.Where(r => r.Level.Contains("垫")).ToList();
        if (cushion.Count > 0)
        {
            sb.AppendLine($"【垫一垫】({cushion.Count}所)");
            sb.AppendLine("序号  院校代号  院校名称              专业名称              投档分  录取概率");
            sb.AppendLine("───────────────────────────────────────────────────────────────");
            for (int i = 0; i < cushion.Count; i++)
            {
                var r = cushion[i];
                sb.AppendLine($"{i + 1,3}   {r.UniversityCode,-8} {CutString(r.UniversityName, 18),-18} {CutString(r.MajorName, 18),-18} {r.AdmissionScore,5}   {r.Probability:P0}");
            }
            sb.AppendLine();
        }

        sb.AppendLine("═══════════════════════════════════════════════════════════════");
        sb.AppendLine($"                        统计信息");
        sb.AppendLine("═══════════════════════════════════════════════════════════════");
        sb.AppendLine($"  冲一冲：{rush.Count}所（录取概率30-50%）");
        sb.AppendLine($"  稳一稳：{stable.Count}所（录取概率60-80%）");
        sb.AppendLine($"  保一保：{safe.Count}所（录取概率90%+）");
        sb.AppendLine($"  垫一垫：{cushion.Count}所（录取概率98%+）");
        sb.AppendLine($"  合计：{recommendations.Count}所");
        sb.AppendLine();
        sb.AppendLine("【填报建议】");
        sb.AppendLine("  1. 按冲→稳→保顺序填报，确保梯度合理");
        sb.AppendLine("  2. 每个院校专业组内建议服从专业调剂");
        sb.AppendLine("  3. 仔细阅读院校招生章程，了解特殊要求");
        sb.AppendLine("  4. 填报前再次核对院校代码和专业代码");
        sb.AppendLine();
        sb.AppendLine("═══════════════════════════════════════════════════════════════");
        sb.AppendLine("              本方案仅供参考，请以官方数据为准");
        sb.AppendLine("═══════════════════════════════════════════════════════════════");

        return sb.ToString();
    }

    /// <summary>
    /// 生成CSV格式（可用Excel打开）
    /// </summary>
    public string GenerateCsv(
        int score, int rank, string subjectType, string province,
        List<RecommendationResult> recommendations, string schemeName = "我的志愿方案")
    {
        var sb = new StringBuilder();
        
        // 表头信息
        sb.AppendLine($"方案名称,{schemeName}");
        sb.AppendLine($"生成时间,{DateTime.Now:yyyy-MM-dd HH:mm}");
        sb.AppendLine($"高考分数,{score}");
        sb.AppendLine($"全省位次,{rank}");
        sb.AppendLine($"科类,{subjectType}");
        sb.AppendLine($"省份,{province}");
        sb.AppendLine();
        
        // 数据表头
        sb.AppendLine("序号,层次,院校代号,院校名称,专业名称,投档分,录取概率,计划数,学费,选科要求");
        
        // 数据行
        int index = 1;
        foreach (var r in recommendations)
        {
            sb.AppendLine($"{index++},{r.Level},{r.UniversityCode},{r.UniversityName},{r.MajorName},{r.AdmissionScore},{r.Probability:P0},{r.PlanCount},{r.Tuition},{r.SubjectRequirement}");
        }

        return sb.ToString();
    }

    /// <summary>
    /// 生成Markdown格式
    /// </summary>
    public string GenerateMarkdown(
        int score, int rank, string subjectType, string province,
        List<RecommendationResult> recommendations, string schemeName = "我的志愿方案")
    {
        var sb = new StringBuilder();
        
        sb.AppendLine($"# {schemeName}");
        sb.AppendLine();
        sb.AppendLine($"> 生成时间：{DateTime.Now:yyyy-MM-dd HH:mm}");
        sb.AppendLine();
        sb.AppendLine("## 考生信息");
        sb.AppendLine();
        sb.AppendLine($"| 项目 | 内容 |");
        sb.AppendLine($"|------|------|");
        sb.AppendLine($"| 高考分数 | {score}分 |");
        sb.AppendLine($"| 全省位次 | {rank}名 |");
        sb.AppendLine($"| 科类 | {subjectType} |");
        sb.AppendLine($"| 省份 | {province} |");
        sb.AppendLine();

        // 冲一冲
        var rush = recommendations.Where(r => r.Level.Contains("冲")).ToList();
        if (rush.Count > 0)
        {
            sb.AppendLine($"## 冲一冲 ({rush.Count}所)");
            sb.AppendLine();
            sb.AppendLine("| 序号 | 院校代号 | 院校名称 | 专业名称 | 投档分 | 录取概率 |");
            sb.AppendLine("|------|----------|----------|----------|--------|----------|");
            for (int i = 0; i < rush.Count; i++)
            {
                var r = rush[i];
                sb.AppendLine($"| {i + 1} | {r.UniversityCode} | {r.UniversityName} | {r.MajorName} | {r.AdmissionScore} | {r.Probability:P0} |");
            }
            sb.AppendLine();
        }

        // 稳一稳
        var stable = recommendations.Where(r => r.Level.Contains("稳")).ToList();
        if (stable.Count > 0)
        {
            sb.AppendLine($"## 稳一稳 ({stable.Count}所)");
            sb.AppendLine();
            sb.AppendLine("| 序号 | 院校代号 | 院校名称 | 专业名称 | 投档分 | 录取概率 |");
            sb.AppendLine("|------|----------|----------|----------|--------|----------|");
            for (int i = 0; i < stable.Count; i++)
            {
                var r = stable[i];
                sb.AppendLine($"| {i + 1} | {r.UniversityCode} | {r.UniversityName} | {r.MajorName} | {r.AdmissionScore} | {r.Probability:P0} |");
            }
            sb.AppendLine();
        }

        // 保一保
        var safe = recommendations.Where(r => r.Level.Contains("保")).ToList();
        if (safe.Count > 0)
        {
            sb.AppendLine($"## 保一保 ({safe.Count}所)");
            sb.AppendLine();
            sb.AppendLine("| 序号 | 院校代号 | 院校名称 | 专业名称 | 投档分 | 录取概率 |");
            sb.AppendLine("|------|----------|----------|----------|--------|----------|");
            for (int i = 0; i < safe.Count; i++)
            {
                var r = safe[i];
                sb.AppendLine($"| {i + 1} | {r.UniversityCode} | {r.UniversityName} | {r.MajorName} | {r.AdmissionScore} | {r.Probability:P0} |");
            }
            sb.AppendLine();
        }

        // 垫一垫
        var cushion = recommendations.Where(r => r.Level.Contains("垫")).ToList();
        if (cushion.Count > 0)
        {
            sb.AppendLine($"## 垫一垫 ({cushion.Count}所)");
            sb.AppendLine();
            sb.AppendLine("| 序号 | 院校代号 | 院校名称 | 专业名称 | 投档分 | 录取概率 |");
            sb.AppendLine("|------|----------|----------|----------|--------|----------|");
            for (int i = 0; i < cushion.Count; i++)
            {
                var r = cushion[i];
                sb.AppendLine($"| {i + 1} | {r.UniversityCode} | {r.UniversityName} | {r.MajorName} | {r.AdmissionScore} | {r.Probability:P0} |");
            }
            sb.AppendLine();
        }

        sb.AppendLine("---");
        sb.AppendLine();
        sb.AppendLine("*本方案仅供参考，请以官方数据为准*");

        return sb.ToString();
    }

    /// <summary>
    /// 导出为文件
    /// </summary>
    public async Task ExportToFileAsync(string filePath, string content)
    {
        await File.WriteAllTextAsync(filePath, content, Encoding.UTF8);
    }

    private static string CutString(string str, int maxLen)
    {
        if (string.IsNullOrEmpty(str)) return "";
        return str.Length > maxLen ? str.Substring(0, maxLen) : str;
    }
}
