const recommendService = require('../../services/recommend')
const CONSTANTS = require('../../utils/constants')
const { showToast, showLoading, hideLoading } = require('../../utils/util')

Page({
  data: {
    score: '',
    subject: '物理类',
    rank: '',
    riskPreference: 'steady',
    province: '黑龙江省',
    riskPreferences: CONSTANTS.RISK_PREFERENCES,

    canSubmit: false,
    submitting: false,
    years: CONSTANTS.YEARS,
    selectedYear: CONSTANTS.SCORE.DEFAULT_YEAR,

    majorCategories: CONSTANTS.MAJOR_CATEGORIES,
    selectedMajorCategory: '',
    cities: CONSTANTS.CITIES,
    selectedCity: '',
    precisionMode: false,
    showFilters: false
  },

  _rankTimer: null,

  onLoad() {
    this._loadCache()
  },

  _loadCache() {
    try {
      const cache = wx.getStorageSync(CONSTANTS.CACHE_KEY.RECOMMEND_INPUT) || {}
      const data = {}
      if (cache.score) data.score = cache.score
      if (cache.subject) data.subject = cache.subject
      if (cache.riskPreference) data.riskPreference = cache.riskPreference
      if (cache.selectedYear) data.selectedYear = cache.selectedYear
      if (cache.selectedMajorCategory !== undefined) data.selectedMajorCategory = cache.selectedMajorCategory
      if (cache.selectedCity !== undefined) data.selectedCity = cache.selectedCity
      this.setData(data, () => {
        this._updateSubmitState()
        this._scheduleRankQuery()
      })
    } catch (e) {
      console.warn('[Index] Cache load failed:', e)
      this._updateSubmitState()
    }
  },

  _updateSubmitState() {
    const score = parseInt(this.data.score, 10)
    this.setData({
      canSubmit: !this.data.submitting && score > 0 && score <= CONSTANTS.SCORE.MAX
    })
  },

  _scheduleRankQuery() {
    const timer = this._rankTimer
    if (timer) clearTimeout(timer)
    const score = parseInt(this.data.score, 10)
    if (!score || score < CONSTANTS.SCORE.MIN || score > CONSTANTS.SCORE.MAX) return
    const subject = this.data.subject
    const year = this.data.selectedYear
    this._rankTimer = setTimeout(() => {
      this._queryRank(score, subject, year)
    }, CONSTANTS.RANK_QUERY_DEBOUNCE)
  },

  async _queryRank(score, subject, year) {
    try {
      const rank = await recommendService.getRankByScore(score, subject, year)
      if (rank && rank > 0) {
        this.setData({ rank: String(rank) })
      }
    } catch (e) {
      console.warn('[Index] Rank query failed:', e)
    }
  },

  onScoreInput(e) {
    const raw = e.detail.value
    let val = raw.replace(/[^\d]/g, '')
    if (val) {
      const num = parseInt(val, 10)
      if (num > CONSTANTS.SCORE.MAX) val = String(CONSTANTS.SCORE.MAX)
    }
    this.setData({ score: val }, () => {
      this._updateSubmitState()
      this._scheduleRankQuery()
    })
  },

  onRankInput(e) {
    const raw = e.detail.value
    let val = raw.replace(/[^\d]/g, '')
    this.setData({ rank: val })
  },

  onSubjectTap(e) {
    const subject = e.currentTarget.dataset.subject
    this.setData({ subject }, () => {
      this._scheduleRankQuery()
    })
  },

  onRiskTap(e) {
    this.setData({ riskPreference: e.currentTarget.dataset.key })
  },

  onYearChange(e) {
    const idx = e.detail.value
    const year = this.data.years[idx]
    this.setData({ selectedYear: year }, () => {
      this._scheduleRankQuery()
    })
  },

  onMajorCategoryChange(e) {
    const idx = e.detail.value
    const item = this.data.majorCategories[idx]
    this.setData({ selectedMajorCategory: item ? item.key : '' })
  },

  onCityChange(e) {
    const idx = e.detail.value
    const item = this.data.cities[idx]
    this.setData({ selectedCity: item ? item.key : '' })
  },

  onPrecisionToggle() {
    this.setData({ precisionMode: !this.data.precisionMode })
  },

  toggleFilters() {
    this.setData({ showFilters: !this.data.showFilters })
  },

  onSubmit() {
    if (this.data.submitting) return

    const score = parseInt(this.data.score, 10)
    if (!score || score < CONSTANTS.SCORE.MIN || score > CONSTANTS.SCORE.MAX) {
      showToast('请输入有效分数（0-750分）')
      return
    }

    this.setData({ submitting: true }, () => this._updateSubmitState())
    showLoading(this.data.precisionMode ? '正在精准分析...' : '正在智能分析...')

    const filters = {}
    if (this.data.selectedMajorCategory) filters.majorCategory = this.data.selectedMajorCategory
    if (this.data.selectedCity) filters.city = this.data.selectedCity

    const rank = this.data.rank ? parseInt(this.data.rank, 10) : 0
    const svc = this.data.precisionMode ? recommendService.generatePrecisionAnalysis : recommendService.generateRecommendations

    svc.call(recommendService, score, rank, this.data.subject, this.data.province, this.data.riskPreference, this.data.selectedYear, filters).then(result => {
      wx.setStorageSync(CONSTANTS.CACHE_KEY.RECOMMEND_INPUT, {
        score: this.data.score,
        subject: this.data.subject,
        riskPreference: this.data.riskPreference,
        selectedYear: this.data.selectedYear,
        selectedMajorCategory: this.data.selectedMajorCategory,
        selectedCity: this.data.selectedCity
      })
      getApp().globalData.recommendResult = result
      wx.navigateTo({ url: '/pages/recommend/recommend' })
    }).catch(e => {
      console.error('[Index] Recommend failed:', e)
      showToast('推荐失败：' + (e.message || '请稍后重试'))
    }).finally(() => {
      this.setData({ submitting: false }, () => this._updateSubmitState())
      hideLoading()
    })
  },

  onUnload() {
    if (this._rankTimer) clearTimeout(this._rankTimer)
  }
})
