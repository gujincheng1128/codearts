// pages/history/history.js
const app = getApp()

Page({
  data: {
    searchKeyword: '',
    universities: [],
    showFilterPopup: false,
    filters: {
      subject: '物理类',
      level: '全部',
      province: '全部'
    },
    provinces: ['全部', '北京', '上海', '广东', '江苏', '浙江', '黑龙江', '吉林', '辽宁'],
    provinceIndex: 0
  },

  onLoad() {
    this.loadUniversities()
  },

  // 搜索输入
  onSearchInput(e) {
    this.setData({ searchKeyword: e.detail.value })
    this.searchUniversities()
  },

  // 搜索院校
  searchUniversities() {
    const keyword = this.data.searchKeyword.trim().toLowerCase()
    if (!keyword) {
      this.loadUniversities()
      return
    }

    const filtered = this.data.universities.filter(uni => 
      uni.name.toLowerCase().includes(keyword)
    )
    
    this.setData({ universities: filtered })
  },

  // 加载院校数据
  async loadUniversities() {
    try {
      const res = await wx.request({
        url: `${app.globalData.apiBaseUrl}/universities/list`,
        method: 'GET',
        data: this.data.filters
      })

      if (res.data.success) {
        this.setData({ universities: res.data.data })
        this.drawTrendCharts()
      }
    } catch (error) {
      console.error('加载院校失败:', error)
      this.loadMockUniversities()
    }
  },

  // 加载模拟数据
  loadMockUniversities() {
    const mockData = [
      {
        code: '10001',
        name: '哈尔滨工业大学',
        province: '黑龙江',
        city: '哈尔滨',
        is985: true,
        is211: true,
        isDoubleFirst: true,
        historyScores: [
          { year: 2024, minScore: 620, minRank: 3500, lineGap: 120 },
          { year: 2023, minScore: 615, minRank: 3800, lineGap: 115 },
          { year: 2022, minScore: 610, minRank: 4100, lineGap: 110 }
        ]
      },
      {
        code: '10002',
        name: '吉林大学',
        province: '吉林',
        city: '长春',
        is985: true,
        is211: true,
        isDoubleFirst: true,
        historyScores: [
          { year: 2024, minScore: 600, minRank: 5500, lineGap: 100 },
          { year: 2023, minScore: 595, minRank: 5800, lineGap: 95 },
          { year: 2022, minScore: 590, minRank: 6100, lineGap: 90 }
        ]
      },
      {
        code: '10003',
        name: '东北大学',
        province: '辽宁',
        city: '沈阳',
        is985: true,
        is211: true,
        isDoubleFirst: true,
        historyScores: [
          { year: 2024, minScore: 590, minRank: 7000, lineGap: 90 },
          { year: 2023, minScore: 585, minRank: 7300, lineGap: 85 },
          { year: 2022, minScore: 580, minRank: 7600, lineGap: 80 }
        ]
      }
    ]

    this.setData({ universities: mockData })
    this.drawTrendCharts()
  },

  // 绘制趋势图
  drawTrendCharts() {
    this.data.universities.forEach((uni, index) => {
      this.drawLineChart(`trendCanvas${index}`, uni.historyScores)
    })
  },

  // 绘制折线图
  drawLineChart(canvasId, data) {
    const query = wx.createSelectorQuery()
    query.select(`#${canvasId}`)
      .fields({ node: true, size: true })
      .exec((res) => {
        if (!res[0]) return

        const canvas = res[0].node
        const ctx = canvas.getContext('2d')
        const { width, height } = res[0]

        canvas.width = width * 2
        canvas.height = height * 2
        ctx.scale(2, 2)

        // 绘制背景网格
        ctx.strokeStyle = '#f0f0f0'
        ctx.lineWidth = 1
        for (let i = 0; i < 5; i++) {
          const y = (height / 5) * i
          ctx.beginPath()
          ctx.moveTo(0, y)
          ctx.lineTo(width, y)
          ctx.stroke()
        }

        // 绘制折线
        if (data && data.length > 0) {
          const maxScore = Math.max(...data.map(d => d.minScore))
          const minScore = Math.min(...data.map(d => d.minScore))
          const range = maxScore - minScore || 1

          ctx.strokeStyle = '#1890FF'
          ctx.lineWidth = 3
          ctx.beginPath()

          data.forEach((point, i) => {
            const x = (width / (data.length - 1)) * i
            const y = height - ((point.minScore - minScore) / range) * (height - 40) - 20
            
            if (i === 0) {
              ctx.moveTo(x, y)
            } else {
              ctx.lineTo(x, y)
            }
          })

          ctx.stroke()

          // 绘制数据点
          data.forEach((point, i) => {
            const x = (width / (data.length - 1)) * i
            const y = height - ((point.minScore - minScore) / range) * (height - 40) - 20
            
            ctx.fillStyle = '#1890FF'
            ctx.beginPath()
            ctx.arc(x, y, 4, 0, 2 * Math.PI)
            ctx.fill()
          })
        }
      })
  },

  // 查看院校详情
  viewUniversityDetail(e) {
    const item = e.currentTarget.dataset.item
    wx.navigateTo({
      url: `/pages/result/result?code=${item.code}&name=${item.name}`
    })
  },

  // 显示筛选
  showFilter() {
    this.setData({ showFilterPopup: true })
  },

  // 关闭筛选
  closeFilter() {
    this.setData({ showFilterPopup: false })
  },

  // 选择科类
  selectSubject(e) {
    this.setData({
      'filters.subject': e.currentTarget.dataset.value
    })
  },

  // 选择层次
  selectLevel(e) {
    this.setData({
      'filters.level': e.currentTarget.dataset.value
    })
  },

  // 选择省份
  onProvinceChange(e) {
    const index = e.detail.value
    this.setData({
      provinceIndex: index,
      'filters.province': this.data.provinces[index]
    })
  },

  // 重置筛选
  resetFilter() {
    this.setData({
      filters: {
        subject: '物理类',
        level: '全部',
        province: '全部'
      },
      provinceIndex: 0
    })
  },

  // 应用筛选
  applyFilter() {
    this.setData({ showFilterPopup: false })
    this.loadUniversities()
  }
})
