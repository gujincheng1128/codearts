using System.Data;
using System.Text;
using System.Text.RegularExpressions;
using ExcelDataReader;
using Microsoft.Data.Sqlite;

Encoding.RegisterProvider(CodePagesEncodingProvider.Instance);

var dbPath = @"D:\opencode\gz\高考\GaokaoVolunteer\Database\gaokao.db";
var sjDir = @"D:\opencode\gz\高考\sj";
var backupPath = Path.Combine(
    Path.GetDirectoryName(dbPath)!,
    $"gaokao_backup_pre_2025adm_{DateTime.Now:yyyyMMdd_HHmmss}.db");

// 待导入的 2 个文件
var filesToImport = new[]
{
    new { Path = Path.Combine(sjDir, "2025年普通高校招生普通本科批平行志愿投档分数线（物理类）.xlsx"), Subject = "物理类" },
    new { Path = Path.Combine(sjDir, "2025年普通高校招生普通本科批平行志愿投档分数线（历史类）.xlsx"), Subject = "历史类" }
};

// 1. 备份
File.Copy(dbPath, backupPath, overwrite: false);
Console.WriteLine($"[1/3] 备份 → {backupPath}");

using var conn = new SqliteConnection($"Data Source={dbPath}");
conn.Open();

var grandTotal = 0;
var grandSkipped = 0;
var grandFailed = 0;

using (var tx = conn.BeginTransaction())
{
    foreach (var f in filesToImport)
    {
        Console.WriteLine($"\n[2/3] 导入: {Path.GetFileName(f.Path)}");
        Console.WriteLine($"  科类: {f.Subject}");

        using var stream = File.OpenRead(f.Path);
        using var reader = ExcelReaderFactory.CreateReader(stream);
        var ds = reader.AsDataSet();
        var table = ds.Tables[0];
        Console.WriteLine($"  Sheet '{table.TableName}': {table.Rows.Count} 行");

        // 列映射: 0=科类 1=院校代号 2=院校名称 3=专业组代号 4=专业组名称
        //         5=投档分数 6=语数之和 7=语数最高 8=外语 9=首选 10=再选最高 11=再选次高
        const int SKIP_TITLE = 2; // 跳过标题 + 表头

        int inserted = 0, skipped = 0, failed = 0;

        // 用 prepared statement 提速
        using var cmd = new SqliteCommand(@"
            INSERT OR IGNORE INTO AdmissionLines
            (Year, Province, SubjectType, UniversityCode, UniversityName,
             GroupCode, GroupName, AdmissionScore,
             ChineseMathSum, ChineseMathMax, English,
             FirstSubject, SecondSubjectMax, SecondSubjectMin)
            VALUES
            (@y, @p, @s, @uc, @un, @gc, @gn, @score,
             @cms, @cmm, @eng, @fs, @smax, @smin)", conn, tx);

        var pY = cmd.Parameters.Add("@y", SqliteType.Integer);
        var pP = cmd.Parameters.Add("@p", SqliteType.Text);
        var pS = cmd.Parameters.Add("@s", SqliteType.Text);
        var pUC = cmd.Parameters.Add("@uc", SqliteType.Text);
        var pUN = cmd.Parameters.Add("@un", SqliteType.Text);
        var pGC = cmd.Parameters.Add("@gc", SqliteType.Text);
        var pGN = cmd.Parameters.Add("@gn", SqliteType.Text);
        var pScore = cmd.Parameters.Add("@score", SqliteType.Integer);
        var pCMS = cmd.Parameters.Add("@cms", SqliteType.Integer);
        var pCMM = cmd.Parameters.Add("@cmm", SqliteType.Integer);
        var pEng = cmd.Parameters.Add("@eng", SqliteType.Integer);
        var pFS = cmd.Parameters.Add("@fs", SqliteType.Integer);
        var pSMax = cmd.Parameters.Add("@smax", SqliteType.Integer);
        var pSMin = cmd.Parameters.Add("@smin", SqliteType.Integer);

        for (int r = SKIP_TITLE; r < table.Rows.Count; r++)
        {
            var row = table.Rows[r];
            try
            {
                var subject = row[0]?.ToString()?.Trim() ?? "";
                var univCode = row[1]?.ToString()?.Trim() ?? "";
                var univName = row[2]?.ToString()?.Trim() ?? "";
                var groupCode = row[3]?.ToString()?.Trim() ?? "";
                var groupName = row[4]?.ToString()?.Trim() ?? "";

                if (string.IsNullOrEmpty(univCode) || string.IsNullOrEmpty(univName))
                {
                    failed++;
                    continue;
                }

                // 校验科类
                if (subject != f.Subject)
                {
                    Console.WriteLine($"  ⚠️ R{r}: 科类不匹配（行='{subject}' 文件='{f.Subject}'）→ 仍按文件科类入库");
                }

                pY.Value = 2025;
                pP.Value = "黑龙江省";
                pS.Value = f.Subject;
                pUC.Value = univCode;
                pUN.Value = univName;
                pGC.Value = groupCode;
                pGN.Value = string.IsNullOrEmpty(groupName) ? "" : groupName;
                pScore.Value = ParseInt(row[5]);
                pCMS.Value = ParseInt(row[6]);
                pCMM.Value = ParseInt(row[7]);
                pEng.Value = ParseInt(row[8]);
                pFS.Value = ParseInt(row[9]);
                pSMax.Value = ParseInt(row[10]);
                pSMin.Value = ParseInt(row[11]);

                var rows = cmd.ExecuteNonQuery();
                if (rows > 0) inserted++;
                else skipped++;
            }
            catch (Exception ex)
            {
                failed++;
                if (failed <= 3) Console.WriteLine($"  ❌ R{r}: {ex.Message}");
            }
        }

        Console.WriteLine($"  ✅ 新增: {inserted:N0}  跳过(重复): {skipped:N0}  失败: {failed:N0}");
        grandTotal += inserted;
        grandSkipped += skipped;
        grandFailed += failed;
    }

    tx.Commit();
    Console.WriteLine($"\n[3/3] ✅ 事务提交");
}

// 验证
Console.WriteLine($"\n=== 验证 ===");
using (var c = new SqliteCommand("SELECT Year, SubjectType, COUNT(*) FROM AdmissionLines WHERE Year=2025 GROUP BY Year, SubjectType", conn))
using (var r = c.ExecuteReader())
{
    while (r.Read()) Console.WriteLine($"  2025 {r.GetString(1)}: {r.GetInt32(2):N0} 行");
}
using (var c = new SqliteCommand("SELECT COUNT(*) FROM AdmissionLines", conn))
    Console.WriteLine($"  AdmissionLines 总行数: {Convert.ToInt32(c.ExecuteScalar()):N0}");

Console.WriteLine($"\n=== 总计 ===");
Console.WriteLine($"  新增: {grandTotal:N0}");
Console.WriteLine($"  跳过(重复): {grandSkipped:N0}");
Console.WriteLine($"  失败: {grandFailed:N0}");
Console.WriteLine($"  💾 备份: {backupPath}");

static int ParseInt(object? v) => v == null || v == DBNull.Value ? 0 : int.TryParse(v.ToString()?.Trim(), out var n) ? n : 0;
