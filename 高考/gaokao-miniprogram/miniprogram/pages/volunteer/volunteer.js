// pages/volunteer/volunteer.js
const app = getApp()

Page({
  data: {
    volunteerList: [],
    totalCount: 0,
    remainingSlots: 40,
    riskLevel: '适中',
    rushPercent: 0,
    stablePercent: 0,
    safePercent: 0,
    riskTip: '您的志愿表配置合理，冲刺、稳妥、保底院校比例适中'
  },

  onLoad() {
    this.loadVolunteerList()
  },

  onShow() {
    this.loadVolunteerList()
  },

  // 加载志愿表
  loadVolunteerList() {
    const volunteerList = wx.getStorageSync('volunteerList') || []
    const totalCount = volunteerList.length
    const remainingSlots = 40 - totalCount

    // 计算比例
    const rushCount = volunteerList.filter(v => v.level === '冲刺').length
    const stableCount = volunteerList.filter(v => v.level === '稳妥').length
    const safeCount = volunteerList.filter(v => v.level === '保底').length

    const rushPercent = totalCount > 0 ? Math.round((rushCount / totalCount) * 100) : 0
    const stablePercent = totalCount > 0 ? Math.round((stableCount / totalCount) * 100) : 0
    const safePercent = totalCount > 0 ? Math.round((safeCount / totalCount) * 100) : 0

    // 评估风险等级
    let riskLevel = '适中'
    let riskTip = '您的志愿表配置合理，冲刺、稳妥、保底院校比例适中'

    if (rushPercent > 30) {
      riskLevel = '偏高'
      riskTip = '冲刺院校占比过高，建议增加保底院校以降低滑档风险'
    } else if (safePercent > 30) {
      riskLevel = '偏低'
      riskTip = '保底院校占比过高，可能浪费分数，可适当增加冲刺院校'
    }

    this.setData({
      volunteerList,
      totalCount,
      remainingSlots,
      rushPercent,
      stablePercent,
      safePercent,
      riskLevel,
      riskTip
    })
  },

  // 上移
  moveUp(e) {
    const index = e.currentTarget.dataset.index
    if (index === 0) return

    const list = this.data.volunteerList
    const temp = list[index]
    list[index] = list[index - 1]
    list[index - 1] = temp

    // 更新序号
    list.forEach((item, i) => {
      item.order = i + 1
    })

    this.setData({ volunteerList: list })
    wx.setStorageSync('volunteerList', list)
  },

  // 下移
  moveDown(e) {
    const index = e.currentTarget.dataset.index
    const list = this.data.volunteerList
    if (index === list.length - 1) return

    const temp = list[index]
    list[index] = list[index + 1]
    list[index + 1] = temp

    // 更新序号
    list.forEach((item, i) => {
      item.order = i + 1
    })

    this.setData({ volunteerList: list })
    wx.setStorageSync('volunteerList', list)
  },

  // 删除
  deleteItem(e) {
    const index = e.currentTarget.dataset.index
    wx.showModal({
      title: '确认删除',
      content: '确定要删除该志愿吗？',
      success: (res) => {
        if (res.confirm) {
          const list = this.data.volunteerList
          list.splice(index, 1)
          
          // 更新序号
          list.forEach((item, i) => {
            item.order = i + 1
          })

          this.setData({ volunteerList: list })
          wx.setStorageSync('volunteerList', list)
          this.loadVolunteerList()
        }
      }
    })
  },

  // 清空志愿
  clearAll() {
    wx.showModal({
      title: '确认清空',
      content: '确定要清空所有志愿吗？此操作不可恢复',
      success: (res) => {
        if (res.confirm) {
          wx.removeStorageSync('volunteerList')
          this.loadVolunteerList()
          wx.showToast({
            title: '已清空',
            icon: 'success'
          })
        }
      }
    })
  },

  // 智能排序
  sortVolunteer() {
    wx.showLoading({ title: '排序中...' })

    setTimeout(() => {
      const list = this.data.volunteerList
      
      // 按录取概率降序排序，冲刺在前，稳妥在中，保底在后
      const rushList = list.filter(v => v.level === '冲刺').sort((a, b) => b.probability - a.probability)
      const stableList = list.filter(v => v.level === '稳妥').sort((a, b) => b.probability - a.probability)
      const safeList = list.filter(v => v.level === '保底').sort((a, b) => b.probability - a.probability)

      const sortedList = [...rushList, ...stableList, ...safeList]
      
      // 更新序号
      sortedList.forEach((item, i) => {
        item.order = i + 1
      })

      this.setData({ volunteerList: sortedList })
      wx.setStorageSync('volunteerList', sortedList)

      wx.hideLoading()
      wx.showToast({
        title: '排序完成',
        icon: 'success'
      })
    }, 500)
  },

  // 导出志愿
  exportVolunteer() {
    let text = '我的高考志愿表\n\n'
    
    this.data.volunteerList.forEach((item, index) => {
      text += `${index + 1}. ${item.universityName}\n`
      text += `   ${item.province} · ${item.city}\n`
      text += `   ${item.level} · 录取概率 ${item.probability}%\n\n`
    })

    wx.setClipboardData({
      data: text,
      success: () => {
        wx.showToast({
          title: '已复制到剪贴板',
          icon: 'success'
        })
      }
    })
  },

  // 分享志愿
  shareVolunteer() {
    wx.showToast({
      title: '功能开发中',
      icon: 'none'
    })
  },

  // 去推荐页
  goToRecommend() {
    wx.switchTab({
      url: '/pages/recommend/recommend'
    })
  },

  // 提交志愿表
  submitVolunteer() {
    if (this.data.totalCount < 10) {
      wx.showToast({
        title: '至少填写10个志愿',
        icon: 'none'
      })
      return
    }

    wx.showModal({
      title: '提交确认',
      content: '确认要提交志愿表吗？提交后将无法修改',
      success: (res) => {
        if (res.confirm) {
          wx.showLoading({ title: '提交中...' })

          setTimeout(() => {
            wx.hideLoading()
            wx.showToast({
              title: '提交成功',
              icon: 'success'
            })
          }, 1000)
        }
      }
    })
  }
})
