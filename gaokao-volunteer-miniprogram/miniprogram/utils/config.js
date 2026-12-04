// 微信云托管后端地址。部署后替换为云托管分配的服务地址，例如：
// https://<env>-<xxx>.service.tcloudbase.com
const BASE_URL = 'http://127.0.0.1:8080'

module.exports = {
  BASE_URL,
  API_PORTRAIT: `${BASE_URL}/api/portrait`,
  API_PLAN: `${BASE_URL}/api/plan`,
  // 设计 Token（与桌面端一致）
  COLOR: {
    PRIMARY: '#1A56DB',
    RUSH: '#E74C3C',    // 冲
    STABLE: '#27AE60',  // 稳
    SAFE: '#2980B9',    // 保
    BG: '#F5F6F7',      // 页面背景
    CARD: '#FFFFFF',
    TEXT: '#1F2937',
    TEXT_MUTED: '#6B7280',
    BORDER: '#E5E7EB',
  },
  RADIUS: {
    CARD: 12,
    TAG: 999,
  },
}
