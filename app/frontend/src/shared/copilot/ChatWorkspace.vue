<!-- shared/copilot/ChatWorkspace.vue — 共享 AI 对话工作区 (pipeline / creative 两域共用) -->
<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import axios from 'axios'
import CopilotHeader from '@/shared/copilot/CopilotHeader.vue'
import MessageList from '@/shared/copilot/MessageList.vue'
import CommandInput from '@/shared/copilot/CommandInput.vue'
import ContextUsageBar from '@/shared/copilot/ContextUsageBar.vue'
import AttachmentBar from '@/shared/copilot/AttachmentBar.vue'
import { useSessionStore, type ToolProgress, type StreamEvent } from '@/stores/useSessionStore'
import { useVlmStore } from '@/stores/useVlmStore'
import { useSettings } from '@/features/settings/composables/useSettings'
import { useLoadingStages } from '@/features/pipeline/composables/useLoadingStages'
import type { ChatMessage, ProposalChange, BlueprintBlock, BlueprintMutations } from '@/shared/copilot/types'
import { parseBlueprintBlock } from '@/shared/copilot/blueprintParser'
import { Activity, X, Trash2, Loader, FileText, Pencil, Globe, Paperclip, Download } from 'lucide-vue-next'
import { useNotify } from '@/composables/useNotify'
import { useChatCache } from '@/shared/copilot/composables/useChatCache'
import type { Attachment } from '@/shared/copilot/AttachmentBar.vue'

interface Props {
  /** 对话域: pipeline → 管线编辑器顾问, creative → 创作工作台顾问 */
  domain?: 'pipeline' | 'creative'
  /** 页面作用域: 同一 domain 下按页面分会话槽 (如 text:xxx)。为空则沿用 domain 单槽兼容旧缓存 */
  scope?: string
  /** 上下文信息 (透传给 POST /api/copilot/chat), 结构随 domain 不同 */
  chatContext?: Record<string, any>
  /** 上下文状态摘要文本 (显示在输入框上方) */
  contextSummary?: string
  /** 欢迎区定制（透传 MessageList，默认老文案） */
  welcomeTitle?: string
  welcomeDesc?: string
  welcomeHints?: string[]
  /** 输入框占位（默认老文案） */
  inputPlaceholder?: string
}

interface Emits {
  (e: 'focus-node', nodeId: string): void
  /** 用户确认应用参数修改 — 父组件（RightDockContainer 等）处理 */
  (e: 'apply-changes', changes: Record<string, any>, templateId?: string): void
  /** 用户确认应用拓扑变更 — 父组件 (RightDockContainer / PipelineView) 处理 */
  (e: 'apply-blueprint', mutations: BlueprintMutations): void
}

const props = withDefaults(defineProps<Props>(), {
  domain: 'pipeline',
  scope: '',
})
/** 页面跟随键: domain + scope 复合, 页面切到哪会话跟到哪 */
const scopeTag = computed(() => (props.scope || '').trim().replace(/[^\w:-]+/g, '_') || 'main')
const cacheKey = computed(() => (props.scope || '').trim() ? `${props.domain}:${scopeTag.value}` : props.domain)
const emit = defineEmits<Emits>()

const store = useSessionStore()
const vlmStore = useVlmStore()
const chatCache = useChatCache()
const {
  aiConfigs, vlmConfigs,
  loadAIConfigs, loadVLMConfigs,
  setDefaultAIConfig, setDefaultVLMConfig,
  deactivateAIConfig, deactivateVLMConfig,
} = useSettings()
const notify = useNotify()

const activeLlmId = computed(() => {
  const active = aiConfigs.value.find((c: any) => c.enabled)
  return active?.id ?? null
})

// ── LLM/VLM 切换（乐观更新，支持点击已激活项取消勾选）──
function handleSwitchLlm(id: number | string) {
  const target = aiConfigs.value.find((c: any) => c.id === id)
  if (target?.enabled) {
    // 点击已激活项 → 取消激活
    aiConfigs.value = aiConfigs.value.map((c: any) => ({ ...c, enabled: false }))
    deactivateAIConfig(id)
  } else {
    // 点击未激活项 → 激活
    aiConfigs.value = aiConfigs.value.map((c: any) => ({ ...c, enabled: c.id === id }))
    setDefaultAIConfig(id)
  }
}

function handleSwitchVlm(id: number | string) {
  const target = vlmConfigs.value.find((c: any) => c.id === id)
  if (target?.enabled) {
    vlmConfigs.value = vlmConfigs.value.map((c: any) => ({ ...c, enabled: false }))
    deactivateVLMConfig(id)
  } else {
    vlmConfigs.value = vlmConfigs.value.map((c: any) => ({ ...c, enabled: c.id === id }))
    setDefaultVLMConfig(id)
  }
}

onMounted(() => {
  loadAIConfigs()
  loadVLMConfigs()

  // 尝试从 localStorage 恢复上次会话（瞬时展示，后台刷新）
  const cached = chatCache.load(cacheKey.value)
  if (cached && cached.sessionId) {
    store.messages = cached.messages
    store.setCurrentSession(cached.sessionId)
    // ⚠️ 不恢复 contextUsage: cache_hit/miss 是 LLM API 级临时指标，
    // 持久化恢复会展示上轮调用的过期数据，且与当前会话无关。

    // 后台从服务器刷新最新数据（不阻塞 UI）
    store.loadSessionMessages(cached.sessionId).catch(() => {
      // 网络失败 → 缓存数据已展示，静默
    })
  }

  // ── 标签页可见性 & 页面卸载监听 ──
  document.addEventListener('visibilitychange', handleVisibilityChange)
  window.addEventListener('pagehide', handlePageHide)
})

// 自动保存到 localStorage（防抖 500ms）
let saveTimer: ReturnType<typeof setTimeout> | null = null
watch(
  () => [store.messages, store.currentSessionId, store.contextUsage] as const,
  () => {
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = setTimeout(() => {
      chatCache.save(cacheKey.value, store.currentSessionId, store.messages, store.contextUsage)
    }, 500)
  },
  { deep: true },
)

// —— 页面跟随: scope 变化时存旧槽、载新槽会话 ——
watch(
  () => cacheKey.value,
  async (newKey, oldKey) => {
    if (newKey === oldKey) return
    // 存旧槽
    if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
    try { chatCache.save(oldKey, store.currentSessionId, store.messages, store.contextUsage) } catch { /* 忽略 */ }
    // 中止旧流, 避免写回新会话
    abortController.value?.abort()
    loading.value = false
    activeTools.value = []
    streamingMsgId.value = null
    if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
    inputText.value = ''
    // 载新槽
    const cached = chatCache.load(newKey)
    if (cached && cached.sessionId) {
      store.messages = cached.messages
      store.setCurrentSession(cached.sessionId)
      store.loadSessionMessages(cached.sessionId).catch(() => {})
    } else {
      clearPendingFiles()
      store.newSession()
    }
  },
)

// ---- 本地状态 ----
const inputText = ref('')
const webSearchEnabled = ref(false)
const loading = ref(false)
const loadingStage = ref('')
const loadingElapsed = ref(0)
const loadingStages = useLoadingStages(loadingStage, loadingElapsed)
const { currentPhase } = loadingStages
const showSessionList = ref(false)
const editingSessionId = ref<string | null>(null)
const editingTitle = ref('')
/** 取消正在进行的 LLM 请求 */
const abortController = ref<AbortController | null>(null)
// ── T2 流式状态 ──
/** 当前正在执行的工具列表 */
const activeTools = ref<ToolProgress[]>([])
/** 独立计时器 — 从发送消息开始每秒递增，done/error 时清除 */
let elapsedTimer: ReturnType<typeof setInterval> | null = null
/** 最后一次 SSE 事件到达时间 — 用于检测标签页后台切换导致的流中断 */
const lastSseEventTs = ref(0)
/** 标签页可见性检查延迟定时器 */
let visibilityCheckTimer: ReturnType<typeof setTimeout> | null = null
/** 标记恢复已触发 — 阻止原始流的错误回调添加重复错误消息 */
const recovered = ref(false)
/** T2 Step 2: 流式文本消息 ID — chunk 到来时创建/追加，done/error/stop 时清理 */
const streamingMsgId = ref<string | null>(null)
// ---- 从 store 派生 ----
const session = computed(() => store.currentSession)
const messages = computed<ChatMessage[]>(() =>
  store.messages.map(m => ({
    ...m,
    type: (m as any).type || 'text',
  }))
)

// ---- 发送消息 ----
async function sendMessage(quickReplyText?: string) {
  const text = (quickReplyText ?? inputText.value).trim()
  const hasPending = pendingFiles.value.length > 0
  // 至少要有文字或待发送文件之一, 且不在加载中
  if ((!text && !hasPending) || loading.value) return

  // ── 0. 斜杠命令拦截 (/clear /compact /help 不经过 LLM) ──
  if (text === '/clear') { await handleClearCommand(); return }
  if (text === '/compact') { await handleCompactCommand(); return }
  if (text === '/help') { handleHelpCommand(); return }
  // /search /draw 仍然发送到后端（由 _detect_command 路由到对应模式）

  // 确保有活跃会话
  if (!store.currentSessionId) {
    const sid = `${props.domain}_${scopeTag.value}_${Date.now()}`
    try {
      const defaultTitle = props.domain === 'pipeline' ? '管线对话' : '创作对话'
      await store.createSession(sid, defaultTitle)
      store.setCurrentSession(sid)
    } catch (e) {
      console.error('Failed to create session:', e)
      return
    }
  }

  // ── 1. 先上传 pending 文件 (本轮刚添加的资料) ──
  const uploadedIds: number[] = []
  let hasImages = false
  if (hasPending && store.currentSessionId) {
    attachmentUploading.value = true
    const filesToUpload = [...pendingFiles.value]
    for (let i = 0; i < filesToUpload.length; i++) {
      const file = filesToUpload[i]
      const ext = file.name.split('.').pop()?.toLowerCase() || ''
      const isDoc = ['txt', 'md', 'csv', 'docx', 'xlsx', 'pdf'].includes(ext)
      const kind: 'doc' | 'image' = isDoc ? 'doc' : 'image'
      if (kind === 'image') hasImages = true
      // 多文件时显示上传进度
      if (filesToUpload.length > 1) {
        loadingStage.value = `正在上传资料 (${i + 1}/${filesToUpload.length})...`
      } else {
        loadingStage.value = '正在上传资料...'
      }
      try {
        const attachment = await store.uploadAttachment(store.currentSessionId, file, kind, enableVlm.value)
        if (attachment?.id) {
          uploadedIds.push(attachment.id)
        }
      } catch (e: any) {
        console.error('Failed to upload pending file:', e)
        notify.error(`${file.name} 上传失败: ${e.message || '未知错误'}`)
      }
    }
    clearPendingFiles()
    attachmentUploading.value = false
  }

  // ── 2. 组装用户消息文本 ──
  // 如果有附件，自动在消息末尾追加资料引用提示
  let messageText = text
  if (uploadedIds.length > 0 && !text) {
    // 用户只发了附件没打字 → 生成默认消息
    messageText = '请查看我上传的资料'
  }

  // 添加用户消息
  const userMsg = {
    id: `msg_${Date.now()}`,
    role: 'user' as const,
    content: messageText,
    timestamp: Date.now(),
  }
  store.addMessage(userMsg)
  if (!quickReplyText) inputText.value = ''

  // ── 开始加载: T2 由 SSE 事件驱动阶段文本，不再启动假计时器 ──
  loading.value = true
  loadingStage.value = hasImages && enableVlm.value ? '正在准备...' : '正在思考...'
  loadingElapsed.value = 0
  // 独立计时器 — 每秒递增 loadingElapsed
  elapsedTimer = setInterval(() => { loadingElapsed.value++ }, 1000)

  // 组装 context (全部视为客户端自述, 仅用于 prompt 注入)
  const context = {
    domain: props.domain,
    web_search_enabled: webSearchEnabled.value,
    ...(props.chatContext || {}),
  }

  // 创建 AbortController — 用户点击"取消"时中止请求
  const ac = new AbortController()
  abortController.value = ac

  // 清空上一轮流式状态
  activeTools.value = []
  streamingMsgId.value = null

  try {
    // ── T2: SSE 流式对话 ──
    await store.sendMessageStream(
      messageText, context, null,
      uploadedIds.length > 0 ? uploadedIds : undefined,
      activeLlmId.value, undefined, ac.signal,
      (event: StreamEvent) => {
        lastSseEventTs.value = Date.now()  // 每次事件到达更新时间戳
        switch (event.type) {
          case 'heartbeat':
            // keep-alive 帧 — 仅更新时间戳, 无 UI 动作
            break

          case 'section':
            // 阶段文本实时更新 → LoadingIndicator 展示
            loadingStage.value = event.section
            break

          case 'tool_start':
            // ── 保留工具调用前的流式文本, 标记为「思考过程」折叠显示 ──
            if (streamingMsgId.value) {
              const sidx = store.messages.findIndex(m => m.id === streamingMsgId.value)
              if (sidx >= 0) {
                store.messages[sidx] = {
                  ...store.messages[sidx],
                  thinkingPhase: true,
                }
              }
              streamingMsgId.value = null
            }
            // 新增工具进度卡
            activeTools.value.push({
              tool: event.tool,
              args: event.args || {},
              status: 'running',
            })
            break

          case 'tool_end': {
            // 更新匹配的工具卡状态
            const endIdx = activeTools.value.findIndex(
              t => t.tool === event.tool && t.status === 'running'
            )
            if (endIdx >= 0) {
              activeTools.value[endIdx] = {
                ...activeTools.value[endIdx],
                status: 'done',
                resultPreview: event.result_preview || '',
              }
            }
            break
          }

          case 'tool_error': {
            // 更新匹配的工具卡为错误状态
            const errIdx = activeTools.value.findIndex(
              t => t.tool === event.tool && t.status === 'running'
            )
            if (errIdx >= 0) {
              activeTools.value[errIdx] = {
                ...activeTools.value[errIdx],
                status: 'error',
                error: event.error || '未知错误',
              }
            }
            break
          }

          case 'chunk':
            // ── T2 Step 2: 增量构建回复文本 ──
            if (!streamingMsgId.value) {
              // 首个 chunk → 创建流式消息骨架
              const msgId = `msg_${Date.now()}_stream`
              streamingMsgId.value = msgId
              store.addMessage({
                id: msgId,
                role: 'assistant',
                content: event.text || '',
                type: 'text',
                timestamp: Date.now(),
              })
            } else {
              // 后续 chunk → 追加到已有流式消息
              const msg = store.messages.find(m => m.id === streamingMsgId.value)
              if (msg) {
                msg.content += (event.text || '')
              }
            }
            break

          case 'done': {
            // 流结束 — 如果有流式消息则补元数据，否则新建
            let aiMsg: ChatMessage
            if (streamingMsgId.value) {
              const existing = store.messages.find(m => m.id === streamingMsgId.value)
              if (existing) {
                aiMsg = existing as ChatMessage
                // 用服务端正式 message_id 替换临时 id
                if (event.message_id) {
                  aiMsg.id = String(event.message_id)
                }
                if (event.search_results?.length > 0) {
                  aiMsg.searchResults = event.search_results
                }
                // IR 意图数据
                if (event.ir_data) {
                  aiMsg.ir_data = event.ir_data
                }
                // ::blueprint 解析
                const bpParsed = parseBlueprintBlock(aiMsg.content)
                if (bpParsed.blueprint) {
                  aiMsg.blueprint = bpParsed.blueprint
                  aiMsg.content = bpParsed.cleanContent
                  const idx = store.messages.findIndex((m: any) => m.id === aiMsg.id)
                  if (idx >= 0) {
                    store.messages[idx] = { ...aiMsg }
                  }
                }
                streamingMsgId.value = null
              }
            }
            if (!aiMsg!) {
              // 无流式消息 (纯工具调用等) → 添加最终 AI 回复
              aiMsg = {
                id: event.message_id ? String(event.message_id) : `msg_${Date.now()}_ai`,
                role: 'assistant',
                content: event.reply || '(no response)',
                type: 'text',
                timestamp: Date.now(),
              }
              if (event.search_results?.length > 0) {
                aiMsg.searchResults = event.search_results
              }
              // IR 意图数据 (v1.1: 非流式路径也需携带 ir_data，修复 /draw 按钮不出现)
              if (event.ir_data) {
                aiMsg.ir_data = event.ir_data
              }
              store.addMessage(aiMsg)

              // ::blueprint 解析
              const bpParsed2 = parseBlueprintBlock(aiMsg.content)
              if (bpParsed2.blueprint) {
                aiMsg.blueprint = bpParsed2.blueprint
                aiMsg.content = bpParsed2.cleanContent
                const idx2 = store.messages.findIndex((m: any) => m.id === aiMsg.id)
                if (idx2 >= 0) {
                  store.messages[idx2] = { ...aiMsg }
                }
              }
            }

            // 更新 session_id
            if (event.session_id) {
              store.setCurrentSession(event.session_id)
            }

            // 更新 token 用量
            if (event.token_usage) {
              store.contextUsage = event.token_usage
            }

            if (event.tool_fallback) {
              notify.warning('当前模型不支持工具调用，已切换为纯文本对话')
            }
            if (event.vlm_unavailable) {
              notify.warning('VLM 未配置，请在系统设置中配置 VLM 后重试')
            }
            break
          }

          case 'error':
            // 流错误 — 清理流式消息
            streamingMsgId.value = null
            store.addMessage({
              id: `msg_${Date.now()}_err`,
              role: 'assistant',
              content: `[错误] ${event.error || '请求失败'}`,
              timestamp: Date.now(),
            })
            break
        }
      },
    )
  } catch (e: any) {
    // 已通过 recoverStream 处理 → 跳过重复错误消息
    if (recovered.value) return
    // 用户主动取消 — 静默返回
    if (e?.name === 'AbortError' || e?.code === 'ERR_CANCELED') return
    // 结构化错误展示
    const errDetail = e?.message || '请求失败'
    store.addMessage({
      id: `msg_${Date.now()}_err`,
      role: 'assistant' as const,
      content: `[错误] ${errDetail}`,
      timestamp: Date.now(),
    })
  } finally {
    loading.value = false
    activeTools.value = []
    streamingMsgId.value = null
    if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
    loadingStages.stop()
    abortController.value = null
    recovered.value = false  // 重置恢复标记
  }
}

// ── 斜杠命令处理 ──

/** 清空当前会话并创建新会话（/clear 命令与顶栏清空按钮共用） */
async function clearCurrentSession() {
  // 有请求在跑先中止，避免旧流把消息写回新会话
  abortController.value?.abort()
  loading.value = false
  activeTools.value = []
  streamingMsgId.value = null
  if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
  inputText.value = ''
  try {
    if (store.currentSessionId) {
      await store.deleteSession(store.currentSessionId)
    }
  } catch (e) {
    console.error('Failed to delete session:', e)
  }
  // 创建新会话
  store.newSession()
  const sid = `${props.domain}_${scopeTag.value}_${Date.now()}`
  try {
    const defaultTitle = props.domain === 'pipeline' ? '管线对话' : '创作对话'
    await store.createSession(sid, defaultTitle)
    store.setCurrentSession(sid)
  } catch (e) {
    console.error('Failed to create new session:', e)
  }
  store.addMessage({
    id: `msg_${Date.now()}_sys`,
    role: 'assistant',
    content: '会话已清空，开始新对话。',
    timestamp: Date.now(),
  })
}

/** /clear — 清空当前会话并创建新会话 */
async function handleClearCommand() {
  await clearCurrentSession()
}

/** /compact — 压缩当前会话上下文 */
async function handleCompactCommand() {
  inputText.value = ''
  const sid = store.currentSessionId
  if (!sid) {
    store.addMessage({
      id: `msg_${Date.now()}_sys`,
      role: 'assistant',
      content: '当前没有活跃会话，无需压缩。',
      timestamp: Date.now(),
    })
    return
  }
  try {
    const result = await store.compressSession(sid)
    store.addMessage({
      id: `msg_${Date.now()}_sys`,
      role: 'assistant',
      content: `上下文已压缩：${result.summarized_messages ?? '?'} 条消息总结为摘要，保留最近 ${result.short_term_kept ?? 2} 轮。`,
      timestamp: Date.now(),
    })
  } catch (e: any) {
    store.addMessage({
      id: `msg_${Date.now()}_sys`,
      role: 'assistant',
      content: `压缩失败：${e?.message || '未知错误'}`,
      timestamp: Date.now(),
    })
  }
}

/** /help — 显示可用命令列表 */
function handleHelpCommand() {
  store.addMessage({
    id: `msg_${Date.now()}_sys`,
    role: 'assistant',
    content: `**可用命令**

| 命令 | 说明 |
|------|------|
| \`/search <关键词>\` | 查询资料库（标签/角色/画师） |
| \`/draw <描述>\` | 强制进入创作模式，直接构建意图创作器 |
| \`/clear\` | 清空对话，开始新会话 |
| \`/compact\` | 压缩上下文，总结历史消息节省 token |
| \`/help\` | 显示此帮助信息 |

输入 \`/\` 可查看命令提示。`,
    timestamp: Date.now(),
  })
  inputText.value = ''
}

/** 用户点击"取消" — 中止正在进行的 LLM 请求 */
function handleStop() {
  abortController.value?.abort()
  loading.value = false
  activeTools.value = []
  streamingMsgId.value = null
  if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
}

// ── 标签页可见性变化处理 ──
// 修复: 用户切换标签页/应用后, 浏览器可能挂起 ReadableStream,
// 导致 SSE 流中断且未持久化的消息丢失。
// 策略: 隐藏时立即刷缓存; 恢复可见时检测流是否在后台死亡, 从后端重载消息。

/** 标签页隐藏时强制刷缓存 — 绕过防抖, 确保最后状态落盘 */
function flushCacheNow() {
  if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
  chatCache.save(cacheKey.value, store.currentSessionId, store.messages, store.contextUsage)
}

/** 从服务端重载消息以恢复可能已完成的 AI 回复。
 *  指数退避重试 — agent 工具调用可能持续 2-3 分钟，一次性检查 DB 时消息
 *  大概率尚未落库。退避窗口: 0s → 3s → 6s → 12s → 24s → 48s → 60s → 60s ≈ 213s */
async function recoverStream() {
  if (!store.currentSessionId) return
  recovered.value = true
  const oldMsgCount = store.messages.length

  // 指数退避重试序列，覆盖 agent 最多 10 轮工具调用的时间窗口
  const backoffs = [0, 3000, 6000, 12000, 24000, 48000, 60000, 60000]

  for (let i = 0; i < backoffs.length; i++) {
    if (i > 0) {
      loadingStage.value = `正在恢复连接... (${i}/${backoffs.length - 1})`
      await new Promise(r => setTimeout(r, backoffs[i]))
    }

    // 用户可能已手动取消或切换会话
    if (!loading.value || !store.currentSessionId) return

    try {
      await store.loadSessionMessages(store.currentSessionId)
      if (store.messages.length > oldMsgCount) {
        // ✅ 后端已持久化 AI 回复 → 恢复成功
        loading.value = false
        activeTools.value = []
        streamingMsgId.value = null
        if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
        abortController.value?.abort()
        abortController.value = null
        return
      }
    } catch {
      // 网络不可达 → 继续重试
    }
  }

  // 所有重试均未恢复 → 友好提示
  streamingMsgId.value = null
  store.addMessage({
    id: `msg_${Date.now()}_recover`,
    role: 'assistant',
    content: '[提示] 连接在后台中断，回复可能未完成。请稍后刷新页面或重新发送。',
    timestamp: Date.now(),
  })
  loading.value = false
  activeTools.value = []
  if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
  abortController.value?.abort()
  abortController.value = null
}

function handleVisibilityChange() {
  if (document.hidden) {
    // 标签页被隐藏 → 立即持久化
    flushCacheNow()
  } else {
    // 标签页恢复可见 → 检测流是否在后台中断
    if (loading.value) {
      // 等待短暂时间, 看流是否恢复 — 如果还活着, 应很快有新事件
      if (visibilityCheckTimer) clearTimeout(visibilityCheckTimer)
      visibilityCheckTimer = setTimeout(() => {
        visibilityCheckTimer = null
        // 仅检查 loading (不要求 isStreaming) — 浏览器可能在后台已静默断开 stream
        if (loading.value && Date.now() - lastSseEventTs.value > 20000) {
          // 超过 20s 无事件 → 流在后台已断 (心跳 7s, 2× 容差)
          recoverStream()
        }
      }, 5000)
    }
  }
}

function handlePageHide() {
  // 页面卸载前 (关闭/导航离开) 最终持久化
  flushCacheNow()
}

// ---- 会话管理 ----
async function toggleSessionList() {
  if (showSessionList.value) {
    showSessionList.value = false
    return
  }
  // 加载会话列表
  try {
    await store.loadSessions(1, 20, props.domain)
  } catch (e) {
    console.error('Failed to load sessions:', e)
  }
  showSessionList.value = true
}

async function switchSession(sessionId: string) {
  try {
    clearPendingFiles()
    store.clearMessages()
    await store.loadSessionMessages(sessionId)
    store.setCurrentSession(sessionId)
    store.loadAttachments(sessionId)
    showSessionList.value = false
  } catch (e) {
    console.error('Failed to switch session:', e)
  }
}

async function deletePipelineSession(sessionId: string, event: Event) {
  event.stopPropagation()
  if (!await notify.confirm('删除会话', '确定要删除这个会话吗？')) return
  try {
    await store.deleteSession(sessionId)
    // 如果删除的是当前会话，清空
    if (store.currentSessionId === sessionId) {
      clearPendingFiles()
      store.newSession()
      inputText.value = ''
    }
  } catch (e) {
    console.error('Failed to delete session:', e)
  }
}

async function deleteAllSessions() {
  if (!await notify.confirm(
    '删除全部会话',
    `确定要删除当前域 (${props.domain}) 下的全部 ${store.sessions.length} 个会话吗？此操作不可撤销。`
  )) return
  try {
    const count = await store.deleteAllSessions(props.domain)
    clearPendingFiles()
    store.newSession()
    inputText.value = ''
    showSessionList.value = false
  } catch (e) {
    console.error('Failed to delete all sessions:', e)
  }
}

async function exportSessions() {
  try {
    const data = await store.exportSessions(props.domain)
    if (!data || !data.sessions?.length) {
      // 静默 — 无会话时不触发下载
      return
    }
  } catch (e) {
    console.error('Failed to export sessions:', e)
  }
}

function startRename(sessionId: string, currentTitle: string, event: Event) {
  event.stopPropagation()
  editingSessionId.value = sessionId
  editingTitle.value = currentTitle
}

async function saveRename(sessionId: string) {
  const newTitle = editingTitle.value.trim()
  if (!newTitle || newTitle === store.sessions.find(s => s.id === sessionId)?.title) {
    editingSessionId.value = null
    editingTitle.value = ''
    return
  }
  try {
    await store.updateSessionTitle(sessionId, newTitle)
  } catch (e) {
    console.error('Failed to rename session:', e)
  }
  editingSessionId.value = null
  editingTitle.value = ''
}

function cancelRename() {
  editingSessionId.value = null
  editingTitle.value = ''
}

async function newSession() {
  clearPendingFiles()
  store.newSession()
  chatCache.clear(cacheKey.value)
  inputText.value = ''
  showSessionList.value = false
}

// ── 待上传资料 (staged locally, uploaded on send) ──

const attachmentUploading = ref(false)
const attachmentFileInput = ref<HTMLInputElement | null>(null)
const ALLOWED_ATTACH_EXTS = '.txt,.md,.csv,.docx,.xlsx,.pdf,.png,.jpg,.jpeg,.webp,.gif,.bmp'

/** 用户已选择但尚未发送的文件 (本地暂存, 紧贴输入框展示) */
const pendingFiles = ref<File[]>([])
/** 图片类 pending 文件的 object URL (用于缩略图预览) */
const pendingPreviews = ref<Record<string, string>>({})
/** 全局 VLM 开关 (从全局 store 读取) */
const enableVlm = computed(() => vlmStore.vlmEnabled)

function triggerAttachmentUpload() {
  if (!store.currentSessionId) {
    const sid = `pipeline_${Date.now()}`
    store.createSession(sid, '管线对话').then(() => {
      store.setCurrentSession(sid)
    }).catch((e) => {
      console.error('Failed to create session for upload:', e)
    })
  }
  attachmentFileInput.value?.click()
}

function handleAttachmentFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  // 检查是否重复 (by name + size)
  const dup = pendingFiles.value.find(f => f.name === file.name && f.size === file.size)
  if (dup) {
    notify.warning('该文件已在待发送列表中')
    if (input) input.value = ''
    return
  }

  pendingFiles.value.push(file)

  // 图片类生成 object URL 用于缩略图
  const ext = file.name.split('.').pop()?.toLowerCase() || ''
  const imageExts = ['png', 'jpg', 'jpeg', 'webp', 'gif', 'bmp']
  if (imageExts.includes(ext)) {
    pendingPreviews.value[file.name] = URL.createObjectURL(file)
  }

  if (input) input.value = ''
}

function removePendingFile(index: number) {
  const file = pendingFiles.value[index]
  if (!file) return
  // 清理 object URL
  const url = pendingPreviews.value[file.name]
  if (url) {
    URL.revokeObjectURL(url)
    delete pendingPreviews.value[file.name]
  }
  pendingFiles.value.splice(index, 1)
}

function clearPendingFiles() {
  // 清理所有 object URL
  for (const url of Object.values(pendingPreviews.value)) {
    URL.revokeObjectURL(url)
  }
  pendingPreviews.value = {}
  pendingFiles.value = []
}

// 组件卸载时清理 object URL + 中止进行中的请求 + 清除定时器 + 最终持久化
onUnmounted(() => {
  clearPendingFiles()
  abortController.value?.abort()
  if (saveTimer) clearTimeout(saveTimer)
  if (elapsedTimer) { clearInterval(elapsedTimer); elapsedTimer = null }
  if (visibilityCheckTimer) clearTimeout(visibilityCheckTimer)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  window.removeEventListener('pagehide', handlePageHide)
  // 最终强制保存 — 确保卸载前状态落盘
  flushCacheNow()
})

async function handleAttachmentDelete(attachmentId: number) {
  if (!store.currentSessionId) return
  try {
    await store.deleteAttachment(store.currentSessionId, attachmentId)
    notify.success('已删除')
  } catch (e: any) {
    notify.error(`删除失败: ${e.message || '未知错误'}`)
  }
}

// ── 压缩会话 ──
const compressing = computed(() => store.compressing)
const contextUsage = computed(() => store.contextUsage)

async function handleCompress() {
  if (!store.currentSessionId) return
  if (
    !(await notify.confirm(
      '压缩会话',
      '将压缩早期对话历史以释放上下文空间。这可能会丢失一些细节信息。'
    ))
  )
    return
  try {
    const result = await store.compressSession(store.currentSessionId)
    notify.success(`压缩完成：已总结 ${result.summarized_messages} 条消息`)
  } catch (e) {
    notify.error('压缩失败')
  }
}

// ── ::proposal 事件处理 ──

/** 用户确认应用参数修改 → 转为 Record 并向上 emit */
function handleApplyProposal(changes: ProposalChange[], templateId?: string) {
  const record: Record<string, any> = {}
  for (const ch of changes) {
    record[ch.field] = ch.new
  }
  emit('apply-changes', record, templateId)
}

/** 用户拒绝参数修改 — 仅日志 (MessageList 已更新自身状态) */
function handleRejectProposal(_messageId: string) {
  // 无需额外处理, MessageList 已标记为 rejected
}

// ── ::blueprint 拓扑变更事件处理 ──

/** 用户确认应用拓扑变更 → 向上 emit */
function handleApplyBlueprint(mutations: BlueprintMutations) {
  emit('apply-blueprint', mutations)
}

/** 用户拒绝拓扑变更 — 更新消息状态 */
function handleRejectBlueprint(messageId: string) {
  const idx = store.messages.findIndex((m: any) => m.id === messageId)
  if (idx >= 0 && store.messages[idx].blueprint) {
    const updated = { ...store.messages[idx], blueprint: { ...store.messages[idx].blueprint!, status: 'rejected' as const } }
    store.messages[idx] = updated
  }
}

/** 用户提交修改意见 → 发送新消息让 agent 重新提议 */
function handleRefineProposal(messageId: string, feedback: string) {
  const message = `请调整你刚才的参数修改建议：${feedback}`
  sendMessage(message)
}

// ── IR 意图编辑器事件处理 ──

/** 暂存单个维度的编辑 (本地 pending, 不持久化) */
function handleSaveIrDimension(messageId: string, dimKey: string, text: string) {
  const idx = store.messages.findIndex((m: any) => m.id === messageId)
  if (idx < 0) return
  const msg = store.messages[idx] as ChatMessage
  const pending = { ...(msg.ir_editor_pending || {}) }
  pending[dimKey] = text
  store.messages[idx] = { ...msg, ir_editor_pending: pending }
}

/** 撤销单个维度的 pending 编辑 */
function handleRevertIrDimension(messageId: string, dimKey: string) {
  const idx = store.messages.findIndex((m: any) => m.id === messageId)
  if (idx < 0) return
  const msg = store.messages[idx] as ChatMessage
  if (!msg.ir_editor_pending) return
  const pending = { ...msg.ir_editor_pending }
  delete pending[dimKey]
  store.messages[idx] = { ...msg, ir_editor_pending: pending }
}

/** Flush 所有 pending 编辑到后端 */
async function handleFlushIr(messageId: string) {
  const idx = store.messages.findIndex((m: any) => m.id === messageId)
  if (idx < 0 || !store.currentSessionId) return
  const msg = store.messages[idx] as ChatMessage
  if (!msg.ir_editor_pending || Object.keys(msg.ir_editor_pending).length === 0) return

  try {
    const result = await import('@/core/api/copilot').then(m =>
      m.flushIrDimensions(store.currentSessionId!, msg.ir_editor_pending!)
    )
    // 更新 IR 数据
    if (result?.ir) {
      store.messages[idx] = { ...msg, ir_data: result.ir, ir_editor_pending: undefined }
    }
    notify.success('叙事已更新')
  } catch (e: any) {
    notify.error(`更新失败: ${e.message || '未知错误'}`)
  }
}

/** 撤销所有 pending 编辑 */
function handleRevertAllIr(messageId: string) {
  const idx = store.messages.findIndex((m: any) => m.id === messageId)
  if (idx < 0) return
  const msg = store.messages[idx] as ChatMessage
  store.messages[idx] = { ...msg, ir_editor_pending: undefined }
}

/** 将 IR 发送给下游翻译工具 */
function handleSendIrToTool(messageId: string, toolKey: string) {
  const toolLabels: Record<string, string> = {
    sdxl: 'SDXL 标签提示词',
    flux: 'Flux 自然语言',
    cloud: '云端导演提示词',
  }
  const label = toolLabels[toolKey] || toolKey
  const message = `请使用当前的创作蓝图 (IR) 生成 ${label}`
  sendMessage(message)
}

async function handleReedit({ messageId, content }: { messageId: string; content: string }) {
  // 编辑消息并重新发送: 裁剪该消息之后的历史, 更新消息内容, 重新调用 LLM
  const context = {
    web_search_enabled: webSearchEnabled.value,
    ...((props as any).chatContext || (props as any).context || {}),
  }
  // 获取当前活跃的 LLM ID
  const llmId = activeLlmId.value
  try {
    const resp = await store.sendMessage(
      content, context, store.currentSessionId,
      undefined, llmId, undefined,
      Number(messageId)  // reeditMessageId
    )
    if (resp) {
      store.addMessage({
        id: String(resp.message_id || Date.now()),
        role: 'assistant',
        content: resp.reply || '',
        timestamp: Date.now(),
      })
    }
  } catch (e: any) {
    if (e?.name === 'CanceledError') return
    store.addMessage({
      id: 'err-' + Date.now(),
      role: 'assistant',
      content: `发送失败: ${e?.message || 'Unknown error'}`,
      timestamp: Date.now(),
    })
  }
}

// ---- Dev Entry: focus-node (仅开发测试) ----
function devFocusNode() {
  // 开发态测试: 触发第一个画布节点的高亮
  emit('focus-node', '')
}

// ---- 暴露 ----
defineExpose({ devFocusNode })
</script>

<template>
  <div class="chat-workspace">
    <!-- 会话标题栏 -->
    <CopilotHeader
      :current-session="session"
      title=""
      :llm-configs="aiConfigs"
      :vlm-configs="vlmConfigs"
      @new-session="newSession"
      @clear-session="clearCurrentSession"
      @open-session-list="toggleSessionList"
      @update-title="(t) => store.updateSessionTitle(store.currentSessionId!, t)"
      @switch-llm="handleSwitchLlm"
      @switch-vlm="handleSwitchVlm"
    />

    <!-- 领域上下文卡片 -->
    <div v-if="contextSummary" class="pipeline-context">
      <div class="context-header">
        <Activity :size="14" />
        <span>{{ domain === 'pipeline' ? '当前管线' : '当前参数单' }}</span>
      </div>
      <div class="context-items">
        <span class="context-stat">{{ contextSummary }}</span>
      </div>
    </div>

    <!-- 上下文用量指示器 -->
    <ContextUsageBar
      v-if="contextUsage"
      :used="contextUsage.used"
      :total="contextUsage.total"
      :percentage="contextUsage.percentage"
      :loading="loading"
      :compressing="compressing"
      :cache-hit-tokens="contextUsage.cache_hit_tokens || 0"
      :cache-miss-tokens="contextUsage.cache_miss_tokens || 0"
      @compress="handleCompress"
    />

    <!-- 资料档案栏 — 仅当前会话存在且已加载附件时才展示 -->
    <AttachmentBar
      v-if="store.currentSessionId && store.attachments.length > 0"
      :attachments="store.attachments"
      :loading="store.loadingAttachments"
      :session-id="store.currentSessionId"
      @delete="handleAttachmentDelete"
    />

    <!-- 消息列表 -->
    <MessageList
      :messages="messages"
      :loading="loading"
      :loading-stage="loadingStage"
      :loading-elapsed="loadingElapsed"
      :loading-phase="currentPhase"
      :session-id="store.currentSessionId"
      :active-tools="activeTools"
      :welcome-title="props.welcomeTitle"
      :welcome-desc="props.welcomeDesc"
      :welcome-hints="props.welcomeHints"
      @open-intent="() => {}"
      @stop="handleStop"
      @focus-node="(id) => emit('focus-node', id)"
      @send="sendMessage"
      @apply-proposal="handleApplyProposal"
      @reject-proposal="handleRejectProposal"
      @refine-proposal="handleRefineProposal"
      @reedit="handleReedit"
      @apply-blueprint="handleApplyBlueprint"
      @reject-blueprint="handleRejectBlueprint"
      @save-ir-dimension="handleSaveIrDimension"
      @revert-ir-dimension="handleRevertIrDimension"
      @flush-ir="handleFlushIr"
      @revert-all-ir="handleRevertAllIr"
      @send-ir-to-tool="handleSendIrToTool"
    />

    <!-- 待发送资料 (紧贴输入框, DeepSeek 风格) -->
    <div v-if="pendingFiles.length > 0" class="pending-attachments">
      <div
        v-for="(file, i) in pendingFiles"
        :key="file.name + file.size"
        class="pending-chip"
      >
        <!-- 图片缩略图 / 文档图标 -->
        <img
          v-if="pendingPreviews[file.name]"
          :src="pendingPreviews[file.name]"
          class="pending-thumb"
          :alt="file.name"
        />
        <FileText v-else :size="16" class="pending-icon-doc" />
        <span class="pending-name">{{ file.name }}</span>
        <button class="pending-remove" @click="removePendingFile(i)" title="移除">
          <X :size="12" />
        </button>
      </div>
    </div>

    <!-- 输入工具栏 -->
    <div class="input-toolbar">
      <button
        class="toolbar-btn"
        :disabled="attachmentUploading"
        @click="triggerAttachmentUpload"
      >
        <Loader v-if="attachmentUploading" :size="14" class="spin" />
        <Paperclip v-else :size="14" />
        <span>上传资料</span>
      </button>
      <input
        ref="attachmentFileInput"
        type="file"
        :accept="ALLOWED_ATTACH_EXTS"
        class="file-input-hidden"
        @change="handleAttachmentFileChange"
      />
      <button
        :class="['toolbar-btn', 'toolbar-toggle', { active: webSearchEnabled }]"
        :disabled="loading"
        @click="webSearchEnabled = !webSearchEnabled"
      >
        <Globe :size="14" />
        <span>{{ webSearchEnabled ? '已开启搜索' : '联网搜索' }}</span>
      </button>
    </div>

    <!-- 输入行 -->
    <div class="input-row">
      <CommandInput
        v-model="inputText"
        :disabled="loading"
        :placeholder="props.inputPlaceholder || '输入消息... (Enter 发送, Shift+Enter 换行)'"
        @send="sendMessage"
      />
    </div>

    <!-- 会话历史列表 (overlay) -->
    <div v-if="showSessionList" class="session-list-overlay" @click.self="showSessionList = false">
      <div class="session-list-panel">
        <div class="session-list-header">
          <h3>会话历史</h3>
          <div class="session-list-header-actions">
            <button
              class="header-action-btn"
              title="导出全部会话"
              :disabled="store.sessions.length === 0"
              @click="exportSessions"
            ><Download :size="15" /></button>
            <button
              class="header-action-btn header-action-btn--danger"
              title="删除全部会话"
              :disabled="store.sessions.length === 0"
              @click="deleteAllSessions"
            ><Trash2 :size="15" /></button>
            <button class="close-btn" @click="showSessionList = false"><X :size="16" /></button>
          </div>
        </div>
        <div class="session-list-body">
          <div v-if="store.loadingSessions" class="list-state">加载中...</div>
          <div v-else-if="store.sessions.length === 0" class="list-state">暂无历史会话</div>
          <div v-else class="session-items">
            <div
              v-for="s in store.sessions"
              :key="s.id"
              :class="['session-row', { active: s.id === store.currentSessionId }]"
              @click="switchSession(s.id)"
            >
              <div class="session-row-info">
                <input
                  v-if="editingSessionId === s.id"
                  v-model="editingTitle"
                  class="session-row-input"
                  @click.stop
                  @keyup.enter="saveRename(s.id)"
                  @keyup.esc="cancelRename"
                  @blur="saveRename(s.id)"
                  autofocus
                />
                <span v-else class="session-row-title">{{ s.title || '未命名' }}</span>
                <span class="session-row-time">{{ new Date(s.updated_at).toLocaleString('zh-CN', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) }}</span>
              </div>
              <div class="session-row-actions">
                <button class="session-row-edit" @click="(e) => startRename(s.id, s.title || '未命名', e)" title="重命名">
                  <Pencil :size="14" />
                </button>
                <button class="session-row-del" @click="(e) => deletePipelineSession(s.id, e)" title="删除">
                  <Trash2 :size="14" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chat-workspace {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--color-bg-primary);
  position: relative;
}

.pipeline-context {
  margin: 10px 16px;
  padding: 10px 12px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-border-default);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.context-header {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--color-brand-primary);
}

.context-items {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.context-stat {
  font-size: 12px;
  color: var(--color-text-secondary);
}

/* ---- 会话历史列表（右侧贴边抽屉） ---- */
.session-list-overlay {
  position: absolute;
  inset: 0;
  z-index: 100;
  background: rgba(0, 0, 0, 0.4);
  display: flex;
  align-items: stretch;
  justify-content: flex-end;
}

.session-list-panel {
  width: 320px;
  max-width: 86%;
  height: 100%;
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-default);
  border-top: none;
  border-right: none;
  border-bottom: none;
  box-shadow: -12px 0 40px rgba(0, 0, 0, 0.35);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.session-list-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 16px;
  border-bottom: 1px solid var(--color-border-subtle);
  flex-shrink: 0;
}

.session-list-header h3 {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin: 0;
}

.close-btn {
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.close-btn:hover {
  background: var(--color-bg-input);
  color: var(--color-text-primary);
}

.session-list-header-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.header-action-btn {
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.15s, color 0.15s;
}

.header-action-btn:hover:not(:disabled) {
  background: var(--color-bg-input);
  color: var(--color-text-primary);
}

.header-action-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.header-action-btn--danger:hover:not(:disabled) {
  background: rgba(220, 38, 38, 0.12);
  color: #dc2626;
}

.session-list-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.list-state {
  text-align: center;
  padding: 32px 16px;
  color: var(--color-text-tertiary);
  font-size: 13px;
}

.session-items {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.session-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}

.session-row:hover {
  background: var(--color-bg-input);
}

.session-row.active {
  background: var(--color-brand-primary-soft);
}

.session-row-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.session-row-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-row-time {
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.session-row-del {
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
  flex-shrink: 0;
}

.session-row-del:hover {
  background: rgba(255, 107, 107, 0.15);
  color: var(--color-danger);
}

.session-row-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
  opacity: 0;
  transition: opacity 0.15s;
}

.session-row:hover .session-row-actions {
  opacity: 1;
}

.session-row-edit {
  width: 28px;
  height: 28px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s;
  flex-shrink: 0;
}

.session-row-edit:hover {
  background: var(--color-bg-input);
  color: var(--color-brand-primary);
}

.session-row-input {
  width: 100%;
  padding: 2px 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--color-text-primary);
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-default);
  border-radius: 4px;
  outline: none;
}

.session-row-input:focus {
  border-color: var(--color-brand-primary);
}

/* ── 待发送资料 (紧贴输入框, DeepSeek 风格) ── */
.pending-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 0 16px 8px;
}

.pending-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 8px 4px 4px;
  background: var(--color-bg-input);
  border: 1px solid var(--color-border-subtle);
  border-radius: 8px;
  font-size: 12px;
  color: var(--color-text-primary);
  max-width: 220px;
  transition: background 0.15s;
}

.pending-chip:hover {
  background: var(--color-bg-elevated);
}

.pending-thumb {
  width: 28px;
  height: 28px;
  border-radius: 4px;
  object-fit: cover;
  flex-shrink: 0;
}

.pending-icon-doc {
  flex-shrink: 0;
  color: var(--color-text-tertiary);
}

.pending-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.pending-remove {
  width: 20px;
  height: 20px;
  background: transparent;
  border: none;
  color: var(--color-text-tertiary);
  cursor: pointer;
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  padding: 0;
  transition: all 0.15s;
}

.pending-remove:hover {
  background: rgba(255, 107, 107, 0.15);
  color: var(--color-danger);
}

/* ── 输入工具栏 ── */
.input-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 2px 8px 2px;
}

.toolbar-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  font-size: 12px;
  font-weight: 500;
  color: var(--color-text-secondary);
  background: var(--color-bg-elevated);
  border: 1px solid var(--color-border-subtle);
  border-radius: 20px;
  cursor: pointer;
  transition: all 0.18s ease;
  user-select: none;
  white-space: nowrap;
}

.toolbar-btn:hover:not(:disabled) {
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft, rgba(99, 102, 241, 0.08));
  border-color: var(--color-brand-primary-border, rgba(99, 102, 241, 0.25));
}

.toolbar-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.toolbar-toggle.active {
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft, rgba(99, 102, 241, 0.14));
  border-color: var(--color-brand-primary-border, rgba(99, 102, 241, 0.35));
  font-weight: 600;
}

/* ── 输入行 ── */
.input-row {
  display: flex;
  align-items: center;
}

.input-row :deep(.command-input) {
  flex: 1;
  min-width: 0;
}

.input-row :deep(.input-textarea) {
  border-radius: 10px;
}

.file-input-hidden {
  display: none;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
