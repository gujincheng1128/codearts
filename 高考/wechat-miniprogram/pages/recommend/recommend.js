const CONSTANTS = require('../../utils/constants')
const { showToast, formatRankShort, formatPercent, getGradientColor, exportToClipboard, formatVolunteersForExport } = require('../../utils/util')

const GRADIENT_META = {
  rush: { label: '冲一冲', color: '#ff6b6b' },
  stable: { label: '稳一稳', color: '#ffa726' },
  safe: { label: '保一保', color: '#66bb6a' },
  cushion: { label: '垫一垫', color: '#42a5f5' }
}

Page({
  data: {
    result: null,
    riskLabel: '',
    riskColor: '',
    generateTime: '',
    stats: { rush: 0, stable: 0, safe: 0, cushion: 0 },
    gradientGroups: [],
    showConfirmDialog: false,
    isPrecision: false,
    showTopBtn: false
  },

  onLoad() {
    const result = getApp().globalData.recommendResult
    if (!result) {
      wx.showToast({ title: '暂无推荐数据，请先输入分数', icon: 'none', duration: 1500, complete: () => wx.navigateBack() })
      return
    }

    const riskPreference = result.riskPreference || 'steady'
    const riskMeta = CONSTANTS.RISK_PREFERENCES.find(r => r.key === riskPreference)
    const riskColors = { conservative: '#66bb6a', steady: '#ffa726', aggressive: '#ff6b6b' }
    const volunteers = result.volunteers || []

    const isPrecision = volunteers.some(v => v.precision)

    this.setData({
      result,
      riskLabel: riskMeta ? riskMeta.label : '稳妥型',
      riskColor: riskColors[riskPreference] || '#ffa726',
      generateTime: this._formatTime(result.generatedAt),
      stats: this._calcStats(volunteers),
      gradientGroups: this._buildGradientGroups(volunteers),
      isPrecision
    })

    wx.pageScrollTo({ scrollTop: 0, duration: 0 })
  },

  _calcStats(volunteers) {
    return {
      rush: volunteers.filter(v => v.gradient === 'rush').length,
      stable: volunteers.filter(v => v.gradient === 'stable').length,
      safe: volunteers.filter(v => v.gradient === 'safe').length,
      cushion: volunteers.filter(v => v.gradient === 'cushion').length
    }
  },

  _buildGradientGroups(volunteers) {
    const groups = []
    const order = ['rush', 'stable', 'safe', 'cushion']
    for (const key of order) {
      const list = volunteers.filter(v => v.gradient === key)
      if (list.length > 0) {
        groups.push({
          key,
          ...GRADIENT_META[key],
          list
        })
      }
    }
    return groups
  },

  _formatTime(isoString) {
    if (!isoString) return ''
    try {
      const d = new Date(isoString)
      if (isNaN(d.getTime())) return ''
      const h = d.getHours()
      const m = String(d.getMinutes()).padStart(2, '0')
      return (d.getMonth() + 1) + '/' + d.getDate() + ' ' + h + ':' + m
    } catch (e) {
      return ''
    }
  },

  formatRank(rank) {
    return formatRankShort(rank)
  },

  formatPercent(pct) {
    return formatPercent(pct)
  },

  onVolunteerTap(e) {
    const code = e.currentTarget.dataset.code
    if (!code) return
    const volunteers = this.data.result.volunteers || []
    const item = volunteers.find(v => v.universityCode === code)
    if (!item) return
    getApp().globalData.universityDetail = {
      universityCode: item.universityCode,
      universityName: item.universityName,
      subject: this.data.result.subject,
      groups: item.groups || [],
      avgRank: item.avgRank,
      rankPercent: item.rankPercent,
      gradient: item.gradient,
      precision: item.precision || null,
      level: item.level || '',
      tags: item.tags || [],
      majorCategory: item.majorCategory || '',
      city: item.city || ''
    }
    wx.navigateTo({ url: '/pages/detail/detail' })
  },

  onExport() {
    const text = formatVolunteersForExport(this.data.result)
    exportToClipboard(text, '方案已复制到剪贴板')
  },

  onBack() {
    wx.navigateBack()
  },

  onShareAppMessage() {
    const result = this.data.result
    if (!result) return { title: '高考志愿智能推荐' }
    return {
      title: '高考' + result.studentScore + '分智能推荐方案',
      path: '/pages/index/index'
    }
  },

  onPageScroll(e) {
    const threshold = 300
    this.setData({ showTopBtn: e.scrollTop > threshold })
  },

  onBackToTop() {
    wx.pageScrollTo({ scrollTop: 0, duration: 300 })
  }
})
