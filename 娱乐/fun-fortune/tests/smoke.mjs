/** 冒烟测试：跑通全部核心链路 */
import { buildBazi } from '../src/engines/bazi'
import { buildZiwei } from '../src/engines/ziwei'
import { almanacOf } from '../src/engines/almanac'
import { castCoins, buildLiuYao } from '../src/engines/liuyao'
import { castByNumbers, buildMeihua } from '../src/engines/meihua'
import { dailyFortune, liuyaoVerdict, meihuaVerdict } from '../src/lib/fortune'
import { minggeOf, topGods } from '../src/data/fortune/mingge'
import { cardsFor } from '../src/data/fortune/cards'
import { qianOf, QIAN_TOTAL } from '../src/data/fortune/qianwen'
import { funYi, funJi } from '../src/data/fortune/yiJi'

const assert = (name, cond, extra = '') => {
  if (!cond) {
    console.error(`FAIL: ${name} ${extra}`)
    process.exitCode = 1
  } else {
    console.log(`ok: ${name}`)
  }
}

const profile = { name: '测试员', date: '1998-08-08', time: '10:00', gender: '男', timeUnknown: false }
const input = { date: profile.date, time: profile.time, gender: profile.gender, timeUnknown: false }

const bazi = buildBazi(input)
assert('buildBazi', !!bazi && bazi.pillars.length === 4, JSON.stringify(bazi?.pillars?.map(p => p.gan + p.zhi)))
assert('bazi wuxingPct', bazi && bazi.wuxingPct && Object.keys(bazi.wuxingPct).length === 5)

const ziwei = buildZiwei(input)
assert('buildZiwei', !!ziwei && ziwei.palaces.length === 12)
assert('ziwei soul', !!ziwei.soulPalace && !!ziwei.zodiac)

const alm = almanacOf(new Date())
assert('almanacOf', !!alm && Array.isArray(alm.yi) && Array.isArray(alm.ji) && !!alm.dayGZ)

const f = dailyFortune(bazi, alm, 'test-profile')
assert('dailyFortune', !!f && f.total >= 35 && f.total <= 99 && f.dims.length >= 5, JSON.stringify(f?.dims))
assert('lucky fields', !!f.lucky.color && !!f.lucky.number && !!f.lucky.direction)

const cast = castCoins()
const liu = buildLiuYao({ values: cast.values, tosses: cast.tosses, dayGan: alm.dayGan, dayZhi: alm.dayZhi, question: '测试' })
assert('buildLiuYao', !!liu && !!liu.ben && liu.yao.length === 6, JSON.stringify({ v: cast.values, name: liu?.ben?.name }))
const lv = liuyaoVerdict(liu)
assert('liuyaoVerdict', !!lv && lv.score >= 35 && lv.score <= 98 && !!lv.text)

const mh = buildMeihua(castByNumbers(7, 8), '测试占卜')
const mv = meihuaVerdict(mh)
assert('buildMeihua', !!mh && !!mh.ben && !!mh.ti && !!mh.yong, JSON.stringify(mh?.ben?.name))
assert('meihuaVerdict', !!mv && !!mv.text && mv.score >= 35)

const m = minggeOf(bazi.wuxingPct)
assert('minggeOf', !!m && !!m.title && !!m.icon, JSON.stringify(m?.key))
const tags = topGods(bazi.tenGods, 3)
assert('topGods', tags.length >= 1 && !!tags[0].tag, JSON.stringify(tags.map(t => t.god)))

const cards = cardsFor(ziwei)
assert('cardsFor', Array.isArray(cards) && cards.length >= 1 && !!cards[0].icon, `len=${cards.length}`)

const q = qianOf(1)
assert('qianwen', QIAN_TOTAL >= 20 && q.poem.length === 4 && !!q.bai)

const yi = funYi(alm.yi)
const ji = funJi(alm.ji)
assert('funYi/funJi', yi.length > 0 && ji.length > 0 && yi.every(x => x.emoji))

// 边界：无时辰 / 闰月日期 / 每日稳定性
const baziNoTime = buildBazi({ date: '2000-02-29', time: '12:00', gender: '女', timeUnknown: true })
assert('bazi leap day + timeUnknown', !!baziNoTime)
const ziweiNoTime = buildZiwei({ date: '2000-02-29', time: null, gender: '女', timeUnknown: true })
assert('ziwei timeUnknown', !!ziweiNoTime)

const f2 = dailyFortune(bazi, almanacOf(new Date()), 'test-profile')
assert('daily fortune deterministic same-day', f2.total === f.total, `${f.total} vs ${f2.total}`)

// 空宫紫微卡牌不崩
const zEmpty = buildZiwei({ date: '1985-03-15', time: '03:30', gender: '女', timeUnknown: false })
const cardsEmpty = cardsFor(zEmpty)
assert('cardsFor any chart', Array.isArray(cardsEmpty))

console.log(process.exitCode ? '\n=== SOME TESTS FAILED ===' : '\n=== ALL SMOKE TESTS PASSED ===')
