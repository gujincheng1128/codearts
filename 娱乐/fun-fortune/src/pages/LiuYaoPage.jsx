import React, { useState } from 'react'
import { almanacOf } from '../engines/almanac'
import { castCoins, buildLiuYao } from '../engines/liuyao'
import { liuyaoVerdict } from '../lib/fortune'
import { todayIso } from '../lib/random'

export default function LiuYaoPage() {
  const [question, setQuestion] = useState('')
  const [phase, setPhase] = useState('idle') // idle | tossing | done
  const [flipping, setFlipping] = useState([false, false, false])
  const [tossLog, setTossLog] = useState([]) // 已落的爻
  const [result, setResult] = useState(null)
  const [verdict, setVerdict] = useState(null)

  const toss = () => {
    if (phase === 'tossing') return
    const alm = almanacOf(new Date())
    const cast = castCoins()
    const liu = buildLiuYao({ values: cast.values, tosses: cast.tosses, dayGan: alm.dayGan, dayZhi: alm.dayZhi, question: question.trim() })

    setPhase('tossing')
    setResult(null)
    setVerdict(null)
    setTossLog([])

    // 逐爻掷：每爻铜钱翻转 0.75s，落定记录
    cast.tosses.forEach((coins, yi) => {
      setTimeout(() => {
        setFlipping([true, true, true])
        setTimeout(() => {
          setFlipping([false, false, false])
          setTossLog((log) => [...log, { coins, value: cast.values[yi] }])
          if (yi === 5) {
            setResult(liu)
            setVerdict(liuyaoVerdict(liu))
            setPhase('done')
          }
        }, 750)
      }, yi * 900)
    })
  }

  const coinFace = (c) => (c === 3 ? '字' : '背')

  return (
    <div>
      <h2 style={{ letterSpacing: 2, marginTop: 0 }}>🪙 铜钱掷卦 · 六爻问事</h2>
      <p className="muted">想问什么就写什么（可选）。三枚铜钱掷六次，从下往上记爻，得本卦与变卦。</p>

      <div className="card">
        <div className="mh-num-input">
          <input
            style={{ flex: 1, minWidth: 220 }}
            placeholder="心中所问，如：这次跳槽要不要去？"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
          <button className="btn" onClick={toss} disabled={phase === 'tossing'}>
            {phase === 'tossing' ? '铜钱旋转中……' : phase === 'done' ? '再掷一卦' : '🪙 开始掷卦'}
          </button>
        </div>

        <div className="coin-area">
          {[0, 1, 2].map((i) => (
            <div key={i} className={`coin ${flipping[i] ? 'flipping' : ''}`}>
              {flipping[i] ? '卦' : tossLog.length ? coinFace(tossLog[tossLog.length - 1]?.coins[i]) : '?'}
            </div>
          ))}
        </div>

        {tossLog.length > 0 && (
          <p className="muted center">
            已掷 {tossLog.length} / 6 爻 · 本轮：{tossLog[tossLog.length - 1]?.coins.map(coinFace).join(' ')}
          </p>
        )}
      </div>

      {result && (
        <div className="card qian-result">
          <h3 className="card-title">🧧 卦象</h3>
          <div className="center">
            <div className="hexagram-name">
              {result.ben.name}
              <span style={{ fontSize: 15, fontWeight: 400, color: 'var(--text-dim)', letterSpacing: 1 }}> 卦（{result.ben.upper.name}上{result.ben.lower.name}下）</span>
            </div>
            {result.bian && (
              <div className="muted" style={{ marginTop: 6 }}>
                动爻 {result.moving.map((i) => `第${i + 1}爻`).join('、')} → 变卦「{result.bian.name}」
              </div>
            )}
          </div>

          <div style={{ margin: '18px auto', maxWidth: 320 }}>
            {[...result.yao].reverse().map((y) => (
              <div className="yao-line" key={y.index}>
                <span style={{ width: 52, fontSize: 13, color: 'var(--text-dim)' }}>
                  {['初', '二', '三', '四', '五', '上'][y.index]}爻{y.isShi ? '·世' : y.isYing ? '·应' : ''}
                </span>
                <div className="yao-glyph">
                  {y.yang ? (
                    <>
                      <div className="yao-seg" style={y.moving ? { background: 'var(--pink)' } : null} />
                    </>
                  ) : (
                    <>
                      <div className="yao-seg split" style={y.moving ? { background: 'var(--pink)' } : null} />
                      <div className="yao-seg split" style={y.moving ? { background: 'var(--pink)' } : null} />
                    </>
                  )}
                </div>
                <span className="muted" style={{ width: 84, fontSize: 12, textAlign: 'right' }}>
                  {y.label}
                  {y.moving ? ' ✨动' : ''}
                </span>
              </div>
            ))}
          </div>

          {verdict && (
            <div>
              <div className="row" style={{ justifyContent: 'center' }}>
                <span className="pill gold" style={{ fontSize: 14 }}>{verdict.level} · {verdict.score} 分</span>
                <span className="pill">{verdict.label}</span>
              </div>
              <p style={{ lineHeight: 1.9, marginTop: 12 }}>{verdict.text}</p>
              {verdict.godNote && <p className="muted">{verdict.godNote}</p>}
              <p className="muted" style={{ fontSize: 12 }}>
                六爻为传统术数演算 + 娱乐化断语，重要决策请以现实信息为准。
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
