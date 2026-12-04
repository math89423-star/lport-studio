// shared/copilot/composables/useChatCache.ts
// 按 domain 分槽的 localStorage 聊天缓存
// 页面刷新 / 路由切换后瞬时恢复消息，后台静默刷新服务端数据

import { safeLocalStorage } from '@/core/utils/safeLocalStorage'
import type { CopilotMessage } from '@/stores/useSessionStore'

const CACHE_KEY_PREFIX = 'lport_chat_cache_'
const CACHE_EXPIRY_DAYS = 7

export interface ChatCache {
  sessionId: string | null
  messages: CopilotMessage[]
  contextUsage: Record<string, any> | null
  savedAt: number
}

function cacheKey(domain: string): string {
  return `${CACHE_KEY_PREFIX}${domain}`
}

export function useChatCache() {
  /** 保存当前会话状态到 localStorage */
  function save(
    domain: string,
    sessionId: string | null,
    messages: CopilotMessage[],
    contextUsage: Record<string, any> | null,
  ): void {
    // 无会话且无消息 → 不写脏缓存
    if (!sessionId && messages.length === 0) return

    try {
      const data: ChatCache = {
        sessionId,
        messages,
        contextUsage,
        savedAt: Date.now(),
      }
      safeLocalStorage.setItem(cacheKey(domain), JSON.stringify(data))
    } catch (e) {
      // 存储满或序列化失败 → 静默降级
    }
  }

  /** 从 localStorage 恢复会话状态（含过期检查） */
  function load(domain: string): ChatCache | null {
    try {
      const raw = safeLocalStorage.getItem(cacheKey(domain))
      if (!raw) return null

      const parsed: ChatCache = JSON.parse(raw)

      // 过期检查
      const age = Date.now() - parsed.savedAt
      if (age > CACHE_EXPIRY_DAYS * 24 * 60 * 60 * 1000) {
        safeLocalStorage.removeItem(cacheKey(domain))
        return null
      }

      return parsed
    } catch (e) {
      // 解析失败 → 清理损坏缓存
      safeLocalStorage.removeItem(cacheKey(domain))
      return null
    }
  }

  /** 清除指定 domain 的缓存 */
  function clear(domain: string): void {
    safeLocalStorage.removeItem(cacheKey(domain))
  }

  return { save, load, clear }
}
