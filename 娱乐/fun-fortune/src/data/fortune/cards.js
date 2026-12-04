/** 紫微十四主星 · 娱乐人格卡牌 */

export const STAR_CARDS = {
  紫微: {
    icon: '👑', title: '天生的 Chief Everything Officer', element: '土木',
    desc: '气场两米八，走到哪都像自带王座。天生爱掌局，讨厌被安排。',
    skill: '一秒镇场：再乱的局你一开口就服众',
    weak: '听不进"不行"两个字，容易刚愎自用',
    partner: '天相（最佳丞相搭档）', color: '#f5c451',
  },
  天机: {
    icon: '🧠', title: '行走的解题外挂', element: '木',
    desc: '脑子转得比 CPU 快，天生喜欢分析、拆解、琢磨一切背后的逻辑。',
    skill: '智谋满级：别人用蛮力，你用巧劲',
    weak: '想得太多做得太少，容易"知识已学会，行动待 breeding"',
    partner: '巨门（嘴+脑无敌组合）', color: '#6fe3ff',
  },
  太阳: {
    icon: '☀️', title: '人形小太阳 · 免费暖气', element: '火',
    desc: '热情、仗义、有责任感，走到哪都是氛围担当，朋友有事第一个到场。',
    skill: '感召力：你一打气，团队血槽回满',
    weak: '燃烧自己照亮别人，容易过劳，记得给自己充电',
    partner: '太阴（日月同辉）', color: '#ffb26b',
  },
  武曲: {
    icon: '💰', title: '行走印钞机 · 行动力猛兽', element: '金',
    desc: '目标感极强，说干就干，财星入命天生对数字和钱敏感。',
    skill: '执行力：拖延症在你面前是笑话',
    weak: '太直接，容易把人聊死；感情里需要学一点柔软',
    partner: '天府（会赚+会守）', color: '#f0a030',
  },
  天同: {
    icon: '🍭', title: '快乐本仙 · 福气永动机', element: '水',
    desc: '天生乐观，知足常乐，情绪稳定得让内卷人士嫉妒。',
    skill: '精神内耗绝缘体：天塌下来先睡一觉再说',
    weak: '太安逸会被误认为没野心——其实你只是清醒',
    partner: '天梁（福星双倍）', color: '#8fd6ff',
  },
  廉贞: {
    icon: '🎸', title: '白天事业狂 · 晚上摇滚魂', element: '火金',
    desc: '既能扑在事业上死磕，又有骨子里的浪漫和不羁，反差感拉满。',
    skill: '全能选手：理性与感性无缝切换',
    weak: '情绪上头时容易钻牛角尖，需要出口',
    partner: '天相（刚柔并济）', color: '#ff7eb6',
  },
  天府: {
    icon: '🏦', title: '人间安全感 · 稳重管家星', element: '土',
    desc: '端庄大气，稳如泰山，天生擅长攒资源、守江山、管盘子。',
    skill: '风险管控：别人暴雷你在稳步增值',
    weak: '求稳过头，偶尔错过冒险的红利',
    partner: '武曲（最佳财政组合）', color: '#c8b273',
  },
  太阴: {
    icon: '🌙', title: '温柔月光 · 细腻艺术家', element: '水',
    desc: '安静温柔，共情力满分，审美在线，能注意到所有人忽略的细节。',
    skill: '治愈系光环：在你身边情绪自动降温',
    weak: '想太多+报喜不报忧，心事容易攒成小山',
    partner: '太阳（日月相伴）', color: '#b9c8ff',
  },
  贪狼: {
    icon: '🎭', title: '多才多艺社交花 · 人气王', element: '水木',
    desc: '兴趣广泛、魅力值点满，人生副本一个都不想错过。',
    skill: '跨界鬼才：什么都能上手，聊天永不冷场',
    weak: '欲望清单太长，小心精力被摊薄，学会聚焦',
    partner: '紫微（辅佐明君）', color: '#e6a8ff',
  },
  巨门: {
    icon: '🗣️', title: '金句制造机 · 灵魂提问者', element: '水木',
    desc: '口才出众，逻辑在线，天生爱较真，聊天必须聊到本质。',
    skill: '表达力：三句话说服一个人不是梦',
    weak: '毒舌双刃剑，赢了辩论可能输了氛围',
    partner: '天机（头脑风暴二人组）', color: '#9be0c8',
  },
  天相: {
    icon: '⚖️', title: '天生参谋长 · 公平执行官', element: '水',
    desc: '周到靠谱，原则性强，是天生的二把手和最佳拍档。',
    skill: '统筹力：再乱的流程你能理得明明白白',
    weak: '太讲究规矩，偶尔需要一点野路子',
    partner: '紫微（贤相明君）', color: '#a8d8b9',
  },
  天梁: {
    icon: '🌳', title: '老干部庇护星 · 行走的靠山', element: '土',
    desc: '老成持重，乐于庇护他人，天生自带"有事找我"的气场。',
    skill: '化解危机：天塌下来你顶着，还顺便讲个道理',
    weak: '说教欲偶晚上线，朋友当你是心灵导师兼班主任',
    partner: '天同（福荫双全）', color: '#b8a98f',
  },
  七杀: {
    icon: '⚔️', title: '冲锋队长 · 越难越上', element: '金',
    desc: '杀伐果断，抗压能力惊人，越是硬仗越兴奋。',
    skill: '破局力：团队卡住时你一脚踹开新大门',
    weak: '容易刚过线，冲太快忘了带队友',
    partner: '紫微（将帅相配）', color: '#ff9d6f',
  },
  破军: {
    icon: '🌪️', title: '破而后立 · 人生体验派', element: '水',
    desc: '不安于现状，敢推倒重来，人生字典里没有"将就"。',
    skill: '变革力：旧世界见你都得让路',
    weak: '破坏容易建设难，记得给自己留重建计划',
    partner: '武曲（开创+落地）', color: '#c9a0ff',
  },
}

export function cardsFor(ziwei) {
  if (!ziwei) return []
  const stars = (ziwei.soulMajors || []).map((s) => s.name).filter((n) => STAR_CARDS[n])
  return stars.map((name, i) => ({ key: `${ziwei.soul || 'soul'}-${name}-${i}`, name, palace: ziwei.soulPalace.name, ...STAR_CARDS[name] }))
}
