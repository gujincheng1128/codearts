/**
 * 八字趣味命格 —— 按五行占比定主格。
 * 五行: 木 火 土 金 水；及五行均衡格。
 */

export const WUXING_COLORS = {
  木: ['#6fe0a8', '#3ecf8e'],
  火: ['#ff9d6f', '#ff6f6f'],
  土: ['#f5c451', '#d9a02f'],
  金: ['#e8e8f0', '#c0c4d8'],
  水: ['#6fb8ff', '#4f7fe0'],
}

export const WUXING_ICON = { 木: '🌳', 火: '🔥', 土: '⛰️', 金: '⚔️', 水: '🌊' }

export const MINGGE = {
  木旺: {
    title: '春日常青树', icon: '🌳',
    desc: '五行木旺，生命力拉满。你像春天的树：给点阳光就疯长，永远在成长、在学习、在向上。',
    talent: '学习力与创造力：新技能点一遍就会',
    roast: '偶尔"长歪"——兴趣太多，枝丫乱伸，记得修剪一下专注力',
    play: ['学一门新语言', '种点绿植', '去公园深呼吸'],
    color: '#6fe0a8',
  },
  火旺: {
    title: '人间小火炉', icon: '🔥',
    desc: '五行火旺，热情似火。你是行走的能量源：说话有感染力，做事三分钟内就能点燃全场。',
    talent: '感染力与行动力：冷场终结者，气氛发动机',
    roast: '火太旺容易烧到自己——冲动消费和冲动表白都先冷静十秒',
    play: ['约朋友撸串', '看一场演唱会', '把想法立刻写下来'],
    color: '#ff9d6f',
  },
  土旺: {
    title: '行走的靠谱大山', icon: '⛰️',
    desc: '五行土旺，厚重可靠。你是朋友圈里最稳的人：答应的事一定做到，靠在你身上就不想走。',
    talent: '稳定性与包容力：团队定海神针',
    roast: '偶尔过于固执——山是不会动的，但人可以拐个弯',
    play: ['整理收纳', '做一顿家常饭', '早睡早起一天'],
    color: '#f5c451',
  },
  金旺: {
    title: '自带锋芒的宝刀', icon: '⚔️',
    desc: '五行金旺，果决锋利。你说话一针见血，做事雷厉风行，天生带杀气——褒义的那种。',
    talent: '决断力与原则感：该断就断，绝不内耗',
    roast: '刀太亮容易误伤队友，说话前给语言包个糖衣',
    play: ['断舍离一轮', '完成一件拖了很久的硬事', '学防身术'],
    color: '#e8e8f0',
  },
  水旺: {
    title: '上善若水老玩家', icon: '🌊',
    desc: '五行水旺，聪明灵活。你像水一样：什么容器都能适应，什么局面都能找到出口。',
    talent: '应变力与智慧：见招拆招，从不硬碰',
    roast: '水太活容易没定形——计划三天换一版，锚定一个再说',
    play: ['去水边走走', '玩益智游戏', '睡前冥想五分钟'],
    color: '#6fb8ff',
  },
  平衡: {
    title: '五行调匀锦鲤体', icon: '🍀',
    desc: '五行均衡，自带调和气场。你是稀缺的"全面型选手"：哪里需要去哪里，什么都能来两手。',
    talent: '全面性与贵人缘：和谁都合得来',
    roast: '均衡的代价是——没有短板，但也少了一招制敌的绝技',
    play: ['广泛试错', '多交不同圈层的朋友', '保持好奇'],
    color: '#c8b273',
  },
}

/** 十神趣味标签 */
export const GOD_TAGS = {
  比肩: { tag: '队友型选手', desc: '讲义气、爱合作，团战永不缺席' },
  劫财: { tag: '豪爽侠客', desc: '仗义疏财型人格，朋友有难两肋插刀（钱包略危险）' },
  食神: { tag: '干饭人天花板', desc: '懂生活、会享受，美食与快乐领域权威认证' },
  伤官: { tag: '才华毒舌派', desc: '聪明外露、点子奇多，嘴上功夫一绝（慎开麦）' },
  偏财: { tag: '意外之财锦鲤', desc: '财运来得出其不意：红包、抽奖、捡漏专业户' },
  正财: { tag: '攒钱小能手', desc: '踏实理财，一块钱掰成两半花，账户曲线最稳' },
  七杀: { tag: '越挫越勇战神', desc: '压力越大状态越好，危机感是你的燃料' },
  正官: { tag: '规则守护者', desc: '自律、靠谱、讲原则，甲方眼中的满分员工' },
  偏印: { tag: '脑洞星人', desc: '思维清奇、直觉精准，总能在奇怪领域一鸣惊人' },
  正印: { tag: '团队暖宝宝', desc: '温柔包容，人形充电宝，安抚技能满级' },
}

/** 由十神分布取前 n 个标签。tenGods 支持两种形态：数组 [{god, weight}] 或对象 {god: weight} */
export function topGods(tenGods, n = 3) {
  if (!tenGods) return []
  const pairs = Array.isArray(tenGods)
    ? tenGods.map((x) => [x.god, x.weight])
    : Object.entries(tenGods)
  return pairs
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([god]) => ({ god, ...GOD_TAGS[god] }))
    .filter((x) => x.tag)
}

/** 由五行占比推主命格 */
export function minggeOf(wuxingPct) {
  if (!wuxingPct) return null
  const entries = Object.entries(wuxingPct).sort((a, b) => b[1] - a[1])
  const [top, topPct] = entries[0]
  const second = entries[1][1]
  if (topPct - second <= 3 || topPct < 24) return { key: '平衡', top, ...MINGGE['平衡'] }
  const key = `${top}旺`
  return { key, top, ...MINGGE[key] }
}

