const app = getApp()

const request = (url, method = 'POST', data = {}) => {
  const baseUrl = app.globalData.apiBaseUrl
  return new Promise((resolve, reject) => {
    wx.request({
      url: `${baseUrl}${url}`,
      method,
      data,
      header: { 'Content-Type': 'application/json' },
      success: res => {
        if (res.statusCode === 200 && res.data) {
          resolve(res.data)
        } else if (res.statusCode === 200 && !res.data) {
          reject(new Error('接口返回数据为空'))
        } else {
          reject(new Error(`请求失败: ${res.statusCode}`))
        }
      },
      fail: err => {
        reject(err)
      },
      timeout: 15000
    })
  })
}

const api = {
  // 查询位次
  getRank(score, subject, province) {
    return request('/api/score/rank', 'POST', {
      score,
      subject_type: subject,
      province
    })
  },

  // 生成推荐方案
  generateRecommendation(params) {
    return request('/api/recommendation/v2/generate', 'POST', {
      score: params.score,
      rank: params.rank,
      subject_type: params.subject,
      province: params.province,
      plan_type: params.plan,
      batch: params.batch
    })
  },

}

module.exports = api
