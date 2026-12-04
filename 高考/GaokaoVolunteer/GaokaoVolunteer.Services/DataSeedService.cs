// ============================================================================
// 省控线和院校标签数据导入服务
// 功能：导入省控线、院校标签、专业信息等基础数据
// ============================================================================

using Microsoft.Data.Sqlite;

namespace GaokaoVolunteer.Services;

public class DataSeedService
{
    private readonly DatabaseInitializer _db;

    public DataSeedService(DatabaseInitializer db)
    {
        _db = db ?? throw new ArgumentNullException(nameof(db));
    }

    /// <summary>
    /// 初始化所有基础数据
    /// </summary>
    public async Task SeedAllAsync()
    {
        await SeedProvinceControlLinesAsync();
        await SeedUniversityTagsAsync();
    }

    /// <summary>
    /// 导入黑龙江省控线数据（2022-2025）
    /// </summary>
    public async Task SeedProvinceControlLinesAsync()
    {
        using var conn = _db.CreateConnection();
        await conn.OpenAsync();

        // 检查是否已有数据
        using (var checkCmd = new SqliteCommand("SELECT COUNT(*) FROM ProvinceControlLines", conn))
        {
            var count = Convert.ToInt32(await checkCmd.ExecuteScalarAsync());
            if (count > 0) return; // 已有数据，跳过
        }

        // 黑龙江省控线数据（2022-2025）
        var controlLines = new[]
        {
            // 2025年
            (2025, "黑龙江省", "物理类", "本科批", 360),
            (2025, "黑龙江省", "物理类", "特殊类型招生", 480),
            (2025, "黑龙江省", "历史类", "本科批", 410),
            (2025, "黑龙江省", "历史类", "特殊类型招生", 510),
            
            // 2024年
            (2024, "黑龙江省", "物理类", "本科批", 360),
            (2024, "黑龙江省", "物理类", "特殊类型招生", 480),
            (2024, "黑龙江省", "历史类", "本科批", 410),
            (2024, "黑龙江省", "历史类", "特殊类型招生", 510),
            
            // 2023年
            (2023, "黑龙江省", "物理类", "本科批", 287),  // 理科
            (2023, "黑龙江省", "物理类", "特殊类型招生", 430),
            (2023, "黑龙江省", "历史类", "本科批", 341),  // 文科
            (2023, "黑龙江省", "历史类", "特殊类型招生", 463),
            
            // 2022年
            (2022, "黑龙江省", "物理类", "本科批", 308),  // 理科
            (2022, "黑龙江省", "物理类", "特殊类型招生", 426),
            (2022, "黑龙江省", "历史类", "本科批", 365),  // 文科
            (2022, "黑龙江省", "历史类", "特殊类型招生", 500),
        };

        foreach (var (year, province, subjectType, batchType, score) in controlLines)
        {
            using var cmd = new SqliteCommand(
                "INSERT INTO ProvinceControlLines (Year, Province, SubjectType, BatchType, ControlScore) " +
                "VALUES (@y, @p, @s, @b, @c)", conn);
            cmd.Parameters.AddWithValue("@y", year);
            cmd.Parameters.AddWithValue("@p", province);
            cmd.Parameters.AddWithValue("@s", subjectType);
            cmd.Parameters.AddWithValue("@b", batchType);
            cmd.Parameters.AddWithValue("@c", score);
            await cmd.ExecuteNonQueryAsync();
        }
    }

    /// <summary>
    /// 导入院校标签数据（985/211/双一流）
    /// </summary>
    public async Task SeedUniversityTagsAsync()
    {
        using var conn = _db.CreateConnection();
        await conn.OpenAsync();

        // 检查是否已有数据
        using (var checkCmd = new SqliteCommand("SELECT COUNT(*) FROM UniversityTags", conn))
        {
            var count = Convert.ToInt32(await checkCmd.ExecuteScalarAsync());
            if (count > 0) return;
        }

        // 985院校（39所）
        var universities985 = new[]
        {
            ("10001", "北京大学", "北京", "北京", 1),
            ("10002", "中国人民大学", "北京", "北京", 2),
            ("10003", "清华大学", "北京", "北京", 1),
            ("10004", "北京交通大学", "北京", "北京", 40),
            ("10006", "北京航空航天大学", "北京", "北京", 12),
            ("10007", "北京理工大学", "北京", "北京", 16),
            ("10008", "北京科技大学", "北京", "北京", 35),
            ("10010", "北京化工大学", "北京", "北京", 60),
            ("10013", "北京邮电大学", "北京", "北京", 30),
            ("10019", "中国农业大学", "北京", "北京", 28),
            ("10022", "北京林业大学", "北京", "北京", 70),
            ("10023", "北京协和医学院", "北京", "北京", 8),
            ("10027", "北京师范大学", "北京", "北京", 10),
            ("10030", "北京外国语大学", "北京", "北京", 45),
            ("10033", "中国传媒大学", "北京", "北京", 50),
            ("10034", "中央财经大学", "北京", "北京", 25),
            ("10036", "对外经济贸易大学", "北京", "北京", 22),
            ("10052", "中央民族大学", "北京", "北京", 70),
            ("10041", "中国人民公安大学", "北京", "北京", 80),
            ("10042", "北京体育大学", "北京", "北京", 90),
            ("10043", "中央音乐学院", "北京", "北京", 100),
            ("10053", "中国政法大学", "北京", "北京", 35),
            ("10055", "南开大学", "天津", "天津", 14),
            ("10056", "天津大学", "天津", "天津", 18),
            ("10141", "大连理工大学", "辽宁", "大连", 26),
            ("10145", "东北大学", "辽宁", "沈阳", 32),
            ("10151", "大连海事大学", "辽宁", "大连", 55),
            ("10183", "吉林大学", "吉林", "长春", 24),
            ("10200", "东北师范大学", "吉林", "长春", 48),
            ("10213", "哈尔滨工业大学", "黑龙江", "哈尔滨", 11),
            ("10217", "哈尔滨工程大学", "黑龙江", "哈尔滨", 42),
            ("10246", "复旦大学", "上海", "上海", 3),
            ("10247", "同济大学", "上海", "上海", 13),
            ("10248", "上海交通大学", "上海", "上海", 4),
            ("10251", "华东理工大学", "上海", "上海", 38),
            ("10255", "东华大学", "上海", "上海", 65),
            ("10269", "华东师范大学", "上海", "上海", 20),
            ("10271", "上海外国语大学", "上海", "上海", 52),
            ("10272", "上海财经大学", "上海", "上海", 27),
            ("10284", "南京大学", "江苏", "南京", 6),
            ("10285", "苏州大学", "江苏", "苏州", 36),
            ("10286", "东南大学", "江苏", "南京", 15),
            ("10287", "南京航空航天大学", "江苏", "南京", 33),
            ("10288", "南京理工大学", "江苏", "南京", 34),
            ("10294", "河海大学", "江苏", "南京", 44),
            ("10295", "江南大学", "江苏", "无锡", 58),
            ("10300", "南京信息工程大学", "江苏", "南京", 62),
            ("10307", "南京农业大学", "江苏", "南京", 46),
            ("10335", "浙江大学", "浙江", "杭州", 5),
            ("10358", "中国科学技术大学", "安徽", "合肥", 7),
            ("10359", "合肥工业大学", "安徽", "合肥", 56),
            ("10384", "厦门大学", "福建", "厦门", 21),
            ("10386", "福州大学", "福建", "福州", 68),
            ("10422", "山东大学", "山东", "济南", 19),
            ("10423", "中国海洋大学", "山东", "青岛", 39),
            ("10425", "中国石油大学(华东)", "山东", "青岛", 54),
            // 10459 郑州大学 是211非985，移至211列表
            ("10486", "武汉大学", "湖北", "武汉", 9),
            ("10487", "华中科技大学", "湖北", "武汉", 8),
            ("10491", "中国地质大学(武汉)", "湖北", "武汉", 50),
            ("10497", "武汉理工大学", "湖北", "武汉", 43),
            ("10504", "华中农业大学", "湖北", "武汉", 47),
            ("10511", "华中师范大学", "湖北", "武汉", 45),
            ("10520", "中南财经政法大学", "湖北", "武汉", 49),
            ("10532", "湖南大学", "湖南", "长沙", 29),
            ("10533", "中南大学", "湖南", "长沙", 23),
            ("10558", "中山大学", "广东", "广州", 11),
            ("10559", "暨南大学", "广东", "广州", 51),
            ("10561", "华南理工大学", "广东", "广州", 17),
            ("10564", "华南农业大学", "广东", "广州", 69),
            ("10574", "华南师范大学", "广东", "广州", 53),
            ("10610", "四川大学", "四川", "成都", 12),
            ("10611", "重庆大学", "重庆", "重庆", 30),
            ("10613", "西南交通大学", "四川", "成都", 48),
            ("10614", "电子科技大学", "四川", "成都", 22),
            ("10619", "西南科技大学", "四川", "绵阳", 85),
            ("10635", "西南大学", "重庆", "重庆", 40),
            ("10651", "西南财经大学", "四川", "成都", 52),
            ("10673", "云南大学", "云南", "昆明", 64),
            ("10697", "西北大学", "陕西", "西安", 47),
            ("10698", "西安交通大学", "陕西", "西安", 10),
            ("10699", "西北工业大学", "陕西", "西安", 20),
            ("10701", "西安电子科技大学", "陕西", "西安", 35),
            ("10710", "长安大学", "陕西", "西安", 59),
            ("10712", "西北农林科技大学", "陕西", "杨凌", 55),
            ("10718", "陕西师范大学", "陕西", "西安", 53),
            ("10730", "兰州大学", "甘肃", "兰州", 37),
            ("11414", "中国石油大学(北京)", "北京", "北京", 41),
            ("11415", "中国地质大学(北京)", "北京", "北京", 50),
        };

        foreach (var (code, name, province, city, rank) in universities985)
        {
            using var cmd = new SqliteCommand(
                "INSERT INTO UniversityTags (UniversityCode, UniversityName, Level985, Level211, DoubleFirstClass, Province, City, SoftRank) " +
                "VALUES (@c, @n, 1, 1, 1, @p, @city, @r)", conn);
            cmd.Parameters.AddWithValue("@c", code);
            cmd.Parameters.AddWithValue("@n", name);
            cmd.Parameters.AddWithValue("@p", province);
            cmd.Parameters.AddWithValue("@city", city);
            cmd.Parameters.AddWithValue("@r", rank);
            await cmd.ExecuteNonQueryAsync();
        }

        // 211但非985院校（部分重点）
        var universities211Only = new[]
        {
            ("10054", "华北电力大学", "北京", "北京", 45, 0, 1, 1),
            ("10075", "河北工业大学", "河北", "天津", 65, 0, 1, 1),
            ("10112", "太原理工大学", "山西", "太原", 78, 0, 1, 1),
            ("10140", "辽宁大学", "辽宁", "沈阳", 72, 0, 1, 1),
            ("10173", "东北财经大学", "辽宁", "大连", 55, 0, 1, 0),
            ("10212", "黑龙江大学", "黑龙江", "哈尔滨", 95, 0, 0, 0),
            ("10240", "哈尔滨商业大学", "黑龙江", "哈尔滨", 180, 0, 0, 0),
            ("10252", "上海理工大学", "上海", "上海", 58, 0, 0, 0),
            ("10280", "上海大学", "上海", "上海", 36, 0, 1, 1),
            ("10357", "安徽大学", "安徽", "合肥", 55, 0, 1, 1),
            ("10403", "南昌大学", "江西", "南昌", 58, 0, 1, 1),
            ("10459", "郑州大学", "河南", "郑州", 65, 0, 1, 1),

            ("10445", "山东师范大学", "山东", "济南", 85, 0, 0, 0),
            ("10475", "河南大学", "河南", "开封", 72, 0, 0, 1),
            ("10530", "湘潭大学", "湖南", "湘潭", 68, 0, 0, 1),
            ("10537", "湖南师范大学", "湖南", "长沙", 52, 0, 1, 1),
            ("10542", "湖南科技大学", "湖南", "湘潭", 120, 0, 0, 0),
            ("10560", "汕头大学", "广东", "汕头", 85, 0, 0, 0),
            ("10602", "广西大学", "广西", "南宁", 75, 0, 1, 1),
            ("10657", "贵州大学", "贵州", "贵阳", 80, 0, 1, 1),
            ("10674", "昆明理工大学", "云南", "昆明", 72, 0, 0, 0),
            ("10689", "云南财经大学", "云南", "昆明", 150, 0, 0, 0),
            ("10694", "西藏大学", "西藏", "拉萨", 180, 0, 1, 1),
            ("10736", "西北师范大学", "甘肃", "兰州", 95, 0, 0, 0),
            ("10746", "青海大学", "青海", "西宁", 140, 0, 1, 1),
            ("10748", "青海民族大学", "青海", "西宁", 200, 0, 0, 0),
            ("10755", "新疆大学", "新疆", "乌鲁木齐", 85, 0, 1, 1),
            ("10762", "新疆师范大学", "新疆", "乌鲁木齐", 180, 0, 0, 0),
        };

        foreach (var (code, name, province, city, rank, is985, is211, isDouble) in universities211Only)
        {
            using var cmd = new SqliteCommand(
                "INSERT OR IGNORE INTO UniversityTags (UniversityCode, UniversityName, Level985, Level211, DoubleFirstClass, Province, City, SoftRank) " +
                "VALUES (@c, @n, @is985, @is211, @isDouble, @p, @city, @r)", conn);
            cmd.Parameters.AddWithValue("@c", code);
            cmd.Parameters.AddWithValue("@n", name);
            cmd.Parameters.AddWithValue("@is985", is985);
            cmd.Parameters.AddWithValue("@is211", is211);
            cmd.Parameters.AddWithValue("@isDouble", isDouble);
            cmd.Parameters.AddWithValue("@p", province);
            cmd.Parameters.AddWithValue("@city", city);
            cmd.Parameters.AddWithValue("@r", rank);
            await cmd.ExecuteNonQueryAsync();
        }
    }

    /// <summary>
    /// 获取省控线
    /// </summary>
    public async Task<int> GetControlLineAsync(int year, string province, string subjectType, string batchType = "本科批")
    {
        using var conn = _db.CreateConnection();
        await conn.OpenAsync();

        using var cmd = new SqliteCommand(
            "SELECT ControlScore FROM ProvinceControlLines " +
            "WHERE Year = @y AND Province = @p AND SubjectType = @s AND BatchType = @b", conn);
        cmd.Parameters.AddWithValue("@y", year);
        cmd.Parameters.AddWithValue("@p", province);
        cmd.Parameters.AddWithValue("@s", subjectType);
        cmd.Parameters.AddWithValue("@b", batchType);

        var result = await cmd.ExecuteScalarAsync();
        return result != null ? Convert.ToInt32(result) : 0;
    }

    /// <summary>
    /// 获取院校标签
    /// </summary>
    public async Task<UniversityTag?> GetUniversityTagAsync(string universityCode)
    {
        using var conn = _db.CreateConnection();
        await conn.OpenAsync();

        using var cmd = new SqliteCommand(
            "SELECT * FROM UniversityTags WHERE UniversityCode = @c", conn);
        cmd.Parameters.AddWithValue("@c", universityCode);

        using var reader = await cmd.ExecuteReaderAsync();
        if (await reader.ReadAsync())
        {
            return new UniversityTag
            {
                UniversityCode = reader.GetString(1),
                UniversityName = reader.GetString(2),
                Level985 = reader.GetInt32(3) == 1,
                Level211 = reader.GetInt32(4) == 1,
                DoubleFirstClass = reader.GetInt32(5) == 1,
                Province = reader.IsDBNull(6) ? null : reader.GetString(6),
                City = reader.IsDBNull(7) ? null : reader.GetString(7),
                SoftRank = reader.IsDBNull(8) ? null : reader.GetInt32(8)
            };
        }
        return null;
    }
}

public class UniversityTag
{
    public string UniversityCode { get; set; } = "";
    public string UniversityName { get; set; } = "";
    public bool Level985 { get; set; }
    public bool Level211 { get; set; }
    public bool DoubleFirstClass { get; set; }
    public string? Province { get; set; }
    public string? City { get; set; }
    public int? SoftRank { get; set; }
}
