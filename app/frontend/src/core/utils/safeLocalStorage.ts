import { logger } from './logger'

/**
 * 安全的 localStorage 包装器
 * 处理 Safari 隐私模式和存储空间满的异常
 */
export const safeLocalStorage = {
  getItem(key: string): string | null {
    try {
      return localStorage.getItem(key)
    } catch (e) {
      logger.warn('localStorage.getItem failed:', e)
      return null
    }
  },

  setItem(key: string, value: string): boolean {
    try {
      localStorage.setItem(key, value)
      return true
    } catch (e) {
      logger.warn('localStorage.setItem failed:', e)
      return false
    }
  },

  removeItem(key: string): void {
    try {
      localStorage.removeItem(key)
    } catch (e) {
      logger.warn('localStorage.removeItem failed:', e)
    }
  },

  clear(): void {
    try {
      localStorage.clear()
    } catch (e) {
      logger.warn('localStorage.clear failed:', e)
    }
  }
}
