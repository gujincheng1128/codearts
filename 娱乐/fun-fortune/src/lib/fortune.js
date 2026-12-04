import { shiShen, GAN_WUXING, ZHI_WUXING, shengOf, keOf } from '../engines/ganzhi'
import { WUXING_LUCKY } from '../data/fortune/yiJi'
import { hashStr, mulberry32, seedInt, seedPick, todayIso } from './random'

/** ---------- 每日运势 ---------- */

const SHEN_MAP = {
  正官: { dim: 'career', delta: 12, why: '官星临日，事业运在线' },
  七杀: { dim: 'career', delta: 8, why: '杀星催动，压力变动力' },
  正财: { dim: 'wealth', delta: 12, why: '正财照命，稳稳进账' },
  偏财: { dim: 'wealth', delta: 15, why: '偏财闪现，惊喜可能来敲门' },
  食神: { dim: 'joy', delta: 12, why: '食神主快乐，吃喝玩乐皆宜' },
  伤官: { dim: 'charm', delta: 12, why: '伤官显才华，表达力爆棚' },
  正印: { dim: 'health', delta: 12, why: '印星护体，元气满满' },
  偏印: { dim: 'health', delta: 8, why: '偏印加持，直觉灵敏' },
  比肩: { dim: 'social', delta: 10, why: '比肩帮身，朋友是今天的buff' },
  劫财: { dim: 'social', delta: 8, why: '劫财主热闹，社交运旺（管住钱包）' },
}

const HEADLINES = [
  { min: 92, face: '🤩', level: '大吉', texts: ['今天运势拉满，宇宙都在给你开绿灯', '锦鲤本鲤！出门就能捡到好运', '人生巅峰体验卡已到账，请查收'] },
  { min: 80, face: '😄', level: '吉', texts: ['顺风顺水的一天，适合推进重要的事', '好运在线，记得带上笑容出门', '今天的你自带主角光环'] },
  { min: 68, face: '🙂', level: '平顺', texts: ['平稳运行的一天，稳中有点小惊喜', '不好不坏，适合把日常事务理顺', '细水长流，静待花开'] },
  { min: 55, face: '😐', level: '守成', texts: ['今天适合苟住，少折腾多休息', '能量一般，把最重要的事做完就好', '宜躺平充电，忌冲动决策'] },
  { min: 0, face: '🫠', level: '蓄力', texts: ['宇宙提醒你：今天适合低调发育', '水逆擦边而过，苟住就赢了', '先苦后甜剧本，晚上会顺起来'] },
]

const DIM_LABEL = { career: '事业', wealth: '财运', love: '桃花', health: '健康', joy: '快乐', charm: '魅力', social: '社交' }
const DIM_COLOR = { career: '#f5c451', wealth: '#6fe0a8', love: '#ff7eb6', health: '#8fd6ff', joy: '#ffb26b', charm: '#e6a8ff', social: '#9be0c8' }

export function dailyFortune(bazi, alm, profileId) {
  if (!bazi || !alm) return null
  const dayGanUser = bazi.dayGan || (bazi.pillars.find((p) => p.pos === '日') || {}).gan
  const dayZhiUser = bazi.dayZhi || (bazi.pillars.find((p) => p.pos === '日') || {}).zhi
  const rng = mulberry32(hashStr(`${profileId}|${alm.iso}|daily`))
  const dims = { career: 70, wealth: 70, love: 70, health: 72, social: 70 }
  const notes = []

  // 日干十神对日主的影响
  const god = dayGanUser ? shiShen(dayGanUser, alm.dayGan) : null
  if (god && SHEN_MAP[god]) {
    const m = SHEN_MAP[god]
    dims[m.dim] += m.delta
    notes.push(`${m.why}（今日日干「${alm.dayGan}」对你是「${god}」）`)
    if (m.dim === 'wealth' && god === '劫财') dims.wealth -= 10
  }

  // 日支与日支 / 年支的合冲
  const userZhis = [dayZhiUser, (bazi.pillars.find((p) => p.pos === '年') || {}).zhi].filter(Boolean)
  let chongHit = false
  userZhis.forEach((z) => {
    const rel = branchRel(z, alm.dayZhi)
    if (rel === 'chong') { chongHit = true; dims.career -= 8; dims.health -= 5 }
    if (rel === 'he' || rel === 'sanhe') { dims.social += 6; dims.love += 6 }
  })
  if (chongHit) notes.push(`今日日支「${alm.dayZhi}」与你命中有冲，节奏放慢一点`)

  // 黄道吉日加成
  if (alm.tianShenType === '黄道') { dims.career += 5; notes.push('今天是黄道日，办事顺手') }
  if (alm.tianShenType === '黑道') { dims.health -= 3; notes.push('黑道日，宜静不宜躁') }

  // 种子扰动，保证同日同档案稳定
  Object.keys(dims).forEach((k) => {
    dims[k] = Math.max(35, Math.min(99, dims[k] + seedInt(rng, -8, 8)))
  })
  const total = Math.round(Object.values(dims).reduce((a, b) => a + b, 0) / Object.keys(dims).length)
  const hl = HEADLINES.find((h) => total >= h.min)
  const headline = seedPick(rng, hl.texts)

  // 幸运色 / 数字 / 方位
  const pct = bazi.wuxingPct || {}
  const weakest = Object.entries(pct).sort((a, b) => a[1] - b[1])[0]?.[0] || '木'
  const luckyColor = WUXING_LUCKY[weakest] || WUXING_LUCKY['木']
  const lucky = {
    color: seedPick(rng, luckyColor.colors),
    colorHex: luckyColor.hex,
    number: seedInt(rng, 1, 9),
    direction: seedPick(rng, [alm.xiPosition || '喜神方位', alm.caiPosition || '财神方位', alm.fuPosition || '福神方位']),
    item: seedPick(rng, luckyColor.items),
  }

  const advice = seedPick(rng, [
    `穿点${lucky.color}系的衣服，给自己攒一波气场`,
    `把重要的事安排在上午，脑子最清楚`,
    `主动和一位老朋友联系，会有意外收获`,
    `少刷手机多喝水，运势从身体开始`,
    `今天说出口的愿望更容易实现，大声一点`,
  ])

  return {
    date: alm.iso, total, level: hl.level, face: hl.face, headline,
    dims: Object.entries(dims).map(([k, v]) => ({ key: k, label: DIM_LABEL[k], value: v, color: DIM_COLOR[k] })),
    lucky, notes, advice,
    ziXing: `${alm.zhiXing}日`, chongDesc: alm.chongDesc, lunarText: alm.lunarText,
  }
}

const CHONG = { 子: '午', 午: '子', 丑: '未', 未: '丑', 寅: '申', 申: '寅', 卯: '酉', 酉: '卯', 辰: '戌', 戌: '辰', 巳: '亥', 亥: '巳' }
const HE = { 子: '丑', 丑: '子', 寅: '亥', 亥: '寅', 卯: '戌', 戌: '卯', 辰: '酉', 酉: '辰', 巳: '申', 申: '巳', 午: '未', 未: '午' }
const SANHE = [['申', '子', '辰'], ['寅', '午', '戌'], ['巳', '酉', '丑'], ['亥', '卯', '未']]

function branchRel(a, b) {
  if (a === b) return 'same'
  if (CHONG[a] === b) return 'chong'
  if (HE[a] === b) return 'he'
  if (SANHE.some((g) => g.includes(a) && g.includes(b))) return 'sanhe'
  return null
}

/** ---------- 六爻趣味断语 ---------- */

const LY_VERDICTS = {
  same: { label: '世应比和', good: 2, text: '世应比和，心意相通——你想的事和环境的节奏一致，按计划走就好。' },
  sheng_in: { label: '应生世', good: 2, text: '对方在帮你！世爻得生，外部力量正向你输送能量，大方接受别人的好意吧。' },
  ke_out: { label: '世克应', good: 1, text: '你能掌控局面，事情在你手里，但得亲自发力，没有白捡的便宜。' },
  sheng_out: { label: '世生应', good: 0, text: '你在持续付出，热量流向外头。付出可以有，但记得留点电量给自己。' },
  ke_in: { label: '应克世', good: -1, text: '外部在压制你——这卦提醒你：别硬刚，绕着走或者等风向变。' },
}

const MOVING_NOTES = [
  { max: 0, text: '卦象安静，事情按既定节奏推进，不用急。' },
  { max: 1, text: '一爻独发，目标明确：抓住那个变数，事情就有转机。' },
  { max: 2, text: '两处变动，局面有点摇摆，先稳住主线再谈其他。' },
  { max: 6, text: '多爻齐动，这事情热闹得很——变化多，机会也多，宜灵活应变。' },
]

export function liuyaoVerdict(liu) {
  if (!liu) return null
  const rel = LY_VERDICTS[liu.shiYingRel?.key] || { label: '世应关系', good: 0, text: '世应关系平常，事在人为。' }
  const mv = MOVING_NOTES.find((m) => liu.moving.length <= m.max) || MOVING_NOTES[3]
  const score = 70 + rel.good * 12 + (liu.moving.length === 0 ? 4 : liu.moving.length <= 1 ? 6 : -4)
  const level = score >= 82 ? '上吉' : score >= 70 ? '中吉' : score >= 58 ? '中平' : '宜谨慎'
  const shiQin = liu.shi?.liuQin
  const godNote = shiQin ? `世爻持「${shiQin}」——${LY_QIN[shiQin] || '你所求之事与此相关'}` : ''
  return { label: rel.label, text: `${rel.text} ${mv.text}`, godNote, score: Math.max(35, Math.min(98, score)), level, benName: liu.ben?.name, bianName: liu.bian?.name }
}

const LY_QIN = {
  兄弟: '多半和竞争、朋友、花销有关', 子孙: '多半和快乐、成果、放松有关',
  妻财: '多半和钱、收获有关', 官鬼: '多半和压力、事业、心头事有关',
  父母: '多半和文书、长辈、房子有关',
}

/** ---------- 梅花趣味断语 ---------- */

export function meihuaVerdict(mh) {
  if (!mh) return null
  const s = mh.totalScore
  const score = Math.max(35, Math.min(98, 72 + s * 5))
  const level = score >= 85 ? '大顺' : score >= 72 ? '偏顺' : score >= 58 ? '平' : '宜缓'
  const stage = (p) => `${p.label}（${p.desc}）`
  const text =
    s >= 4
      ? `起卦结构大顺：${stage(mh.process.start)}；中期${stage(mh.process.middle)}；结果${stage(mh.process.end)}。放心冲。`
      : s >= 1
        ? `整体偏顺：开始${stage(mh.process.start)}，中途略有波折，结局${stage(mh.process.end)}。值得推进。`
        : s >= -1
          ? `结构中性：成败五五开，多一分准备就多一分胜算。`
          : `结构偏阻：开始${stage(mh.process.start)}，结果${stage(mh.process.end)}。建议缓一缓或换路径。`
  return {
    score, level, text,
    benName: mh.ben?.name, bianName: mh.bian?.name, huName: mh.hu?.name,
    tiWuxing: mh.ti?.trigram?.wuxing, yongWuxing: mh.yong?.trigram?.wuxing,
    tiYongLabel: mh.tiYong?.label,
  }
}
