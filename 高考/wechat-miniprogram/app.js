const CONSTANTS = require('./utils/constants')
const { getDeviceInfo } = require('./utils/util')

App({
  globalData: {
    recommendResult: null,
    universityDetail: null,
    riskPreference: 'steady',
    deviceInfo: null
  },

  onLaunch() {
    this._initLogs()
    this._detectDevice()
    this._initErrorMonitor()
  },

  _initLogs() {
    try {
      const logs = wx.getStorageSync(CONSTANTS.CACHE_KEY.LOGS) || []
      logs.unshift(Date.now())
      if (logs.length > CONSTANTS.MAX_LOG_LENGTH) logs.splice(CONSTANTS.MAX_LOG_LENGTH)
      wx.setStorageSync('logs', logs)
    } catch (e) {
      console.warn('[App] Log init failed:', e)
    }
  },

  _detectDevice() {
    try {
      const info = getDeviceInfo()
      this.globalData.deviceInfo = info
    } catch (e) {
      console.warn('[App] Device detection failed:', e)
    }
  },

  _initErrorMonitor() {
    const originalError = console.error
    console.error = function () {
      const args = Array.prototype.slice.call(arguments)
      originalError.apply(console, args)
      try {
        const errLogs = wx.getStorageSync('errorLogs') || []
        errLogs.unshift({ time: Date.now(), msg: args.slice(0, 2).join(' ') })
        if (errLogs.length > 20) errLogs.splice(20)
        wx.setStorageSync('errorLogs', errLogs)
      } catch (e) {
        originalError.call(console, '[App] Error log save failed:', e)
      }
    }

    wx.onError(function (error) {
      console.warn('[App] Uncaught error:', error)
    })
  },

  onShow() {
    this._checkVersion()
  },

  _checkVersion() {
    const updateManager = wx.getUpdateManager()
    updateManager.onCheckForUpdate(function (res) {
      if (res.hasUpdate) {
        updateManager.onUpdateReady(function () {
          wx.showModal({
            title: '更新提示',
            content: '新版本已下载完成，是否重启应用？',
            success: function (res) {
              if (res.confirm) updateManager.applyUpdate()
            }
          })
        })
        updateManager.onUpdateFailed(function () {
          wx.showToast({ title: '新版本下载失败，请稍后重试', icon: 'none' })
        })
      }
    })
  }
})
