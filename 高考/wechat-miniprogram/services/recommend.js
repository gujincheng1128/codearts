const CONSTANTS = require('../utils/constants')
const api = require('./api')
const { getDeviceInfo } = require('../utils/util')
const SCORE_SEGMENTS = require('../data/score_segment_all')
const dataLoader = require('./data_loader')

const GRADIENT_ORDER = ['rush', 'stable', 'safe', 'cushion']

class RecommendationService {
  constructor() {
    this._cache = {}
    this._deviceInfo = null
  }

  _shouldUseMock() {
    if (!CONSTANTS.USE_MOCK) return false
    if (!this._deviceInfo) {
      try { this._deviceInfo = getDeviceInfo() } catch (e) { this._deviceInfo = { isDevTools: true } }
    }
    return true
  }

  setRankTable(subject, year, data) {
    if (!this._cache.rankTables) this._cache.rankTables = {}
    const key = subject + '_' + year
    this._cache.rankTables[key] = data
  }

  setAdmissionData(subject, year, data) {
    const key = 'admission_' + subject + '_' + (year || CONSTANTS.SCORE.DEFAULT_YEAR)
    this._cache[key] = data
  }

  async getRankByScore(score, subject, year) {
    if (!score || score <= 0) return 0
    const y = year || CONSTANTS.SCORE.DEFAULT_YEAR
    const key = subject + '_' + y

    const tables = this._cache.rankTables
    if (tables && tables[key] && Array.isArray(tables[key])) {
      return this._binarySearchRank(tables[key], score)
    }

    const localTable = this._loadLocalScoreSegment(subject, y)
    if (localTable) {
      if (!this._cache.rankTables) this._cache.rankTables = {}
      this._cache.rankTables[key] = localTable
      return this._binarySearchRank(localTable, score)
    }

    if (!this._shouldUseMock()) {
      try {
        const data = await api.getScoreSegment(y, subject)
        if (data && data.rows) {
          if (!this._cache.rankTables) this._cache.rankTables = {}
          this._cache.rankTables[key] = data.rows
          return this._binarySearchRank(data.rows, score)
        }
      } catch (e) {
        console.warn('[Recommend] API rank query failed:', e.message)
      }
    }

    const mockTable = this._generateScoreSegmentMock(subject, y)
    if (!this._cache.rankTables) this._cache.rankTables = {}
    this._cache.rankTables[key] = mockTable
    return this._binarySearchRank(mockTable, score)
  }

  _loadLocalScoreSegment(subject, year) {
    const yearData = SCORE_SEGMENTS[year]
    if (!yearData) return null
    const subjectData = yearData[subject]
    if (!subjectData || !Array.isArray(subjectData) || subjectData.length === 0) return null
    return subjectData
  }

  async getControlLine(year, subject) {
    const cl = dataLoader.getControlLine(year, subject, '本科批')
    if (cl) return cl

    if (!this._shouldUseMock()) {
      try {
        const data = await api.getControlLine(year, subject)
        if (data && data.score) return data.score
      } catch (e) {
        console.warn('[Recommend] API control line failed, fallback to default:', e.message)
      }
    }
    return CONSTANTS.DEFAULT_CONTROL_LINE[subject] || 360
  }

  async generateRecommendations(score, rank, subject, province, riskPreference, year, filters) {
    const rp = riskPreference || 'steady'
    const p = province || '黑龙江省'
    const s = subject || '物理类'
    const y = year || CONSTANTS.SCORE.DEFAULT_YEAR
    const f = filters || {}

    if (!score || score < CONSTANTS.SCORE.MIN || score > CONSTANTS.SCORE.MAX) {
      throw new Error('分数超出有效范围（0-750分）')
    }

    let studentRank = (rank && rank > 0) ? rank : await this.getRankByScore(score, s, y)
    if (!studentRank || studentRank <= 0) {
      studentRank = this._estimateRank(score, s)
    }

    const controlLine = await this.getControlLine(CONSTANTS.SCORE.DEFAULT_YEAR, s)
    const admissionData = await this._loadAdmissionData(s, y)
    if (!admissionData || admissionData.length === 0) {
      throw new Error('暂无可用招生数据，请稍后重试')
    }
    const enrichedData = this._enrichAdmissionData(admissionData)
    const filteredData = this._applyFilters(enrichedData, f)
    const candidates = this._classify(filteredData, studentRank)
    const allocation = CONSTANTS.ALLOCATION[rp] || CONSTANTS.ALLOCATION.steady
    const volunteers = this._allocate(candidates, allocation)
    const riskCheck = this._checkRisk(volunteers, studentRank, score, controlLine)

    return {
      studentScore: score,
      studentRank,
      subject: s,
      province: p,
      riskPreference: rp,
      controlLine,
      volunteers,
      riskCheck,
      filters: f,
      generatedAt: new Date().toISOString()
    }
  }

  async generatePrecisionAnalysis(score, rank, subject, province, riskPreference, year, filters) {
    const result = await this.generateRecommendations(score, rank, subject, province, riskPreference, year, filters)
    const volunteers = result.volunteers || []

    for (const v of volunteers) {
      v.precision = this._calcPrecision(v, result)
    }

    return result
  }

  _calcPrecision(volunteer, result) {
    const rankPercent = volunteer.rankPercent || 0
    const w = CONSTANTS.PRECISION

    const rankScore = Math.max(0, Math.min(100, (0.30 - Math.abs(rankPercent)) / 0.30 * 100))

    const trendFactor = volunteer.groups && volunteer.groups.length >= 2 ? 80 : 50
    const trendScore = trendFactor * w.WEIGHT_TREND

    const planScore = (volunteer.enrollmentPlanChange && volunteer.enrollmentPlanChange > 0) ? 60 : 80
    const planWeighted = planScore * w.WEIGHT_PLAN

    const composite = rankScore * w.WEIGHT_RANK + trendScore + planWeighted

    let probability = 50
    for (const t of CONSTANTS.PRECISION.RANK_PROB_THRESHOLDS) {
      if (rankPercent <= t.max) { probability = t.prob; break }
    }

    return {
      rankScore: Math.round(rankScore),
      trendScore: Math.round(trendFactor),
      planScore: Math.round(planScore),
      composite: Math.round(Math.min(100, composite)),
      probability,
      riskLevel: probability >= 70 ? '低' : probability >= 40 ? '中' : '高',
      suggestion: probability >= 70 ? '建议填报' : probability >= 40 ? '可选填报' : '谨慎填报'
    }
  }

  _applyFilters(admissionData, filters) {
    let data = admissionData
    if (!Array.isArray(data)) return data

    if (filters.majorCategory) {
      data = data.filter(function (item) {
        return item.majorCategory === filters.majorCategory
      })
    }

    if (filters.city) {
      data = data.filter(function (item) {
        return item.city === filters.city
      })
    }

    if (filters.keyword) {
      const kw = filters.keyword.toLowerCase()
      data = data.filter(function (item) {
        return (item.universityName || '').toLowerCase().indexOf(kw) !== -1 ||
               (item.universityCode || '').indexOf(kw) !== -1
      })
    }

    return data
  }

  async _loadAdmissionData(subject, year) {
    const cacheKey = 'admission_' + subject + '_' + year
    if (this._cache[cacheKey]) return this._cache[cacheKey]

    const entries = dataLoader.getAdmissionEntries(year, subject)
    if (entries && entries.length > 0) {
      this._cache[cacheKey] = entries
      return entries
    }

    if (!this._shouldUseMock()) {
      try {
        const data = await api.getAdmissionLines(year, subject)
        if (data && data.rows && data.rows.length > 0) {
          this._cache[cacheKey] = data.rows
          return data.rows
        }
      } catch (e) {
        console.warn('[Recommend] API admission data failed:', e.message)
      }
    }

    return null
  }

  _enrichAdmissionData(rawEntries) {
    if (!Array.isArray(rawEntries) || rawEntries.length === 0) return []
    return rawEntries.map(function (e) {
      const code = e[0]
      const name = e[1]
      const avgScore = e[2]
      const avgRank = e[3]
      const meta = dataLoader.getUniversityMeta(code)
      const tag = dataLoader.getUniversityTag(code)
      return {
        universityCode: code,
        universityName: name,
        avgScore: avgScore || 0,
        avgRank: avgRank || 0,
        city: (meta && meta.c) || (tag && tag.c) || '',
        level: tag ? (tag['985'] ? '985/211/双一流' : tag['211'] ? '211/双一流' : '') : '',
        tags: tag ? (tag['985'] ? ['985'] : tag['211'] ? ['211'] : []) : [],
        majorCategory: '',
        enrollmentPlanChange: 0
      }
    })
  }

  _classify(enrichedData, studentRank) {
    const candidates = []

    for (const item of enrichedData) {
      const avgRank = item.avgRank
      if (!avgRank || avgRank <= 0) continue

      const rankPercent = (studentRank - avgRank) / studentRank
      const gradient = this._classifyByRankPercent(rankPercent)
      if (!gradient) continue

      candidates.push({
        universityCode: item.universityCode,
        universityName: item.universityName,
        majorGroup: '',
        majorCategory: item.majorCategory || '',
        city: item.city || '',
        level: item.level || '',
        tags: item.tags || [],
        avgRank,
        avgScore: item.avgScore || 0,
        rankPercent,
        gradient,
        enrollmentPlanChange: item.enrollmentPlanChange || 0,
        groups: [{ name: '普通类', score: item.avgScore || 0, rank: avgRank }]
      })
    }

    return this._sortByGradientAndRank(candidates)
  }

  _classifyByRankPercent(rankPercent) {
    const t = CONSTANTS.RANK_PERCENT_THRESHOLDS
    if (rankPercent >= t.RUSH_HIGH) return null
    if (rankPercent >= t.RUSH_LOW) return 'rush'
    if (rankPercent >= t.STABLE_LOW) return 'stable'
    if (rankPercent >= t.SAFE_LOW) return 'safe'
    if (rankPercent >= t.CUSHION_LOW) return 'cushion'
    return null
  }

  _sortByGradientAndRank(candidates) {
    const order = { rush: 0, stable: 1, safe: 2, cushion: 3 }
    return candidates.sort((a, b) => {
      if (order[a.gradient] !== order[b.gradient]) return order[a.gradient] - order[b.gradient]
      return b.rankPercent - a.rankPercent
    })
  }

  _allocate(candidates, allocation) {
    const result = []
    const grouped = { rush: [], stable: [], safe: [], cushion: [] }

    for (const c of candidates) {
      if (grouped[c.gradient]) grouped[c.gradient].push(c)
    }

    const quotas = {
      rush: { count: allocation.rush, order: 'desc' },
      stable: { count: allocation.stable, order: 'desc' },
      safe: { count: allocation.safe, order: 'asc' },
      cushion: { count: allocation.cushion, order: 'asc' }
    }

    for (const gradient of GRADIENT_ORDER) {
      const pool = grouped[gradient] || []
      const q = quotas[gradient]

      if (q.order === 'desc') pool.sort((a, b) => b.rankPercent - a.rankPercent)
      else pool.sort((a, b) => a.rankPercent - b.rankPercent)

      const selected = pool.slice(0, q.count)
      for (const item of selected) {
        result.push({
          ...item,
          volunteerIndex: result.length + 1,
          obeyAdjust: gradient === 'rush' || gradient === 'stable'
        })
      }
    }

    return result
  }

  _checkRisk(volunteers, studentRank, studentScore, controlLine) {
    const warnings = []

    if (volunteers.length < 45) {
      warnings.push({ type: 'count', level: 'error', msg: '志愿数不足45个（当前' + volunteers.length + '个），请尽量填满' })
    }

    const hasCushion = volunteers.some(v => v.gradient === 'cushion')
    const hasRush = volunteers.some(v => v.gradient === 'rush')
    if (hasRush && !hasCushion) {
      warnings.push({ type: 'gradient', level: 'warn', msg: '缺少垫一垫志愿，滑档风险较高' })
    }

    if (studentScore < controlLine) {
      warnings.push({ type: 'controlLine', level: 'error', msg: '分数(' + studentScore + ')低于省控线(' + controlLine + ')，本科批次录取概率较低' })
    }

    for (let i = 1; i < volunteers.length; i++) {
      const prev = volunteers[i - 1]
      const curr = volunteers[i]
      if (prev.gradient === curr.gradient) continue
      if (prev.rankPercent && curr.rankPercent && prev.rankPercent < curr.rankPercent) {
        if (i > 0 && (i + 1) % 5 !== 0) {
          warnings.push({
            type: 'gradient',
            level: 'warn',
            msg: '第' + (i + 1) + '志愿梯度排序异常，建议按位次从高到低排列'
          })
          break
        }
      }
    }

    return {
      safe: warnings.filter(w => w.level === 'error').length === 0,
      totalWarnings: warnings.length,
      warnings: warnings.slice(0, 10),
      summary: warnings.length === 0
        ? '方案较为合理，建议按此填报'
        : '发现' + warnings.length + '个问题，请参考建议调整'
    }
  }

  _binarySearchRank(table, score) {
    const sorted = [].concat(table).sort((a, b) => b.score - a.score)
    let low = 0
    let high = sorted.length - 1
    while (low <= high) {
      const mid = Math.floor((low + high) / 2)
      if (sorted[mid].score === score) return sorted[mid].rank
      if (sorted[mid].score > score) low = mid + 1
      else high = mid - 1
    }
    if (high >= 0 && high < sorted.length) return sorted[high].rank
    if (low >= 0 && low < sorted.length) return sorted[low].rank
    return this._estimateRank(score, '物理类')
  }

  _estimateRank(score, subject) {
    if (!score || score <= 0) return 0
    if (score >= 750) return 1
    const isHistory = typeof subject === 'string' && subject.indexOf('历史') !== -1
    const totalStudents = isHistory ? 60000 : 120000
    const estimated = Math.round(totalStudents * Math.exp(-score / 100))
    return Math.max(1, Math.min(estimated, totalStudents))
  }

  _getPhysicsAnchors() {
    return [
      { score: 750, rank: 1 }, { score: 720, rank: 20 }, { score: 700, rank: 55 },
      { score: 680, rank: 150 }, { score: 660, rank: 400 }, { score: 650, rank: 520 },
      { score: 640, rank: 750 }, { score: 620, rank: 2800 }, { score: 600, rank: 3300 },
      { score: 580, rank: 5500 }, { score: 560, rank: 8500 }, { score: 550, rank: 10500 },
      { score: 540, rank: 12500 }, { score: 520, rank: 18000 }, { score: 512, rank: 26000 },
      { score: 500, rank: 28000 }, { score: 480, rank: 35000 }, { score: 460, rank: 43000 },
      { score: 440, rank: 51000 }, { score: 420, rank: 59000 }, { score: 400, rank: 67000 },
      { score: 380, rank: 76000 }, { score: 360, rank: 85000 }, { score: 340, rank: 93000 },
      { score: 320, rank: 100000 }, { score: 300, rank: 106000 }, { score: 280, rank: 111000 },
      { score: 250, rank: 115000 }, { score: 200, rank: 118500 }, { score: 150, rank: 119800 },
      { score: 100, rank: 120000 }
    ]
  }

  _getHistoryAnchors() {
    return [
      { score: 750, rank: 1 }, { score: 680, rank: 20 }, { score: 660, rank: 50 },
      { score: 640, rank: 120 }, { score: 620, rank: 250 }, { score: 600, rank: 500 },
      { score: 580, rank: 900 }, { score: 560, rank: 1600 }, { score: 550, rank: 2100 },
      { score: 540, rank: 2800 }, { score: 520, rank: 4500 }, { score: 500, rank: 7000 },
      { score: 480, rank: 10000 }, { score: 460, rank: 14000 }, { score: 440, rank: 18500 },
      { score: 420, rank: 23500 }, { score: 410, rank: 26000 }, { score: 400, rank: 28500 },
      { score: 380, rank: 34000 }, { score: 360, rank: 39000 }, { score: 340, rank: 43500 },
      { score: 320, rank: 47500 }, { score: 300, rank: 51000 }, { score: 280, rank: 54000 },
      { score: 250, rank: 56500 }, { score: 200, rank: 58500 }, { score: 100, rank: 60000 }
    ]
  }

  _generateScoreSegmentMock(subject, year) {
    const isHistory = typeof subject === 'string' && subject.indexOf('历史') !== -1
    const anchors = isHistory ? this._getHistoryAnchors() : this._getPhysicsAnchors()
    const yearFactor = 1 + (CONSTANTS.SCORE.DEFAULT_YEAR - year) * 0.03

    const table = []
    for (let score = 750; score >= 100; score--) {
      const rank = this._interpolateRank(score, anchors, yearFactor)
      const prevRank = this._interpolateRank(score - 1, anchors, yearFactor)
      const count = Math.max(1, prevRank - rank)
      table.push({ score, rank, count })
    }
    return table
  }

  _interpolateRank(score, anchors, yearFactor) {
    if (score >= anchors[0].score) return Math.round(anchors[0].rank / yearFactor)
    if (score <= anchors[anchors.length - 1].score) return Math.round(anchors[anchors.length - 1].rank / yearFactor)

    for (let i = 0; i < anchors.length - 1; i++) {
      const hi = anchors[i]
      const lo = anchors[i + 1]
      if (score <= hi.score && score >= lo.score) {
        const t = (score - lo.score) / (hi.score - lo.score)
        const rank = lo.rank + t * (hi.rank - lo.rank)
        return Math.max(1, Math.round(rank / yearFactor))
      }
    }
    return 120000
  }
}

module.exports = new RecommendationService()
