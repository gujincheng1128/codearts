import React, { useState } from 'react'
import { saveProfile } from '../lib/profile'

export default function ProfileForm({ onDone }) {
  const [form, setForm] = useState({ name: '', date: '1998-08-08', time: '10:00', gender: '男', timeUnknown: false })
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const submit = () => {
    if (!/^\d{4}-\d{1,2}-\d{1,2}$/.test(form.date)) {
      alert('请填写正确的出生日期，例如 1998-08-08')
      return
    }
    const p = { ...form, name: form.name.trim() || '神秘游客' }
    saveProfile(p)
    onDone(p)
  }

  return (
    <div className="app-main" style={{ maxWidth: 620, margin: '0 auto' }}>
      <div className="card" style={{ marginTop: 40 }}>
        <h1 className="center" style={{ fontSize: 30, letterSpacing: 6, color: 'var(--gold)', marginTop: 4 }}>
          🔮 开心占卜馆
        </h1>
        <p className="center muted" style={{ marginTop: 8, lineHeight: 1.8 }}>
          每日运势 · 求签 · 趣味命格 · 紫微星卡 · 掷卦 · 梅花占卜 · 黄历宜忌
          <br />
          一切解读均为娱乐文案，认真你就输了
        </p>
        <div className="form-grid" style={{ marginTop: 24 }}>
          <div className="field">
            <label>昵称（可选）</label>
            <input value={form.name} placeholder="怎么称呼你" onChange={(e) => set('name', e.target.value)} />
          </div>
          <div className="field">
            <label>出生日期</label>
            <input type="date" value={form.date} onChange={(e) => set('date', e.target.value)} />
          </div>
          <div className="field">
            <label>出生时间（24小时制）</label>
            <input type="time" value={form.time} disabled={form.timeUnknown} onChange={(e) => set('time', e.target.value)} />
          </div>
          <div className="field">
            <label>性别</label>
            <select value={form.gender} onChange={(e) => set('gender', e.target.value)}>
              <option value="男">男</option>
              <option value="女">女</option>
            </select>
          </div>
        </div>
        <label className="row" style={{ marginTop: 14, fontSize: 13, color: 'var(--text-dim)', cursor: 'pointer' }}>
          <input type="checkbox" checked={form.timeUnknown} onChange={(e) => set('timeUnknown', e.target.checked)} />
          时辰不确定（按午时占位，星卡与命格依然可玩）
        </label>
        <div className="center" style={{ marginTop: 22 }}>
          <button className="btn gold" style={{ fontSize: 17, padding: '13px 40px' }} onClick={submit}>
            🎫 取号进入占卜馆
          </button>
        </div>
        <p className="center muted" style={{ marginTop: 14, fontSize: 12 }}>
          数据仅保存在你的浏览器 localStorage，不联网上传
        </p>
      </div>
    </div>
  )
}
