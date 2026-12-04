<template>
  <div
    v-if="ready"
    class="agent-orb-shell"
    :class="{ 'is-open': expanded, 'is-dragging': dragging }"
    :style="{ left: `${pos.x}px`, top: `${pos.y}px` }"
  >
    <section
      v-if="expanded"
      class="agent-float-panel"
      :class="`anchor-x-${anchorX}`"
      :style="panelStyle"
      role="dialog"
      aria-label="青汐 Agent 浮窗"
    >
        <header class="float-head" title="拖动浮窗" @pointerdown="beginDrag($event, 'panel')">
          <div class="float-id">
            <span class="float-avatar">
              <img v-if="avatar && !avatarError" :src="avatar" alt="" draggable="false" @error="avatarError = true" />
              <span v-else aria-hidden="true">汐</span>
              <i class="float-avatar-dot" :class="`is-${displayStatus}`" aria-hidden="true" />
            </span>
            <span class="float-name">
              <b>青汐</b>
              <small>L-Port 资源管家 / STEWARD 001</small>
            </span>
          </div>
          <div class="float-head-actions">
            <span class="float-state" :class="`is-${displayStatus}`">{{ statusText }}</span>
            <button
              class="float-collapse"
              type="button"
              title="缩起浮窗"
              aria-label="缩起浮窗"
              @click.stop="collapse"
            >﹀</button>
          </div>
        </header>

        <div ref="bodyEl" class="float-body" @scroll="onBodyScroll">
          <div v-if="pendingCount > 0" class="float-pending">
            <span><i aria-hidden="true" />{{ pendingCount }} 个操作待确认</span>
            <button type="button" @click="openAgent">去确认</button>
          </div>

          <div v-if="!previewTurns.length" class="float-empty">
            <p>{{ activity.running || sending ? '青汐正在处理一个任务' : '有什么想做的？' }}</p>
            <span>{{ activity.running || sending ? '完成后可以在这里继续对话。' : '查模型、看队列、清理资源，直接和青汐说。' }}</span>
            <div v-if="!activity.running && !sending" class="float-hints">
              <button v-for="hint in hints" :key="hint" type="button" @click="draft = hint">{{ hint }}</button>
            </div>
          </div>

          <div v-for="(turn, index) in previewTurns" :key="`${turn.ts}-${index}`" class="float-turn">
            <p class="float-q">{{ turn.q }}</p>
            <div class="float-a" :class="`is-${turn.status}`">
              <template v-if="displayText(turn.a)">{{ displayText(turn.a) }}</template>
              <span v-else-if="turn.status === 'running'" class="float-typing" aria-label="正在思考">
                <i /><i /><i />
              </span>
              <span v-else class="float-muted">等待回复…</span>
            </div>
          </div>

          <p v-if="loadError" class="float-error">{{ loadError }}</p>
        </div>

        <div v-if="sending || activity.running" class="float-live">
          <span class="float-live-pulse" aria-hidden="true" />
          <span class="float-live-text">{{ liveText }}</span>
          <button v-if="canStop" type="button" class="float-stop" @click="stopRun">停止</button>
        </div>

        <form class="float-composer" @submit.prevent="send">
          <textarea
            ref="composerEl"
            v-model="draft"
            rows="1"
            :placeholder="sending || activity.running ? '青汐正在运行…' : '和青汐说…'"
            :disabled="sending || activity.running"
            aria-label="和青汐说"
            @input="resizeComposer"
            @keydown.enter.exact.prevent="send"
          />
          <button
            class="float-send"
            type="submit"
            :disabled="!canSend"
            :title="canSend ? '发送' : activity.running ? '等青汐完成当前任务' : '说点什么'"
            aria-label="发送"
          >↑</button>
        </form>

        <footer class="float-foot">
          <button type="button" class="float-open" @click="openAgent">
            <span>打开完整 Agent</span>
            <span aria-hidden="true">↗</span>
          </button>
          <span class="float-key" :title="sessionId || '新会话'">{{ sessionTitle || '新会话' }}</span>
        </footer>
      </section>

    <button
      class="agent-orb"
      :class="[`is-${displayStatus}`, { 'is-open': expanded }]"
      type="button"
      :title="orbTitle"
      :aria-label="orbTitle"
      @pointerdown="beginDrag($event, 'orb')"
      @click="onOrbClick"
    >
      <span v-if="activity.running || sending" class="orb-pulse" aria-hidden="true" />
      <img v-if="avatar && !avatarError" :src="avatar" alt="" draggable="false" @error="avatarError = true" />
      <span v-else class="orb-fallback" aria-hidden="true">汐</span>
      <span class="orb-dot" aria-hidden="true" />
      <span v-if="pendingCount" class="orb-badge" aria-hidden="true">{{ pendingCount > 9 ? '9+' : pendingCount }}</span>
      <span class="orb-drag-hint" aria-hidden="true">⠿</span>
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  DEFAULT_STEWARD_PROFILE,
  createStewardDraftSession,
  getStewardApprovals,
  getStewardMessages,
  getStewardProfile,
  getStewardSessions,
  streamStewardChat,
  type StewardMessage,
  type StewardSession,
  type StewardStreamEvent,
} from '@/core/api/steward'
import { useStewardActivityStore } from '@/stores/stewardActivityStore'

type DisplayStatus = 'idle' | 'running' | 'done' | 'error' | 'pending'
type TurnStatus = 'running' | 'done' | 'error' | 'stopped'

interface FloatTurn {
  q: string
  a: string
  status: TurnStatus
  ts: number
}

interface DragState {
  kind: 'orb' | 'panel'
  startX: number
  startY: number
  originX: number
  originY: number
  moved: boolean
}

const props = withDefaults(defineProps<{ right?: number; bottom?: number }>(), {
  right: 24,
  bottom: 24,
})

const POS_KEY = 'lport.agent.orb.pos.v1'
const LAST_SESSION_KEY = 'lport.agent.last-session.v1'
const ORB_SIZE = 54
const MIN_GAP = 12
const PANEL_WIDTH = 330
const PANEL_HEIGHT = 420
const HINTS = ['看看运行队列', '盘点模型目录', '检查这台机器']
const PENDING_REFRESH_MS = 30_000

const router = useRouter()
const activity = useStewardActivityStore()

const avatar = ref(DEFAULT_STEWARD_PROFILE.avatar_url)
const avatarError = ref(false)
const ready = ref(false)
const expanded = ref(false)
const dragging = ref(false)
const pos = ref({ x: 0, y: 0 })
const panelW = ref(PANEL_WIDTH)
const panelH = ref(PANEL_HEIGHT)
const anchorX = ref<'left' | 'right'>('right')
const bodyEl = ref<HTMLElement | null>(null)
const composerEl = ref<HTMLTextAreaElement | null>(null)
const stickToBottom = ref(true)

const sessionId = ref('')
const sessionTitle = ref('')
const turns = ref<FloatTurn[]>([])
const draft = ref('')
const sending = ref(false)
const activeAbort = ref<AbortController | null>(null)
const loadError = ref('')
const pendingCount = ref(0)
const liveHint = ref('')

let hydrateSeq = 0
let pendingTimer: number | undefined
let suppressOrbClick = false
let drag: DragState | null = null

const hints = HINTS

const panelStyle = computed<Record<string, string>>(() => ({
  width: `${panelW.value}px`,
  height: `${panelH.value}px`,
  ...(anchorX.value === 'right' ? { right: '0px' } : { left: '0px' }),
  bottom: '0px',
}))

const displayStatus = computed<DisplayStatus>(() => {
  if (sending.value || activity.running) return 'running'
  if (activity.status === 'error') return 'error'
  if (pendingCount.value > 0) return 'pending'
  if (activity.status === 'done') return 'done'
  return 'idle'
})

const statusText = computed(() => {
  if (sending.value && !activity.running) return '正在接上…'
  if (pendingCount.value > 0) return `${pendingCount.value} 个待确认`
  if (activity.running) return '正在思考'
  if (activity.status === 'done') return '已完成'
  if (activity.status === 'error') return '运行失败'
  return '待命'
})

const liveText = computed(() => {
  if (sending.value && !activity.running) return '正在接上青汐…'
  if (activity.running) return liveHint.value || activity.hint || '青汐正在处理'
  return ''
})

const orbTitle = computed(() => {
  if (expanded.value) return '缩起青汐浮窗；拖动可移动'
  if (pendingCount.value > 0) return `青汐有 ${pendingCount.value} 个待确认操作，点击展开`
  if (activity.running) return '青汐正在处理，点击展开'
  if (activity.status === 'done') return '青汐已完成，点击查看'
  if (activity.status === 'error') return '青汐运行失败，点击查看'
  return '打开青汐浮窗'
})

const canStop = computed(() => Boolean(activeAbort.value) || activity.running)
const canSend = computed(() => Boolean(draft.value.trim()) && !sending.value && !activity.running)
const previewTurns = computed(() => turns.value.slice(-3))

function readPos(): { x: number; y: number } | null {
  try {
    const value = JSON.parse(localStorage.getItem(POS_KEY) || 'null') as { x?: unknown; y?: unknown } | null
    if (value && Number.isFinite(value.x) && Number.isFinite(value.y)) {
      return { x: Number(value.x), y: Number(value.y) }
    }
  } catch {
    // 隐私模式下位置记忆失效，不影响浮球可用。
  }
  return null
}

function savePos() {
  try {
    localStorage.setItem(POS_KEY, JSON.stringify(pos.value))
  } catch {
    // ignore
  }
}

function readLastSession(): string {
  try {
    return localStorage.getItem(LAST_SESSION_KEY) || ''
  } catch {
    return ''
  }
}

function rememberSession(id: string) {
  try {
    if (id) localStorage.setItem(LAST_SESSION_KEY, id)
  } catch {
    // ignore
  }
}

function measurePanel() {
  panelW.value = Math.min(PANEL_WIDTH, Math.max(220, window.innerWidth - 24))
  panelH.value = Math.min(PANEL_HEIGHT, Math.max(240, window.innerHeight - 24))
}

function clampPos(x: number, y: number) {
  const width = window.innerWidth
  const height = window.innerHeight
  let minX = MIN_GAP
  let maxX = width - ORB_SIZE - MIN_GAP
  let minY = MIN_GAP
  let maxY = height - ORB_SIZE - MIN_GAP

  if (expanded.value) {
    if (anchorX.value === 'right') minX = Math.max(minX, panelW.value - ORB_SIZE + MIN_GAP)
    else maxX = Math.min(maxX, width - panelW.value - MIN_GAP)
    minY = Math.max(minY, panelH.value - ORB_SIZE + MIN_GAP)
  }

  if (minX > maxX) minX = Math.max(MIN_GAP, width - ORB_SIZE - MIN_GAP)
  if (minY > maxY) minY = Math.max(MIN_GAP, height - ORB_SIZE - MIN_GAP)
  return {
    x: Math.min(Math.max(x, minX), Math.max(minX, maxX)),
    y: Math.min(Math.max(y, minY), Math.max(minY, maxY)),
  }
}

function initPosition() {
  measurePanel()
  const saved = readPos()
  if (saved) {
    pos.value = clampPos(saved.x, saved.y)
  } else {
    pos.value = clampPos(
      window.innerWidth - props.right - ORB_SIZE,
      window.innerHeight - props.bottom - ORB_SIZE,
    )
  }
  ready.value = true
}

function updateAnchor() {
  anchorX.value = pos.value.x + ORB_SIZE / 2 >= window.innerWidth / 2 ? 'right' : 'left'
}

function formatTurnTime(value?: string | null): number {
  const parsed = value ? Date.parse(value) : Number.NaN
  return Number.isFinite(parsed) ? parsed : Date.now()
}

function messagesToTurns(messages: StewardMessage[]): FloatTurn[] {
  const result: FloatTurn[] = []
  let pending: FloatTurn | null = null

  for (const message of messages) {
    if (message.role === 'user') {
      if (pending) result.push(pending)
      pending = {
        q: message.content,
        a: '',
        status: 'done',
        ts: formatTurnTime(message.created_at),
      }
      continue
    }
    if (message.role !== 'assistant') continue
    if (!pending) continue
    pending.a = message.content
    pending.status = 'done'
    result.push(pending)
    pending = null
  }
  if (pending) result.push(pending)
  return result.slice(-6)
}

async function loadMessages(id: string) {
  const messages = await getStewardMessages(id)
  turns.value = messagesToTurns(messages.filter((item) => item.role === 'user' || item.role === 'assistant'))
  const last = turns.value[turns.value.length - 1]
  if (last && !last.a && activity.running && activity.sessionId === id) {
    last.status = 'running'
    last.a = activity.preview
  }
}

function sortedSessions(rows: StewardSession[]): StewardSession[] {
  return [...rows].sort((a, b) => {
    const left = Date.parse(b.updated_at || b.created_at || '')
    const right = Date.parse(a.updated_at || a.created_at || '')
    return (Number.isFinite(left) ? left : 0) - (Number.isFinite(right) ? right : 0)
  })
}

async function hydrate() {
  const seq = ++hydrateSeq
  loadError.value = ''
  try {
    const rows = sortedSessions(await getStewardSessions())
    if (seq !== hydrateSeq) return
    const preferred = activity.sessionId || readLastSession()
    const row = rows.find((item) => item.id === preferred) || rows[0]
    if (!row) {
      sessionId.value = ''
      sessionTitle.value = ''
      turns.value = []
      return
    }
    sessionId.value = row.id
    sessionTitle.value = row.title || ''
    await loadMessages(row.id)
    await loadPending()
    await nextTick()
    scrollBottom(true)
  } catch {
    if (seq === hydrateSeq) loadError.value = '对话暂时读不到，稍后再试。'
  }
}

function defaultSessionId(): string {
  const random = typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID().replace(/-/g, '').slice(0, 16)
    : Math.random().toString(36).slice(2, 18).padEnd(16, '0')
  return `steward_orb_${random}`
}

async function ensureSession(): Promise<boolean> {
  if (sessionId.value) return true
  try {
    const session = await createStewardDraftSession(defaultSessionId(), '新对话')
    sessionId.value = session.id
    sessionTitle.value = session.title || '新对话'
    turns.value = []
    rememberSession(session.id)
    return true
  } catch {
    loadError.value = '新建会话失败，后端未起？'
    return false
  }
}

function displayText(text: string) {
  return String(text || '')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '[图片]')
    .replace(/^ATTACH:.*$/gm, '')
    .replace(/^#+\s*/gm, '')
    .replace(/[*_`>]/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

function onBodyScroll() {
  const el = bodyEl.value
  if (!el) return
  stickToBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 28
}

function scrollBottom(force = false) {
  nextTick(() => {
    const el = bodyEl.value
    if (el && (force || stickToBottom.value)) el.scrollTop = el.scrollHeight
  })
}

function resizeComposer() {
  nextTick(() => {
    const el = composerEl.value
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(96, Math.max(38, el.scrollHeight))}px`
  })
}

async function loadPending() {
  try {
    pendingCount.value = (await getStewardApprovals(sessionId.value || undefined, 'pending')).length
  } catch {
    // 审批数量不可用时保留上一次值，不阻断对话。
  }
}

async function refreshSessionTitle() {
  if (!sessionId.value) return
  try {
    const rows = await getStewardSessions()
    const row = rows.find((item) => item.id === sessionId.value)
    if (row?.title) sessionTitle.value = row.title
  } catch {
    // ignore
  }
}

function openPanel() {
  if (!ready.value || expanded.value) return
  measurePanel()
  updateAnchor()
  expanded.value = true
  pos.value = clampPos(pos.value.x, pos.value.y)
  stickToBottom.value = true
  activity.markRead()
  void hydrate()
  void loadPending()
  nextTick(() => {
    scrollBottom(true)
    resizeComposer()
  })
}

function collapse() {
  expanded.value = false
}

function toggle() {
  if (expanded.value) collapse()
  else openPanel()
}

function onOrbClick() {
  if (suppressOrbClick) {
    suppressOrbClick = false
    return
  }
  toggle()
}

function openAgent() {
  const target = activity.sessionId || sessionId.value
  if (target) rememberSession(target)
  activity.markRead()
  void router.push({
    path: '/agent',
    query: target ? { session: target } : {},
  })
}

function beginDrag(event: PointerEvent, kind: 'orb' | 'panel') {
  if (event.button !== 0 || !ready.value) return
  if (kind === 'panel' && (event.target as HTMLElement)?.closest('button, textarea, input')) return
  if (kind === 'panel') event.preventDefault()
  drag = {
    kind,
    startX: event.clientX,
    startY: event.clientY,
    originX: pos.value.x,
    originY: pos.value.y,
    moved: false,
  }
  window.addEventListener('pointermove', onDragMove, { passive: false })
  window.addEventListener('pointerup', onDragEnd, { once: true })
  window.addEventListener('pointercancel', onDragEnd, { once: true })
}

function onDragMove(event: PointerEvent) {
  if (!drag) return
  const dx = event.clientX - drag.startX
  const dy = event.clientY - drag.startY
  if (!drag.moved && Math.hypot(dx, dy) > 6) {
    drag.moved = true
    dragging.value = true
  }
  if (!drag.moved) return
  event.preventDefault()
  pos.value = clampPos(drag.originX + dx, drag.originY + dy)
}

function onDragEnd() {
  if (!drag) return
  const moved = drag.moved
  const kind = drag.kind
  drag = null
  dragging.value = false
  window.removeEventListener('pointermove', onDragMove)
  window.removeEventListener('pointerup', onDragEnd)
  window.removeEventListener('pointercancel', onDragEnd)
  if (!moved) {
    if (kind === 'orb') suppressOrbClick = false
    return
  }
  savePos()
  if (kind === 'orb') {
    suppressOrbClick = true
    window.setTimeout(() => { suppressOrbClick = false }, 0)
  }
}

function onResize() {
  measurePanel()
  pos.value = clampPos(pos.value.x, pos.value.y)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && expanded.value) collapse()
}

function toolLabel(tool: string): string {
  return tool.replace(/^mcp__lport-steward__/, '').replace(/_/g, ' ')
}

async function send() {
  const text = draft.value.trim()
  if (!text || sending.value || activity.running) return
  if (!(await ensureSession())) return

  const controller = new AbortController()
  if (!activity.begin(controller, sessionId.value)) {
    loadError.value = '青汐正在处理另一个任务，稍后再发。'
    return
  }
  activeAbort.value = controller
  sending.value = true
  loadError.value = ''
  liveHint.value = ''
  stickToBottom.value = true

  const turn: FloatTurn = { q: text, a: '', status: 'running', ts: Date.now() }
  turns.value.push(turn)
  draft.value = ''
  resizeComposer()
  scrollBottom(true)

  let receivedDone = false

  const handleEvent = (event: StewardStreamEvent) => {
    if (event.type === 'section') {
      liveHint.value = event.section
      activity.setHint(event.section)
      return
    }
    if (event.type === 'tool_start') {
      const label = toolLabel(event.tool)
      liveHint.value = `正在调用 ${label}`
      activity.noteTool(label)
      return
    }
    if (event.type === 'tool_end') {
      liveHint.value = '工具结果已返回'
      activity.setHint('工具结果已返回')
      return
    }
    if (event.type === 'tool_error') {
      liveHint.value = '工具调用失败'
      activity.setHint('工具调用失败')
      return
    }
    if (event.type === 'approval') {
      activity.noteApproval(event.approval.token)
      void loadPending()
      return
    }
    if (event.type === 'chunk') {
      turn.a = `${turn.a}${event.text}`
      liveHint.value = ''
      activity.appendPreview(event.text)
      scrollBottom()
      return
    }
    if (event.type === 'done') {
      receivedDone = true
      turn.a = event.reply || turn.a
      turn.status = 'done'
      if (event.session_id) {
        sessionId.value = event.session_id
        rememberSession(event.session_id)
      }
      activity.complete(event.session_id || sessionId.value, event.reply)
      if (expanded.value) activity.markRead()
      void loadPending()
      void refreshSessionTitle()
      scrollBottom()
      return
    }
    if (event.type === 'error') {
      turn.a = `[失败] ${event.error.slice(0, 180)}`
      turn.status = 'error'
      loadError.value = event.error
      activity.fail(event.error)
      scrollBottom()
    }
  }

  try {
    await streamStewardChat(
      { message: text, session_id: sessionId.value },
      handleEvent,
      controller.signal,
    )
  } catch (error) {
    if ((error as Error).name === 'AbortError') {
      turn.status = 'stopped'
      turn.a = turn.a || '[已停止]'
    } else {
      const message = error instanceof Error ? error.message : String(error)
      turn.a = `[失败] ${message.slice(0, 180)}`
      turn.status = 'error'
      loadError.value = message
      activity.fail(message)
    }
  } finally {
    sending.value = false
    if (activeAbort.value === controller) activeAbort.value = null
    if (!receivedDone && activity.running) {
      const pendingTurn = turns.value.find((item) => item.status === 'running')
      if (pendingTurn) {
        pendingTurn.a = pendingTurn.a || '[对话流已结束，但没有收到完成事件]'
        pendingTurn.status = 'error'
      }
      activity.fail('对话流已结束，但没有收到完成事件')
    }
    resizeComposer()
    scrollBottom()
  }
}

function stopRun() {
  activeAbort.value?.abort()
  activity.stop()
  const running = [...turns.value].reverse().find((turn) => turn.status === 'running')
  if (running) {
    running.a = running.a || '[已停止]'
    running.status = 'stopped'
  }
  activeAbort.value = null
  sending.value = false
  liveHint.value = ''
  scrollBottom()
}

async function loadProfile() {
  try {
    const profile = await getStewardProfile()
    const url = profile.avatar_url || ''
    if (url) {
      avatar.value = url
      avatarError.value = false
    }
  } catch {
    // 人格接口不可用时使用本地默认头像。
  }
}

watch(() => activity.status, (status) => {
  if (!expanded.value) return
  if (status === 'done') void hydrate()
})

watch(() => activity.running, (running) => {
  if (!running && expanded.value) void loadPending()
})

onMounted(() => {
  initPosition()
  void loadProfile()
  void loadPending()
  pendingTimer = window.setInterval(() => { void loadPending() }, PENDING_REFRESH_MS)
  window.addEventListener('resize', onResize)
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  // 不在这里中止活动流：跳到 /agent 时浮球会卸载，但后台任务必须继续，
  // AgentView 才能通过 stewardActivityStore 接上同一轮进度。
  if (pendingTimer !== undefined) window.clearInterval(pendingTimer)
  window.removeEventListener('resize', onResize)
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('pointermove', onDragMove)
  window.removeEventListener('pointerup', onDragEnd)
  window.removeEventListener('pointercancel', onDragEnd)
})
</script>

<style scoped>
.agent-orb-shell {
  --orb-line: rgba(190, 255, 245, 0.11);
  --orb-line-strong: rgba(53, 221, 203, 0.32);
  --orb-teal: #35ddcb;
  --orb-teal-deep: #0f9f92;
  --orb-ink: #e8f4f1;
  --orb-muted: rgba(228, 241, 238, 0.62);
  --orb-faint: rgba(228, 241, 238, 0.35);
  --orb-amber: #f3c969;
  --orb-red: #f87171;
  position: fixed;
  z-index: 1990;
  width: 54px;
  height: 54px;
  pointer-events: none;
}

.agent-float-panel {
  position: absolute;
  z-index: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--orb-line-strong);
  border-radius: 14px;
  background:
    radial-gradient(circle at 92% 0%, rgba(53, 221, 203, 0.12), transparent 34%),
    linear-gradient(155deg, #0c1414 0%, #080e0e 54%, #060b0b 100%);
  box-shadow:
    0 24px 70px rgba(0, 0, 0, 0.56),
    0 2px 8px rgba(0, 0, 0, 0.28);
  color: var(--orb-ink);
  font-family: var(--font-family-sans);
  pointer-events: auto;
  transform-origin: bottom right;
}

.agent-float-panel.anchor-x-left { transform-origin: bottom left; }

.float-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex: 0 0 auto;
  padding: 10px 12px;
  border-bottom: 1px solid var(--orb-line);
  cursor: grab;
  user-select: none;
  touch-action: none;
}
.float-head:active { cursor: grabbing; }

.float-id {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.float-avatar {
  position: relative;
  display: grid;
  width: 30px;
  height: 30px;
  flex: 0 0 30px;
  place-items: center;
  overflow: hidden;
  border: 1px solid var(--orb-line);
  border-radius: 50%;
  background: rgba(20, 184, 166, 0.08);
  font-family: var(--font-family-serif, serif);
  font-size: 17px;
}
.float-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 18%;
}
.float-avatar-dot {
  position: absolute;
  right: -1px;
 bottom: -1px;
  width: 8px;
  height: 8px;
  border: 2px solid #0b1212;
  border-radius: 50%;
  background: var(--orb-muted);
}
.float-avatar-dot.is-running { background: var(--orb-amber); }
.float-avatar-dot.is-done { background: #4f8f72; }
.float-avatar-dot.is-error,
.float-avatar-dot.is-stopped { background: var(--orb-red); }
.float-avatar-dot.is-pending { background: var(--orb-red); }

.float-name {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  line-height: 1.2;
}
.float-name b {
  color: var(--orb-ink);
  font-size: 13px;
  font-weight: 580;
  letter-spacing: 0.02em;
}
.float-name small {
  overflow: hidden;
  color: var(--orb-muted);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.float-head-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}

.float-state {
  padding: 3px 6px;
  border: 1px solid var(--orb-line);
  border-radius: 4px;
  color: var(--orb-muted);
  font-size: 9px;
  line-height: 1.2;
  white-space: nowrap;
}
.float-state.is-running { border-color: rgba(243, 201, 105, 0.32); color: var(--orb-amber); }
.float-state.is-done { border-color: rgba(79, 143, 114, 0.3); color: #7fd0aa; }
.float-state.is-error,
.float-state.is-stopped { border-color: rgba(248, 113, 113, 0.3); color: var(--orb-red); }
.float-state.is-pending { border-color: rgba(248, 113, 113, 0.3); color: var(--orb-red); }

.float-collapse {
  display: grid;
  width: 24px;
  height: 24px;
  padding: 0;
  place-items: center;
  border: 1px solid var(--orb-line);
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.03);
  color: var(--orb-muted);
  font-size: 11px;
  cursor: pointer;
}
.float-collapse:hover { border-color: var(--orb-teal); color: var(--orb-ink); }

.float-body {
  flex: 1 1 auto;
  min-height: 0;
  padding: 12px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
}

.float-pending {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
  padding: 7px 9px;
  border: 1px solid rgba(248, 113, 113, 0.28);
  background: rgba(248, 113, 113, 0.06);
  color: #f0a3a3;
  font-size: 10px;
}
.float-pending span { display: inline-flex; align-items: center; gap: 6px; }
.float-pending i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--orb-red);
}
.float-pending button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #f0a3a3;
  font-size: 10px;
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.float-empty {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 10px 2px 6px;
}
.float-empty p {
  margin: 0;
  color: var(--orb-ink);
  font-size: 16px;
  font-weight: 560;
}
.float-empty span { color: var(--orb-muted); font-size: 11px; line-height: 1.55; }
.float-hints {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 8px;
}
.float-hints button {
  padding: 4px 7px;
  border: 1px solid var(--orb-line);
  border-radius: 4px;
  background: transparent;
  color: var(--orb-muted);
  font-size: 10px;
  cursor: pointer;
}
.float-hints button:hover { border-color: var(--orb-teal); color: var(--orb-ink); }

.float-turn {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-bottom: 12px;
}
.float-q {
  align-self: flex-end;
  max-width: 88%;
  margin: 0;
  padding: 6px 9px;
  border: 1px solid rgba(53, 221, 203, 0.18);
  border-radius: 8px 8px 2px 8px;
  background: rgba(53, 221, 203, 0.08);
  color: var(--orb-ink);
  font-size: 11px;
  line-height: 1.45;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.float-a {
  max-width: 94%;
  color: var(--orb-ink);
  font-size: 11px;
  line-height: 1.62;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.float-a.is-error,
.float-a.is-stopped { color: var(--orb-red); }
.float-a.is-running { min-height: 18px; color: var(--orb-muted); }
.float-muted { color: var(--orb-muted); font-size: 10px; }
.float-typing {
  display: inline-flex;
  gap: 3px;
  align-items: center;
  height: 18px;
}
.float-typing i {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--orb-teal);
  animation: float-typing 1.1s ease-in-out infinite;
}
.float-typing i:nth-child(2) { animation-delay: 0.15s; }
.float-typing i:nth-child(3) { animation-delay: 0.3s; }

.float-error {
  margin: 4px 0 0;
  color: var(--orb-red);
  font-size: 10px;
  line-height: 1.5;
}

.float-live {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 0 0 auto;
  padding: 7px 12px;
  border-top: 1px solid var(--orb-line);
  color: var(--orb-muted);
  font-size: 10px;
}
.float-live-text { flex: 1 1 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.float-live-pulse {
  width: 6px;
  height: 6px;
  flex: 0 0 6px;
  border-radius: 50%;
  background: var(--orb-teal);
  animation: float-live 1.4s ease-in-out infinite;
}
.float-stop {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--orb-red);
  font-size: 10px;
  text-decoration: underline;
  text-underline-offset: 2px;
  cursor: pointer;
}

.float-composer {
  display: flex;
  align-items: flex-end;
  gap: 7px;
  flex: 0 0 auto;
  padding: 9px 66px 9px 10px;
  border-top: 1px solid var(--orb-line);
}
.float-composer textarea {
  flex: 1 1 auto;
  width: 100%;
  min-height: 38px;
  max-height: 96px;
  padding: 8px 9px;
  border: 1px solid var(--orb-line);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.035);
  color: var(--orb-ink);
  font: 12px/1.45 var(--font-family-sans);
  resize: none;
  outline: none;
}
.float-composer textarea:focus { border-color: var(--orb-teal); }
.float-composer textarea::placeholder { color: var(--orb-faint); }
.float-send {
  display: grid;
  width: 32px;
  height: 32px;
  flex: 0 0 32px;
  place-items: center;
  border: 1px solid var(--orb-line-strong);
  border-radius: 50%;
  background: var(--orb-teal);
  color: #04100e;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}
.float-send:disabled { opacity: 0.35; cursor: not-allowed; }

.float-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex: 0 0 auto;
  padding: 0 66px 9px 12px;
}
.agent-float-panel.anchor-x-left .float-composer { padding-right: 10px; padding-left: 66px; }
.agent-float-panel.anchor-x-left .float-foot { padding-right: 12px; padding-left: 66px; }
.float-open {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--orb-ink);
  font-size: 10px;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}
.float-open:hover { color: var(--orb-teal); }
.float-key {
  overflow: hidden;
  max-width: 54%;
  color: var(--orb-faint);
  font-family: var(--font-family-mono, monospace);
  font-size: 8px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.agent-orb {
  position: absolute;
  right: 0;
  bottom: 0;
  z-index: 3;
  display: grid;
  width: 54px;
  height: 54px;
  padding: 0;
  place-items: center;
  border: 1px solid var(--orb-line-strong);
  border-radius: 50%;
  background: #0b1212;
  box-shadow:
    0 10px 30px rgba(0, 0, 0, 0.42),
    0 0 0 1px rgba(53, 221, 203, 0.06) inset;
  color: var(--orb-ink);
  cursor: grab;
  pointer-events: auto;
  transition: border-color 0.18s, box-shadow 0.18s;
  touch-action: none;
}
.agent-orb:hover {
  border-color: var(--orb-teal);
  box-shadow:
    0 12px 34px rgba(0, 0, 0, 0.5),
    0 0 0 1px rgba(53, 221, 203, 0.12) inset;
}
.agent-orb:active { cursor: grabbing; }
.agent-orb:focus-visible {
  outline: 2px solid var(--orb-teal);
  outline-offset: 3px;
}
.agent-orb img,
.orb-fallback {
  display: grid;
  width: 100%;
  height: 100%;
  border-radius: 50%;
  object-fit: cover;
  object-position: center 18%;
  place-items: center;
  overflow: hidden;
}
.orb-fallback {
  background: rgba(20, 184, 166, 0.08);
  font-size: 24px;
}

.orb-dot {
  position: absolute;
  right: 3px;
  bottom: 4px;
  width: 8px;
  height: 8px;
  border: 2px solid #0b1212;
  border-radius: 50%;
  background: var(--orb-muted);
}
.agent-orb.is-running .orb-dot { background: var(--orb-amber); }
.agent-orb.is-done .orb-dot { background: #4f8f72; }
.agent-orb.is-error .orb-dot,
.agent-orb.is-stopped .orb-dot { background: var(--orb-red); }
.agent-orb.is-pending .orb-dot { background: var(--orb-red); }

.orb-pulse {
  position: absolute;
  inset: -4px;
  border: 1px solid var(--orb-teal);
  border-radius: 50%;
  opacity: 0.65;
  animation: orb-pulse 1.6s ease-out infinite;
  pointer-events: none;
}
@keyframes orb-pulse {
  0% { transform: scale(0.92); opacity: 0.7; }
  70% { transform: scale(1.18); opacity: 0; }
  100% { transform: scale(1.18); opacity: 0; }
}

.orb-badge {
  position: absolute;
  top: -3px;
  right: -3px;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border: 2px solid #0b1212;
  border-radius: 9px;
  background: var(--orb-red);
  color: #fff;
  font-family: var(--font-family-mono, monospace);
  font-size: 9px;
  line-height: 14px;
  text-align: center;
}

.orb-drag-hint {
  position: absolute;
  top: 2px;
  left: 5px;
  color: var(--orb-muted);
  font-size: 9px;
  line-height: 1;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.15s;
}
.agent-orb:hover .orb-drag-hint { opacity: 0.55; }

@keyframes float-typing {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.35; }
  30% { transform: translateY(-3px); opacity: 0.9; }
}
@keyframes float-live {
  0%, 100% { opacity: 0.35; }
  50% { opacity: 1; }
}
</style>
