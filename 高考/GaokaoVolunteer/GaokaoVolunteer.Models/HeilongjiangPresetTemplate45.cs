namespace GaokaoVolunteer.Models;

public class PresetTemplateItem
{
    public int Order { get; init; }
    public string Tier { get; init; } = "";
    public string UniversityGroupName { get; init; } = "";
    public string UniversityName { get; init; } = "";
    public List<string> Majors { get; init; } = new();
    public string PrimaryMajor => Majors.Count > 0 ? Majors[0] : "";
    public double Probability { get; init; }
    public string Remark { get; init; } = "";
}

public static class HeilongjiangPresetTemplate45
{
    /// <summary>
    /// 四梯度位次缩放比率（基于 Excel 模板 Sheet1 公式）
    /// 冲一冲: 0.6N ~ 0.8N
    /// 稳一稳: 0.8N ~ 0.95N
    /// 保一保: 0.95N ~ 1.15N
    /// 垫一垫: 1.15N ~ 1.4N
    /// </summary>
    private static readonly Dictionary<string, (double MinRatio, double MaxRatio)> TierRatios = new()
    {
        ["冲一冲"] = (0.60, 0.80),
        ["稳一稳"] = (0.80, 0.95),
        ["保一保"] = (0.95, 1.15),
        ["垫一垫"] = (1.15, 1.40),
    };

    /// <summary>
    /// 根据考生位次和梯度计算位次区间
    /// </summary>
    public static (int MinRank, int MaxRank) GetTierRankRange(string tier, int studentRank)
    {
        if (TierRatios.TryGetValue(tier, out var ratios))
        {
            return ((int)(studentRank * ratios.MinRatio), (int)(studentRank * ratios.MaxRatio));
        }
        return (studentRank, studentRank);
    }

    public static List<PresetTemplateItem> GetAllItems()
    {
        return
        [
            // 冲一冲（1-8）
            new() { Order = 1,  Tier = "冲一冲", UniversityGroupName = "哈尔滨工业大学（威海）-计算机类",          UniversityName = "哈尔滨工业大学（威海）", Majors = ["计算机科学与技术", "软件工程", "人工智能", "信息安全", "物联网工程", "数据科学与大数据技术"], Probability = 0.40, Remark = "冲刺985院校热门计算机类专业" },
            new() { Order = 2,  Tier = "冲一冲", UniversityGroupName = "东北大学-自动化类",                      UniversityName = "东北大学",             Majors = ["自动化", "电气工程及其自动化", "智能感知工程", "工业智能", "机器人工程", "新能源科学与工程"],   Probability = 0.40, Remark = "985院校工科王牌专业" },
            new() { Order = 3,  Tier = "冲一冲", UniversityGroupName = "哈尔滨工程大学-船舶与海洋工程类",         UniversityName = "哈尔滨工程大学",        Majors = ["船舶与海洋工程", "港口航道与海岸工程", "海洋工程与技术", "智能船舶", "水下机器人", "海洋信息工程"], Probability = 0.40, Remark = "国防特色211院校王牌专业" },
            new() { Order = 4,  Tier = "冲一冲", UniversityGroupName = "东北师范大学-师范类（物理）",             UniversityName = "东北师范大学",          Majors = ["物理学（师范）", "化学（师范）", "数学与应用数学（师范）", "生物科学（师范）", "地理科学（师范）", "教育技术学（师范）"], Probability = 0.40, Remark = "211师范院校，公费师范可选" },
            new() { Order = 5,  Tier = "冲一冲", UniversityGroupName = "哈尔滨医科大学-临床医学类",              UniversityName = "哈尔滨医科大学",        Majors = ["临床医学（5+3一体化）", "临床医学", "麻醉学", "医学影像学", "眼视光医学", "精神医学"],        Probability = 0.40, Remark = "省内顶尖医科院校，热门医学专业" },
            new() { Order = 6,  Tier = "冲一冲", UniversityGroupName = "东北财经大学-财经类",                    UniversityName = "东北财经大学",          Majors = ["会计学", "金融学", "财政学", "税收学", "国际经济与贸易", "经济学"],                            Probability = 0.40, Remark = "财经类强校，热门经管专业" },
            new() { Order = 7,  Tier = "冲一冲", UniversityGroupName = "大连理工大学（盘锦）-化工与制药类",       UniversityName = "大连理工大学（盘锦）",  Majors = ["化学工程与工艺", "制药工程", "能源化学工程", "高分子材料与工程", "应用化学", "生物工程"],    Probability = 0.40, Remark = "985院校，化工学科全国顶尖" },
            new() { Order = 8,  Tier = "冲一冲", UniversityGroupName = "吉林大学-法学类",                        UniversityName = "吉林大学",              Majors = ["法学", "知识产权", "政治学与行政学", "国际政治", "外交学", "社会学"],                        Probability = 0.40, Remark = "985院校，法学学科实力强劲" },

            // 稳一稳（9-28）
            new() { Order = 9,  Tier = "稳一稳", UniversityGroupName = "东北林业大学-林学类",                    UniversityName = "东北林业大学",          Majors = ["林学", "园林", "森林保护", "经济林", "水土保持与荒漠化防治", "野生动物与自然保护区管理"], Probability = 0.70, Remark = "211院校，林学学科全国第一" },
            new() { Order = 10, Tier = "稳一稳", UniversityGroupName = "东北农业大学-农学类",                    UniversityName = "东北农业大学",          Majors = ["农学", "园艺", "植物保护", "种子科学与工程", "设施农业科学与工程", "茶学"],                  Probability = 0.70, Remark = "211院校，省内农业龙头院校" },
            new() { Order = 11, Tier = "稳一稳", UniversityGroupName = "哈尔滨师范大学-师范类",                  UniversityName = "哈尔滨师范大学",        Majors = ["汉语言文学（师范）", "英语（师范）", "数学与应用数学（师范）", "物理学（师范）", "化学（师范）", "生物科学（师范）"], Probability = 0.70, Remark = "省内师范强校，就业认可度高" },
            new() { Order = 12, Tier = "稳一稳", UniversityGroupName = "黑龙江大学-外国语言文学类",              UniversityName = "黑龙江大学",            Majors = ["英语", "俄语", "日语", "韩语", "德语", "法语"],                                              Probability = 0.70, Remark = "省属重点，外语学科实力强" },
            new() { Order = 13, Tier = "稳一稳", UniversityGroupName = "哈尔滨理工大学-电气类",                  UniversityName = "哈尔滨理工大学",        Majors = ["电气工程及其自动化", "自动化", "智能电网信息工程", "新能源科学与工程", "电机电器智能化", "电缆工程"], Probability = 0.70, Remark = "省内工科强校，电气专业就业好" },
            new() { Order = 14, Tier = "稳一稳", UniversityGroupName = "东北石油大学-石油工程类",                UniversityName = "东北石油大学",          Majors = ["石油工程", "油气储运工程", "资源勘查工程", "勘查技术与工程", "化学工程与工艺", "过程装备与控制工程"], Probability = 0.70, Remark = "石油特色院校，行业认可度高" },
            new() { Order = 15, Tier = "稳一稳", UniversityGroupName = "黑龙江中医药大学-中医学类",              UniversityName = "黑龙江中医药大学",      Majors = ["中医学", "针灸推拿学", "中西医临床医学", "中药学", "药学", "药物制剂"],                      Probability = 0.70, Remark = "省内中医药龙头院校" },
            new() { Order = 16, Tier = "稳一稳", UniversityGroupName = "哈尔滨商业大学-经管类",                  UniversityName = "哈尔滨商业大学",        Majors = ["会计学", "财务管理", "金融学", "国际经济与贸易", "工商管理", "市场营销"],                       Probability = 0.70, Remark = "省内财经类强校" },
            new() { Order = 17, Tier = "稳一稳", UniversityGroupName = "黑龙江工程学院-土木类",                  UniversityName = "黑龙江工程学院",        Majors = ["土木工程", "建筑环境与能源应用工程", "给排水科学与工程", "建筑电气与智能化", "测绘工程", "地质工程"], Probability = 0.70, Remark = "省内工科院校，土木专业就业稳定" },
            new() { Order = 18, Tier = "稳一稳", UniversityGroupName = "哈尔滨学院-师范类",                      UniversityName = "哈尔滨学院",            Majors = ["小学教育（师范）", "学前教育（师范）", "汉语言文学（师范）", "英语（师范）", "数学与应用数学（师范）", "美术学（师范）"], Probability = 0.70, Remark = "市属本科，师范专业就业稳定" },
            new() { Order = 19, Tier = "稳一稳", UniversityGroupName = "黑龙江八一农垦大学-农学类",              UniversityName = "黑龙江八一农垦大学",    Majors = ["农学", "园艺", "植物保护", "动物科学", "动物医学", "水产养殖学"],                              Probability = 0.70, Remark = "省属农业院校，专业实用性强" },
            new() { Order = 20, Tier = "稳一稳", UniversityGroupName = "哈尔滨体育学院-体育类",                  UniversityName = "哈尔滨体育学院",        Majors = ["体育教育", "运动训练", "社会体育指导与管理", "运动人体科学", "运动康复", "休闲体育"],         Probability = 0.70, Remark = "省内体育类专业院校" },
            new() { Order = 21, Tier = "稳一稳", UniversityGroupName = "黑龙江外国语学院-外语类",                UniversityName = "黑龙江外国语学院",      Majors = ["英语", "俄语", "日语", "韩语", "西班牙语", "阿拉伯语"],                                        Probability = 0.70, Remark = "民办本科，外语专业特色鲜明" },
            new() { Order = 22, Tier = "稳一稳", UniversityGroupName = "哈尔滨华德学院-机械类",                  UniversityName = "哈尔滨华德学院",        Majors = ["机械设计制造及其自动化", "电气工程及其自动化", "自动化", "机器人工程", "车辆工程", "新能源汽车工程"], Probability = 0.70, Remark = "民办本科，工科专业就业好" },
            new() { Order = 23, Tier = "稳一稳", UniversityGroupName = "黑龙江财经学院-财经类",                  UniversityName = "黑龙江财经学院",        Majors = ["会计学", "金融学", "财务管理", "国际经济与贸易", "工商管理", "电子商务"],                       Probability = 0.70, Remark = "民办本科，财经类专业热门" },
            new() { Order = 24, Tier = "稳一稳", UniversityGroupName = "哈尔滨信息工程学院-计算机类",            UniversityName = "哈尔滨信息工程学院",    Majors = ["计算机科学与技术", "软件工程", "人工智能", "大数据技术与应用", "物联网工程", "信息安全"],  Probability = 0.70, Remark = "民办本科，计算机专业就业前景好" },
            new() { Order = 25, Tier = "稳一稳", UniversityGroupName = "黑龙江工商学院-经管类",                  UniversityName = "黑龙江工商学院",        Majors = ["工商管理", "市场营销", "会计学", "财务管理", "金融学", "国际经济与贸易"],                       Probability = 0.70, Remark = "民办本科，经管类专业齐全" },
            new() { Order = 26, Tier = "稳一稳", UniversityGroupName = "哈尔滨剑桥学院-教育类",                  UniversityName = "哈尔滨剑桥学院",        Majors = ["学前教育", "小学教育", "汉语言文学", "英语", "数学与应用数学", "美术学"],                       Probability = 0.70, Remark = "民办本科，教育类专业就业稳定" },
            new() { Order = 27, Tier = "稳一稳", UniversityGroupName = "黑龙江东方学院-食品类",                  UniversityName = "黑龙江东方学院",        Majors = ["食品科学与工程", "食品质量与安全", "生物工程", "环境工程", "应用化学", "高分子材料与工程"], Probability = 0.70, Remark = "民办本科，食品专业特色鲜明" },
            new() { Order = 28, Tier = "稳一稳", UniversityGroupName = "哈尔滨石油学院-石油类",                  UniversityName = "哈尔滨石油学院",        Majors = ["石油工程", "油气储运工程", "化学工程与工艺", "过程装备与控制工程", "电气工程及其自动化", "自动化"], Probability = 0.70, Remark = "民办本科，石油行业认可度高" },

            // 保一保（29-40）
            new() { Order = 29, Tier = "保一保", UniversityGroupName = "佳木斯大学-综合类",                      UniversityName = "佳木斯大学",            Majors = ["临床医学", "口腔医学", "药学", "护理学", "机械设计制造及其自动化", "电气工程及其自动化"],    Probability = 0.90, Remark = "省内东部地区龙头本科，招生计划多" },
            new() { Order = 30, Tier = "保一保", UniversityGroupName = "齐齐哈尔大学-综合类",                    UniversityName = "齐齐哈尔大学",          Majors = ["汉语言文学", "英语", "数学与应用数学", "化学", "生物科学", "机械设计制造及其自动化"],         Probability = 0.90, Remark = "省内西部地区重点本科，录取稳定" },
            new() { Order = 31, Tier = "保一保", UniversityGroupName = "牡丹江师范学院-师范类",                  UniversityName = "牡丹江师范学院",        Majors = ["汉语言文学（师范）", "英语（师范）", "数学与应用数学（师范）", "物理学（师范）", "化学（师范）", "生物科学（师范）"], Probability = 0.90, Remark = "省属师范院校，师范专业就业好" },
            new() { Order = 32, Tier = "保一保", UniversityGroupName = "绥化学院-综合类",                        UniversityName = "绥化学院",              Majors = ["汉语言文学", "英语", "数学与应用数学", "小学教育", "学前教育", "计算机科学与技术"],            Probability = 0.90, Remark = "省属本科，录取分数线稳定，保底首选" },
            new() { Order = 33, Tier = "保一保", UniversityGroupName = "黑河学院-综合类",                        UniversityName = "黑河学院",              Majors = ["汉语言文学", "英语", "俄语", "数学与应用数学", "物理学", "化学"],                             Probability = 0.90, Remark = "省属本科，边境地区院校，录取概率高" },
            new() { Order = 34, Tier = "保一保", UniversityGroupName = "大庆师范学院-师范类",                    UniversityName = "大庆师范学院",          Majors = ["汉语言文学（师范）", "英语（师范）", "数学与应用数学（师范）", "学前教育", "小学教育", "化学（师范）"], Probability = 0.90, Remark = "省属师范院校，石油城市就业机会多" },
            new() { Order = 35, Tier = "保一保", UniversityGroupName = "鸡西大学-综合类",                        UniversityName = "鸡西大学",              Majors = ["汉语言文学", "英语", "数学与应用数学", "机械设计制造及其自动化", "电气工程及其自动化", "计算机科学与技术"], Probability = 0.90, Remark = "省属本科，录取分数线低，保底稳妥" },
            new() { Order = 36, Tier = "保一保", UniversityGroupName = "双鸭山大学-综合类",                      UniversityName = "双鸭山大学",            Majors = ["汉语言文学", "英语", "数学与应用数学", "化学", "生物科学", "机械设计制造及其自动化"],         Probability = 0.90, Remark = "省属本科，招生计划多，录取稳定" },
            new() { Order = 37, Tier = "保一保", UniversityGroupName = "伊春职业学院-本科类",                    UniversityName = "伊春职业学院",          Majors = ["汉语言文学", "英语", "数学与应用数学", "计算机科学与技术", "机械设计制造及其自动化", "电气工程及其自动化"], Probability = 0.90, Remark = "省属本科，录取概率极高" },
            new() { Order = 38, Tier = "保一保", UniversityGroupName = "大兴安岭职业学院-本科类",                UniversityName = "大兴安岭职业学院",      Majors = ["汉语言文学", "英语", "数学与应用数学", "林业技术", "园林技术", "计算机科学与技术"],         Probability = 0.90, Remark = "省属本科，边境地区，录取分数线低" },
            new() { Order = 39, Tier = "保一保", UniversityGroupName = "哈尔滨科学技术职业学院-本科类",          UniversityName = "哈尔滨科学技术职业学院", Majors = ["机械设计制造及其自动化", "电气工程及其自动化", "计算机科学与技术", "软件工程", "大数据技术", "人工智能"], Probability = 0.90, Remark = "省属本科，工科专业就业好" },
            new() { Order = 40, Tier = "保一保", UniversityGroupName = "哈尔滨职业技术学院-本科类",              UniversityName = "哈尔滨职业技术学院",    Majors = ["建筑工程技术", "工程造价", "机械设计制造及其自动化", "电气工程及其自动化", "计算机科学与技术", "会计学"], Probability = 0.90, Remark = "省属本科，专业实用性强，录取稳定" },

            // 垫一垫（41-45）
            new() { Order = 41, Tier = "垫一垫", UniversityGroupName = "黑龙江农业职业技术学院-本科类",          UniversityName = "黑龙江农业职业技术学院", Majors = ["农学", "园艺", "植物保护", "动物科学", "动物医学", "计算机科学与技术"],                        Probability = 0.98, Remark = "省属农业类本科，录取概率100%" },
            new() { Order = 42, Tier = "垫一垫", UniversityGroupName = "黑龙江林业职业技术学院-本科类",          UniversityName = "黑龙江林业职业技术学院", Majors = ["林学", "园林", "森林保护", "木材加工技术", "家具设计与制造", "计算机科学与技术"],            Probability = 0.98, Remark = "省属林业类本科，录取稳定" },
            new() { Order = 43, Tier = "垫一垫", UniversityGroupName = "黑龙江建筑职业技术学院-本科类",          UniversityName = "黑龙江建筑职业技术学院", Majors = ["建筑工程技术", "工程造价", "市政工程技术", "给排水工程技术", "建筑装饰工程技术", "计算机科学与技术"], Probability = 0.98, Remark = "省属建筑类本科，就业稳定" },
            new() { Order = 44, Tier = "垫一垫", UniversityGroupName = "黑龙江交通职业技术学院-本科类",          UniversityName = "黑龙江交通职业技术学院", Majors = ["道路桥梁工程技术", "汽车检测与维修技术", "新能源汽车技术", "轨道交通运营管理", "计算机科学与技术", "会计学"], Probability = 0.98, Remark = "省属交通类本科，行业认可度高" },
            new() { Order = 45, Tier = "垫一垫", UniversityGroupName = "黑龙江能源职业学院-本科类",              UniversityName = "黑龙江能源职业学院",    Majors = ["煤矿开采技术", "机电一体化技术", "电气自动化技术", "新能源发电工程技术", "计算机科学与技术", "工商管理"], Probability = 0.98, Remark = "省属能源类本科，录取分数线极低，终极兜底" },
        ];
    }
}
