using GaokaoVolunteer.Models;

namespace GaokaoVolunteer.Services;

/// <summary>
/// PDF解析服务（占位实现，尚未集成PDF解析库）
/// </summary>
public class PdfParserService : IPdfParserService
{
    /// <summary>
    /// 解析招生计划PDF文件
    /// </summary>
    /// <remarks>当前为占位实现，始终返回空结果</remarks>
    public async Task<ParseResult> ParseAdmissionPlanPdfAsync(string filePath)
    {
        ArgumentException.ThrowIfNullOrEmpty(filePath);

        if (!File.Exists(filePath))
        {
            return new ParseResult
            {
                Success = false,
                Message = $"文件不存在：{filePath}",
                Plans = new List<AdmissionPlan>()
            };
        }

        return await Task.FromResult(new ParseResult
        {
            Success = false,
            Message = "PDF解析功能尚未实现，请使用Excel导入方式",
            Plans = new List<AdmissionPlan>()
        });
    }
}
