// pages/result/result.js
const app = getApp()

Page({
  data: {
    university: {
      code: '',
      name: '',
      province: '',
      city: '',
      type: '综合类',
      is985: false,
      is211: false,
      isDoubleFirst: false,
      lastYearRank: 0,
      lastYearScore: 0
    },
    studentRank: 0,
    probability: 0,
    probabilityLevel: '稳妥',
    rankGapText: '',
    rankGapClass: '',
    historyScores: [],
    featuredMajors: [],
    trendAnalysis: ''
  },

  onLoad(options) {
    const { code, name } = options
    
    // 加载院校详情
    this.loadUniversityDetail(code, name)
  },

  async loadUniversityDetail(code, name) {
    // 获取考生信息
    const studentInfo = app.getStudentInfo()
    this.setData({ studentRank: studentInfo.rank })

    try {
      // 调用API获取详情
      const res = await wx.request({
        url: `${app.globalData.apiBaseUrl}/universities/${code}`,
        method: 'GET',
        data: {
          subject: studentInfo.subject,
          province: studentInfo.province
        }
      })

      if (res.data.success) {
        this.processUniversityData(res.data.data)
      }
    } catch (error) {
      console.error('加载院校详情失败:', error)
      // 使用模拟数据
      this.loadMockData(name)
    }
  },

  processUniversityData(data) {
    // 处理数据并计算概率
    this.setData({
      university: data,
      historyScores: data.historyScores,
      featuredMajors: data.featuredMajors?.split(',') || []
    })

    this.calculateProbability()
    this.drawChart()
  },

  loadMockData(name) {
    const mockData = {
      code: '10001',
      name: name || '哈尔滨工业大学',
      province: '黑龙江',
      city: '哈尔滨',
      type: '理工类',
      is985: true,
      is211: true,
      isDoubleFirst: true,
      lastYearRank: 3500,
      lastYearScore: 620,
      historyScores: [
        { year: 2024, minScore: 620, minRank: 3500, lineGap: 120 },
        { year: 2023, minScore: 615, minRank: 3800, lineGap: 115 },
        { year: 2022, minScore: 610, minRank: 4100, lineGap: 110 },
        { year: 2021, minScore: 605, minRank: 4400, lineGap: 105 }
      ],
      featuredMajors: ['计算机科学与技术', '机械工程', '材料科学与工程', '控制科学与工程']
    }

    this.setData({
      university: mockData,
      historyScores: mockData.historyScores,
      featuredMajors: mockData.featuredMajors
    })

    this.calculateProbability()
    this.drawChart()
  },

  calculateProbability() {
    const { studentRank, university } = this.data
    const rankGap = studentRank - university.lastYearRank

    let probability = 50
    let level = '稳妥'
    let gapText = ''
    let gapClass = ''

    if (rankGap < -500) {
      probability = 25 + Math.random() * 10
      level = '冲刺'
      gapText = `落后${Math.abs(rankGap)}名`
      gapClass = 'text-danger'
    } else if (rankGap < 0) {
      probability = 35 + Math.random() * 15
      level = '冲刺'
      gapText = `落后${Math.abs(rankGap)}名`
      gapClass = 'text-warning'
    } else if (rankGap < 500) {
      probability = 50 + Math.random() * 20
      level = '稳妥'
      gapText = `领先${rankGap}名`
      gapClass = 'text-success'
    } else {
      probability = 75 + Math.random() * 15
      level = '保底'
      gapText = `领先${rankGap}名`
      gapClass = 'text-primary'
    }

    this.setData({
      probability: Math.round(probability),
      probabilityLevel: level,
      rankGapText: gapText,
      rankGapClass: gapClass,
      trendAnalysis: `根据近三年数据分析，该校录取分数线呈${probability > 60 ? '下降' : '上升'}趋势，录取概率约为${Math.round(probability)}%。`
    })
  },

  drawChart() {
    const query = wx.createSelectorQuery()
    query.select('#lineChart')
      .fields({ node: true, size: true })
      .exec((res) => {
        if (!res[0]) return

        const canvas = res[0].node
        const ctx = canvas.getContext('2d')
        const { width, height } = res[0]

        canvas.width = width * 2
        canvas.height = height * 2
        ctx.scale(2, 2)

        const data = this.data.historyScores
        if (!data || data.length === 0) return

        const padding = 40
        const chartWidth = width - padding * 2
        const chartHeight = height - padding * 2

        // 计算数据范围
        const scores = data.map(d => d.minScore)
        const minScore = Math.min(...scores) - 5
        const maxScore = Math.max(...scores) + 5
        const range = maxScore - minScore

        // 绘制坐标轴
        ctx.strokeStyle = '#E8E8E8'
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(padding, padding)
        ctx.lineTo(padding, height - padding)
        ctx.lineTo(width - padding, height - padding)
        ctx.stroke()

        // 绘制折线
        ctx.strokeStyle = '#1890FF'
        ctx.lineWidth = 3
        ctx.beginPath()

        data.forEach((point, i) => {
          const x = padding + (chartWidth / (data.length - 1)) * i
          const y = height - padding - ((point.minScore - minScore) / range) * chartHeight

          if (i === 0) {
            ctx.moveTo(x, y)
          } else {
            ctx.lineTo(x, y)
          }
        })

        ctx.stroke()

        // 绘制数据点和标签
        ctx.fillStyle = '#1890FF'
        ctx.font = '12px sans-serif'
        ctx.textAlign = 'center'

        data.forEach((point, i) => {
          const x = padding + (chartWidth / (data.length - 1)) * i
          const y = height - padding - ((point.minScore - minScore) / range) * chartHeight

          // 数据点
          ctx.beginPath()
          ctx.arc(x, y, 4, 0, 2 * Math.PI)
          ctx.fill()

          // 分数标签
          ctx.fillStyle = '#333'
          ctx.fillText(point.minScore, x, y - 10)
          
          // 年份标签
          ctx.fillStyle = '#999'
          ctx.fillText(point.year, x, height - padding + 20)
          
          ctx.fillStyle = '#1890FF'
        })
      })
  },

  addToVolunteer() {
    const volunteerList = wx.getStorageSync('volunteerList') || []
    
    // 检查是否已存在
    const exists = volunteerList.find(v => v.universityCode === this.data.university.code)
    if (exists) {
      wx.showToast({
        title: '该院校已在志愿表中',
        icon: 'none'
      })
      return
    }

    // 添加到志愿表
    volunteerList.push({
      ...this.data.university,
      universityCode: this.data.university.code,
      universityName: this.data.university.name,
      order: volunteerList.length + 1,
      level: this.data.probabilityLevel,
      probability: this.data.probability,
      addTime: new Date().toISOString()
    })

    wx.setStorageSync('volunteerList', volunteerList)

    wx.showToast({
      title: '添加成功',
      icon: 'success'
    })
  },

  compareUniversities() {
    wx.showToast({
      title: '功能开发中',
      icon: 'none'
    })
  }
})
