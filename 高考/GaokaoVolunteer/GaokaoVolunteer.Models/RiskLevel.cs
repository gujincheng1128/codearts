namespace GaokaoVolunteer.Models;

/// <summary>
/// 风险等级枚举（全局统一，供 Models/Services/Algorithms 共用）
/// </summary>
public enum RiskLevel
{
    /// <summary>安全</summary>
    Safe = 0,
    /// <summary>低风险</summary>
    Low = 1,
    /// <summary>中风险</summary>
    Medium = 2,
    /// <summary>高风险</summary>
    High = 3,
    /// <summary>极高风险</summary>
    Critical = 4
}
