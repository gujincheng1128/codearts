namespace GaokaoVolunteer.Models;

/// <summary>
/// 批次类型（黑龙江 2026 标准）
/// </summary>
public enum FillingBatch
{
    本科提前批,
    本科批,
    专科提前批,
    专科批
}

/// <summary>
/// 填报方案类型
/// </summary>
public enum FillingPlanType
{
    冲刺型,
    稳妥型,
    按专业选学校
}

/// <summary>
/// 分数段类型
/// </summary>
public enum ScoreTierType
{
    高分段,
    中分段,
    本科线边缘
}

/// <summary>
/// 填报方案配置（进取型/稳妥型 + 专科标准）
/// </summary>
public class FillingPlanConfig
{
    public FillingPlanType Type { get; set; }
    public FillingBatch Batch { get; set; }
    public string Description { get; set; } = "";
    public int TotalSlots { get; set; }
    public int RushCount { get; set; }
    public int StableCount { get; set; }
    public int SafeCount { get; set; }
    public int CushionCount { get; set; }
    public string Ratio { get; set; } = "";
    public string SuitableFor { get; set; } = "";
}

/// <summary>
/// 分数段配置
/// </summary>
public class ScoreTierConfig
{
    public ScoreTierType Type { get; set; }
    public string Description { get; set; } = "";
    public int MinPercentile { get; set; }      // 位次前 X%
    public int MaxPercentile { get; set; }      // 位次前 Y%
    public int MinScorePhysics { get; set; }    // 物理类最低分
    public int MinScoreHistory { get; set; }    // 历史类最低分
    public string RushStrategy { get; set; } = "";
    public string StableStrategy { get; set; } = "";
    public string SafeStrategy { get; set; } = "";
    public string MajorAdvice { get; set; } = "";
    public string Strategy { get; set; } = "";
}

/// <summary>
/// 位次差规则（冲/稳/保 的位次浮动范围）
/// </summary>
public class RankGapRule
{
    public string Level { get; set; } = "";     // 冲/稳/保
    public int MinGap { get; set; }             // 位次差下界（正数=考生位次更靠后）
    public int MaxGap { get; set; }             // 位次差上界
    public string Description { get; set; } = "";
    public double PercentMin { get; set; }      // 占自身位次的最小百分比
    public double PercentMax { get; set; }      // 占自身位次的最大百分比
}

/// <summary>
/// 提前批小批次（5 个）
/// </summary>
public class EarlyBatchItem
{
    public string Name { get; set; } = "";
    public string Description { get; set; } = "";
    public string Recommendation { get; set; } = "";
    public int Priority { get; set; }
}

/// <summary>
/// 志愿填报总配置（根）
/// </summary>
public class RecommendationConfig
{
    public string Province { get; set; } = "";
    public string Year { get; set; } = "";
    public string Title { get; set; } = "";
    public string Summary { get; set; } = "";

    public List<FillingPlanConfig> Plans { get; set; } = new();
    public List<ScoreTierConfig> Tiers { get; set; } = new();
    public List<RankGapRule> RankGapRules { get; set; } = new();
    public List<EarlyBatchItem> EarlyBatches { get; set; } = new();
    public List<string> GoldenPrinciples { get; set; } = new();

    /// <summary>
    /// 根据方案类型 + 批次返回配置
    /// </summary>
    public FillingPlanConfig? GetPlan(FillingPlanType type, FillingBatch batch)
    {
        return Plans.FirstOrDefault(p => p.Type == type && p.Batch == batch);
    }

    /// <summary>
    /// 根据位次百分比判定分数段
    /// </summary>
    public ScoreTierConfig? GetTierByPercentile(double percentile)
    {
        var pct = percentile * 100;
        return Tiers.FirstOrDefault(t => pct >= t.MinPercentile && pct < t.MaxPercentile)
            ?? Tiers.OrderBy(t => t.MinPercentile).LastOrDefault();
    }

    /// <summary>
    /// 根据分数 + 科类判定分数段
    /// </summary>
    public ScoreTierConfig? GetTierByScore(int score, bool isHistory)
    {
        return Tiers.FirstOrDefault(t => score >= (isHistory ? t.MinScoreHistory : t.MinScorePhysics))
            ?? Tiers.OrderBy(t => isHistory ? t.MinScoreHistory : t.MinScorePhysics).LastOrDefault();
    }
}

/// <summary>
/// 黑龙江 2026 填报规则配置工厂
/// 来源：黑龙江省招生考试院发布的 2026 年普通高校招生志愿填报指南
/// </summary>
public static class Heilongjiang2026Config
{
    public static RecommendationConfig Create()
    {
        return new RecommendationConfig
        {
            Province = "黑龙江省",
            Year = "2026",
            Title = "黑龙江 2026 普通类志愿填报规则",
            Summary = "位次优先、冲稳保梯度、填满志愿、服从调剂。本科批 45 个院校专业组，专科批 40 个院校专业组。",

            Plans = new List<FillingPlanConfig>
            {
                new() {
                    Type = FillingPlanType.冲刺型, Batch = FillingBatch.本科批,
                    Description = "适配高分考生、位次靠前、想冲优质院校",
                    TotalSlots = 55, RushCount = 12, StableCount = 28, SafeCount = 10, CushionCount = 5,
                    Ratio = "12:28:10:5",
                    SuitableFor = "高分段 / 位次靠前 / 想冲目标院校"
                },
                new() {
                    Type = FillingPlanType.稳妥型, Batch = FillingBatch.本科批,
                    Description = "适配 80% 普通考生、分数/位次中游、求稳优先",
                    TotalSlots = 55, RushCount = 8, StableCount = 22, SafeCount = 20, CushionCount = 5,
                    Ratio = "8:22:20:5",
                    SuitableFor = "中游考生 / 位次波动大 / 求稳优先"
                },
                new() {
                    Type = FillingPlanType.冲刺型, Batch = FillingBatch.专科批,
                    Description = "专科批标准方案（兜底+就业优先）",
                    TotalSlots = 40, RushCount = 8, StableCount = 20, SafeCount = 10, CushionCount = 2,
                    Ratio = "8:20:10:2",
                    SuitableFor = "国企定向 / 公办专科 / 升学类（专升本）"
                },
                new() {
                    Type = FillingPlanType.稳妥型, Batch = FillingBatch.专科批,
                    Description = "专科批标准方案（兜底+就业优先）",
                    TotalSlots = 40, RushCount = 8, StableCount = 20, SafeCount = 10, CushionCount = 2,
                    Ratio = "8:20:10:2",
                    SuitableFor = "保底为主 / 求稳妥"
                },
                new() {
                    Type = FillingPlanType.按专业选学校, Batch = FillingBatch.本科批,
                    Description = "按专业意向选学校，45个志愿梯度分配（冲8+稳20+保12+垫5）",
                    TotalSlots = 45, RushCount = 8, StableCount = 20, SafeCount = 12, CushionCount = 5,
                    Ratio = "8:20:12:5",
                    SuitableFor = "专业优先 / 位次中游 / 求稳"
                }
            },

            Tiers = new List<ScoreTierConfig>
            {
                new() {
                    Type = ScoreTierType.高分段,
                    Description = "特控线以上，位次前 15%",
                    MinPercentile = 0, MaxPercentile = 15,
                    MinScorePhysics = 480, MinScoreHistory = 470,
                    RushStrategy = "985/211 双一流院校冷门专业组、省外头部双一流分校、东北片区 211（吉大、辽大、哈工大威海/深圳）",
                    StableStrategy = "省内哈工大、哈工程、东北林大、东北农大；省外普通 211、省属重点一本",
                    SafeStrategy = "省内黑大、哈师大、哈理工；省外公办一本；振兴龙江计划、国家专项计划（降分录取，优先填报）",
                    MajorAdvice = "计算机、电气、师范、医学、法学、财会、自动化（国企/考公适配）",
                    Strategy = "冲 985/211 冷门 / 稳 211 + 重点一本 / 保 双非一本 + 专项"
                },
                new() {
                    Type = ScoreTierType.中分段,
                    Description = "本科线 - 特控线，位次 15%-60%",
                    MinPercentile = 15, MaxPercentile = 60,
                    MinScorePhysics = 380, MinScoreHistory = 370,
                    RushStrategy = "省外公办二本、省内省属公办本科（黑科大、黑中医、齐大、牡师院等）",
                    StableStrategy = "省内公办本科为主（性价比最高，就业适配本地国企、考公），省外偏远地区公办二本",
                    SafeStrategy = "省内民办本科、省外优质民办本科；优先选公办，民办兜底",
                    MajorAdvice = "师范、护理、土木、机械、农林、经管类（就业稳定，避开冷门天坑专业）",
                    Strategy = "冲 省外公办二本 / 稳 省内公办 / 保 民办兜底"
                },
                new() {
                    Type = ScoreTierType.本科线边缘,
                    Description = "位次 60% 以后",
                    MinPercentile = 60, MaxPercentile = 100,
                    MinScorePhysics = 340, MinScoreHistory = 330,
                    RushStrategy = "省内民办本科、省外偏远公办二本（招生计划少、往年捡漏院校）",
                    StableStrategy = "省内头部民办本科（东方学院、剑桥学院等）",
                    SafeStrategy = "省外民办本科 + 优质公办专科（本科滑档直接保专科）",
                    MajorAdvice = "本科专科同时填报，专科优先公办，预留专升本通道",
                    Strategy = "本科冲民办 / 稳头部民办 / 保优质公办专科"
                }
            },

            RankGapRules = new List<RankGapRule>
            {
                new() {
                    Level = "冲", MinGap = 0, MaxGap = 0,
                    PercentMin = -0.40, PercentMax = -0.20,
                    Description = "目标院校录取位次约为考生位次的 115%–140%（位次差 -40%~-20%），录取概率 30%-50%"
                },
                new() {
                    Level = "稳", MinGap = 0, MaxGap = 0,
                    PercentMin = -0.20, PercentMax = -0.05,
                    Description = "目标院校录取位次约为考生位次的 95%–115%（位次差 -20%~-5%），录取概率 60%-80%"
                },
                new() {
                    Level = "保", MinGap = 0, MaxGap = 0,
                    PercentMin = -0.05, PercentMax = 0.15,
                    Description = "目标院校录取位次优于考生位次 5%–20%（位次差 -5%~15%），录取概率 80%–100%+"
                },
                new() {
                    Level = "垫", MinGap = 0, MaxGap = 0,
                    PercentMin = 0.15, PercentMax = 0.40,
                    Description = "目标院校录取位次优于考生位次 20%–40%（位次差 15%~40%），录取概率接近 110%–130%"
                }
            },

            EarlyBatches = new List<EarlyBatchItem>
            {
                new() { Priority = 1, Name = "招飞", Description = "空军/海军/民航飞行员",
                    Recommendation = "适合视力达标、身体素质好的考生" },
                new() { Priority = 2, Name = "军警类", Description = "军队院校、公安院校",
                    Recommendation = "黑龙江公安警官职业学院，男生优先，就业包分配" },
                new() { Priority = 3, Name = "公费计划", Description = "国家公费师范、地方公费师范、免费医学生",
                    Recommendation = "毕业包分配、有编制，中分段考生必冲" },
                new() { Priority = 4, Name = "特殊院校", Description = "北电科、港中文、上纽大、深北莫（综合评价）",
                    Recommendation = "分数高可报，分数线通常较高" },
                new() { Priority = 5, Name = "其他提前批", Description = "教育部直属师范、北外、北语等",
                    Recommendation = "提前批录取优先级最高，不影响普通本科批，符合条件务必填报" }
            },

            GoldenPrinciples = new List<string>
            {
                "填满所有志愿：45 个本科、40 个专科全部填满，志愿越多录取概率越高",
                "服从调剂必勾：平行志愿一次投档，不服从调剂直接退档，只能走征集志愿",
                "优先位次、次看分数：每年分数线波动，位次最稳定，以近 3 年位次为核心",
                "省内院校性价比最高：黑龙江国企、考公、事业单位招聘优先本省本科",
                "专项计划必冲：振兴龙江计划、国家专项、高校专项，降分录取",
                "专业组内避坑：核对专业组内所有专业，无完全无法接受的专业再勾选调剂"
            }
        };
    }
}
