const { showToast, getGradientColor, calculateTrend, calculateSuggestion, formatRankShort, formatPercent } = require('../../utils/util')

Page({
  data: {
    detail: {},
    initials: '',
    gradientColor: { label: '稳一稳', text: '#ffa726', bg: '#fff8e1' },
    probability: 50,
    detailGroups: [],
    trend: '稳定',
    avgDiff: 0,
    suggestion: { label: '稳', color: '#ffa726' },
    hasTags: false,
    hasPrecision: false
  },

  onLoad() {
    const detail = getApp().globalData.universityDetail
    if (!detail || !detail.universityName) {
      wx.showToast({ title: '暂无院校数据', icon: 'none', duration: 1500, complete: () => wx.navigateBack() })
      return
    }

    const groups = detail.groups || []
    const rankPercent = detail.rankPercent || 0
    const precision = detail.precision || null
    const tags = detail.tags || []

    this.setData({
      detail,
      initials: detail.universityName.charAt(0) || '?',
      gradientColor: getGradientColor(detail.gradient),
      probability: precision
        ? precision.probability
        : this._calcProbability(rankPercent),
      detailGroups: this._buildChartData(groups),
      hasTags: tags.length > 0,
      hasPrecision: precision !== null,
      ...this._calcTrendAnalysis(groups)
    })
  },

  _calcProbability(rankPercent) {
    if (rankPercent >= 0.10) return Math.round((1 - rankPercent) * 40 + 20)
    if (rankPercent >= -0.10) return Math.round((rankPercent + 0.30) * 100)
    if (rankPercent >= -0.20) return Math.round((rankPercent + 0.35) * 100)
    return 90
  },

  _buildChartData(groups) {
    if (!Array.isArray(groups) || groups.length === 0) return []
    const scores = groups.map(g => g.score || 0)
    const maxScore = Math.max.apply(null, scores.concat([750]))
    const minScore = Math.min.apply(null, scores.concat([0]))
    const range = maxScore - minScore || 1

    const barColors = ['#1a73e8', '#ffa726', '#66bb6a', '#ff6b6b']
    return groups.map((g, i) => ({
      name: g.name || '专业组' + (i + 1),
      score: g.score || 0,
      percent: ((g.score - minScore) / range) * 80 + 10,
      color: barColors[i % barColors.length]
    }))
  },

  _calcTrendAnalysis(groups) {
    if (!Array.isArray(groups) || groups.length < 2) {
      return { trend: '稳定', avgDiff: 0, suggestion: { label: '稳', color: '#ffa726' } }
    }

    const scores = groups.map(g => g.score || 0)
    const yearScores = {}
    groups.forEach((g, i) => { yearScores[2024 - i] = g.score || 0 })

    const trend = calculateTrend(yearScores)
    let totalDiff = 0
    for (let i = 1; i < scores.length; i++) {
      totalDiff += scores[i] - scores[i - 1]
    }
    const avgDiff = scores.length > 1
      ? Math.round(totalDiff / (scores.length - 1))
      : 0

    const avgScore = scores.reduce(function(a, b) { return a + b }, 0) / scores.length
    const suggestion = calculateSuggestion(avgScore, avgScore)

    return { trend, avgDiff, suggestion }
  },

  formatRank(rank) {
    return formatRankShort(rank)
  },

  formatPercent(pct) {
    return formatPercent(pct)
  }
})
