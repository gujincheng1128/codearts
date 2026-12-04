namespace GaokaoVolunteer.Algorithms;

using RiskLevel = GaokaoVolunteer.Models.RiskLevel;

/// <summary>
/// 滑档退档风险规避引擎 - 规则硬约束 + 概率阈值截断模型
/// 
/// 内置本省招生政策规则：
/// 1. 平行志愿投档规则
/// 2. 批次线约束
/// 3. 专业极差、单科要求
/// 4. 身体条件、选科限制过滤前置
/// 5. 滑档退档概率计算
/// 6. 志愿梯度检查
/// 7. 风险预警生成
/// 
/// 在推荐前先过滤非法志愿，再打分排序，从源头杜绝无效志愿
/// </summary>
public class RiskAvoidanceEngine
{
    /// <summary>
    /// 风险检查结果
    /// </summary>
    public class RiskCheckResult
    {
        public bool IsValid { get; set; }
        public List<string> Warnings { get; set; } = new();
        public List<string> Errors { get; set; } = new();
        public double RiskScore { get; set; }
        public RiskLevel RiskLevel { get; set; }
    }

    /// <summary>
    /// 综合风险报告
    /// </summary>
    public class ComprehensiveRiskReport
    {
        public double SlipProbability { get; set; }
        public double WithdrawalProbability { get; set; }
        public double OverallRiskScore { get; set; }
        public RiskLevel OverallRiskLevel { get; set; }
        public List<string> CriticalWarnings { get; set; } = new();
        public List<string> Suggestions { get; set; } = new();
        public Dictionary<int, List<string>> VolunteerWarnings { get; set; } = new();
    }

    /// <summary>
    /// 志愿硬约束检查
    /// </summary>
    public static RiskCheckResult ValidateVolunteer(
        VolunteerInfo volunteer,
        StudentInfo student,
        ProvinceRules rules)
    {
        if (volunteer == null) throw new ArgumentNullException(nameof(volunteer));
        if (student == null) throw new ArgumentNullException(nameof(student));
        if (rules == null) throw new ArgumentNullException(nameof(rules));

        var result = new RiskCheckResult { IsValid = true, RiskLevel = RiskLevel.Low };

        // 1. 批次线检查
        if (student.Score < rules.BatchLineScore)
        {
            result.IsValid = false;
            result.Errors.Add($"分数低于批次线({rules.BatchLineScore}分)，无法填报");
            result.RiskLevel = RiskLevel.Critical;
            return result;
        }

        // 2. 选科要求检查
        if (!CheckSubjectRequirement(volunteer.SubjectRequirement, student.SelectedSubjects))
        {
            result.IsValid = false;
            result.Errors.Add($"选科不符合要求：{volunteer.SubjectRequirement}");
            result.RiskLevel = RiskLevel.Critical;
            return result;
        }

        // 3. 单科成绩检查
        if (volunteer.SingleSubjectRequirement.HasValue)
        {
            var (subject, minScore) = volunteer.SingleSubjectRequirement.Value;
            int? studentSubjectScore = subject switch
            {
                "语文" => student.ChineseScore,
                "数学" => student.MathScore,
                "英语" => student.EnglishScore,
                _ => null
            };

            if (studentSubjectScore.HasValue && studentSubjectScore < minScore)
            {
                result.IsValid = false;
                result.Errors.Add($"{subject}成绩({studentSubjectScore}分)不满足最低要求({minScore}分)");
                result.RiskLevel = RiskLevel.Critical;
                return result;
            }
        }

        if (!string.IsNullOrEmpty(volunteer.HealthRequirement))
        {
            if (!CheckHealthCondition(volunteer.HealthRequirement, student.HealthCondition ?? ""))
            {
                result.Warnings.Add($"身体条件可能受限：{volunteer.HealthRequirement}");
                result.RiskScore += 0.1;
                result.RiskLevel = RiskLevel.Medium;
            }
        }

        // 5. 专业极差检查
        if (volunteer.HasMajorDifference && student.Score > 0)
        {
            result.Warnings.Add("该专业设有专业极差，建议分数留有余量");
            result.RiskScore += 0.05;
        }

        // 6. 位次密度风险
        if (volunteer.DensityWeight < 0.3)
        {
            result.Warnings.Add($"同分扎堆严重(密度权重:{volunteer.DensityWeight:F2})，建议谨慎填报");
            result.RiskScore += 0.15;
            result.RiskLevel = RiskLevel.Medium;
        }

        // 7. 大小年风险
        if (volunteer.IsBigSmallYear)
        {
            result.Warnings.Add("该院校存在大小年波动，建议参考多年数据");
            result.RiskScore += 0.1;
        }

        // 8. 招生计划变化风险
        if (volunteer.PlanChangeRate < -0.1)
        {
            result.Warnings.Add($"招生计划缩减{Math.Abs(volunteer.PlanChangeRate) * 100:F0}%，竞争加剧");
            result.RiskScore += 0.1;
            result.RiskLevel = RiskLevel.Medium;
        }

        // 更新风险等级
        if (result.RiskScore > 0.3)
            result.RiskLevel = RiskLevel.High;
        else if (result.RiskScore > 0.15)
            result.RiskLevel = RiskLevel.Medium;

        return result;
    }

    /// <summary>
    /// 综合风险分析
    /// </summary>
    public static ComprehensiveRiskReport AnalyzeComprehensiveRisk(
        List<VolunteerInfo> volunteers,
        StudentInfo student,
        ProvinceRules rules)
    {
        var report = new ComprehensiveRiskReport();

        if (volunteers.Count == 0)
        {
            report.SlipProbability = 1.0;
            report.OverallRiskLevel = RiskLevel.Critical;
            report.CriticalWarnings.Add("未填报任何志愿，必定滑档");
            return report;
        }

        // 1. 计算滑档概率
        var probabilities = volunteers.Select(v => v.AdmissionProbability).ToList();
        report.SlipProbability = CalculateSlipRisk(probabilities);

        // 2. 计算退档概率（取最高风险）
        report.WithdrawalProbability = volunteers
            .Max(v => CalculateWithdrawalRisk(v.AdmissionProbability, v.HasAdjustMajor, v.HasMajorDifference));

        // 3. 检查每个志愿
        for (int i = 0; i < volunteers.Count; i++)
        {
            var checkResult = ValidateVolunteer(volunteers[i], student, rules);
            if (!checkResult.IsValid)
            {
                report.VolunteerWarnings[i + 1] = checkResult.Errors;
                report.CriticalWarnings.AddRange(checkResult.Errors);
            }
            else if (checkResult.Warnings.Count > 0)
            {
                report.VolunteerWarnings[i + 1] = checkResult.Warnings;
            }
        }

        // 4. 梯度检查
        var gradientWarnings = CheckGradient(volunteers);
        if (gradientWarnings.Count > 0)
        {
            report.Suggestions.AddRange(gradientWarnings);
        }

        // 5. 冲稳保比例检查
        var ratioWarnings = CheckRushStableSafeRatio(volunteers);
        report.Suggestions.AddRange(ratioWarnings);

        // 6. 计算综合风险分数
        report.OverallRiskScore = CalculateOverallRiskScore(
            report.SlipProbability,
            report.WithdrawalProbability,
            volunteers.Count,
            rules.MaxVolunteerCount);

        // 7. 确定风险等级
        report.OverallRiskLevel = DetermineRiskLevel(report.OverallRiskScore);

        // 8. 生成建议
        GenerateSuggestions(report, volunteers, student);

        return report;
    }

    /// <summary>
    /// 选科要求检查
    /// </summary>
    private static bool CheckSubjectRequirement(string requirement, List<string> selectedSubjects)
    {
        if (string.IsNullOrEmpty(requirement) || requirement == "不限")
            return true;

        // 解析选科要求
        var required = requirement.Split(new[] { "、", ",", " " }, StringSplitOptions.RemoveEmptyEntries);

        // 检查是否满足所有要求
        foreach (var r in required)
        {
            if (!selectedSubjects.Any(s => s.Contains(r) || r.Contains(s)))
            {
                return false;
            }
        }

        return true;
    }

    /// <summary>
    /// 身体条件检查
    /// </summary>
    private static bool CheckHealthCondition(string requirement, string studentCondition)
    {
        if (string.IsNullOrEmpty(requirement))
            return true;

        if (string.IsNullOrEmpty(studentCondition))
            return true;

        var restrictions = new[] { "色盲", "色弱", "近视", "听力", "肢体" };
        foreach (var r in restrictions)
        {
            if (requirement.Contains(r) && studentCondition.Contains(r))
            {
                return false;
            }
        }

        return true;
    }

    /// <summary>
    /// 计算滑档概率
    /// </summary>
    public static double CalculateSlipRisk(
        List<double> probabilities,
        double threshold = 0.3)
    {
        if (probabilities.Count == 0) return 1.0;

        // 滑档概率 = 所有志愿录取概率都低于阈值的概率
        // 使用概率乘法原理
        double allFailProb = 1.0;
        foreach (var p in probabilities)
        {
            allFailProb *= (1.0 - Math.Max(p, threshold));
        }

        return allFailProb;
    }

    /// <summary>
    /// 计算退档概率
    /// </summary>
    public static double CalculateWithdrawalRisk(
        double admissionProbability,
        bool hasAdjustMajor,
        bool hasMajorDifference)
    {
        // 基础退档风险
        double baseRisk = 0.02;

        // 不服从调剂增加风险
        if (!hasAdjustMajor)
        {
            baseRisk += 0.15;
        }

        // 专业极差增加风险
        if (hasMajorDifference)
        {
            baseRisk += 0.05;
        }

        // 录取概率越低，退档风险越高
        const double minWithdrawalFactor = 0.3;   // 退档风险最低乘数
        const double probWeight = 0.7;            // 录取概率对退档风险的影响权重
        baseRisk *= Math.Max(minWithdrawalFactor, 1.0 - admissionProbability * probWeight);

        return Math.Min(0.5, baseRisk);
    }

    /// <summary>
    /// 志愿梯度检查
    /// </summary>
    public static List<string> CheckGradient(List<VolunteerInfo> volunteers)
    {
        var warnings = new List<string>();

        for (int i = 1; i < volunteers.Count; i++)
        {
            int gap = volunteers[i - 1].AdmissionRank - volunteers[i].AdmissionRank;

            // 检查位次梯度
            if (gap < 0)
            {
                warnings.Add($"第{i}志愿位次({volunteers[i - 1].AdmissionRank})低于第{i + 1}志愿({volunteers[i].AdmissionRank})，梯度不合理");
            }
            else if (gap < 100)
            {
                warnings.Add($"第{i}志愿与第{i + 1}志愿位次差距过小({gap}位)，建议拉开梯度");
            }
            else if (gap > 5000)
            {
                warnings.Add($"第{i}志愿与第{i + 1}志愿位次差距过大({gap}位)，可能浪费志愿");
            }
        }

        return warnings;
    }

    /// <summary>
    /// 冲稳保比例检查
    /// </summary>
    private static List<string> CheckRushStableSafeRatio(List<VolunteerInfo> volunteers)
    {
        var warnings = new List<string>();

        int rushCount = volunteers.Count(v => v.Level == "冲");
        int stableCount = volunteers.Count(v => v.Level == "稳");
        int safeCount = volunteers.Count(v => v.Level == "保");
        int total = volunteers.Count;

        if (total == 0) return warnings;

        double rushRatio = (double)rushCount / total;
        double safeRatio = (double)safeCount / total;

        // 冲刺过多
        if (rushRatio > 0.4)
        {
            warnings.Add($"冲刺志愿占比{rushRatio:P0}过高，建议不超过30%");
        }

        // 保底不足
        if (safeRatio < 0.2)
        {
            warnings.Add($"保底志愿占比{safeRatio:P0}过低，建议至少20%");
        }

        // 无保底
        if (safeCount == 0)
        {
            warnings.Add("缺少保底志愿，滑档风险极高");
        }

        return warnings;
    }

    /// <summary>
    /// 计算综合风险分数
    /// </summary>
    private static double CalculateOverallRiskScore(
        double slipProb,
        double withdrawalProb,
        int volunteerCount,
        int maxVolunteers)
    {
        double score = 0;

        // 滑档风险权重 50%
        score += slipProb * 0.5;

        // 退档风险权重 30%
        score += withdrawalProb * 0.3;

        // 志愿数量不足风险权重 20%
        if (volunteerCount < maxVolunteers * 0.5)
        {
            score += 0.2 * (1.0 - (double)volunteerCount / maxVolunteers);
        }

        return Math.Min(1.0, score);
    }

    /// <summary>
    /// 确定风险等级
    /// </summary>
    private static RiskLevel DetermineRiskLevel(double riskScore)
    {
        return riskScore switch
        {
            >= 0.7 => RiskLevel.Critical,
            >= 0.5 => RiskLevel.High,
            >= 0.3 => RiskLevel.Medium,
            _ => RiskLevel.Low
        };
    }

    /// <summary>
    /// 生成建议
    /// </summary>
    private static void GenerateSuggestions(
        ComprehensiveRiskReport report,
        List<VolunteerInfo> volunteers,
        StudentInfo student)
    {
        // 滑档风险高
        if (report.SlipProbability > 0.3)
        {
            report.Suggestions.Add($"滑档概率{report.SlipProbability:P0}较高，建议增加保底院校");
        }

        // 退档风险高
        if (report.WithdrawalProbability > 0.1)
        {
            report.Suggestions.Add("建议选择'服从专业调剂'以降低退档风险");
        }

        // 无985/211冲刺
        var hasTopUniversity = volunteers.Any(v => v.UniversityLevel == "985" || v.UniversityLevel == "211");
        if (!hasTopUniversity && student.Rank < 10000)
        {
            report.Suggestions.Add("您的位次较优，可考虑冲刺985/211院校");
        }

        // 专业集中度
        var majorGroups = volunteers.GroupBy(v => v.MajorCategory).ToList();
        if (majorGroups.Count == 1)
        {
            report.Suggestions.Add("所有志愿集中在同一专业类，建议分散风险");
        }
    }
}

/// <summary>

/// 志愿信息
/// </summary>
public class VolunteerInfo
{
    public string UniversityName { get; set; } = "";
    public string MajorName { get; set; } = "";
    public string MajorCategory { get; set; } = "";
    public int AdmissionRank { get; set; }
    public double AdmissionProbability { get; set; }
    public string SubjectRequirement { get; set; } = "";
    public (string Subject, int MinScore)? SingleSubjectRequirement { get; set; }
    public string? HealthRequirement { get; set; }
    public bool HasMajorDifference { get; set; }
    public bool HasAdjustMajor { get; set; } = true;
    public double DensityWeight { get; set; } = 1.0;
    public bool IsBigSmallYear { get; set; }
    public double PlanChangeRate { get; set; }
    public string Level { get; set; } = "";
    public string UniversityLevel { get; set; } = "";
}

/// <summary>
/// 考生信息
/// </summary>
public class StudentInfo
{
    public int Score { get; set; }
    public int Rank { get; set; }
    public int TargetYear { get; set; }
    public List<string> SelectedSubjects { get; set; } = new();
    public int? ChineseScore { get; set; }
    public int? MathScore { get; set; }
    public int? EnglishScore { get; set; }
    public string? HealthCondition { get; set; }
}

/// <summary>
/// 省份规则
/// </summary>
public class ProvinceRules
{
    public int BatchLineScore { get; set; }
    public int MaxVolunteerCount { get; set; } = 40;
    public int MaxUniversityCount { get; set; } = 6;
}
