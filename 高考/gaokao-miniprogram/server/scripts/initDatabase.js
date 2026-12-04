// scripts/initDatabase.js - 数据库初始化脚本
const Database = require('better-sqlite3');
const fs = require('fs');
const path = require('path');

const dbPath = path.join(__dirname, '../database/gaokao.db');
const schemaPath = path.join(__dirname, '../database/schema.sql');

console.log('🚀 开始初始化数据库...');
console.log('数据库路径:', dbPath);

// 创建数据库连接
const db = new Database(dbPath);

// 读取schema文件
const schema = fs.readFileSync(schemaPath, 'utf-8');

// 执行schema
try {
  db.exec(schema);
  console.log('✅ 数据库表创建成功');

  // 验证表
  const tables = db.prepare("SELECT name FROM sqlite_master WHERE type='table'").all();
  console.log('📊 已创建的表:');
  tables.forEach(table => {
    console.log(`  - ${table.name}`);
  });

  // 插入示例数据
  insertSampleData(db);

  console.log('✅ 数据库初始化完成!');
} catch (error) {
  console.error('❌ 初始化失败:', error);
} finally {
  db.close();
}

function insertSampleData(db) {
  console.log('📝 插入示例数据...');

  // 插入示例院校
  const universities = [
    ['10001', '哈尔滨工业大学', '黑龙江', '哈尔滨', '理工类', 1, 1, 1, '计算机科学与技术,机械工程,材料科学与工程'],
    ['10002', '吉林大学', '吉林', '长春', '综合类', 1, 1, 1, '车辆工程,法学,化学'],
    ['10003', '东北大学', '辽宁', '沈阳', '理工类', 1, 1, 1, '软件工程,自动化,材料科学'],
    ['10004', '大连理工大学', '辽宁', '大连', '理工类', 0, 1, 1, '化学工程,土木工程,船舶与海洋工程'],
    ['10005', '东北师范大学', '吉林', '长春', '师范类', 0, 1, 1, '教育学,心理学,中国语言文学'],
    ['10006', '哈尔滨工程大学', '黑龙江', '哈尔滨', '理工类', 0, 1, 1, '船舶与海洋工程,核工程与核技术'],
    ['10007', '辽宁大学', '辽宁', '沈阳', '综合类', 0, 1, 0, '经济学,法学,工商管理'],
    ['10008', '东北林业大学', '黑龙江', '哈尔滨', '农林类', 0, 1, 1, '林学,生态学,林业工程'],
    ['10009', '东北农业大学', '黑龙江', '哈尔滨', '农林类', 0, 1, 0, '农学,动物医学,食品科学与工程'],
    ['10010', '黑龙江大学', '黑龙江', '哈尔滨', '综合类', 0, 0, 0, '俄语,哲学,法学']
  ];

  const insertUniversity = db.prepare(`
    INSERT OR IGNORE INTO universities 
    (university_code, university_name, province, city, university_type, is_985, is_211, is_double_first, featured_majors)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
  `);

  for (const uni of universities) {
    insertUniversity.run(...uni);
  }
  console.log(`  ✓ 插入 ${universities.length} 所院校`);

  // 插入示例录取数据
  const scores = [
    // 2024年
    ['10001', null, null, 2024, '黑龙江', '物理类', '本科批', 620, 3500, 635, 650, 360, 260],
    ['10002', null, null, 2024, '黑龙江', '物理类', '本科批', 600, 5500, 615, 630, 360, 240],
    ['10003', null, null, 2024, '黑龙江', '物理类', '本科批', 590, 7000, 605, 620, 360, 230],
    ['10004', null, null, 2024, '黑龙江', '物理类', '本科批', 580, 8500, 595, 610, 360, 220],
    ['10005', null, null, 2024, '黑龙江', '物理类', '本科批', 570, 10000, 585, 600, 360, 210],
    ['10006', null, null, 2024, '黑龙江', '物理类', '本科批', 560, 11500, 575, 590, 360, 200],
    ['10007', null, null, 2024, '黑龙江', '物理类', '本科批', 550, 13000, 565, 580, 360, 190],
    ['10008', null, null, 2024, '黑龙江', '物理类', '本科批', 540, 14500, 555, 570, 360, 180],
    ['10009', null, null, 2024, '黑龙江', '物理类', '本科批', 530, 16000, 545, 560, 360, 170],
    ['10010', null, null, 2024, '黑龙江', '物理类', '本科批', 520, 17500, 535, 550, 360, 160],
    
    // 2023年
    ['10001', null, null, 2023, '黑龙江', '物理类', '本科批', 615, 3800, 630, 645, 355, 260],
    ['10002', null, null, 2023, '黑龙江', '物理类', '本科批', 595, 5800, 610, 625, 355, 240],
    ['10003', null, null, 2023, '黑龙江', '物理类', '本科批', 585, 7300, 600, 615, 355, 230],
    ['10004', null, null, 2023, '黑龙江', '物理类', '本科批', 575, 8800, 590, 605, 355, 220],
    ['10005', null, null, 2023, '黑龙江', '物理类', '本科批', 565, 10300, 580, 595, 355, 210],
    
    // 2022年
    ['10001', null, null, 2022, '黑龙江', '物理类', '本科批', 610, 4100, 625, 640, 350, 260],
    ['10002', null, null, 2022, '黑龙江', '物理类', '本科批', 590, 6100, 605, 620, 350, 240],
    ['10003', null, null, 2022, '黑龙江', '物理类', '本科批', 580, 7600, 595, 610, 350, 230]
  ];

  const insertScore = db.prepare(`
    INSERT OR IGNORE INTO admission_scores
    (university_code, major_code, major_name, year, province, subject_type, batch, min_score, min_rank, avg_score, max_score, control_line, line_gap)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `);

  for (const score of scores) {
    insertScore.run(...score);
  }
  console.log(`  ✓ 插入 ${scores.length} 条录取数据`);

  // 插入一分一段表示例数据
  const scoreRanks = [];
  for (let score = 750; score >= 400; score--) {
    const sameScoreCount = Math.floor(Math.random() * 150 + 30);
    const cumCount = score === 750 ? sameScoreCount : scoreRanks[scoreRanks.length - 1].cumCount + sameScoreCount;
    const rank = cumCount;
    
    scoreRanks.push([2024, '黑龙江', '物理类', score, sameScoreCount, cumCount, rank]);
  }

  const insertScoreRank = db.prepare(`
    INSERT OR IGNORE INTO score_rank_table
    (year, province, subject_type, score, same_score_count, cum_count, rank)
    VALUES (?, ?, ?, ?, ?, ?, ?)
  `);

  for (const sr of scoreRanks) {
    insertScoreRank.run(...sr);
  }
  console.log(`  ✓ 插入 ${scoreRanks.length} 条一分一段数据`);

  // 插入省控线
  const controlLines = [
    [2024, '黑龙江', '物理类', '本科批', 360],
    [2024, '黑龙江', '历史类', '本科批', 410],
    [2023, '黑龙江', '物理类', '本科批', 355],
    [2023, '黑龙江', '历史类', '本科批', 405],
    [2022, '黑龙江', '物理类', '本科批', 350],
    [2022, '黑龙江', '历史类', '本科批', 400]
  ];

  const insertControlLine = db.prepare(`
    INSERT OR IGNORE INTO control_lines
    (year, province, subject_type, batch, score)
    VALUES (?, ?, ?, ?, ?)
  `);

  for (const cl of controlLines) {
    insertControlLine.run(...cl);
  }
  console.log(`  ✓ 插入 ${controlLines.length} 条省控线数据`);
}
