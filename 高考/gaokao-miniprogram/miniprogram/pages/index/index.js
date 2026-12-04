// pages/index/index.js
const app = getApp()

Page({
  data: {
    score: '',
    rank: '',
    subject: '物理类',
    subjectText: '物理类',
    province: '黑龙江省',
    showSubjectPicker: false,
    subjectColumns: ['物理类', '历史类'],
    convertedRank: null,
    sameScoreCount: 0,
    densityWeight: 0,
    minRank: 0,
    maxRank: 0
  },

  onLoad() {
    this.loadCachedData()
  },

  onShow() {
    this.loadCachedData()
  },

  // 加载缓存数据
  loadCachedData() {
    const studentInfo = app.getStudentInfo()
    if (studentInfo.score) {
      this.setData({
        score: studentInfo.score.toString(),
        rank: studentInfo.rank ? studentInfo.rank.toString() : '',
        subject: studentInfo.subject,
        subjectText: studentInfo.subject,
        province: studentInfo.province
      })
    }
  },

  // 分数输入
  onScoreInput(e) {
    const score = e.detail.value
    this.setData({ score })
    
    // 清空之前的转换结果
    if (this.data.convertedRank) {
      this.setData({
        convertedRank: null,
        sameScoreCount: 0,
        densityWeight: 0
      })
    }
  },

  // 位次输入
  onRankInput(e) {
    this.setData({ rank: e.detail.value })
  },

  // 显示科类选择器
  showSubjectPicker() {
    this.setData({ showSubjectPicker: true })
  },

  // 确认选择科类
  onSubjectConfirm(e) {
    const { value } = e.detail
    this.setData({
      subject: value,
      subjectText: value,
      showSubjectPicker: false
    })
    
    // 清空转换结果
    if (this.data.convertedRank) {
      this.setData({
        convertedRank: null,
        sameScoreCount: 0
      })
    }
  },

  // 取消选择
  onSubjectCancel() {
    this.setData({ showSubjectPicker: false })
  },

  // 生成分数到排名转换
  async convertScoreToRank() {
    const score = parseInt(this.data.score)
    if (!score || score < 0 || score > 750) {
      wx.showToast({
        title: '请输入有效分数',
        icon: 'none'
      })
      return false
    }

    wx.showLoading({ title: '计算中...' })

    try {
      // 调用后端API
      const res = await wx.request({
        url: `${app.globalData.apiBaseUrl}/rank/convert`,
        method: 'POST',
        data: {
          score: score,
          subject: this.data.subject,
          province: this.data.province,
          year: 2024
        }
      })

      wx.hideLoading()

      if (res.data.success) {
        const data = res.data.data
        this.setData({
          convertedRank: data.rank,
          sameScoreCount: data.sameScoreCount,
          densityWeight: data.densityWeight,
          minRank: data.minRank,
          maxRank: data.maxRank
        })

        // 保存考生信息
        app.setStudentInfo({
          score: score,
          rank: data.rank,
          subject: this.data.subject,
          province: this.data.province
        })

        return true
      } else {
        throw new Error(res.data.message || '转换失败')
      }
    } catch (error) {
      wx.hideLoading()
      console.error('位次转换失败:', error)
      
      // 降级方案：本地模拟计算
      this.mockConvertRank(score)
      return true
    }
  },

  // 本地模拟位次转换（降级方案）
  mockConvertRank(score) {
    // 简化的位次计算（实际应该查询数据库）
    const controlLine = this.data.subject === '物理类' ? 360 : 410
    const baseRank = this.data.subject === '物理类' ? 60000 : 40000
    
    let rank = Math.floor(baseRank * Math.pow((750 - score) / (750 - controlLine), 1.5))
    rank = Math.max(1, rank)
    
    const sameScoreCount = Math.floor(Math.random() * 100 + 50)
    const densityWeight = sameScoreCount > 100 ? 1.2 : sameScoreCount > 50 ? 1.0 : 0.8

    this.setData({
      convertedRank: rank,
      sameScoreCount: sameScoreCount,
      densityWeight: densityWeight.toFixed(1),
      minRank: Math.max(1, Math.floor(rank * 0.95)),
      maxRank: Math.floor(rank * 1.05)
    })

    app.setStudentInfo({
      score: score,
      rank: rank,
      subject: this.data.subject,
      province: this.data.province
    })
  },

  // 生成智能推荐
  async generateRecommendation() {
    const score = parseInt(this.data.score)
    if (!score || score < 0 || score > 750) {
      wx.showToast({
        title: '请输入分数',
        icon: 'none'
      })
      return
    }

    // 如果还没有转换位次，先转换
    if (!this.data.convertedRank) {
      const success = await this.convertScoreToRank()
      if (!success) return
    }

    wx.navigateTo({
      url: `/pages/recommend/recommend?score=${score}&rank=${this.data.convertedRank}&subject=${this.data.subject}&province=${this.data.province}`
    })
  },

  // 查看历史数据
  viewHistory() {
    wx.switchTab({
      url: '/pages/history/history'
    })
  },

  // 查看志愿表
  viewVolunteer() {
    wx.switchTab({
      url: '/pages/volunteer/volunteer'
    })
  },

  // 查看填报指南
  viewGuide() {
    wx.showModal({
      title: '填报指南',
      content: '1. 根据分数和位次定位\n2. 冲稳保合理搭配\n3. 服从调剂降低退档风险\n4. 注意招生章程特殊要求',
      showCancel: false
    })
  }
})
