const { plan } = require('../../utils/api.js')

Page({
  data: {
    provinces: ['黑龙江'],
    provinceIdx: 0,
    selectedProvince: '黑龙江',
    categories: ['物理', '历史'],
    categoryIdx: 0,
    selectedCategory: '物理',
    score: '',
    rank: '',
    include_private: false,
    loading: false,
    result: null,
  },

  onProvinceChange(e) {
    this.setData({
      provinceIdx: e.detail.value,
      selectedProvince: this.data.provinces[e.detail.value],
    })
  },
  onCategoryChange(e) {
    this.setData({
      categoryIdx: e.detail.value,
      selectedCategory: this.data.categories[e.detail.value],
    })
  },
  onScoreInput(e) { this.setData({ score: e.detail.value }) },
  onRankInput(e) { this.setData({ rank: e.detail.value }) },
  onPrivateChange(e) {
    this.setData({ include_private: e.detail.value.length > 0 })
  },

  modeLabel(m) {
    return m === 'score' ? '分数模式' : m === 'rank' ? '位次模式' : m
  },

  async onGenerate() {
    const { selectedProvince, score, selectedCategory, rank, include_private } = this.data
    if (!score) {
      wx.showToast({ title: '请输入分数', icon: 'none' })
      return
    }
    this.setData({ loading: true, result: null })
    try {
      const res = await plan({
        province: selectedProvince,
        score: parseInt(score, 10),
        category: selectedCategory,
        rank: rank ? parseInt(rank, 10) : null,
        include_private,
      })
      this.setData({ result: res })
    } catch (err) {
      wx.showToast({ title: '请求失败：' + err.message, icon: 'none' })
    } finally {
      this.setData({ loading: false })
    }
  },
})
