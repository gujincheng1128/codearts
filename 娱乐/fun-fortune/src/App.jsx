import React, { useMemo, useState } from 'react'
import { loadProfile, clearProfile, computeCharts } from './lib/profile'
import ProfileForm from './pages/ProfileForm.jsx'
import Daily from './pages/Daily.jsx'
import Qian from './pages/Qian.jsx'
import MingGe from './pages/MingGe.jsx'
import Cards from './pages/Cards.jsx'
import LiuYaoPage from './pages/LiuYaoPage.jsx'
import MeiHua from './pages/MeiHua.jsx'
import Almanac from './pages/Almanac.jsx'

const TABS = [
  { key: 'daily', label: '今日运势', icon: '🔮' },
  { key: 'qian', label: '求签', icon: '🎋' },
  { key: 'mingge', label: '趣味命格', icon: '🧬' },
  { key: 'cards', label: '紫微星卡', icon: '🃏' },
  { key: 'liuyao', label: '掷卦', icon: '🪙' },
  { key: 'meihua', label: '梅花占卜', icon: '🔢' },
  { key: 'almanac', label: '黄历宜忌', icon: '📜' },
]

export default function App() {
  const [profile, setProfile] = useState(() => loadProfile())
  const [tab, setTab] = useState('daily')

  const charts = useMemo(() => computeCharts(profile), [profile])
  const profileId = profile ? `${profile.name || '游客'}|${profile.date}|${profile.time}|${profile.gender}` : ''

  if (!profile) return <ProfileForm onDone={setProfile} />

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand" onClick={() => setTab('daily')}>
          <span className="brand-title">🔮 开心占卜馆</span>
          <span className="brand-sub">仅供娱乐 · 认真你就输了</span>
        </div>
        <button
          className="btn ghost"
          onClick={() => {
            if (confirm('重新建档将清除当前档案（仅本地保存），确定吗？')) {
              clearProfile()
              setProfile(null)
            }
          }}
        >
          {profile.name || '游客'} · 换人
        </button>
      </header>

      <main className="app-main">
        <nav className="tab-bar">
          {TABS.map((t) => (
            <button key={t.key} className={`tab-btn ${tab === t.key ? 'active' : ''}`} onClick={() => setTab(t.key)}>
              {t.icon} {t.label}
            </button>
          ))}
        </nav>

        {tab === 'daily' && <Daily profile={profile} charts={charts} profileId={profileId} />}
        {tab === 'qian' && <Qian profileId={profileId} />}
        {tab === 'mingge' && <MingGe charts={charts} profile={profile} />}
        {tab === 'cards' && <Cards charts={charts} />}
        {tab === 'liuyao' && <LiuYaoPage />}
        {tab === 'meihua' && <MeiHua />}
        {tab === 'almanac' && <Almanac charts={charts} />}
      </main>

      <footer className="disclaimer">
        🎗️ 本应用全部内容（运势、签文、命格、卦象解读）均为程序生成的娱乐文案，不构成任何现实建议。
        排盘数据基于传统历法（八字 / 紫微斗数 / 六爻 / 梅花易数 / 黄历）本地计算，无网络请求、不上传任何数据。开心就好！
      </footer>
    </div>
  )
}
