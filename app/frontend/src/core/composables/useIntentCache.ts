import { ref } from 'vue'
import type { StructuredIntent } from '@/core/api/copilot'
import { getVariants } from '@/core/api/copilot'
import { safeLocalStorage } from '@/core/utils/safeLocalStorage'
import { logger } from '@/core/utils/logger'

const CACHE_KEY_PREFIX = 'lport_intent_cache_'
const CACHE_KEY_CURRENT_INTENT = 'lport_current_intent_id'
const CACHE_KEY_SELECTED_VARIANT = 'lport_selected_variant_index'
const CACHE_KEY_SESSION_MESSAGES = 'lport_session_messages'
const CACHE_KEY_WIZARD_STEP = 'lport_wizard_step'
const CACHE_EXPIRY_DAYS = 7

interface CachedIntent {
  intent: StructuredIntent
  timestamp: number
}

interface CopilotMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  diff?: any
  timestamp: number
  intentId?: string
  variants?: any[]
  variantCount?: number
}

interface CachedSession {
  sessionId: string | null
  messages: CopilotMessage[]
  timestamp: number
}

export function useIntentCache() {
  const currentIntentId = ref<string | null>(null)
  const selectedVariantIndex = ref<number>(0)

  /**
   * 保存当前 intent ID
   */
  function saveCurrentIntentId(intentId: string) {
    const success = safeLocalStorage.setItem(CACHE_KEY_CURRENT_INTENT, intentId)
    if (success) {
      currentIntentId.value = intentId
    } else {
      // 降级：仅保存到内存
      currentIntentId.value = intentId
    }
  }

  /**
   * 获取当前 intent ID
   */
  function getCurrentIntentId(): string | null {
    if (!currentIntentId.value) {
      currentIntentId.value = safeLocalStorage.getItem(CACHE_KEY_CURRENT_INTENT)
    }
    return currentIntentId.value
  }

  /**
   * 保存选中的变体索引
   */
  function saveSelectedVariantIndex(index: number) {
    const success = safeLocalStorage.setItem(CACHE_KEY_SELECTED_VARIANT, index.toString())
    if (success) {
      selectedVariantIndex.value = index
    } else {
      // 降级：仅保存到内存
      selectedVariantIndex.value = index
    }
  }

  /**
   * 获取选中的变体索引
   */
  function getSelectedVariantIndex(): number {
    if (selectedVariantIndex.value === 0) {
      const cached = safeLocalStorage.getItem(CACHE_KEY_SELECTED_VARIANT)
      selectedVariantIndex.value = cached ? parseInt(cached, 10) : 0
    }
    return selectedVariantIndex.value
  }

  /**
   * 缓存 intent（带时间戳）
   */
  function cacheIntent(intent: StructuredIntent) {
    const key = `${CACHE_KEY_PREFIX}${intent.intent_id}`
    const cached: CachedIntent = {
      intent,
      timestamp: Date.now()
    }
    safeLocalStorage.setItem(key, JSON.stringify(cached))
  }

  /**
   * 从缓存读取 intent
   */
  function getCachedIntent(intentId: string): StructuredIntent | null {
    const key = `${CACHE_KEY_PREFIX}${intentId}`
    const cached = safeLocalStorage.getItem(key)
    if (!cached) return null

    try {
      const parsed: CachedIntent = JSON.parse(cached)
      // 检查是否过期（7 天）
      const age = Date.now() - parsed.timestamp
      if (age > CACHE_EXPIRY_DAYS * 24 * 60 * 60 * 1000) {
        safeLocalStorage.removeItem(key)
        return null
      }
      return parsed.intent
    } catch {
      return null
    }
  }

  /**
   * 批量缓存变体
   */
  function cacheVariants(variants: StructuredIntent[]) {
    variants.forEach(variant => cacheIntent(variant))
  }

  /**
   * 恢复最近的会话（从后端获取变体列表）
   */
  async function restoreRecentSession(): Promise<{
    intentId: string | null
    variants: StructuredIntent[]
    selectedIndex: number
  }> {
    const intentId = getCurrentIntentId()
    if (!intentId) {
      return { intentId: null, variants: [], selectedIndex: 0 }
    }

    try {
      // 从后端获取变体列表
      const variants = await getVariants(intentId)

      // 缓存所有变体
      cacheVariants(variants)

      // 获取选中的变体索引
      const selectedIndex = getSelectedVariantIndex()

      return { intentId, variants, selectedIndex }
    } catch (error) {
      logger.error('Failed to restore session:', error)
      return { intentId: null, variants: [], selectedIndex: 0 }
    }
  }

  /**
   * 清理过期缓存
   */
  function cleanExpiredCache() {
    try {
      const keys = Object.keys(localStorage)
      const now = Date.now()
      const expiryMs = CACHE_EXPIRY_DAYS * 24 * 60 * 60 * 1000

      keys.forEach(key => {
        if (key.startsWith(CACHE_KEY_PREFIX)) {
          try {
            const cached = safeLocalStorage.getItem(key)
            if (cached) {
              const parsed: CachedIntent = JSON.parse(cached)
              if (now - parsed.timestamp > expiryMs) {
                safeLocalStorage.removeItem(key)
              }
            }
          } catch {
            // 清理损坏的缓存
            safeLocalStorage.removeItem(key)
          }
        }
      })
    } catch (e) {
      logger.warn('Failed to clean expired cache:', e)
    }
  }

  /**
   * 清空所有缓存
   */
  function clearAllCache() {
    currentIntentId.value = null
    selectedVariantIndex.value = 0
    safeLocalStorage.removeItem(CACHE_KEY_CURRENT_INTENT)
    safeLocalStorage.removeItem(CACHE_KEY_SELECTED_VARIANT)
    safeLocalStorage.removeItem(CACHE_KEY_SESSION_MESSAGES)
    safeLocalStorage.removeItem(CACHE_KEY_WIZARD_STEP)
    try {
      const keys = Object.keys(localStorage)
      keys.forEach(key => {
        if (key.startsWith(CACHE_KEY_PREFIX)) {
          safeLocalStorage.removeItem(key)
        }
      })
    } catch (e) {
      logger.warn('Failed to clear cache keys:', e)
    }
  }

  /**
   * 保存会话消息到本地缓存
   */
  function saveSessionMessages(sessionId: string | null, messages: CopilotMessage[]) {
    const cached: CachedSession = {
      sessionId,
      messages,
      timestamp: Date.now()
    }
    safeLocalStorage.setItem(CACHE_KEY_SESSION_MESSAGES, JSON.stringify(cached))
  }

  /**
   * 从本地缓存恢复会话消息
   */
  function restoreSessionMessages(): { sessionId: string | null; messages: CopilotMessage[] } {
    const cached = safeLocalStorage.getItem(CACHE_KEY_SESSION_MESSAGES)
    if (!cached) return { sessionId: null, messages: [] }

    try {
      const parsed: CachedSession = JSON.parse(cached)
      // 检查是否过期（7 天）
      const age = Date.now() - parsed.timestamp
      if (age > CACHE_EXPIRY_DAYS * 24 * 60 * 60 * 1000) {
        safeLocalStorage.removeItem(CACHE_KEY_SESSION_MESSAGES)
        return { sessionId: null, messages: [] }
      }
      return { sessionId: parsed.sessionId, messages: parsed.messages }
    } catch {
      return { sessionId: null, messages: [] }
    }
  }

  function saveWizardStep(intentId: string, step: number) {
    safeLocalStorage.setItem(CACHE_KEY_WIZARD_STEP, JSON.stringify({ intentId, step }))
  }

  function getWizardStep(intentId: string): number | null {
    try {
      const raw = safeLocalStorage.getItem(CACHE_KEY_WIZARD_STEP)
      if (!raw) return null
      const parsed = JSON.parse(raw)
      return parsed.intentId === intentId ? parsed.step : null
    } catch {
      return null
    }
  }

  return {
    saveCurrentIntentId,
    getCurrentIntentId,
    saveSelectedVariantIndex,
    getSelectedVariantIndex,
    cacheIntent,
    getCachedIntent,
    cacheVariants,
    restoreRecentSession,
    cleanExpiredCache,
    clearAllCache,
    saveSessionMessages,
    restoreSessionMessages,
    saveWizardStep,
    getWizardStep
  }
}
