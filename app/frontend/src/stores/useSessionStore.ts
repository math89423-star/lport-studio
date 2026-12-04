// frontend/src/stores/useSessionStore.ts
import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import axios from 'axios'
import { parseBlueprintBlock } from '@/shared/copilot/blueprintParser'
import type { VisualBlueprintIR } from '@/shared/copilot/types'

export interface CopilotSession {
  id: string
  title: string
  engine_type?: string
  workflow_mode?: string
  created_at: string
  updated_at: string
}

export interface CopilotMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  type?: 'text' | 'card'
  timestamp: number
  diff?: any
  proposal?: { changes: Array<{ field: string; label: string; old: any; new: any; reason: string }>; summary: string; status?: 'pending' | 'applied' | 'rejected' }
  blueprint?: { summary: string; mutations: Record<string, any>; status?: 'pending' | 'applied' | 'rejected'; autoExecute?: boolean; confidence?: number }
  intentId?: string
  variants?: any[]
  variantCount?: number
  searchResults?: Array<{ title: string; url: string; snippet: string }>
  /** 工具调用前的流式「思考」文本 */
  thinkingPhase?: boolean
  /** IR (VisualBlueprintIR) — 意图编辑器数据源 */
  ir_data?: VisualBlueprintIR
  /** 维度级别 pending 编辑 */
  ir_editor_pending?: Record<string, string>
}

export interface Attachment {
  id: number
  session_id: string
  filename: string
  kind: 'doc' | 'image'
  storage_path: string
  processed: any
  created_at: string
  url?: string
}

// ── T2 流式输出类型 ──

export interface ToolProgress {
  tool: string
  args: Record<string, any>
  status: 'running' | 'done' | 'error'
  resultPreview?: string
  error?: string
}

export interface StreamEvent {
  type: string
  [key: string]: any
}

export const useSessionStore = defineStore('session', () => {
  // State
  const currentSessionId = ref<string | null>(null)
  const sessions = ref<CopilotSession[]>([])
  const messages = ref<CopilotMessage[]>([])
  const loading = ref(false)
  const loadingSessions = ref(false)
  const loadingMessages = ref(false)
  const compressing = ref(false)
  const isStreaming = ref(false)
  const contextUsage = ref<{
    used: number
    total: number
    percentage: number
    cache_hit_tokens?: number
    cache_miss_tokens?: number
  } | null>(null)
  const attachments = ref<Attachment[]>([])
  const loadingAttachments = ref(false)

  // Getters
  const hasSession = computed(() => currentSessionId.value !== null)
  const sessionCount = computed(() => sessions.value.length)
  const messageCount = computed(() => messages.value.length)

  const currentSession = computed(() => {
    if (!currentSessionId.value) return null
    return sessions.value.find(s => s.id === currentSessionId.value) || null
  })

  // Actions
  async function loadSessions(page = 1, pageSize = 20, source?: string) {
    loadingSessions.value = true
    try {
      const params: Record<string, any> = { page, page_size: pageSize }
      if (source) params.source = source
      const response = await axios.get('/api/copilot/sessions', { params })
      const data = response.data?.data
      sessions.value = Array.isArray(data?.sessions) ? data.sessions
                     : Array.isArray(data) ? data
                     : []
      return data
    } catch (error) {
      console.error('Failed to load sessions:', error)
      sessions.value = []
      throw error
    } finally {
      loadingSessions.value = false
    }
  }

  async function loadSessionMessages(sessionId: string, page = 1, pageSize = 50) {
    loadingMessages.value = true
    try {
      const response = await axios.get(`/api/copilot/sessions/${sessionId}/messages`, {
        params: { page, page_size: pageSize }
      })

      const data = response.data?.data
      const rawMessages = Array.isArray(data?.messages) ? data.messages
                        : Array.isArray(data) ? data
                        : []

      messages.value = rawMessages.map((msg: any) => {
        const base: CopilotMessage = {
          id: String(msg.id),
          role: msg.role,
          content: msg.content,
          timestamp: new Date(msg.created_at).getTime()
        }
        if (msg.role === 'assistant' && msg.content) {
          // 还原 [INTENT_CREATED:xxx] 标记中的 intentId
          const match = msg.content.match(/\[INTENT_CREATED:([^\]]+)\]/)
          if (match) {
            base.intentId = match[1]
            base.content = msg.content.replace(/\[INTENT_CREATED:[^\]]+\]\s*/, '')
          }
          // ★ 重新解析 ::blueprint 块 (发送时解析后存的是内存对象, 不会持久化到 DB)
          const blueprintParsed = parseBlueprintBlock(base.content)
          if (blueprintParsed.blueprint) {
            ;(base as any).blueprint = blueprintParsed.blueprint
            base.content = blueprintParsed.cleanContent
          }
        }
        return base
      })

      currentSessionId.value = sessionId
      return data
    } catch (error) {
      console.error('Failed to load messages:', error)
      messages.value = []
      throw error
    } finally {
      loadingMessages.value = false
    }
  }

  async function sendMessage(message: string, context: any, sessionId: string | null = null, attachmentIds?: number[], llmId?: number | string | null, signal?: AbortSignal, reeditMessageId?: number) {
    loading.value = true
    try {
      const body: any = {
        message,
        context,
        session_id: sessionId || currentSessionId.value
      }
      if (attachmentIds && attachmentIds.length > 0) {
        body.attachment_ids = attachmentIds
      }
      if (llmId) {
        body.llm_id = llmId
      }
      if (reeditMessageId) {
        body.reedit_message_id = reeditMessageId
      }

      // 编辑重发: 本地裁剪被编辑消息之后的所有消息 + 更新其内容
      if (reeditMessageId) {
        const idx = messages.value.findIndex(m => m.id === String(reeditMessageId))
        if (idx >= 0) {
          messages.value[idx].content = message
          messages.value.splice(idx + 1)
        }
      }

      const response = await axios.post('/api/copilot/chat', body, signal ? { signal } : undefined)

      if (response.data.data.session_id) {
        currentSessionId.value = response.data.data.session_id
      }

      // 提取 token 用量
      if (response.data.data.token_usage) {
        contextUsage.value = response.data.data.token_usage
      }

      return response.data.data
    } catch (error) {
      // 用户主动取消 — 静默返回 null, 不记日志不抛异常
      if (axios.isCancel(error)) return null
      console.error('Failed to send message:', error)
      throw error
    } finally {
      loading.value = false
    }
  }

  /** T2: SSE 流式发送消息 — 用 fetch + ReadableStream 消费 /chat/stream。
   *  onEvent 回调在每条 SSE 事件到达时调用，由调用方 (ChatWorkspace) 处理 UI 更新。
   *  返回 Promise<void> — 流结束或出错时 resolve。 */
  async function sendMessageStream(
    message: string,
    context: any,
    sessionId: string | null,
    attachmentIds: number[] | undefined,
    llmId: number | string | null,
    reeditMessageId: number | undefined,
    signal: AbortSignal,
    onEvent: (event: StreamEvent) => void,
  ): Promise<void> {
    isStreaming.value = true
    try {
      const body: any = {
        message,
        context,
        session_id: sessionId || currentSessionId.value,
      }
      if (attachmentIds && attachmentIds.length > 0) {
        body.attachment_ids = attachmentIds
      }
      if (llmId) {
        body.llm_id = llmId
      }
      if (reeditMessageId) {
        body.reedit_message_id = reeditMessageId
      }

      const response = await fetch('/api/copilot/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal,
      })

      if (!response.ok) {
        const err = await response.json().catch(() => ({ error: 'Request failed' }))
        throw new Error(err.error || err.message || `HTTP ${response.status}`)
      }

      const reader = response.body!.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })

        // SSE 帧以 \n\n 分隔
        const parts = buffer.split('\n\n')
        buffer = parts.pop() || ''  // 最后一段可能不完整

        for (const part of parts) {
          const lines = part.split('\n')
          for (const line of lines) {
            if (line.startsWith('data: ')) {
              try {
                const event: StreamEvent = JSON.parse(line.slice(6))
                onEvent(event)
              } catch (e) {
                console.warn('[SSE] 解析事件失败:', line.slice(0, 80))
              }
            }
          }
        }
      }
    } finally {
      isStreaming.value = false
    }
  }

  function newSession() {
    currentSessionId.value = null
    messages.value = []
    contextUsage.value = null
    attachments.value = []
  }

  async function deleteAllSessions(source?: string) {
    try {
      const params: Record<string, any> = {}
      if (source) params.source = source
      const response = await axios.delete('/api/copilot/sessions', { params })
      const deleted = response.data?.data?.deleted ?? 0
      sessions.value = []
      if (currentSessionId.value) {
        newSession()
      }
      return deleted
    } catch (error) {
      console.error('Failed to delete all sessions:', error)
      throw error
    }
  }

  async function exportSessions(source?: string) {
    try {
      const params: Record<string, any> = {}
      if (source) params.source = source
      const response = await axios.get('/api/copilot/sessions/export', { params })
      const data = response.data?.data
      if (!data?.sessions?.length) {
        return null
      }
      // 触发浏览器下载
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      const ts = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
      const label = source || 'all'
      a.download = `lport-sessions-${label}-${ts}.json`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      return data
    } catch (error) {
      console.error('Failed to export sessions:', error)
      throw error
    }
  }

  async function deleteSession(sessionId: string) {
    try {
      await axios.delete(`/api/copilot/sessions/${sessionId}`)

      if (currentSessionId.value === sessionId) {
        newSession()
      }

      sessions.value = sessions.value.filter(s => s.id !== sessionId)
    } catch (error) {
      console.error('Failed to delete session:', error)
      throw error
    }
  }

  async function updateSessionTitle(sessionId: string, title: string) {
    try {
      const response = await axios.patch(`/api/copilot/sessions/${sessionId}`, {
        title
      })

      const session = sessions.value.find(s => s.id === sessionId)
      if (session) {
        session.title = title
      }

      return response.data.data
    } catch (error) {
      console.error('Failed to update session title:', error)
      throw error
    }
  }

  function addMessage(message: CopilotMessage) {
    messages.value.push(message)
  }

  function clearMessages() {
    messages.value = []
    contextUsage.value = null
  }

  function setCurrentSession(sessionId: string | null) {
    currentSessionId.value = sessionId
  }

  async function createSession(sessionId: string, title: string = '新对话', engineType?: string, workflowMode?: string, metadata?: Record<string, any>) {
    try {
      const response = await axios.post('/api/copilot/sessions', {
        session_id: sessionId,
        title,
        engine_type: engineType,
        workflow_mode: workflowMode,
        metadata,
      })
      return response.data.data
    } catch (error) {
      console.error('Failed to create session:', error)
    }
  }

  async function compressSession(sessionId: string) {
    compressing.value = true
    try {
      const response = await axios.post(`/api/copilot/sessions/${sessionId}/compress`)
      return response.data.data
    } catch (error) {
      console.error('Failed to compress session:', error)
      throw error
    } finally {
      compressing.value = false
    }
  }

  async function saveMessage(sessionId: string, role: string, content: string) {
    try {
      await axios.post(`/api/copilot/sessions/${sessionId}/messages`, {
        role,
        content
      })
    } catch (error) {
      console.error('Failed to save message:', error)
    }
  }

  // ── 附件 ──

  async function loadAttachments(sessionId?: string) {
    const sid = sessionId || currentSessionId.value
    if (!sid) return
    loadingAttachments.value = true
    try {
      const response = await axios.get(`/api/copilot/sessions/${sid}/attachments`)
      attachments.value = Array.isArray(response.data?.data) ? response.data.data : []
    } catch (error) {
      console.error('Failed to load attachments:', error)
      attachments.value = []
    } finally {
      loadingAttachments.value = false
    }
  }

  async function uploadAttachment(sessionId: string, file: File, kind: 'doc' | 'image', enableVlm: boolean = false) {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('kind', kind)
    if (enableVlm) {
      formData.append('enable_vlm', 'true')
    }

    const response = await fetch(`/api/copilot/sessions/${sessionId}/attachments`, {
      method: 'POST',
      body: formData,
      headers: {
        'Authorization': `Bearer ${localStorage.getItem('token') || ''}`,
      },
    })

    if (!response.ok) {
      const err = await response.json().catch(() => ({ error: 'Upload failed' }))
      throw new Error(err.error || err.message || 'Upload failed')
    }

    const data = await response.json()
    const attachment = data.data
    if (attachment) {
      attachments.value.push(attachment)
    }
    return attachment
  }

  async function deleteAttachment(sessionId: string, attachmentId: number) {
    await axios.delete(`/api/copilot/sessions/${sessionId}/attachments/${attachmentId}`)
    attachments.value = attachments.value.filter(a => a.id !== attachmentId)
  }

  return {
    // State
    currentSessionId,
    sessions,
    messages,
    loading,
    loadingSessions,
    loadingMessages,
    compressing,
    isStreaming,
    contextUsage,
    attachments,
    loadingAttachments,
    // Getters
    hasSession,
    sessionCount,
    messageCount,
    currentSession,
    // Actions
    loadSessions,
    loadSessionMessages,
    sendMessage,
    sendMessageStream,
    newSession,
    deleteSession,
    deleteAllSessions,
    exportSessions,
    updateSessionTitle,
    addMessage,
    clearMessages,
    compressSession,
    setCurrentSession,
    createSession,
    saveMessage,
    loadAttachments,
    uploadAttachment,
    deleteAttachment,
  }
})
