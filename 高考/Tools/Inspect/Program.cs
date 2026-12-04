using System.Data;
using System.Text;
using ExcelDataReader;
using Microsoft.Data.Sqlite;

Encoding.RegisterProvider(CodePagesEncodingProvider.Instance);
var gbk = Encoding.GetEncoding(936);
Console.OutputEncoding = gbk;

var sjDir = @"D:\opencode\gz\高考\sj";
var files = Directory.GetFiles(sjDir);
Array.Sort(files);

foreach (var f in files)
{
    var name = Path.GetFileName(f);
    Console.WriteLine($"\n========== {name} ==========");

    string ftype = "Unknown", year = "?", subject = "?";
    if (name.Contains("一分一档") || name.Contains("一分段")) ftype = "ScoreSegment";
    else if (name.Contains("投档线") || name.Contains("投档分数")) ftype = "AdmissionLine";

    var yearMatch = System.Text.RegularExpressions.Regex.Match(name, @"\b(20\d{2})\b");
    if (yearMatch.Success) year = yearMatch.Groups[1].Value;

    if (name.Contains("物理类") || name.Contains("理科")) subject = "物理类";
    else if (name.Contains("历史类") || name.Contains("文科") || name.Contains("文史")) subject = "历史类";

    Console.WriteLine($"Type={ftype}  Year={year}  Subject={subject}");

    try
    {
        using var stream = File.OpenRead(f);
        using var reader = ExcelReaderFactory.CreateReader(stream);
        var ds = reader.AsDataSet();

        Console.WriteLine($"Sheets: {ds.Tables.Count}");
        for (int si = 0; si < ds.Tables.Count; si++)
        {
            var t = ds.Tables[si];
            Console.WriteLine($"  [{si}] {t.TableName}  rows={t.Rows.Count}  cols={t.Columns.Count}");
            int dump = Math.Min(3, t.Rows.Count);
            for (int r = 0; r < dump; r++)
            {
                var vals = Enumerable.Range(0, t.Columns.Count).Select(c => t.Rows[r][c]?.ToString()?.Trim() ?? "");
                Console.WriteLine($"    R{r}: {string.Join(" | ", vals)}");
            }
        }
    }
    catch (Exception ex)
    {
        Console.WriteLine($"  ERROR: {ex.Message}");
    }
}
