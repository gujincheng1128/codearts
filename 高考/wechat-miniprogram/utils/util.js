function showToast(title, icon, duration) {
  wx.showToast({ title, icon: icon || 'none', duration: duration || 2000 })
}

function showLoading(title) {
  wx.showLoading({ title: title || '加载中...', mask: true })
}

function hideLoading() {
  wx.hideLoading()
}

function calculateTrend(yearScores, threshold) {
  const t = threshold || 10
  const years = Object.keys(yearScores).sort()
  if (years.length < 2) return '稳定'
  let totalDiff = 0
  for (let i = 1; i < years.length; i++) {
    totalDiff += yearScores[years[i]] - yearScores[years[i - 1]]
  }
  const avgDiff = totalDiff / (years.length - 1)
  if (Math.abs(avgDiff) <= t) return '稳定'
  return avgDiff > 0 ? '上升' : '下降'
}

function calculateSuggestion(studentScore, avgScore) {
  const diff = avgScore - studentScore
  if (diff > 20) return { label: '冲', color: '#ff6b6b' }
  if (diff >= -10) return { label: '稳', color: '#ffa726' }
  if (diff >= -30) return { label: '保', color: '#66bb6a' }
  return { label: '垫', color: '#42a5f5' }
}

function getGradientColor(gradient) {
  const map = {
    rush: { bg: '#fff0f0', text: '#ff6b6b', border: '#ff6b6b', label: '冲一冲' },
    stable: { bg: '#fff8e1', text: '#ffa726', border: '#ffa726', label: '稳一稳' },
    safe: { bg: '#e8f5e9', text: '#66bb6a', border: '#66bb6a', label: '保一保' },
    cushion: { bg: '#e3f2fd', text: '#42a5f5', border: '#42a5f5', label: '垫一垫' }
  }
  return map[gradient] || map.stable
}

function formatRankShort(rank) {
  if (!rank || rank <= 0) return '暂无数据'
  if (rank >= 10000) return (rank / 10000).toFixed(1) + '万'
  return String(rank)
}

function formatPercent(pct) {
  if (pct === 0) return '持平'
  const val = (pct * 100).toFixed(1)
  return pct > 0 ? '+' + val + '%' : val + '%'
}

function isValidScore(score) {
  const num = parseInt(score, 10)
  return !isNaN(num) && num > 0 && num <= 750
}

function throttle(fn, delay) {
  let timer = null
  return function () {
    const ctx = this, args = arguments
    if (timer) return
    timer = setTimeout(function () {
      fn.apply(ctx, args)
      timer = null
    }, delay)
  }
}

function exportToClipboard(text, title) {
  wx.setClipboardData({
    data: text,
    success: function () {
      showToast(title || '已复制到剪贴板', 'success')
    },
    fail: function () {
      showToast('复制失败，请手动复制')
    }
  })
}

function formatVolunteersForExport(result) {
  if (!result || !result.volunteers) return ''
  const lines = []
  lines.push('═══════════════════════════════════════')
  lines.push('  高考志愿智能推荐方案')
  lines.push('═══════════════════════════════════════')
  lines.push('')
  lines.push('  分数：' + result.studentScore + '分')
  lines.push('  位次：' + formatRankShort(result.studentRank))
  lines.push('  科类：' + result.subject)
  lines.push('  风险偏好：' + (result.riskPreference || 'steady'))
  lines.push('  生成时间：' + (result.generatedAt ? result.generatedAt.slice(0, 19).replace('T', ' ') : ''))
  lines.push('')
  lines.push('───────────────────────────────────────')
  lines.push('  志愿列表')
  lines.push('───────────────────────────────────────')
  lines.push('')

  const gradientNames = { rush: '冲一冲', stable: '稳一稳', safe: '保一保', cushion: '垫一垫' }
  let currentGradient = ''
  for (const v of result.volunteers) {
    if (v.gradient !== currentGradient) {
      currentGradient = v.gradient
      lines.push('  【' + (gradientNames[currentGradient] || currentGradient) + '】')
    }
    const idx = String(v.volunteerIndex || '').padStart(2, ' ')
    lines.push('  ' + idx + '. ' + v.universityName + ' (位次' + formatRankShort(v.avgRank) + ')')
    if (v.majorGroup) lines.push('     专业组：' + v.majorGroup)
  }

  lines.push('')
  lines.push('  共' + result.volunteers.length + '个志愿')
  lines.push('')
  lines.push('  由「高考志愿智能推荐」小程序生成')
  return lines.join('\n')
}

function getDeviceInfo() {
  try {
    const info = wx.getSystemInfoSync()
    return {
      brand: info.brand || '',
      model: info.model || '',
      system: info.system || '',
      platform: info.platform || '',
      safeArea: info.safeArea || null,
      statusBarHeight: info.statusBarHeight || 0,
      isIOS: info.platform === 'ios',
      isAndroid: info.platform === 'android',
      isDevTools: info.platform === 'devtools'
    }
  } catch (e) {
    return { brand: '', model: '', system: '', platform: '', isDevTools: true }
  }
}

function debounce(fn, delay) {
  let timer = null
  return function () {
    const ctx = this, args = arguments
    if (timer) clearTimeout(timer)
    timer = setTimeout(function () {
      fn.apply(ctx, args)
      timer = null
    }, delay)
  }
}

module.exports = {
  showToast,
  showLoading,
  hideLoading,
  calculateTrend,
  calculateSuggestion,
  getGradientColor,
  formatRankShort,
  formatPercent,
  isValidScore,
  throttle,
  debounce,
  exportToClipboard,
  formatVolunteersForExport,
  getDeviceInfo
}
