using System.Data;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using ExcelDataReader;
using Microsoft.Data.Sqlite;

Encoding.RegisterProvider(CodePagesEncodingProvider.Instance);
var gbk = Encoding.GetEncoding(936);
Console.OutputEncoding = gbk;

var sjDir = @"D:\opencode\gz\高考\sj";
var dbPath = @"D:\opencode\gz\高考\GaokaoVolunteer\Database\gaokao.db";

Console.WriteLine($"=== RebuildDb ===");
Console.WriteLine($"Source: {sjDir}");
Console.WriteLine($"Target: {dbPath}");

using var conn = new SqliteConnection($"Data Source={dbPath}");
conn.Open();

Console.WriteLine("\n[1/3] Truncating ScoreSegments and AdmissionLines...");
using (var tx = conn.BeginTransaction())
{
    using (var c = new SqliteCommand("DELETE FROM ScoreSegments", conn, tx)) c.ExecuteNonQuery();
    using (var c = new SqliteCommand("DELETE FROM AdmissionLines", conn, tx)) c.ExecuteNonQuery();
    using (var c = new SqliteCommand("DELETE FROM sqlite_sequence WHERE name='ScoreSegments'", conn, tx)) c.ExecuteNonQuery();
    using (var c = new SqliteCommand("DELETE FROM sqlite_sequence WHERE name='AdmissionLines'", conn, tx)) c.ExecuteNonQuery();
    tx.Commit();
}
Console.WriteLine("  Done");

var files = Directory.GetFiles(sjDir);
Array.Sort(files);

int segImported = 0, admImported = 0, segSkipped = 0, admSkipped = 0, broken = 0;
int filesScoreSeg = 0, filesAdm = 0;

foreach (var f in files)
{
    var name = Path.GetFileName(f);
    Console.WriteLine($"\n  → {name}");

    string ftype;
    if (name.Contains("一分一档") || name.Contains("一分段")) ftype = "ScoreSegment";
    else if (name.Contains("投档线") || name.Contains("投档分数") || name.Contains("录取院校") || name.Contains("123")) ftype = "AdmissionLine";
    else { Console.WriteLine("    ⚠️ Unknown type, skip"); continue; }

    int year = 0;
    for (int y = 2014; y <= 2025; y++)
        if (name.Contains(y.ToString())) { year = y; break; }
    if (year == 0) { Console.WriteLine("    ⚠️ No year, skip"); continue; }

    try
    {
        DataSet ds;
        using (var stream = File.OpenRead(f))
        using (var reader = ExcelReaderFactory.CreateReader(stream))
            ds = reader.AsDataSet();

        var table = ds.Tables.Cast<DataTable>().FirstOrDefault(t => t.Rows.Count > 0);
        if (table == null) { Console.WriteLine("    ⚠️ All sheets empty, skip"); broken++; continue; }

        if (ftype == "ScoreSegment")
        {
            var (yearActual, subject, startRow) = DetectScoreSegmentMeta(name, table);
            int inserted = ImportScoreSegment(conn, table, yearActual, subject, startRow);
            segImported += inserted;
            filesScoreSeg++;
            Console.WriteLine($"    → ScoreSegment year={yearActual} subject={subject} skip={startRow} inserted={inserted}");
        }
        else
        {
            var (yearActual, subject, startRow, colMap) = DetectAdmissionLineMeta(name, table);
            if (subject == "?")
            {
                Console.WriteLine($"    ⚠️ Cannot detect subject, skip");
                continue;
            }
            int inserted = ImportAdmissionLine(conn, table, yearActual, subject, startRow, colMap);
            admImported += inserted;
            filesAdm++;
            Console.WriteLine($"    → AdmissionLine year={yearActual} subject={subject} skip={startRow} cols={colMap.Count} inserted={inserted}");
        }
    }
    catch (Exception ex)
    {
        Console.WriteLine($"    ❌ Error: {ex.Message}");
        broken++;
    }
}

Console.WriteLine($"\n=== Summary ===");
Console.WriteLine($"ScoreSegment files: {filesScoreSeg}, rows: {segImported}");
Console.WriteLine($"AdmissionLine files: {filesAdm}, rows: {admImported}");
Console.WriteLine($"Broken/skipped: {broken}");

Console.WriteLine("\n=== Final counts ===");
using (var c = new SqliteCommand("SELECT COUNT(*) FROM ScoreSegments", conn))
    Console.WriteLine($"  ScoreSegments: {Convert.ToInt64(c.ExecuteScalar())}");
using (var c = new SqliteCommand("SELECT COUNT(*) FROM AdmissionLines", conn))
    Console.WriteLine($"  AdmissionLines: {Convert.ToInt64(c.ExecuteScalar())}");

using (var c = new SqliteCommand("SELECT Year, SubjectType, COUNT(*) FROM ScoreSegments GROUP BY Year, SubjectType ORDER BY Year DESC, SubjectType", conn))
using (var r = c.ExecuteReader())
{
    Console.WriteLine("\n  ScoreSegments breakdown:");
    while (r.Read()) Console.WriteLine($"    {r.GetValue(0)} {r.GetValue(1),-8} {Convert.ToInt64(r.GetValue(2))}");
}
using (var c = new SqliteCommand("SELECT Year, SubjectType, COUNT(*) FROM AdmissionLines GROUP BY Year, SubjectType ORDER BY Year DESC, SubjectType", conn))
using (var r = c.ExecuteReader())
{
    Console.WriteLine("\n  AdmissionLines breakdown:");
    while (r.Read()) Console.WriteLine($"    {r.GetValue(0)} {r.GetValue(1),-8} {Convert.ToInt64(r.GetValue(2))}");
}

static (int year, string subject, int startRow) DetectScoreSegmentMeta(string name, DataTable table)
{
    int year = 0;
    for (int y = 2014; y <= 2025; y++)
        if (name.Contains(y.ToString())) { year = y; break; }

    string subject = "?";
    if (name.Contains("物理") || name.Contains("理科") || name.Contains("理工")) subject = "物理类";
    else if (name.Contains("历史") || name.Contains("文科") || name.Contains("文史")) subject = "历史类";

    int startRow = 0;
    while (startRow < table.Rows.Count - 1)
    {
        var r = table.Rows[startRow];
        var c0 = r[0]?.ToString()?.Trim() ?? "";
        if (int.TryParse(c0, out _)) break;
        startRow++;
    }
    return (year, subject, startRow);
}

static (int year, string subject, int startRow, Dictionary<string, int> colMap) DetectAdmissionLineMeta(string name, DataTable table)
{
    int year = 0;
    for (int y = 2014; y <= 2025; y++)
        if (name.Contains(y.ToString())) { year = y; break; }

    string subject = "?";
    if (name.Contains("物理类") || name.Contains("普通类") || name.Contains("理工")) subject = "物理类";
    else if (name.Contains("历史类") || name.Contains("文史")) subject = "历史类";

    var colMap = new Dictionary<string, int>();
    if (table.Columns.Count >= 12)
    {
        colMap["UniversityCode"] = 1;
        colMap["UniversityName"] = 2;
        colMap["GroupCode"] = 3;
        colMap["GroupName"] = 4;
        colMap["AdmissionScore"] = 5;
        colMap["ChineseMathSum"] = 6;
        colMap["ChineseMathMax"] = 7;
        colMap["English"] = 8;
        colMap["FirstSubject"] = 9;
        colMap["SecondSubjectMax"] = 10;
        colMap["SecondSubjectMin"] = 11;
        int startRow = 2;
        if (table.Rows.Count > 0)
        {
            var r0c0 = table.Rows[0][0]?.ToString()?.Trim() ?? "";
            if (string.IsNullOrEmpty(r0c0)) startRow = 2;
            else if (r0c0.Length > 4) startRow = 2;
            else startRow = 1;
        }
        if (subject == "?" && table.Rows.Count > 0)
        {
            var firstDataRow = table.Rows[startRow < table.Rows.Count ? startRow : 0];
            var subjectCell = firstDataRow[0]?.ToString()?.Trim() ?? "";
            if (subjectCell == "物理类" || subjectCell == "理科") subject = "物理类";
            else if (subjectCell == "历史类" || subjectCell == "文科" || subjectCell == "文") subject = "历史类";
        }
        return (year, subject, startRow, colMap);
    }

    if (table.Columns.Count == 5)
    {
        colMap["UniversityCode"] = 1;
        colMap["SubjectCell"] = 2;
        colMap["UniversityName"] = 3;
        colMap["AdmissionScore"] = 4;
        int startRow = 1;
        if (table.Rows.Count > 0)
        {
            var r0c0 = table.Rows[0][0]?.ToString()?.Trim() ?? "";
            if (!string.IsNullOrEmpty(r0c0) && r0c0.Contains("科类"))
                startRow = 1;
        }
        if (subject == "?" && table.Rows.Count > startRow)
        {
            var r = table.Rows[startRow];
            var s = r[2]?.ToString()?.Trim() ?? "";
            if (s == "理科" || s == "理工") subject = "物理类";
            else if (s == "文科" || s == "文史" || s == "文") subject = "历史类";
        }
        return (year, subject, startRow, colMap);
    }

    if (table.Columns.Count == 4)
    {
        colMap["UniversityCode"] = 0;
        colMap["SubjectCell"] = 1;
        colMap["UniversityName"] = 2;
        colMap["AdmissionScore"] = 3;
        int startRow = 1;
        if (table.Rows.Count > 0)
        {
            var r0c0 = table.Rows[0][0]?.ToString()?.Trim() ?? "";
            if (r0c0 == "院校代码" || r0c0.Contains("代码"))
                startRow = 1;
        }
        if (subject == "?" && table.Rows.Count > startRow)
        {
            var r = table.Rows[startRow];
            var s = r[1]?.ToString()?.Trim() ?? "";
            if (s == "理科" || s == "理工") subject = "物理类";
            else if (s == "文科" || s == "文史" || s == "文") subject = "历史类";
        }
        return (year, subject, startRow, colMap);
    }

    return (year, subject, 0, colMap);
}

static int ImportScoreSegment(SqliteConnection conn, DataTable table, int year, string subject, int startRow)
{
    if (string.IsNullOrEmpty(subject) || subject == "?") return 0;

    int inserted = 0;
    using var tx = conn.BeginTransaction();
    using var cmd = new SqliteCommand(
        "INSERT INTO ScoreSegments (Year, Province, SubjectType, Score, SegmentCount, CumulativeRank) " +
        "VALUES (@y, '黑龙江省', @s, @sc, @seg, @cum)", conn, tx);
    cmd.Parameters.AddWithValue("@y", year);
    var pS = cmd.Parameters.Add("@s", SqliteType.Text);
    var pSc = cmd.Parameters.Add("@sc", SqliteType.Integer);
    var pSeg = cmd.Parameters.Add("@seg", SqliteType.Integer);
    var pCum = cmd.Parameters.Add("@cum", SqliteType.Integer);

    for (int r = startRow; r < table.Rows.Count; r++)
    {
        var row = table.Rows[r];
        if (!int.TryParse((row[0]?.ToString() ?? "").Trim(), out int score)) continue;
        if (!int.TryParse((row[1]?.ToString() ?? "").Trim(), out int seg)) continue;
        if (!int.TryParse((row[2]?.ToString() ?? "").Trim(), out int cum)) continue;
        pS.Value = subject;
        pSc.Value = score;
        pSeg.Value = seg;
        pCum.Value = cum;
        cmd.ExecuteNonQuery();
        inserted++;
    }
    tx.Commit();
    return inserted;
}

static int ImportAdmissionLine(SqliteConnection conn, DataTable table, int year, string subject, int startRow, Dictionary<string, int> colMap)
{
    if (colMap.Count == 0) return 0;
    bool perRowSubject = colMap.ContainsKey("SubjectCell");

    int inserted = 0;
    using var tx = conn.BeginTransaction();
    using var cmd = new SqliteCommand(
        @"INSERT OR IGNORE INTO AdmissionLines
          (Year, Province, SubjectType, UniversityCode, UniversityName, GroupCode, GroupName, AdmissionScore,
           ChineseMathSum, ChineseMathMax, English, FirstSubject, SecondSubjectMax, SecondSubjectMin)
          VALUES
          (@y, '黑龙江省', @s, @uc, @un, @gc, @gn, @score,
           @cms, @cmm, @eng, @fs, @smax, @smin)", conn, tx);
    cmd.Parameters.AddWithValue("@y", year);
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

    for (int r = startRow; r < table.Rows.Count; r++)
    {
        var row = table.Rows[r];
        string Get(string key)
        {
            if (!colMap.TryGetValue(key, out int idx)) return "";
            return row[idx]?.ToString()?.Trim() ?? "";
        }
        var uc = Get("UniversityCode");
        var un = Get("UniversityName");
        if (string.IsNullOrEmpty(uc) || string.IsNullOrEmpty(un)) continue;

        var scoreStr = Get("AdmissionScore");
        var scoreOnly = Regex.Match(scoreStr, @"\d+").Value;
        if (!int.TryParse(scoreOnly, out int score)) continue;

        string rowSubject = subject;
        if (perRowSubject)
        {
            var cell = Get("SubjectCell");
            if (cell == "物理" || cell == "理工" || cell == "理科") rowSubject = "物理类";
            else if (cell == "历史" || cell == "文史" || cell == "文科" || cell == "文") rowSubject = "历史类";
            if (string.IsNullOrEmpty(rowSubject) || rowSubject == "?") continue;
        }
        else
        {
            if (string.IsNullOrEmpty(rowSubject) || rowSubject == "?") continue;
        }

        pS.Value = rowSubject;
        pUC.Value = uc;
        pUN.Value = un;
        pGC.Value = Get("GroupCode");
        pGN.Value = Get("GroupName");
        pScore.Value = score;
        pCMS.Value = int.TryParse(Regex.Match(Get("ChineseMathSum"), @"\d+").Value, out var cms) ? cms : (object)DBNull.Value;
        pCMM.Value = int.TryParse(Regex.Match(Get("ChineseMathMax"), @"\d+").Value, out var cmm) ? cmm : (object)DBNull.Value;
        pEng.Value = int.TryParse(Regex.Match(Get("English"), @"\d+").Value, out var eng) ? eng : (object)DBNull.Value;
        pFS.Value = int.TryParse(Regex.Match(Get("FirstSubject"), @"\d+").Value, out var fs) ? fs : (object)DBNull.Value;
        pSMax.Value = int.TryParse(Regex.Match(Get("SecondSubjectMax"), @"\d+").Value, out var smax) ? smax : (object)DBNull.Value;
        pSMin.Value = int.TryParse(Regex.Match(Get("SecondSubjectMin"), @"\d+").Value, out var smin) ? smin : (object)DBNull.Value;
        cmd.ExecuteNonQuery();
        inserted++;
    }
    tx.Commit();
    return inserted;
}
