import React, { useState } from 'react'
import { cardsFor } from '../data/fortune/cards'

export default function Cards({ charts }) {
  const cards = cardsFor(charts.ziwei)
  const [open, setOpen] = useState({})

  if (!charts.ziwei) return <p className="muted">排盘中……</p>

  return (
    <div>
      <h2 style={{ letterSpacing: 2, marginTop: 0 }}>🃏 紫微星卡 · 翻牌看人格</h2>
      <p className="muted">
        命宫主星（{charts.ziwei.soulPalace?.name || '命宫'}
        {charts.ziwei.borrowedFrom ? `，主星借自对宫${charts.ziwei.borrowedFrom}` : ''}）对应的娱乐人格卡牌。点击卡牌翻开。
      </p>

      {cards.length === 0 && (
        <div className="card center">
          <p style={{ fontSize: 16 }}>🫥 你的命宫是空宫，没有主星卡牌。</p>
          <p className="muted">空宫说明你的人生不被单一剧本定义——自由度拉满，想怎么活就怎么活！</p>
        </div>
      )}

      <div className="grid-3 section-gap">
        {cards.map((c) => (
          <div
            key={c.key}
            className={`star-card ${open[c.key] ? 'open' : ''}`}
            onClick={() => setOpen((o) => ({ ...o, [c.key]: !o[c.key] }))}
          >
            <div className="star-card-inner">
              <div className="star-card-face star-card-back">
                <div>🌟</div>
                <div style={{ fontSize: 15, marginTop: 10, letterSpacing: 2 }}>{c.name}</div>
                <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>
                  点我翻牌
                </div>
              </div>
              <div className="star-card-face star-card-front">
                <div className="star-card-icon">{c.icon}</div>
                <div className="star-card-name">{c.name}星</div>
                <div className="star-card-title">{c.title}</div>
                <div className="star-card-desc">{c.desc}</div>
                <div className="star-card-desc" style={{ color: 'var(--gold-soft)' }}>⚔️ 技能：{c.skill}</div>
                <div className="star-card-desc" style={{ color: 'var(--warn)' }}>⚠️ 弱点：{c.weak}</div>
                <div className="star-card-desc">🤝 最佳拍档：{c.partner}</div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {cards.length > 0 && (
        <p className="muted" style={{ marginTop: 14 }}>
          十四主星对照为娱乐化演绎，与传统紫微命理的严肃解读无关。双主星者可自由切换人格形态 😎
        </p>
      )}
    </div>
  )
}
