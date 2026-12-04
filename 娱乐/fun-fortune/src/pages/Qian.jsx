import React, { useState } from 'react'
import { hashStr, mulberry32, seedInt } from '../lib/random'
import { QIANS, QIAN_LEVELS, QIAN_TOTAL, qianOf } from '../data/fortune/qianwen'

export default function Qian({ profileId }) {
  const [shaking, setShaking] = useState(false)
  const [result, setResult] = useState(null)
  const [clicks, setClicks] = useState(0)

  const shake = () => {
    if (shaking) return
    setShaking(true)
    setResult(null)
    setClicks((c) => c + 1)
    setTimeout(() => {
      const n = clicks
      const rng = mulberry32(hashStr(`${profileId}|qian|${n}|${Math.floor(Date.now() / 500)}`))
      // 权重：上上 15% 上吉 25% 中吉 22% 中平 22% 下签 16%
      const roll = rng()
      const levelKeys = roll < 0.15 ? ['上上'] : roll < 0.4 ? ['上吉'] : roll < 0.62 ? ['中吉'] : roll < 0.84 ? ['中平'] : ['下签']
      const pool = QIANS.filter((q) => levelKeys.includes(q.level))
      const pick = pool.length ? pool[seedInt(rng, 0, pool.length - 1)] : qianOf(seedInt(rng, 1, QIAN_TOTAL))
      setShaking(false)
      setResult(pick)
    }, 1600)
  }

  const levelMeta = result ? QIAN_LEVELS.find((l) => l.key === result.level) : null

  return (
    <div>
      <h2 style={{ letterSpacing: 2, marginTop: 0 }}>🎋 灵签一枚 · 心诚则灵</h2>
      <p className="muted">默念心中的问题（今晚吃什么也算），然后摇晃签筒。</p>

      <div className="card center" style={{ paddingTop: 30, paddingBottom: 30 }}>
        {!result && (
          <>
            <div className={`qian-stick ${shaking ? 'shaking' : ''}`} onClick={shake}>
              <div className="qian-papers">
                {Array.from({ length: 7 }).map((_, i) => (
                  <div key={i} className="qian-paper" style={{ transform: `rotate(${(i - 3) * 3}deg)` }} />
                ))}
              </div>
            </div>
            <button className="btn gold" onClick={shake} disabled={shaking}>
              {shaking ? '签筒摇动中……哗啦哗啦……' : '🙏 诚心摇签'}
            </button>
          </>
        )}

        {result && levelMeta && (
          <div className="qian-result">
            <div style={{ fontSize: 42 }}>{levelMeta.face}</div>
            <div style={{ fontSize: 24, fontWeight: 900, color: levelMeta.color, letterSpacing: 4, margin: '8px 0' }}>
              第 {result.no} 签 · {levelMeta.label}
            </div>
            <div className="qian-poem">
              {result.poem.map((line, i) => (
                <div key={i}>{line}</div>
              ))}
            </div>
            <div className="pill gold" style={{ fontSize: 14 }}>
              解曰：{result.jie}
            </div>
            <p style={{ maxWidth: 560, margin: '14px auto 0', lineHeight: 1.9 }}>{result.bai}</p>
            <div className="row" style={{ justifyContent: 'center', marginTop: 20 }}>
              <button className="btn ghost" onClick={() => setResult(null)}>
                收起签文
              </button>
              <button className="btn gold" onClick={shake}>
                🔁 再摇一签
              </button>
            </div>
            <p className="muted" style={{ marginTop: 16, fontSize: 12 }}>
              今日已摇 {clicks} 签 · 上上签概率 15%，脸黑不是你的错
            </p>
          </div>
        )}
      </div>
    </div>
  )
}
