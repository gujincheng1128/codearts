import React from 'react'
import { minggeOf, topGods, WUXING_COLORS, WUXING_ICON } from '../data/fortune/mingge'

export default function MingGe({ charts, profile }) {
  const bazi = charts.bazi
  if (!bazi) return <p className="muted">排盘中……</p>

  const m = minggeOf(bazi.wuxingPct)
  const tags = topGods(bazi.tenGods, 3)
  const dayPillar = bazi.pillars.find((p) => p.pos === '日')
  const ziweiSoul = charts.ziwei?.soul
  const zodiac = charts.ziwei?.zodiac
  const pct = bazi.wuxingPct || {}

  return (
    <div>
      <h2 style={{ letterSpacing: 2, marginTop: 0 }}>🧬 趣味命格研究所</h2>

      <div className="card">
        <h3 className="card-title">🧾 盘面速览</h3>
        <div className="row" style={{ gap: 8 }}>
          {bazi.pillars.map((p) => (
            <div key={p.pos} className="trigram-box" style={{ flex: 1, minWidth: 90 }}>
              <div style={{ fontSize: 26, fontWeight: 900, letterSpacing: 4, color: 'var(--gold)' }}>
                {p.gan} {p.zhi}
              </div>
              <div className="trigram-label">{p.pos}柱 · {p.naYin}</div>
            </div>
          ))}
        </div>
        <div className="row section-gap" style={{ gap: 6 }}>
          <span className="pill gold">日主 {dayPillar?.gan}</span>
          {zodiac && <span className="pill">属{zodiac}</span>}
          {ziweiSoul && <span className="pill">紫微命主 {ziweiSoul}</span>}
          <span className="pill">五行局 {charts.ziwei?.fiveElementsClass || '—'}</span>
          <span className="pill">{profile.gender}命</span>
        </div>
      </div>

      {m && (
        <div className="card">
          <h3 className="card-title">🏷️ 你的趣味命格</h3>
          <div className="mingge-badge">
            <div style={{ fontSize: 46 }}>{m.icon}</div>
            <div className="mingge-title">{m.title}</div>
            <p style={{ maxWidth: 560, margin: '10px auto 0', lineHeight: 1.9 }}>{m.desc}</p>
          </div>
          <div className="grid-2 section-gap">
            <div>
              <strong style={{ color: 'var(--good)' }}>✨ 天赋点</strong>
              <p className="muted" style={{ lineHeight: 1.8 }}>{m.talent}</p>
            </div>
            <div>
              <strong style={{ color: 'var(--warn)' }}>🔥 温柔吐槽</strong>
              <p className="muted" style={{ lineHeight: 1.8 }}>{m.roast}</p>
            </div>
          </div>
          <div className="row">
            <span className="muted">今日宜玩：</span>
            {m.play.map((x) => (
              <span className="pill gold" key={x}>{x}</span>
            ))}
          </div>
        </div>
      )}

      <div className="card">
        <h3 className="card-title">⚖️ 五行能量条</h3>
        <div className="wuxing-bar">
          {Object.entries(pct).map(([k, v]) => (
            <div key={k} className="wuxing-seg" style={{ width: `${v}%`, background: WUXING_COLORS[k][0] }} title={`${k} ${v}%`}>
              {v >= 10 ? `${k}${Math.round(v)}%` : ''}
            </div>
          ))}
        </div>
        <div className="wuxing-legend">
          {Object.entries(pct).map(([k, v]) => (
            <span key={k}>
              {WUXING_ICON[k]} {k} {v}% &nbsp;
            </span>
          ))}
        </div>
      </div>

      {tags.length > 0 && (
        <div className="card">
          <h3 className="card-title">🎭 十神性格标签</h3>
          <div className="tag-cloud">
            {tags.map((t) => (
              <div key={t.god} className="tag" title={t.desc}>
                {t.tag}
              </div>
            ))}
          </div>
          <p className="muted" style={{ marginTop: 10, lineHeight: 1.8 }}>
            {tags.map((t) => (
              <span key={t.god}>
                「{t.tag}」：{t.desc}
                <br />
              </span>
            ))}
          </p>
          <p className="muted" style={{ fontSize: 12 }}>
            想看你的紫微星人格卡牌？去「🃏 紫微星卡」页翻牌！
          </p>
        </div>
      )}
    </div>
  )
}
