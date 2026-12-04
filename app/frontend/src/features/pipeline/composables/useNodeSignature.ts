/**
 * 节点签名工具
 *
 * 用于 watch / 计算缓存键的稳定字符串。核心诉求：
 * 绕开 image dataUrl 等大字段，避免每次重新计算都把几 MB 的
 * base64 字符串拉去 JSON.stringify，把主线程卡住。
 */

const DATA_URL_PREFIX = 'data:'

function signValue(v: any): any {
  if (v === null || v === undefined) return v
  const t = typeof v
  if (t === 'string') {
    if (v.length > 512 && v.startsWith(DATA_URL_PREFIX)) {
      return `__dataurl:${v.length}`
    }
    return v.length > 2048 ? `__long:${v.length}` : v
  }
  if (t === 'number' || t === 'boolean') return v
  if (Array.isArray(v)) return v.map(signValue)
  if (t === 'object') {
    const obj = v as Record<string, any>
    if (typeof obj.dataUrl === 'string' && obj.dataUrl.startsWith(DATA_URL_PREFIX)) {
      return {
        name: obj.name,
        size: obj.size,
        type: obj.type,
        __dataurl: obj.dataUrl.length
      }
    }
    if (obj.__ref) return { __ref: obj.__ref, __port: obj.__port }
    const out: Record<string, any> = {}
    for (const k of Object.keys(obj)) out[k] = signValue(obj[k])
    return out
  }
  return String(v)
}

export function signRecord(v: Record<string, any> | undefined | null): string {
  if (!v) return ''
  return JSON.stringify(signValue(v))
}

/**
 * 逐项比较两个 record 在"签名意义"下是否等价。
 * 相比 stringify 再比字符串，避免一次性构造大字符串。
 */
export function recordsEqualLite(
  a: Record<string, any> | undefined | null,
  b: Record<string, any> | undefined | null
): boolean {
  if (a === b) return true
  const aKeys = a ? Object.keys(a) : []
  const bKeys = b ? Object.keys(b) : []
  if (aKeys.length !== bKeys.length) return false
  for (const k of aKeys) {
    if (!valuesEqualLite((a as any)[k], (b as any)[k])) return false
  }
  return true
}

function valuesEqualLite(a: any, b: any): boolean {
  if (a === b) return true
  if (a == null || b == null) return a === b
  const ta = typeof a
  const tb = typeof b
  if (ta !== tb) return false
  if (ta === 'string') {
    // 两个 dataUrl：长度一致就算等价（来自同一上游时指针一致会先命中 a === b）
    if (a.startsWith(DATA_URL_PREFIX) && b.startsWith(DATA_URL_PREFIX)) {
      return a.length === b.length
    }
    return false
  }
  if (ta !== 'object') return false
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false
    for (let i = 0; i < a.length; i++) if (!valuesEqualLite(a[i], b[i])) return false
    return true
  }
  // dataUrl 对象：比较非 dataUrl 字段 + dataUrl 长度
  if (typeof a.dataUrl === 'string' && typeof b.dataUrl === 'string') {
    return a.name === b.name && a.size === b.size && a.type === b.type && a.dataUrl.length === b.dataUrl.length
  }
  const ka = Object.keys(a)
  const kb = Object.keys(b)
  if (ka.length !== kb.length) return false
  for (const k of ka) if (!valuesEqualLite(a[k], b[k])) return false
  return true
}
