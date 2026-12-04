// pages/recommend/recommend.js
const app = getApp()

Page({
  data: {
    score: 0,
    rank: 0,
    subject: '物理类',
    province: '黑龙江省',
    currentPlan: '稳妥型',
    planDescription: '稳妥型：冲刺6所 + 稳妥14所 + 保底5所，适合大多数考生，风险适中',
    loading: false,
    recommendations: [],
    rushList: [],
    stableList: [],
    safeList: [],
    rushCount: 0,
    stableCount: 0,
    safeCount: 0
  },

  onLoad(options) {
    const score = parseInt(options.score) || 0
    const rank = parseInt(options.rank) || 0
    const subject = options.subject || '物理类'
    const province = options.province || '黑龙江省'

    this.setData({
      score,
      rank,
      subject,
      province
    })

    this.loadRecommendations()
  },

  // 切换方案类型
  switchPlan(e) {
    const plan = e.currentTarget.dataset.plan
    const descriptions = {
      '进取型': '进取型：冲刺10所 + 稳妥10所 + 保底5所，适合分数优势明显、敢于冲刺的考生',
      '稳妥型': '稳妥型：冲刺6所 + 稳妥14所 + 保底5所，适合大多数考生，风险适中'
    }

    this.setData({
      currentPlan: plan,
      planDescription: descriptions[plan]
    })

    this.loadRecommendations()
  },

  // 加载推荐数据
  async loadRecommendations() {
    this.setData({ loading: true })

    try {
      const res = await wx.request({
        url: `${app.globalData.apiBaseUrl}/recommend/generate`,
        method: 'POST',
        data: {
          score: this.data.score,
          rank: this.data.rank,
          subject: this.data.subject,
          province: this.data.province,
          planType: this.data.currentPlan
        }
      })

      if (res.data.success) {
        this.processRecommendations(res.data.data)
      } else {
        throw new Error(res.data.message)
      }
    } catch (error) {
      console.error('获取推荐失败:', error)
      // 使用模拟数据
      this.loadMockRecommendations()
    } finally {
      this.setData({ loading: false })
    }
  },

  // 处理推荐结果
  processRecommendations(data) {
    const rushList = data.filter(item => item.level === '冲刺')
    const stableList = data.filter(item => item.level === '稳妥')
    const safeList = data.filter(item => item.level === '保底')

    this.setData({
      recommendations: data,
      rushList,
      stableList,
      safeList,
      rushCount: rushList.length,
      stableCount: stableList.length,
      safeCount: safeList.length
    })
  },

  // 加载模拟数据（降级方案）
  loadMockRecommendations() {
    const mockData = this.generateMockData()
    this.processRecommendations(mockData)
  },

  // 生成模拟数据
  generateMockData() {
    const universities = [
      { name: '哈尔滨工业大学', province: '黑龙江', city: '哈尔滨', majors: '计算机、机械工程' },
      { name: '吉林大学', province: '吉林', city: '长春', majors: '车辆工程、法学' },
      { name: '东北大学', province: '辽宁', city: '沈阳', majors: '软件工程、自动化' },
      { name: '大连理工大学', province: '辽宁', city: '大连', majors: '化学工程、土木' },
      { name: '东北师范大学', province: '吉林', city: '长春', majors: '教育学、心理学' },
      { name: '哈尔滨工程大学', province: '黑龙江', city: '哈尔滨', majors: '船舶工程、核工程' },
      { name: '辽宁大学', province: '辽宁', city: '沈阳', majors: '经济学、法学' },
      { name: '东北林业大学', province: '黑龙江', city: '哈尔滨', majors: '林学、生态学' },
      { name: '东北农业大学', province: '黑龙江', city: '哈尔滨', majors: '农学、动物医学' },
      { name: '黑龙江大学', province: '黑龙江', city: '哈尔滨', majors: '俄语、哲学' }
    ]

    const baseRank = this.data.rank || 20000
    const result = []

    // 冲刺院校 (位次比自己靠前 5%-15%)
    for (let i = 0; i < 6; i++) {
      const uni = universities[i % universities.length]
      const rankGap = Math.floor(baseRank * (0.05 + Math.random() * 0.10))
      result.push({
        universityCode: `1000${i}`,
        universityName: uni.name,
        province: uni.province,
        city: uni.city,
        featuredMajors: uni.majors,
        lastYearRank: baseRank - rankGap,
        lastYearScore: this.data.score + Math.floor(Math.random() * 10 + 5),
        probability: Math.floor(30 + Math.random() * 20),
        level: '冲刺'
      })
    }

    // 稳妥院校 (位次接近)
    for (let i = 0; i < 14; i++) {
      const uni = universities[i % universities.length]
      const rankGap = Math.floor(baseRank * (-0.05 + Math.random() * 0.10))
      result.push({
        universityCode: `2000${i}`,
        universityName: uni.name,
        province: uni.province,
        city: uni.city,
        featuredMajors: uni.majors,
        lastYearRank: baseRank + rankGap,
        lastYearScore: this.data.score - Math.floor(Math.random() * 10),
        probability: Math.floor(50 + Math.random() * 30),
        level: '稳妥'
      })
    }

    // 保底院校 (位次明显靠后)
    for (let i = 0; i < 5; i++) {
      const uni = universities[i % universities.length]
      const rankGap = Math.floor(baseRank * (0.15 + Math.random() * 0.10))
      result.push({
        universityCode: `3000${i}`,
        universityName: uni.name,
        province: uni.province,
        city: uni.city,
        featuredMajors: uni.majors,
        lastYearRank: baseRank + rankGap,
        lastYearScore: this.data.score - Math.floor(Math.random() * 15 + 10),
        probability: Math.floor(80 + Math.random() * 15),
        level: '保底'
      })
    }

    return result
  },

  // 查看院校详情
  viewUniversityDetail(e) {
    const item = e.currentTarget.dataset.item
    wx.navigateTo({
      url: `/pages/result/result?code=${item.universityCode}&name=${item.universityName}`
    })
  },

  // 添加到志愿表
  addToVolunteer() {
    const volunteerList = wx.getStorageSync('volunteerList') || []
    
    // 将推荐结果添加到志愿表
    const newVolunteers = this.data.recommendations.slice(0, 40).map((item, index) => ({
      ...item,
      order: index + 1,
      addTime: new Date().toISOString()
    }))

    wx.setStorageSync('volunteerList', newVolunteers)

    wx.showToast({
      title: '已添加到志愿表',
      icon: 'success'
    })

    setTimeout(() => {
      wx.switchTab({
        url: '/pages/volunteer/volunteer'
      })
    }, 1500)
  },

  // 导出推荐方案
  exportRecommendation() {
    wx.showActionSheet({
      itemList: ['导出为图片', '分享给好友', '复制到剪贴板'],
      success: (res) => {
        switch (res.tapIndex) {
          case 0:
            this.exportAsImage()
            break
          case 1:
            this.shareToFriend()
            break
          case 2:
            this.copyToClipboard()
            break
        }
      }
    })
  },

  exportAsImage() {
    wx.showToast({
      title: '功能开发中',
      icon: 'none'
    })
  },

  shareToFriend() {
    wx.showToast({
      title: '功能开发中',
      icon: 'none'
    })
  },

  copyToClipboard() {
    let text = `高考志愿推荐方案\n`
    text += `分数: ${this.data.score} | 位次: ${this.data.rank} | 科类: ${this.data.subject}\n\n`
    
    text += `【冲刺院校】\n`
    this.data.rushList.forEach(item => {
      text += `${item.universityName} - ${item.probability}%\n`
    })

    text += `\n【稳妥院校】\n`
    this.data.stableList.forEach(item => {
      text += `${item.universityName} - ${item.probability}%\n`
    })

    text += `\n【保底院校】\n`
    this.data.safeList.forEach(item => {
      text += `${item.universityName} - ${item.probability}%\n`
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

  // 重新生成
  regenerate() {
    this.loadRecommendations()
  }
})
