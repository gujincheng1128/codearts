const { API_PORTRAIT, API_PLAN } = require('./config.js')

function request(url, data) {
  return new Promise((resolve, reject) => {
    wx.request({
      url,
      method: 'POST',
      data,
      header: { 'content-type': 'application/json' },
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
        } else {
          reject(new Error(`HTTP ${res.statusCode}`))
        }
      },
      fail: (err) => reject(err),
    })
  })
}

function portrait(payload) {
  return request(API_PORTRAIT, payload)
}

function plan(payload) {
  return request(API_PLAN, payload)
}

module.exports = { portrait, plan }
