const CONSTANTS = require('../utils/constants')

class ApiService {
  constructor() {
    this.baseUrl = CONSTANTS.API_BASE_URL
    this._token = ''
  }

  setToken(token) {
    this._token = token
  }

  request(method, path, data) {
    return new Promise((resolve, reject) => {
      const url = this.baseUrl + path
      const header = { 'Content-Type': 'application/json' }
      if (this._token) header['Authorization'] = 'Bearer ' + this._token

      wx.request({
        url,
        method,
        data,
        header,
        timeout: CONSTANTS.API_TIMEOUT || 15000,
        success: (res) => {
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(res.data)
          } else {
            const errMsg = res.data && res.data.message
              ? res.data.message
              : '请求失败(' + res.statusCode + ')'
            reject(new Error(errMsg))
          }
        },
        fail: (err) => {
          if (err.errMsg && err.errMsg.indexOf('timeout') !== -1) {
            reject(new Error('请求超时，请检查网络'))
          } else if (err.errMsg && err.errMsg.indexOf('fail') !== -1) {
            reject(new Error('网络异常，请稍后重试'))
          } else {
            reject(new Error(err.errMsg || '网络请求失败'))
          }
        }
      })
    })
  }

  async requestWithRetry(method, path, data, retries) {
    const maxRetries = retries || CONSTANTS.API_RETRY.MAX_RETRIES
    for (let i = 0; i <= maxRetries; i++) {
      try {
        return await this.request(method, path, data)
      } catch (e) {
        if (i < maxRetries) {
          await new Promise(r => setTimeout(r, CONSTANTS.API_RETRY.DELAY_MS))
        } else {
          throw e
        }
      }
    }
  }

  get(path) { return this.requestWithRetry('GET', path) }
  post(path, data) { return this.requestWithRetry('POST', path, data) }

  getScoreSegment(year, subject, province) {
    return this.get('/api/score-segment?year=' + year + '&subject=' + encodeURIComponent(subject) + '&province=' + encodeURIComponent(province || '黑龙江省'))
  }

  getAdmissionLines(year, subject, province) {
    return this.get('/api/admission-lines?year=' + year + '&subject=' + encodeURIComponent(subject) + '&province=' + encodeURIComponent(province || '黑龙江省'))
  }

  getControlLine(year, subject, province) {
    return this.get('/api/control-line?year=' + year + '&subject=' + encodeURIComponent(subject) + '&province=' + encodeURIComponent(province || '黑龙江省'))
  }

  getRankByScore(score, subject, province) {
    return this.get('/api/rank?score=' + score + '&subject=' + encodeURIComponent(subject) + '&province=' + encodeURIComponent(province || '黑龙江省'))
  }

  getRecommendations(score, rank, subject, province, riskPreference) {
    return this.post('/api/recommend', { score, rank, subject, province, riskPreference })
  }

  getPrecisionAnalysis(score, rank, subject, province, riskPreference) {
    return this.post('/api/recommend/precision', { score, rank, subject, province, riskPreference })
  }

  getUniversityDetail(code, subject) {
    return this.get('/api/university/' + code + '?subject=' + encodeURIComponent(subject))
  }

  getMajorCategories() {
    return this.get('/api/meta/major-categories')
  }

  getCities() {
    return this.get('/api/meta/cities')
  }
}

module.exports = new ApiService()
