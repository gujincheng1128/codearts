using GaokaoVolunteer.Services;
using GaokaoVolunteer.Models;

// 独立测试程序：直接调用推荐逻辑
Console.OutputEncoding = System.Text.Encoding.UTF8;

Console.WriteLine("================================================================================");
Console.WriteLine("高考志愿填报系统 - 推荐引擎独立测试");
Console.WriteLine("================================================================================");

var dbInitializer = new DatabaseInitializer();
var service = new RecommendationServiceV2(dbInitializer);

// 测试不同考生位次
int[] testRanks = { 5000, 10000, 20000, 30000 };

foreach (var studentRank in testRanks)
{
    Console.WriteLine($"\n{'=',-80}");
    Console.WriteLine($"考生位次: {studentRank} 名（物理类）");
    Console.WriteLine($"{'=',-80}");
    
    try
    {
        var results = await service.GenerateRecommendationsAsync(
            0, studentRank, "物理类", "黑龙江省");
        
        // 统计各档位数量
        var tierCounts = results.GroupBy(r => r.Level)
            .ToDictionary(g => g.Key, g => g.Count());
        
        Console.WriteLine($"\n各档位推荐数量:");
        foreach (var tier in new[] { "冲一冲", "稳一稳", "保一保", "垫一垫" })
        {
            var count = tierCounts.GetValueOrDefault(tier, 0);
            Console.WriteLine($"  {tier}: {count} 个");
        }
        
        // 显示垫一垫档位详情
        var cushion = results.Where(r => r.Level == "垫一垫").ToList();
        Console.WriteLine($"\n垫一垫档位院校详情（录取位次范围: {(int)(studentRank * 1.15)}-{(int)(studentRank * 1.40)} 名）:");
        
        // 按院校代号去重
        var uniqueUniversities = new Dictionary<string, List<RecommendationResult>>();
        foreach (var item in cushion)
        {
            if (!uniqueUniversities.ContainsKey(item.UniversityCode))
                uniqueUniversities[item.UniversityCode] = new List<RecommendationResult>();
            uniqueUniversities[item.UniversityCode].Add(item);
        }
        
        foreach (var (code, items) in uniqueUniversities.Take(10))
        {
            var first = items[0];
            Console.WriteLine($"  {code} - {first.UniversityName}");
            Console.WriteLine($"    录取位次: {first.AdmissionRank} 名, 位次差: {first.RankGapPercent:P1}");
            Console.WriteLine($"    专业数: {items.Count}");
        }
        
        // 检查北京大学和中国传媒大学
        var beida = results.Where(r => r.UniversityCode == "1001").ToList();
        var zhongchuan = results.Where(r => r.UniversityCode == "1023").ToList();
        
        Console.WriteLine($"\n北京大学（1001）位置:");
        if (beida.Any())
        {
            foreach (var item in beida)
                Console.WriteLine($"  {item.Level} - 组{item.MajorCode} - {item.MajorName} (位次差: {item.RankGapPercent:P1})");
        }
        else
        {
            Console.WriteLine("  未在推荐结果中（应该在淘汰列表）");
        }
        
        Console.WriteLine($"\n中国传媒大学（1023）位置:");
        if (zhongchuan.Any())
        {
            foreach (var item in zhongchuan)
                Console.WriteLine($"  {item.Level} - 组{item.MajorCode} - {item.MajorName} (位次差: {item.RankGapPercent:P1})");
        }
        else
        {
            Console.WriteLine("  未在推荐结果中");
        }
    }
    catch (Exception ex)
    {
        Console.WriteLine($"错误: {ex.Message}");
        Console.WriteLine($"堆栈: {ex.StackTrace}");
    }
}

Console.WriteLine($"\n{'=',-80}");
Console.WriteLine("测试完成");
Console.WriteLine("================================================================================");
