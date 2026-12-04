import React, { useMemo, useState } from 'react'
import { almanacOf } from '../engines/almanac'
import { dailyFortune } from '../lib/fortune'
import { todayIso } from '../lib/random'

export default function Daily({ profile, charts, profileId }) {
  const [offset, setOffset] = useState(0) // 0 今天，1 明天……
  const date = useMemo(() => new Date(Date.now() + offset * 86400000), [offset])
  const iso = todayIso(date)
  const alm = useMemo(() => almanacOf(date), [date])
  const f = useMemo(() => dailyFortune(charts.bazi, alm, profileId), [charts.bazi, alm, profileId])

  if (!f) return <p className="muted">排盘中……</p>

  return (
    <div>
      <div className="row spread" style={{ marginBottom: 14 }}>
        <h2 style={{ margin: 0, letterSpacing: 2 }}>
          🔮 {iso} 运势 {offset > 0 && <span className="muted">（偷看未来）</span>}
        </h2>
        <div className="row">
          <button className="btn ghost" onClick={() => setOffset((o) => Math.max(0, o - 1))} disabled={offset === 0}>
            ← 回到今天
          </button>
          <button className="btn ghost" onClick={() => setOffset((o) => Math.min(6, o + 1))}>
            偷看明天 →
          </button>
        </div>
      </div>

      <div className="fortune-banner">
        <div className="luck-face">{f.face}</div>
        <div className="big-num">{f.total}</div>
        <div style={{ fontSize: 15, color: 'var(--gold-soft)', fontWeight: 800, marginTop: 6, letterSpacing: 3 }}>
          {f.level} · {profile.name || '游客'} 的{f.level === '蓄力' ? '发育' : '幸运'}日
        </div>
        <p style={{ margin: '10px auto 0', maxWidth: 520, lineHeight: 1.8 }}>{f.headline}</p>
      </div>

      <div className="grid-2 section-gap">
        <div className="card">
          <h3 className="card-title">📊 运势雷达</h3>
          {f.dims.map((d) => (
            <div className="score-row" key={d.key}>
              <span className="score-label">{d.label}</span>
              <div className="score-bar">
                <div
                  className="score-fill"
                  style={{ width: `${d.value}%`, background: `linear-gradient(90deg, ${d.color}88, ${d.color})` }}
                />
              </div>
              <span className="score-num" style={{ color: d.color }}>
                {d.value}
              </span>
            </div>
          ))}
          <p className="muted" style={{ marginTop: 10, lineHeight: 1.8 }}>
            {f.notes.map((n, i) => (
              <span key={i}>
                · {n}
                <br />
              </span>
            ))}
          </p>
        </div>

        <div className="card">
          <h3 className="card-title">🍀 今日锦囊</h3>
          <div className="grid-3">
            <MiniStat label="幸运色" value={f.lucky.color} color={f.lucky.colorHex} />
            <MiniStat label="幸运数字" value={String(f.lucky.number)} color="var(--gold)" />
            <MiniStat label="幸运方位" value={f.lucky.direction} color="var(--cyan)" />
          </div>
          <p style={{ marginTop: 14, lineHeight: 1.8 }}>
            💡 {f.advice}
            <br />
            <span className="muted">随身锦鲤物：{f.lucky.item}</span>
          </p>
          <div className="pill gold">{f.ziXing}</div>
          <div className="pill">{f.chongDesc}</div>
          <div className="pill">农历 {f.lunarText}</div>
        </div>
      </div>
    </div>
  )
}

function MiniStat({ label, value, color }) {
  return (
    <div className="trigram-box">
      <div style={{ fontSize: 22, fontWeight: 900, color }}>{value}</div>
      <div className="trigram-label">{label}</div>
    </div>
  )
}
