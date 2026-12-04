// stores/stewardActivityStore.ts
// /agent 对话的跨页面活动状态。这里刻意使用模块级单例，而不是 Pinia：
// SSE 流由 AgentView 持有，浮窗在 App 层挂载；两者必须共享同一份瞬时活动，
// 不能因为组件重新挂载或 store 初始化时机不同而各拿一份。

import { computed, reactive } from 'vue'

export type StewardActivityStatus = 'idle' | 'running' | 'done' | 'error'

interface ActivityState {
  status: StewardActivityStatus
  sessionId: string | null
  hint: string
  preview: string
  startedAt: number
  finishedAt: number
  toolCount: number
  lastTool: string
  approvalCount: number
  error: string
  unread: boolean
  foreground: boolean
}

const RUNTIME_KEY = '__lportStewardActivityRuntime'

interface ActivityRuntime {
  state: ActivityState
  controller: AbortController | null
}

const globalScope = (typeof window !== 'undefined' ? window : globalThis) as unknown as Record<string, unknown>

function createRuntime(): ActivityRuntime {
  return {
    state: reactive<ActivityState>({
      status: 'idle',
      sessionId: null,
      hint: '',
      preview: '',
      startedAt: 0,
      finishedAt: 0,
      toolCount: 0,
      lastTool: '',
      approvalCount: 0,
      error: '',
      unread: false,
      foreground: false,
    }),
    controller: null,
  }
}

// AgentView 在异步路由 chunk 里，Dock 在主包；构建器可能把本模块拆成两份。
// 把瞬时任务状态挂到 window 上，保证两条 chunk 永远读写同一份 runtime。
const runtime = (globalScope[RUNTIME_KEY] as ActivityRuntime | undefined) ?? createRuntime()
if (!globalScope[RUNTIME_KEY]) globalScope[RUNTIME_KEY] = runtime
const state = runtime.state

const running = computed(() => state.status === 'running')
const visible = computed(() => running.value
  || ((state.status === 'done' || state.status === 'error') && state.unread))

function resetState() {  state.status = 'idle'
  state.sessionId = null
  state.hint = ''
  state.preview = ''
  state.startedAt = 0
  state.finishedAt = 0
  state.toolCount = 0
  state.lastTool = ''
  state.approvalCount = 0
  state.error = ''
  state.unread = false
}

function begin(controller: AbortController, activeSessionId: string | null = null): boolean {
  if (running.value && runtime.controller && !runtime.controller.signal.aborted) return false
  runtime.controller = controller
  state.status = 'running'
  state.sessionId = activeSessionId
  state.hint = '正在读取 L-Port 状态'
  state.preview = ''
  state.startedAt = Date.now()
  state.finishedAt = 0
  state.toolCount = 0
  state.lastTool = ''
  state.approvalCount = 0
  state.error = ''
  state.unread = false
  return true
}

function setSession(id: string | null) {
  if (id) state.sessionId = id
}

function setHint(text: string) {
  if (running.value) state.hint = text
}

function noteTool(label: string) {
  state.toolCount += 1
  state.lastTool = label
  state.hint = `正在调用 ${label}`
}

function appendPreview(text: string) {
  if (!running.value || !text) return
  state.preview = `${state.preview}${text}`.slice(-180)
  state.hint = '正在生成回复'
}

function noteApproval(token: string) {
  if (token) state.approvalCount += 1
}

function complete(finalSessionId: string | null, reply = '') {
  if (finalSessionId) state.sessionId = finalSessionId
  if (reply) state.preview = reply.slice(-180)
  state.status = 'done'
  state.finishedAt = Date.now()
  state.hint = '本轮已完成'
  runtime.controller = null
  state.unread = !state.foreground
}

function fail(message: string) {
  state.status = 'error'
  state.finishedAt = Date.now()
  state.error = message
  state.hint = '执行失败'
  runtime.controller = null
  state.unread = !state.foreground
}

function stop() {
  runtime.controller?.abort()
  runtime.controller = null
  resetState()
}

function markRead() {
  state.unread = false
}

function dismiss() {
  if (running.value) return
  resetState()
}

function setForeground(value: boolean) {
  state.foreground = value
  if (value) state.unread = false
}

export const stewardActivity = {
  get status() {
    return state.status
  },
  get sessionId() {
    return state.sessionId
  },
  get hint() {
    return state.hint
  },
  get preview() {
    return state.preview
  },
  get startedAt() {
    return state.startedAt
  },
  get finishedAt() {
    return state.finishedAt
  },
  get toolCount() {
    return state.toolCount
  },
  get lastTool() {
    return state.lastTool
  },
  get approvalCount() {
    return state.approvalCount
  },
  get error() {
    return state.error
  },
  get unread() {
    return state.unread
  },
  get foreground() {
    return state.foreground
  },
  get running() {
    return running.value
  },
  get visible() {
    return visible.value
  },
  begin,
  setSession,
  setHint,
  noteTool,
  appendPreview,
  noteApproval,
  complete,
  fail,
  stop,
  markRead,
  dismiss,
  setForeground,
  reset: resetState,
}

export function useStewardActivityStore() {
  return stewardActivity
}
