/** 稳定种子随机：同一 (档案, 日期, 盐) 永远得到同一结果 */

export function hashStr(s) {
  let h = 2166136261
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

export function mulberry32(seed) {
  let a = seed >>> 0
  return function () {
    a |= 0
    a = (a + 0x6d2b79f5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** 取 [min, max] 的整数（含端点），由种子决定 */
export function seedInt(rng, min, max) {
  return min + Math.floor(rng() * (max - min + 1))
}

export function seedPick(rng, arr) {
  return arr[Math.floor(rng() * arr.length) % arr.length]
}

export const todayIso = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
