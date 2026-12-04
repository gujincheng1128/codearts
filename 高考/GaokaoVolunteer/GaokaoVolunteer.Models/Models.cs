namespace GaokaoVolunteer.Models;

/// <summary>
/// 一分一段表数据
/// </summary>
public class ScoreSegment
{
    public int Id { get; set; }
    public int Year { get; set; }
    public string Province { get; set; } = "";
    public string SubjectType { get; set; } = ""; // 物理类/历史类
    public int Score { get; set; }
    public int SegmentCount { get; set; } // 本分数段人数
    public int CumulativeRank { get; set; } // 累计位次
    public DateTime CreatedAt { get; set; }
}

/// <summary>
/// 投档线数据
/// </summary>
public class AdmissionLine
{
    public int Id { get; set; }
    public int Year { get; set; }
    public string Province { get; set; } = "";
    public string CollegeCode { get; set; } = "";
    public string CollegeName { get; set; } = "";
    public string MajorGroup { get; set; } = ""; // 专业组
    public string MajorCode { get; set; } = "";
    public string MajorName { get; set; } = "";
    public int AdmissionScore { get; set; } // 投档线
    public int MinRank { get; set; } // 最低位次
    public int PlanCount { get; set; } // 计划数
    public string SubjectRequirement { get; set; } = ""; // 选科要求
    public string Tuition { get; set; } = "";
    public string SchoolingLength { get; set; } = "";
    public DateTime CreatedAt { get; set; }
}

/// <summary>
/// 招生计划
/// </summary>
public class AdmissionPlan
{
    public int Id { get; set; }
    public int Year { get; set; }
    public string Province { get; set; } = "";
    public string CollegeCode { get; set; } = "";
    public string CollegeName { get; set; } = "";
    public string MajorCode { get; set; } = "";
    public string MajorName { get; set; } = "";
    public string SubjectRequire { get; set; } = "";
    public int PlanNum { get; set; }
    public string SchoolingLength { get; set; } = "";
    public decimal Tuition { get; set; }
    public string PhysicalExam { get; set; } = "";
    public string Remark { get; set; } = "";
    public string Version { get; set; } = ""; // 初稿版/最终版
    public double Confidence { get; set; } // 解析置信度
    public DateTime CreatedAt { get; set; }
}

/// <summary>
/// 院校信息
/// </summary>
public class University
{
    public int Id { get; set; }
    public string Code { get; set; } = "";
    public string Name { get; set; } = "";
    public string Province { get; set; } = "";
    public string City { get; set; } = "";
    public string Type { get; set; } = ""; // 985/211/双一流/普通
    public string Level { get; set; } = ""; // 本科/专科
    public string Website { get; set; } = "";
    public string Introduction { get; set; } = "";
}

/// <summary>
/// 用户信息
/// </summary>
public class User
{
    public int Id { get; set; }
    public string Username { get; set; } = "";
    public string Password { get; set; } = "";
    public string Role { get; set; } = "user"; // admin/user
    public string Phone { get; set; } = "";
    public string Email { get; set; } = "";
    public DateTime CreatedAt { get; set; }
    public DateTime LastLoginAt { get; set; }
}

/// <summary>
/// 考生档案
/// </summary>
public class StudentProfile
{
    public int Id { get; set; }
    public int UserId { get; set; }
    public string Name { get; set; } = "";
    public string IdCard { get; set; } = "";
    public string Province { get; set; } = "";
    public string SubjectType { get; set; } = ""; // 物理类/历史类
    public int Score { get; set; }
    public int Rank { get; set; }
    public DateTime ExamYear { get; set; }
}

/// <summary>
/// 志愿方案
/// </summary>
public class VolunteerScheme
{
    public int Id { get; set; }
    public int UserId { get; set; }
    public string SchemeName { get; set; } = "";
    public DateTime CreatedAt { get; set; }
    public List<VolunteerItem> Items { get; set; } = new();
}

/// <summary>
/// 志愿条目
/// </summary>
public class VolunteerItem
{
    public int Id { get; set; }
    public int SchemeId { get; set; }
    public int Priority { get; set; } // 志愿顺序
    public string CollegeCode { get; set; } = "";
    public string CollegeName { get; set; } = "";
    public string MajorCode { get; set; } = "";
    public string MajorName { get; set; } = "";
    public string Level { get; set; } = ""; // 冲/稳/保
    public double Probability { get; set; }
}
