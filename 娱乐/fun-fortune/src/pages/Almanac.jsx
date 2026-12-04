import React, { useMemo } from 'react'
import { almanacOf } from '../engines/almanac'
import { funYi, funJi } from '../data/fortune/yiJi'
import { todayIso } from '../lib/random'

export default function Almanac({ charts }) {
  const date = useMemo(() => new Date(), [])
  const alm = useMemo(() => almanacOf(date), [date])
  if (!alm) return <p className="muted">推算中……</p>

  const yi = funYi(alm.yi)
  const ji = funJi(alm.ji)
  const zodiac = charts.ziwei?.zodiac
  const chongMe = zodiac && alm.chongDesc?.includes(zodiac)

  return (
    <div>
      <h2 style={{ letterSpacing: 2, marginTop: 0 }}>📜 今日黄历 · 趣味翻译版</h2>

      <div className="card">
        <div className="row spread">
          <div>
            <div style={{ fontSize: 22, fontWeight: 900, color: 'var(--gold)' }}>{todayIso(date)}</div>
            <div className="muted" style={{ marginTop: 4 }}>
              农历{alm.lunarText} · {alm.yearGZ}年 · {alm.monthGZ}月 · {alm.dayGZ}日
            </div>
          </div>
          <div className="row" style={{ gap: 6 }}>
            <span className={`pill ${alm.tianShenType === '黄道' ? 'gold' : ''}`}>{alm.tianShenType}日 · {alm.tianShen}</span>
            <span className="pill">{alm.zhiXing}日</span>
            <span className="pill">{alm.chongDesc}</span>
            <span className="pill">煞{alm.sha}</span>
          </div>
        </div>
        {alm.festivals?.length > 0 && (
          <div style={{ marginTop: 10 }}>
            🎉 今天是：<span className="pill gold">{alm.festivals.join('、')}</span>
          </div>
        )}
        {chongMe && (
          <p style={{ marginTop: 10, color: 'var(--warn)' }}>
            ⚠️ 今天{alm.chongDesc}——正冲你属相「{zodiac}」！大事缓一缓，稳字当头。
          </p>
        )}
      </div>

      <div className="yiji-grid section-gap">
        <div className="card">
          <h3 className="card-title">✅ 宜（{alm.yi.length} 项）</h3>
          <div className="yiji-list">
            {yi.map((x) => (
              <span key={x.text} className="yiji-item yi" title={x.fun || x.text}>
                {x.emoji} {x.text}
                {x.fun && <span className="muted" style={{ marginLeft: 6, fontSize: 12 }}>{x.fun}</span>}
              </span>
            ))}
          </div>
        </div>
        <div className="card">
          <h3 className="card-title">⛔ 忌（{alm.ji.length} 项）</h3>
          <div className="yiji-list">
            {ji.map((x) => (
              <span key={x.text} className="yiji-item ji" title={x.fun || x.text}>
                {x.emoji} {x.text}
                {x.fun && <span className="muted" style={{ marginLeft: 6, fontSize: 12 }}>{x.fun}</span>}
              </span>
            ))}
          </div>
        </div>
      </div>

      <div className="grid-3 section-gap">
        <LuckBox title="😊 喜神方位" value={alm.xiPosition} note="开心事朝这边找" />
        <LuckBox title="💰 财神方位" value={alm.caiPosition} note="搞钱面朝这边" />
        <LuckBox title="🧧 福神方位" value={alm.fuPosition} note="接福气站这边" />
      </div>

      <div className="card section-gap">
        <h3 className="card-title">⏰ 十二时辰速查</h3>
        <div className="grid-3">
          {alm.times.map((t) => (
            <div key={t.ganZhi} className="trigram-box" style={{ padding: '10px 12px' }}>
              <div style={{ fontWeight: 800, color: 'var(--gold-soft)' }}>{t.ganZhi}时</div>
              <div className="yiji-list" style={{ marginTop: 6 }}>
                <span className="yiji-item yi" style={{ fontSize: 12 }}>宜：{(t.yi || []).slice(0, 3).join(' ')}</span>
                <span className="yiji-item ji" style={{ fontSize: 12 }}>忌：{(t.ji || []).slice(0, 3).join(' ')}</span>
              </div>
            </div>
          ))}
        </div>
        <p className="muted" style={{ marginTop: 10, fontSize: 12 }}>
          彭祖百忌：{alm.pengZu.join('；')}
        </p>
      </div>
    </div>
  )
}

function LuckBox({ title, value, note }) {
  return (
    <div className="trigram-box center">
      <div style={{ fontSize: 20, fontWeight: 900, color: 'var(--gold)' }}>{value}</div>
      <div className="trigram-label">
        {title} · {note}
      </div>
    </div>
  )
}
