const { portrait } = require('../../utils/api.js')
const { COLOR } = require('../../utils/config.js')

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

  async onCalculate() {
    const { selectedProvince, score, selectedCategory, rank } = this.data
    if (!score) {
      wx.showToast({ title: '请输入分数', icon: 'none' })
      return
    }
    this.setData({ loading: true, result: null })
    try {
      const res = await portrait({
        province: selectedProvince,
        score: parseInt(score, 10),
        category: selectedCategory,
        rank: rank ? parseInt(rank, 10) : null,
      })
      this.setData({ result: res })
    } catch (err) {
      wx.showToast({ title: '请求失败：' + err.message, icon: 'none' })
    } finally {
      this.setData({ loading: false })
    }
  },
})
