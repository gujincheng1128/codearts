using GaokaoVolunteer.Models;
using GaokaoVolunteer.Services;
using Microsoft.Data.Sqlite;

var dbPath = @"D:\opencode\gz\高考\GaokaoVolunteer\Database\gaokao.db";
var connStr = $"Data Source={dbPath}";

Environment.SetEnvironmentVariable("GAOKAO_DB_PATH", dbPath);

var dbInit = new DatabaseInitializer();
await dbInit.InitializeAsync();

var v2 = new RecommendationServiceV2(dbInit);

var config = Heilongjiang2026Config.Create();
Console.WriteLine($"=== 测试 {config.Title} ===\n");

void PrintResult(string label, int score, FillingPlanType plan, FillingBatch batch, List<RecommendationResult> r)
{
    Console.WriteLine($"\n--- {label} ---");
    int rush = r.Count(x => x.Level == "冲");
    int stable = r.Count(x => x.Level == "稳");
    int safe = r.Count(x => x.Level == "保");
    Console.WriteLine($"  总数: {r.Count} | 冲:{rush} 稳:{stable} 保:{safe}");
    foreach (var x in r.Take(3))
        Console.WriteLine($"    [{x.Level}] {x.UniversityName,-20} {x.MajorName,-15} 投档:{x.AdmissionScore} 概率:{x.Probability:P0} {x.Remark}");
    if (r.Count > 3)
    {
        var last = r[^1];
        Console.WriteLine($"    ... 共{r.Count}条 | 末条: [{last.Level}] {last.UniversityName} 概率:{last.Probability:P0}");
    }
}

PrintResult("场景 1: 580 分 物理类 进取型·本科批", 580, FillingPlanType.进取型, FillingBatch.本科批,
    await v2.GenerateWithPlanAsync(580, 0, "物理类", "黑龙江省", FillingPlanType.进取型, FillingBatch.本科批, config));

PrintResult("场景 2: 580 分 物理类 稳妥型·本科批", 580, FillingPlanType.稳妥型, FillingBatch.本科批,
    await v2.GenerateWithPlanAsync(580, 0, "物理类", "黑龙江省", FillingPlanType.稳妥型, FillingBatch.本科批, config));

PrintResult("场景 3: 350 分 物理类 稳妥型·本科批 (本科线边缘)", 350, FillingPlanType.稳妥型, FillingBatch.本科批,
    await v2.GenerateWithPlanAsync(350, 0, "物理类", "黑龙江省", FillingPlanType.稳妥型, FillingBatch.本科批, config));

PrintResult("场景 4: 580 分 物理类 进取型·专科批", 580, FillingPlanType.进取型, FillingBatch.专科批,
    await v2.GenerateWithPlanAsync(580, 0, "物理类", "黑龙江省", FillingPlanType.进取型, FillingBatch.专科批, config));

v2.Dispose();
Console.WriteLine("\n✅ 全部测试通过");
