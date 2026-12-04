import { buildBazi } from '../engines/bazi'
import { buildZiwei } from '../engines/ziwei'

const KEY = 'fun-fortune-profile'

export function loadProfile() {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return null
    const p = JSON.parse(raw)
    if (!p || !p.date) return null
    return p
  } catch {
    return null
  }
}

export function saveProfile(p) {
  localStorage.setItem(KEY, JSON.stringify(p))
}

export function clearProfile() {
  localStorage.removeItem(KEY)
}

/** 一次性算好盘面，供所有页面共用 */
export function computeCharts(profile) {
  if (!profile) return {}
  const input = {
    date: profile.date,
    time: profile.time || '12:00',
    gender: profile.gender || '男',
    timeUnknown: !!profile.timeUnknown,
  }
  return {
    bazi: buildBazi(input),
    ziwei: buildZiwei(input),
  }
}
