using System.Text;
using Microsoft.Data.Sqlite;

Encoding.RegisterProvider(CodePagesEncodingProvider.Instance);
var gbk = Encoding.GetEncoding(936);
Console.OutputEncoding = gbk;

var dbPath = @"D:\opencode\gz\高考\GaokaoVolunteer\Database\gaokao.db";

using var conn = new SqliteConnection($"Data Source={dbPath}");
conn.Open();

Console.WriteLine("=== P0+P1 Cleaning ===\n");

Console.WriteLine("[1] Province 归一化");
int pNorm = 0;
using (var c = new SqliteCommand(
    @"UPDATE ScoreSegments SET Province = '黑龙江省' WHERE Province != '黑龙江省';
      UPDATE AdmissionLines SET Province = '黑龙江省' WHERE Province != '黑龙江省';
      SELECT changes()", conn))
{
    pNorm = Convert.ToInt32(c.ExecuteScalar());
}
Console.WriteLine($"  更新 {pNorm} 行\n");

Console.WriteLine("[2] 删除负 CumulativeRank");
int delNeg = 0;
using (var c = new SqliteCommand("DELETE FROM ScoreSegments WHERE CumulativeRank < 0", conn))
    delNeg = c.ExecuteNonQuery();
Console.WriteLine($"  删除 {delNeg} 行\n");

Console.WriteLine("[3] 删除空 SubjectType / Province / Score");
int delEmpty = 0;
using (var c = new SqliteCommand(
    @"DELETE FROM ScoreSegments WHERE SubjectType='' OR SubjectType IS NULL OR Province='' OR Province IS NULL OR Score IS NULL;
      DELETE FROM AdmissionLines WHERE SubjectType='' OR SubjectType IS NULL OR UniversityName='' OR UniversityName IS NULL;
      SELECT changes()", conn))
{
    delEmpty = Convert.ToInt32(c.ExecuteScalar());
}
Console.WriteLine($"  删除 {delEmpty} 行\n");

Console.WriteLine("[4] 删除 ScoreSegments 中 CumulativeRank 不单调递增的行（同 Year+Subject+Score）");
int delNonMono = 0;
using (var c = new SqliteCommand(
    @"DELETE FROM ScoreSegments
      WHERE Id IN (
        SELECT s1.Id FROM ScoreSegments s1
        JOIN ScoreSegments s2
          ON s1.Year=s2.Year AND s1.SubjectType=s2.SubjectType AND s1.Score=s2.Score
        WHERE s1.Id > s2.Id
      )", conn))
    delNonMono = c.ExecuteNonQuery();
Console.WriteLine($"  删除 {delNonMono} 行（同分保留最小 Id）\n");

Console.WriteLine("[5] 重算 CumulativeRank（按 Year+SubjectType+Score DESC 累加 SegmentCount）");
int updated = 0;
using (var tx = conn.BeginTransaction())
{
    var groups = new List<(int year, string subject)>();
    using (var c = new SqliteCommand(
        "SELECT DISTINCT Year, SubjectType FROM ScoreSegments ORDER BY Year, SubjectType", conn, tx))
    using (var r = c.ExecuteReader())
        while (r.Read()) groups.Add((Convert.ToInt32(r.GetValue(0)), r.GetString(1)));

    foreach (var g in groups)
    {
        var rows = new List<(int id, int seg)>();
        using (var c = new SqliteCommand(
            "SELECT Id, SegmentCount FROM ScoreSegments WHERE Year=@y AND SubjectType=@s ORDER BY Score DESC, Id",
            conn, tx))
        {
            c.Parameters.AddWithValue("@y", g.year);
            c.Parameters.AddWithValue("@s", g.subject);
            using var rr = c.ExecuteReader();
            while (rr.Read()) rows.Add((Convert.ToInt32(rr.GetValue(0)), Convert.ToInt32(rr.GetValue(1))));
        }

        int cum = 0;
        using var upd = new SqliteCommand("UPDATE ScoreSegments SET CumulativeRank=@c WHERE Id=@id", conn, tx);
        upd.Parameters.Add("@c", SqliteType.Integer);
        upd.Parameters.Add("@id", SqliteType.Integer);
        foreach (var (id, seg) in rows)
        {
            cum += seg;
            upd.Parameters["@c"].Value = cum;
            upd.Parameters["@id"].Value = id;
            upd.ExecuteNonQuery();
            updated++;
        }
    }
    tx.Commit();
}
Console.WriteLine($"  更新 {updated} 行\n");

Console.WriteLine("[6] VACUUM");
using (var c = new SqliteCommand("VACUUM", conn))
    c.ExecuteNonQuery();
Console.WriteLine("  Done\n");

Console.WriteLine("=== Final counts ===");
using (var c = new SqliteCommand("SELECT COUNT(*) FROM ScoreSegments", conn))
    Console.WriteLine($"  ScoreSegments: {Convert.ToInt64(c.ExecuteScalar())}");
using (var c = new SqliteCommand("SELECT COUNT(*) FROM AdmissionLines", conn))
    Console.WriteLine($"  AdmissionLines: {Convert.ToInt64(c.ExecuteScalar())}");

Console.WriteLine("\n=== Validation ===");
using (var c = new SqliteCommand("SELECT DISTINCT Province FROM ScoreSegments UNION SELECT DISTINCT Province FROM AdmissionLines", conn))
using (var r = c.ExecuteReader())
{
    Console.Write("  Province: ");
    while (r.Read()) Console.Write($"'{r.GetString(0)}' ");
    Console.WriteLine();
}
using (var c = new SqliteCommand("SELECT MIN(CumulativeRank), MAX(CumulativeRank), COUNT(*) FROM ScoreSegments WHERE CumulativeRank<0", conn))
using (var r = c.ExecuteReader())
{
    if (r.Read()) Console.WriteLine($"  Negative CumulativeRank: {(Convert.ToInt64(r.GetValue(2)))}");
}
using (var c = new SqliteCommand("SELECT MIN(Year), MAX(Year) FROM ScoreSegments", conn))
using (var r = c.ExecuteReader())
{
    if (r.Read()) Console.WriteLine($"  ScoreSegments year range: {r.GetValue(0)} - {r.GetValue(1)}");
}
using (var c = new SqliteCommand("SELECT MIN(Year), MAX(Year) FROM AdmissionLines", conn))
using (var r = c.ExecuteReader())
{
    if (r.Read()) Console.WriteLine($"  AdmissionLines year range: {r.GetValue(0)} - {r.GetValue(1)}");
}
