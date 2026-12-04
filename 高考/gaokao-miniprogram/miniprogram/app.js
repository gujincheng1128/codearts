// app.js
App({
  globalData: {
    userInfo: null,
    score: 0,
    rank: 0,
    subject: '物理类',
    province: '黑龙江省',
    apiBaseUrl: 'http://localhost:3000/api'  // 本地测试地址
  },

  onLaunch() {
    // 检查登录状态
    this.checkLoginStatus()
    
    // 初始化云开发（如果使用云函数）
    // if (!wx.cloud) {
    //   console.error('请使用 2.2.3 或以上的基础库以使用云能力')
    // } else {
    //   wx.cloud.init({
    //     env: 'your-env-id',
    //     traceUser: true,
    //   })
    // }
  },

  checkLoginStatus() {
    const userInfo = wx.getStorageSync('userInfo')
    if (userInfo) {
      this.globalData.userInfo = userInfo
    }
  },

  // 设置用户信息
  setUserInfo(userInfo) {
    this.globalData.userInfo = userInfo
    wx.setStorageSync('userInfo', userInfo)
  },

  // 设置考生信息
  setStudentInfo(data) {
    this.globalData.score = data.score || 0
    this.globalData.rank = data.rank || 0
    this.globalData.subject = data.subject || '物理类'
    this.globalData.province = data.province || '黑龙江省'
    
    wx.setStorageSync('studentInfo', {
      score: this.globalData.score,
      rank: this.globalData.rank,
      subject: this.globalData.subject,
      province: this.globalData.province
    })
  },

  // 获取考生信息
  getStudentInfo() {
    const cached = wx.getStorageSync('studentInfo')
    if (cached) {
      this.globalData.score = cached.score
      this.globalData.rank = cached.rank
      this.globalData.subject = cached.subject
      this.globalData.province = cached.province
    }
    return {
      score: this.globalData.score,
      rank: this.globalData.rank,
      subject: this.globalData.subject,
      province: this.globalData.province
    }
  }
})
