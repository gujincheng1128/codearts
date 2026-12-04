import React, { useState } from 'react'
import { castByNumbers, castByTime, buildMeihua } from '../engines/meihua'
import { meihuaVerdict } from '../lib/fortune'

export default function MeiHua() {
  const [question, setQuestion] = useState('')
  const [a, setA] = useState('')
  const [b, setB] = useState('')
  const [result, setResult] = useState(null)
  const [verdict, setVerdict] = useState(null)

  const cast = () => {
    let castResult
    if (a.trim() !== '' && b.trim() !== '') {
      castResult = castByNumbers(Number(a), Number(b))
    } else {
      castResult = castByTime(new Date())
    }
    const mh = buildMeihua(castResult, question.trim())
    setResult(mh)
    setVerdict(meihuaVerdict(mh))
  }

  const Tri = ({ tri, label, highlight }) => (
    <div className="trigram-box" style={highlight ? { borderColor: 'var(--gold)' } : null}>
      <div className="trigram-sym">{tri.sym}</div>
      <div style={{ fontSize: 17, fontWeight: 800, color: 'var(--text)' }}>
        {tri.name}卦 · {tri.wuxing}
      </div>
      <div className="trigram-label">{label}</div>
    </div>
  )

  return (
    <div>
      <h2 style={{ letterSpacing: 2, marginTop: 0 }}>🔢 梅花易数 · 报数起卦</h2>
      <p className="muted">
        心中默想所问之事，随口报两个数字（1–255 随意），或直接让时间起卦。上卦 / 下卦 / 动爻皆由数定，体用生克定吉顺。
      </p>

      <div className="card">
        <div className="mh-num-input">
          <input placeholder="心中所问（可选）" style={{ flex: 1, minWidth: 200 }} value={question} onChange={(e) => setQuestion(e.target.value)} />
          <input placeholder="数一" style={{ width: 100 }} value={a} onChange={(e) => setA(e.target.value)} />
          <input placeholder="数二" style={{ width: 100 }} value={b} onChange={(e) => setB(e.target.value)} />
          <button className="btn" onClick={cast}>起卦</button>
          <button className="btn ghost" onClick={() => { setA(''); setB(''); cast() }}>🎲 时间随机起卦</button>
        </div>
        <p className="muted" style={{ marginTop: 8, fontSize: 12 }}>不填数字则按起卦时刻的年月日时数起卦（传统梅花方法）。</p>
      </div>

      {result && verdict && (
        <div className="card qian-result">
          <h3 className="card-title">🌺 卦象结构</h3>
          <div className="trigram-display">
            <Tri tri={result.ti.trigram} label={`体卦（${result.ti.pos}）`} highlight />
            <Tri tri={result.yong.trigram} label={`用卦（${result.yong.pos}）`} />
            <Tri tri={result.hu.upper} label={`互卦上`} />
            <Tri tri={result.hu.lower} label={`互卦下`} />
            <Tri tri={result.bian.upper} label={`变卦上`} />
            <Tri tri={result.bian.lower} label={`变卦下`} />
          </div>
          <div className="center" style={{ marginTop: 8 }}>
            <div className="hexagram-name">{result.ben.name} 卦</div>
            <div className="muted" style={{ marginTop: 6 }}>
              {result.cast.text} · 动在第 {result.movingLine} 爻 · 体用「{verdict.tiYongLabel}」（{verdict.tiWuxing} / {verdict.yongWuxing}）
            </div>
            <div className="muted">{result.cast.formula && `${result.cast.formula.upper}；${result.cast.formula.lower}；${result.cast.formula.moving}`}</div>
          </div>

          <div className="row" style={{ justifyContent: 'center', marginTop: 16 }}>
            <span className="pill gold" style={{ fontSize: 14 }}>{verdict.level} · {verdict.score} 分</span>
          </div>
          <p style={{ lineHeight: 1.9, marginTop: 12, maxWidth: 640, margin: '12px auto 0' }}>{verdict.text}</p>
          <p className="muted" style={{ fontSize: 12, textAlign: 'center' }}>
            梅花易数演算 + 娱乐化断语。数字越小越"心诚"是玄学，报自己生日也是可以的。
          </p>
        </div>
      )}
    </div>
  )
}
