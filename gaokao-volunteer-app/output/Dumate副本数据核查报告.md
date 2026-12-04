# D:\AiSof\Dumate\工作区\gaokao-volunteer-app 数据价值核查报告

生成时间：2026-08-22
执行人：龙儿 🐉

## 一、该目录定位
这是高考志愿填报助手项目的**早期/另一份工作副本**（July 版本），与主交付项目
`D:\CodeArts\gz\gaokao-volunteer-app` 同源但数据**落后**（根 builtin_data.json 时间戳 Jul 26，
主项目已 Aug 22 合并黑龙江 2026 + 院校库补全）。

## 二、逐目录排查结论

| 位置 | 内容 | 主项目是否已覆盖 | 价值 |
|------|------|------------------|------|
| `builtin_data.json` (234MB, Jul26) | 旧版全量数据 | 是（主项目已更新更全） | 无，落后 |
| `webfetch_data/all_special_scores*.json` | 专业分数聚合 API（2024/2025、历史/物理类，约 1.1 万条） | 是（major_toudang 已有 31 万+ 条，结构更全） | 无 |
| `unified_extracted/all_crawled_data_normalized.json` | 黑龙江专业级含位次 6918 条（2020–2025） | 是（黑龙江 major_toudang 已覆盖且字段更细） | 低 |
| `excel_output/*.xlsx` | 全国/黑龙江录取数据库（Excel 导出物） | 是（由主数据导出） | 无 |
| `archive/*` | 历史爬虫脚本与中间 JSON（_bk_uncovered 等） | 否（脚本归档，非数据） | 无 |
| **`.gaokao_school_cache.json`** | **1496 所院校官网/电话/地址/邮箱/排名/硕博点等 24 字段** | **否（主项目院校仅 5 字段，缺联系方式与排名）** | **高** |

## 三、已采纳的高价值数据 → `.gaokao_school_cache.json`

- 主项目 `school_database.all` 共 2952 所院校，原仅 `name/province/nature/level/code` 5 字段
- cache 按院校名匹配：1487/1496 命中（9 所未匹配：分校/特殊命名，如"北京大学医学部"）
- **补充字段总数：35,688 个**（website/phone/address/email/postcode/description/
  rank_ruanke/rank_qs/rank_us/rank_xyh/school_type_name/school_nature_name/level_name/
  department/province_name/city_name/town_name/num_subject/num_master/num_doctor/
  create_date/area/motto/gaokao_school_id）
- 抽查：哈尔滨工业大学现含 28 字段（含官网/电话/US排名/软科排名/博士点等）

## 四、文件变更
- 已写回：`D:\CodeArts\gz\gaokao-volunteer-app\builtin_data.json`（132MB 紧凑）
- 已备份：`builtin_data.json.bak_before_schoolcache`
- dist 副本：`dist/高考志愿填报助手/_internal/builtin_data.json`（后台同步 task IyK2Ce）

## 五、未采纳（说明原因）
- webfetch_data / unified_extracted 专业分数：主项目 major_toudang 已覆盖 31 省 31 万+ 条，
  且结构更完整（含 scores/subject_req/group_code），Dumate 副本仅为黑龙江子集且字段简陋。
- 旧 builtin_data.json：时间戳落后，且主项目已含其全部内容 + 增量。

## 六、回滚
`copy builtin_data.json.bak_before_schoolcache builtin_data.json` 并同步 dist。
