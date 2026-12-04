using Microsoft.Data.Sqlite;
using System.Text.Json;

namespace GaokaoVolunteer.Services;

public class DatabaseInitializer
{
    private readonly string _connectionString;
    private static string? _cachedDbPath;

    public DatabaseInitializer()
    {
        // 使用动态路径，支持开发环境和发布环境
        var dbPath = GetDefaultDatabasePath();
        var dir = Path.GetDirectoryName(dbPath)!;
        if (!Directory.Exists(dir))
            Directory.CreateDirectory(dir);
        _connectionString = $"Data Source={dbPath}";
    }

    /// <summary>
    /// 获取数据库路径（公开方法）
    /// </summary>
    public string GetDatabasePath()
    {
        // 调用私有静态方法
        return GetDefaultDatabasePath();
    }

    /// <summary>
    /// 获取默认数据库路径（公开静态方法，供 SettingsViewModel 等使用）
    /// </summary>
    public static string GetDefaultDatabasePath()
    {
        if (_cachedDbPath != null) return _cachedDbPath;

        // 1. 环境变量优先
        var envPath = Environment.GetEnvironmentVariable("GAOKAO_DB_PATH");
        if (!string.IsNullOrEmpty(envPath) && File.Exists(envPath))
        {
            _cachedDbPath = envPath;
            return envPath;
        }

        // 2. appsettings.json 配置
        var exeDir = AppDomain.CurrentDomain.BaseDirectory;
        var configPath = Path.Combine(exeDir, "appsettings.json");
        if (File.Exists(configPath))
        {
            try
            {
                var json = File.ReadAllText(configPath);
                using var doc = System.Text.Json.JsonDocument.Parse(json);
                var dbPathSetting = doc.RootElement
                    .GetProperty("Database")
                    .GetProperty("Path")
                    .GetString();
                if (!string.IsNullOrEmpty(dbPathSetting))
                {
                    var resolved = Path.Combine(exeDir, dbPathSetting);
                    var fullPath = Path.GetFullPath(resolved);
                    if (File.Exists(fullPath))
                    {
                        _cachedDbPath = fullPath;
                        return fullPath;
                    }
                }
            }
            catch (Exception ex)
            {
                System.Diagnostics.Trace.TraceWarning($"appsettings.json 解析失败: {ex.Message}");
            }
        }

        // 3. 可执行文件目录（发布后使用）
        var publishedPath = Path.Combine(exeDir, "Database", "gaokao.db");
        if (File.Exists(publishedPath))
        {
            _cachedDbPath = publishedPath;
            return publishedPath;
        }

        // 4. 开发环境路径
        var devPath = Path.Combine(exeDir, "..", "..", "..", "..", "Database", "gaokao.db");
        devPath = Path.GetFullPath(devPath);
        if (File.Exists(devPath))
        {
            _cachedDbPath = devPath;
            return devPath;
        }

        // 5. 上级目录搜索（兼容打包后路径偏移）
        var parentDir = Path.GetFullPath(Path.Combine(exeDir, ".."));
        var searchPath = Path.Combine(parentDir, "Database", "gaokao.db");
        if (File.Exists(searchPath))
        {
            _cachedDbPath = searchPath;
            return searchPath;
        }

        // 6. 最终兜底：可执行文件同目录
        var finalPath = Path.Combine(exeDir, "gaokao.db");
        _cachedDbPath = finalPath;
        return finalPath;
    }

    /// <summary>
    /// 获取数据库连接字符串（供其他服务使用）
    /// 缓存在静态字段中，避免重复创建实例
    /// </summary>
    private static string? _staticConnectionString;
    public static string ConnectionString
    {
        get
        {
            if (_staticConnectionString == null)
            {
                var path = GetDefaultDatabasePath();
                var dir = Path.GetDirectoryName(path)!;
                if (!Directory.Exists(dir))
                    Directory.CreateDirectory(dir);
                _staticConnectionString = $"Data Source={path}";
            }
            return _staticConnectionString;
        }
    }

    public async Task InitializeAsync()
    {
        using var connection = new SqliteConnection(_connectionString);
        await connection.OpenAsync();

        // 检查 Python 端已创建的表是否存在（小写表名）
        var tableNames = new HashSet<string>();
        using (var checkCmd = new SqliteCommand(
            "SELECT name FROM sqlite_master WHERE type='table'", connection))
        using (var reader = await checkCmd.ExecuteReaderAsync())
        {
            while (await reader.ReadAsync())
                tableNames.Add(reader.GetString(0).ToLowerInvariant());
        }

        // ── 1. ScoreSegments（一分一段数据，WPF端独立导入）───────────────
        if (!tableNames.Contains("scoresegments"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE ScoreSegments (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    Year INTEGER NOT NULL,
                    Province TEXT NOT NULL,
                    SubjectType TEXT NOT NULL,
                    Score INTEGER NOT NULL,
                    SegmentCount INTEGER NOT NULL,
                    CumulativeRank INTEGER NOT NULL,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_score_segments
                    ON ScoreSegments(Year, Province, SubjectType, Score);
            ");
        }

        // ── 2. Users（用户表）────────────────────────────────────────────
        if (!tableNames.Contains("users"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    role TEXT DEFAULT 'user',
                    phone TEXT,
                    email TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_login_at TIMESTAMP
                );
            ");
        }

        // ── 3. StudentProfiles（考生档案）────────────────────────────────
        if (!tableNames.Contains("student_profiles"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE student_profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT,
                    id_card TEXT,
                    province TEXT,
                    subject_type TEXT,
                    score INTEGER,
                    rank INTEGER,
                    exam_year INTEGER
                );
            ");
        }

        // ── 4. VolunteerSchemes（志愿方案）──────────────────────────────
        if (!tableNames.Contains("volunteer_schemes"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE volunteer_schemes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    scheme_name TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            ");
        }

        // ── 5. VolunteerItems（志愿条目）─────────────────────────────────
        if (!tableNames.Contains("volunteer_items"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE volunteer_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scheme_id INTEGER NOT NULL,
                    priority INTEGER NOT NULL,
                    college_code TEXT NOT NULL,
                    college_name TEXT NOT NULL,
                    major_code TEXT NOT NULL,
                    major_name TEXT NOT NULL,
                    level TEXT,
                    probability REAL
                );
            ");
        }

        // ── 6. ProvinceControlLines（省控线）────────────────────────────────
        if (!tableNames.Contains("provincecontrollines"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE ProvinceControlLines (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    Year INTEGER NOT NULL,
                    Province TEXT NOT NULL,
                    SubjectType TEXT NOT NULL,
                    BatchType TEXT NOT NULL,
                    ControlScore INTEGER NOT NULL,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_control_lines
                    ON ProvinceControlLines(Year, Province, SubjectType);
            ");
        }

        // ── 7. UniversityTags（院校标签）──────────────────────────────────
        if (!tableNames.Contains("universitytags"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE UniversityTags (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    UniversityCode TEXT NOT NULL UNIQUE,
                    UniversityName TEXT NOT NULL,
                    Level985 INTEGER DEFAULT 0,
                    Level211 INTEGER DEFAULT 0,
                    DoubleFirstClass INTEGER DEFAULT 0,
                    Province TEXT,
                    City TEXT,
                    SoftRank INTEGER,
                    UniversityType TEXT,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_university_tags
                    ON UniversityTags(UniversityCode);
            ");
        }

        // ── 8. MajorInfo（专业信息）────────────────────────────────────────
        if (!tableNames.Contains("majorinfo"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE MajorInfo (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    MajorCode TEXT,
                    MajorName TEXT NOT NULL,
                    Category TEXT,
                    EmploymentRate REAL,
                    AvgSalary REAL,
                    HotRank INTEGER,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            ");
        }

        // ── 9. VocationalAdmissionLines（专科投档线）────────────────────────
        if (!tableNames.Contains("vocationaladmissionlines"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE VocationalAdmissionLines (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    Year INTEGER NOT NULL,
                    Province TEXT NOT NULL,
                    SubjectType TEXT NOT NULL,
                    UniversityCode TEXT NOT NULL,
                    UniversityName TEXT NOT NULL,
                    GroupCode TEXT NOT NULL,
                    GroupName TEXT,
                    AdmissionScore INTEGER,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_vocational_lines
                    ON VocationalAdmissionLines(Year, Province, SubjectType, UniversityCode);
            ");
        }

        // ── 10. VocationalMajors（专科专业计划）────────────────────────────
        if (!tableNames.Contains("vocationalmajors"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE VocationalMajors (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    Year INTEGER NOT NULL,
                    Province TEXT NOT NULL,
                    UniversityCode TEXT NOT NULL,
                    UniversityName TEXT NOT NULL,
                    GroupCode TEXT NOT NULL,
                    MajorCode TEXT,
                    MajorName TEXT NOT NULL,
                    Duration TEXT,
                    PlanCount INTEGER,
                    Tuition TEXT,
                    SubjectRequirement TEXT,
                    Remarks TEXT,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_vocational_majors
                    ON VocationalMajors(Year, Province, UniversityCode, GroupCode);
            ");
        }

        // ── 11. AdmissionPlans2026（2026 招生计划）────────────────────────
        if (!tableNames.Contains("admission_plan_2026"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE admission_plan_2026 (
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    UniversityCode TEXT NOT NULL,
                    UniversityName TEXT NOT NULL,
                    GroupCode TEXT,
                    GroupName TEXT,
                    MajorName TEXT,
                    Duration TEXT,
                    PlanCount INTEGER,
                    Tuition TEXT,
                    SubjectRequirement TEXT,
                    Remarks TEXT,
                    Category TEXT NOT NULL,
                    CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_plan2026_uni
                    ON admission_plan_2026(UniversityCode);
                CREATE INDEX IF NOT EXISTS idx_plan2026_cat
                    ON admission_plan_2026(Category);
            ");
        }

        // ── 12. heilongjiang_majors（招生计划主表，由2026数据填充）───────
        if (!tableNames.Contains("heilongjiang_majors"))
        {
            await CreateTableAsync(connection, @"
                CREATE TABLE heilongjiang_majors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    university_code TEXT,
                    university_name TEXT,
                    group_code TEXT,
                    group_name TEXT,
                    major_code TEXT,
                    major_name TEXT,
                    plan_count TEXT,
                    tuition TEXT,
                    subjects TEXT,
                    source TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_hlj_majors_code ON heilongjiang_majors(university_code);
                CREATE INDEX IF NOT EXISTS idx_hlj_majors_source ON heilongjiang_majors(source);
            ");
        }

        // ── 13. 插入默认管理员 ───────────────────────────────────────────
        // 仅在 users 表为空时插入，密码优先使用环境变量
        var rawPassword = Environment.GetEnvironmentVariable("GAOKAO_ADMIN_PASSWORD");
        if (string.IsNullOrEmpty(rawPassword))
        {
            rawPassword = "admin@2026";
            System.Diagnostics.Trace.TraceWarning("未设置 GAOKAO_ADMIN_PASSWORD 环境变量，使用默认管理员密码。生产环境请务必设置环境变量！");
        }
        var adminPassword = PasswordHelper.Hash(rawPassword);
        using var countCmd = new SqliteCommand("SELECT COUNT(*) FROM users", connection);
        var userCountObj = await countCmd.ExecuteScalarAsync();
        var userCount = userCountObj != null && userCountObj != DBNull.Value ? Convert.ToInt64(userCountObj) : 0;
        if (userCount == 0)
        {
            using var adminCmd = new SqliteCommand(
                "INSERT INTO users (username, password, role) VALUES ('admin', @pwd, 'admin')", connection);
            adminCmd.Parameters.AddWithValue("@pwd", adminPassword);
            await adminCmd.ExecuteNonQueryAsync();
        }
    }

    private static async Task CreateTableAsync(SqliteConnection connection, string sql)
    {
        using var cmd = new SqliteCommand(sql, connection);
        await cmd.ExecuteNonQueryAsync();
    }

    public SqliteConnection CreateConnection()
    {
        return new SqliteConnection(_connectionString);
    }
}
