const ADMISSION_SUMMARY = require('../data/admission_summary')
const UNIVERSITY_METADATA = require('../data/university_metadata')
const CONTROL_LINES = require('../data/control_lines')

class DataLoader {
  getAdmissionEntries(year, subject) {
    const key = year + '_' + subject
    return ADMISSION_SUMMARY[key] || null
  }

  getUniversityMeta(code) {
    if (!code) return null
    const unis = UNIVERSITY_METADATA.universities
    return unis[code] || unis[code.replace(/^0+/, '')] || null
  }

  getUniversityTag(code) {
    if (!code) return null
    const tags = UNIVERSITY_METADATA.tags
    return tags[code] || tags[code.replace(/^0+/, '')] || null
  }

  getControlLine(year, subject, batch) {
    const key = year + '_' + subject + '_' + (batch || '本科批')
    return CONTROL_LINES[key] || null
  }

  getAllYears() {
    const years = new Set()
    for (const key of Object.keys(ADMISSION_SUMMARY)) {
      const y = parseInt(key.split('_')[0], 10)
      if (y) years.add(y)
    }
    return Array.from(years).sort()
  }
}

module.exports = new DataLoader()
