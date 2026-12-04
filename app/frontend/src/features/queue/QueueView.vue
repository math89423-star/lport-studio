<!-- features/queue/QueueView.vue -->
<template>
  <div class="queue-view">
    <div class="px-8 pt-5">
      <PageHeader
        :icon="ListChecks"
        title="运行队列"
        subtitle="执行侧任务看板：排队、执行中与最近完成"
      >
        <template #actions>
          <span class="live-pill" :class="{ busy: refreshing }">
            <span class="live-dot" />
            {{ refreshing ? '同步中' : '每 3 秒自动刷新' }}
          </span>
          <button class="ph-btn ph-btn-primary" :disabled="refreshing" @click="refresh(true)">
            <RefreshCw :size="15" :class="{ spinning: refreshing }" />
            刷新
          </button>
        </template>
      </PageHeader>
    </div>

    <div class="queue-content px-8">
      <div v-if="error" class="queue-error">
        <AlertTriangle :size="16" />
        <span>{{ error }}</span>
        <button type="button" class="error-retry" @click="refresh(true)">重试</button>
      </div>

      <div class="summary-grid">
        <div class="summary-card">
          <div class="summary-icon waiting"><Clock3 :size="17" /></div>
          <div>
            <div class="summary-label">排队中</div>
            <div class="summary-value">{{ waitingCount }}</div>
          </div>
          <span class="summary-note">先入先出</span>
        </div>
        <div class="summary-card">
          <div class="summary-icon running"><LoaderCircle :size="17" /></div>
          <div>
            <div class="summary-label">执行中</div>
            <div class="summary-value">{{ runningTasks.length }}</div>
          </div>
          <span class="summary-note">单 worker 串行</span>
        </div>
        <div class="summary-card">
          <div class="summary-icon completed"><CheckCircle2 :size="17" /></div>
          <div>
            <div class="summary-label">已完成</div>
            <div class="summary-value">{{ completedTasks.length }}</div>
          </div>
          <span class="summary-note">{{ lastUpdatedLabel }}</span>
        </div>
      </div>

      <div class="queue-board">
        <section
          v-for="column in columns"
          :key="column.key"
          class="queue-column"
          :class="`is-${column.tone}`"
          :aria-label="column.label"
        >
          <header class="column-head">
            <div class="column-title">
              <span class="column-icon"><component :is="column.icon" :size="16" /></span>
              <h2>{{ column.label }}</h2>
              <span class="column-count">{{ column.tasks.length }}</span>
            </div>
            <span class="column-hint">{{ column.hint }}</span>
          </header>

          <div class="column-body">
            <template v-if="initialLoading && column.tasks.length === 0">
              <div v-for="i in 3" :key="`skeleton-${column.key}-${i}`" class="task-skeleton">
                <span class="skeleton-line wide" />
                <span class="skeleton-line" />
                <span class="skeleton-line short" />
              </div>
            </template>

            <div v-else-if="column.tasks.length === 0" class="column-empty">
              <component :is="Inbox" :size="26" />
              <span>{{ column.empty }}</span>
            </div>

            <article
              v-for="(task, index) in column.tasks"
              :key="task.id"
              class="queue-card"
              :aria-busy="busyTaskId === task.id"
            >
              <div class="card-main">
                <div class="card-heading">
                  <span class="status-dot" :class="`dot-${statusKey(task.status)}`" />
                  <h3 class="card-title" :title="taskTitle(task)">{{ taskTitle(task) }}</h3>
                  <span class="status-chip" :class="`chip-${statusKey(task.status)}`">
                    {{ statusLabel(task.status) }}
                  </span>
                </div>

                <div class="card-meta">
                  <span class="meta-item">
                    <span class="meta-key">引擎</span>
                    {{ engineLabel(task.engine_type) }}
                  </span>
                  <span class="meta-item">
                    <span class="meta-key">节点</span>
                    {{ gpuLabel(task.gpu_id) }}
                  </span>
                  <span class="meta-item">
                    <span class="meta-key">{{ timeKey(task) }}</span>
                    {{ timeLabel(task) }}
                  </span>
                </div>

                <div v-if="task.status === 'running'" class="running-track" aria-hidden="true">
                  <span class="running-bar" />
                </div>

                <div v-if="task.status === 'queued' || task.status === 'pending'" class="queue-position">
                  <ListOrdered :size="13" />
                  队列第 {{ index + 1 }} 位
                </div>

                <div v-if="task.error_message" class="card-error">
                  {{ task.error_message }}
                </div>
              </div>

              <div class="card-side">
                <div v-if="task.status === 'completed' && imageOf(task)" class="result-thumb">
                  <img :src="imageOf(task) || ''" :alt="taskTitle(task)" loading="lazy" />
                </div>
                <div v-else class="result-placeholder" :class="`placeholder-${statusKey(task.status)}`">
                  <ImageIcon v-if="task.status === 'completed'" :size="18" />
                  <LoaderCircle v-else-if="task.status === 'running'" :size="18" class="spinning" />
                  <Clock3 v-else :size="18" />
                </div>

                <div class="card-actions">
                  <button
                    v-if="task.status === 'queued' || task.status === 'pending'"
                    type="button"
                    class="card-action danger"
                    :disabled="busyTaskId !== null"
                    title="取消排队任务"
                    @click="handleCancel(task)"
                  >
                    <Ban :size="14" />
                    取消
                  </button>
                  <button
                    v-else-if="task.status === 'running'"
                    type="button"
                    class="card-action danger"
                    :disabled="busyTaskId !== null"
                    title="中断执行任务"
                    @click="handleCancel(task)"
                  >
                    <Ban :size="14" />
                    中断
                  </button>
                  <template v-else-if="task.status === 'completed'">
                    <button
                      type="button"
                      class="card-action"
                      :disabled="busyTaskId !== null"
                      title="按原参数重新提交"
                      @click="handleRetry(task)"
                    >
                      <RotateCcw :size="14" />
                      重试
                    </button>
                    <button
                      type="button"
                      class="card-action danger"
                      :disabled="busyTaskId !== null"
                      title="删除任务记录"
                      @click="handleDelete(task)"
                    >
                      <Trash2 :size="14" />
                      删除
                    </button>
                  </template>
                </div>
              </div>
            </article>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, type Component } from 'vue'
import PageHeader from '@/components/layout/PageHeader.vue'
import { useNotify } from '@/composables/useNotify'
import {
  cancelQueueTask,
  deleteQueueTask,
  fetchQueueTasks,
  retryQueueTask,
  type QueueTask,
} from '@/core/api/queue'
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock3,
  Image as ImageIcon,
  Inbox,
  ListChecks,
  ListOrdered,
  LoaderCircle,
  RefreshCw,
  RotateCcw,
  Trash2,
} from 'lucide-vue-next'

defineOptions({ name: 'QueueView' })

interface QueueColumn {
  key: string
  label: string
  hint: string
  empty: string
  tone: 'waiting' | 'running' | 'completed'
  icon: Component
  tasks: QueueTask[]
}

const notify = useNotify()

const queuedTasks = ref<QueueTask[]>([])
const runningTasks = ref<QueueTask[]>([])
const completedTasks = ref<QueueTask[]>([])
const initialLoading = ref(true)
const refreshing = ref(false)
const error = ref<string | null>(null)
const lastUpdated = ref<Date | null>(null)
const busyTaskId = ref<string | null>(null)

let refreshTimer: ReturnType<typeof setInterval> | null = null
let refreshSequence = 0
let mounted = false

const waitingCount = computed(() => queuedTasks.value.length)

const lastUpdatedLabel = computed(() => {
  if (!lastUpdated.value) return '尚未同步'
  const seconds = Math.max(0, Math.round((Date.now() - lastUpdated.value.getTime()) / 1000))
  if (seconds < 5) return '刚刚同步'
  if (seconds < 60) return `${seconds} 秒前同步`
  return `${Math.floor(seconds / 60)} 分钟前同步`
})

const columns = computed<QueueColumn[]>(() => [
  {
    key: 'waiting',
    label: '排队中',
    hint: '等待 worker 领取',
    empty: '队列空闲',
    tone: 'waiting',
    icon: Clock3,
    tasks: queuedTasks.value,
  },
  {
    key: 'running',
    label: '执行中',
    hint: '单 worker 串行消费',
    empty: '当前没有执行中的任务',
    tone: 'running',
    icon: LoaderCircle,
    tasks: runningTasks.value,
  },
  {
    key: 'completed',
    label: '最近完成',
    hint: '保留最近 40 条',
    empty: '还没有完成记录',
    tone: 'completed',
    icon: CheckCircle2,
    tasks: completedTasks.value,
  },
])

function parseTime(value?: string | null): Date | null {
  if (!value) return null
  const normalized = value.endsWith('Z') || value.includes('+') ? value : `${value}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? null : date
}

function sortNewestFirst(a: QueueTask, b: QueueTask): number {
  const delta = (parseTime(b.created_at)?.getTime() ?? 0) - (parseTime(a.created_at)?.getTime() ?? 0)
  return delta || b.id.localeCompare(a.id)
}

function sortOldestFirst(a: QueueTask, b: QueueTask): number {
  const delta = (parseTime(a.created_at)?.getTime() ?? 0) - (parseTime(b.created_at)?.getTime() ?? 0)
  return delta || a.id.localeCompare(b.id)
}

function errorMessage(value: unknown): string {
  if (value instanceof Error && value.message) return value.message
  return '队列数据加载失败'
}

async function refresh(manual = false): Promise<void> {
  if (!mounted) return
  if (refreshing.value && !manual) return

  const sequence = ++refreshSequence
  refreshing.value = true
  if (manual) error.value = null

  try {
    const [queued, pending, running, completed] = await Promise.all([
      fetchQueueTasks('queued', 100),
      fetchQueueTasks('pending', 100),
      fetchQueueTasks('running', 100),
      fetchQueueTasks('completed', 40),
    ])

    if (sequence !== refreshSequence) return

    queuedTasks.value = [...pending, ...queued].sort(sortOldestFirst)
    runningTasks.value = [...running].sort(sortOldestFirst)
    completedTasks.value = [...completed].sort(sortNewestFirst)
    lastUpdated.value = new Date()
    error.value = null
  } catch (requestError) {
    if (sequence === refreshSequence) error.value = errorMessage(requestError)
  } finally {
    if (sequence === refreshSequence) {
      refreshing.value = false
      initialLoading.value = false
    }
  }
}

function statusKey(status: string): string {
  if (status === 'pending' || status === 'queued') return 'waiting'
  if (status === 'running') return 'running'
  if (status === 'completed') return 'completed'
  return 'other'
}

function statusLabel(status: string): string {
  if (status === 'pending' || status === 'queued') return '排队中'
  if (status === 'running') return '执行中'
  if (status === 'completed') return '已完成'
  if (status === 'failed') return '失败'
  if (status === 'cancelled') return '已取消'
  return status
}

function taskTitle(task: QueueTask): string {
  const prompt = task.original_prompt?.trim()
  if (prompt) return prompt
  return task.task_type ? `${task.task_type} 任务` : '未命名任务'
}

function engineLabel(engine?: string | null): string {
  if (!engine || engine === 'comfyui') return '本地'
  if (engine === 'cloud' || engine === 'gpt_image') return '云端'
  return engine
}

function gpuLabel(gpuId?: number | string | null): string {
  if (gpuId === null || gpuId === undefined || gpuId === -1 || gpuId === '-1' || gpuId === 'AUTO') {
    return '自动'
  }
  return `GPU ${gpuId}`
}

function timeKey(task: QueueTask): string {
  if (task.status === 'completed') return '耗时'
  if (task.status === 'running') return '已运行'
  return '入队'
}

function formatDuration(value: number): string {
  const seconds = Math.max(0, Math.floor(value / 1000))
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  return `${minutes}m ${seconds % 60}s`
}

function timeLabel(task: QueueTask): string {
  if (task.status === 'completed') {
    if (task.execution_time_ms) return formatDuration(task.execution_time_ms)
    const started = parseTime(task.started_at)
    const completed = parseTime(task.completed_at)
    if (started && completed) return formatDuration(completed.getTime() - started.getTime())
  }
  if (task.status === 'running') {
    const started = parseTime(task.started_at) ?? parseTime(task.created_at)
    if (started) return formatDuration(Date.now() - started.getTime())
  }
  const created = parseTime(task.created_at)
  if (!created) return '—'
  return created.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function imageOf(task: QueueTask): string | null {
  const image = task.thumbnail_url || task.image_url
  if (!image) return null
  return image.split(',')[0]?.trim() || null
}

async function handleCancel(task: QueueTask): Promise<void> {
  if (busyTaskId.value !== null) return
  const running = task.status === 'running'
  const confirmed = await notify.confirm(
    running ? '中断执行' : '取消排队',
    running
      ? `确定中断「${taskTitle(task)}」吗？当前执行会被标记为取消。`
      : `确定把「${taskTitle(task)}」移出队列吗？`,
    { positiveText: running ? '中断' : '取消任务', negativeText: '保留' }
  )
  if (!confirmed) return

  busyTaskId.value = task.id
  try {
    await cancelQueueTask(task.id)
    notify.success(running ? '已发送中断请求' : '已取消排队任务')
    await refresh(true)
  } catch (requestError) {
    notify.error(errorMessage(requestError))
  } finally {
    busyTaskId.value = null
  }
}

async function handleDelete(task: QueueTask): Promise<void> {
  if (busyTaskId.value !== null) return
  const confirmed = await notify.confirmDelete(taskTitle(task))
  if (!confirmed) return

  busyTaskId.value = task.id
  try {
    await deleteQueueTask(task.id)
    notify.success('已删除任务记录')
    await refresh(true)
  } catch (requestError) {
    notify.error(errorMessage(requestError))
  } finally {
    busyTaskId.value = null
  }
}

async function handleRetry(task: QueueTask): Promise<void> {
  if (busyTaskId.value !== null) return
  busyTaskId.value = task.id
  try {
    await retryQueueTask(task.id)
    notify.success('已按原参数重新提交')
    await refresh(true)
  } catch (requestError) {
    notify.error(errorMessage(requestError))
  } finally {
    busyTaskId.value = null
  }
}

onMounted(() => {
  mounted = true
  void refresh()
  refreshTimer = window.setInterval(() => {
    if (!document.hidden) void refresh()
  }, 3000)
})

onUnmounted(() => {
  mounted = false
  refreshSequence += 1
  if (refreshTimer !== null) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
})
</script>

<style scoped>
.queue-view {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  padding-bottom: 28px;
  /* 路由 Transition 在 Suspense 内层偶发残留 fade-enter-from，导致整页 opacity:0。 */
  opacity: 1 !important;
}

.queue-content {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.live-pill {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 999px;
  color: var(--color-text-tertiary);
  font-size: 11.5px;
  white-space: nowrap;
}

.live-dot {
  width: 6px;
  height: 6px;
  border-radius: 999px;
  background: var(--color-success-400);
  box-shadow: 0 0 0 3px rgba(52, 211, 153, 0.12);
}

.live-pill.busy .live-dot {
  background: var(--color-primary-400);
  box-shadow: 0 0 0 3px var(--color-primary-soft);
}

.queue-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid rgba(248, 113, 113, 0.25);
  border-radius: 10px;
  background: rgba(248, 113, 113, 0.08);
  color: var(--color-error-400);
  font-size: 12.5px;
}

.queue-error .error-retry {
  margin-left: auto;
  border: 0;
  background: transparent;
  color: var(--color-text-primary);
  font-size: 12px;
  cursor: pointer;
  text-decoration: underline;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.summary-card {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 13px 14px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 12px;
  background: var(--color-bg-shell);
  box-shadow: var(--shadow-panel);
  min-width: 0;
}

.summary-icon {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  border: 1px solid transparent;
}

.summary-icon.waiting {
  color: var(--color-warning-400);
  background: rgba(251, 191, 36, 0.08);
  border-color: rgba(251, 191, 36, 0.18);
}

.summary-icon.running {
  color: var(--color-primary-400);
  background: var(--color-primary-soft);
  border-color: var(--color-primary-border);
}

.summary-icon.completed {
  color: var(--color-success-400);
  background: rgba(52, 211, 153, 0.08);
  border-color: rgba(52, 211, 153, 0.18);
}

.summary-label {
  font-size: 11.5px;
  color: var(--color-text-tertiary);
  letter-spacing: 0.02em;
}

.summary-value {
  margin-top: 1px;
  font-size: 19px;
  font-weight: 700;
  line-height: 1.2;
  color: var(--color-text-primary);
  font-variant-numeric: tabular-nums;
}

.summary-note {
  margin-left: auto;
  align-self: flex-end;
  color: var(--color-text-quaternary);
  font-size: 10.5px;
  white-space: nowrap;
}

.queue-board {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  align-items: start;
}

.queue-column {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 300px;
  max-height: calc(100vh - 340px);
  border: 1px solid var(--color-border-subtle);
  border-radius: 12px;
  background: var(--color-bg-shell);
  box-shadow: var(--shadow-panel);
  overflow: hidden;
}

.queue-column.is-waiting {
  border-top: 2px solid rgba(251, 191, 36, 0.5);
}

.queue-column.is-running {
  border-top: 2px solid var(--color-primary-400);
}

.queue-column.is-completed {
  border-top: 2px solid rgba(52, 211, 153, 0.45);
}

.column-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--color-border-subtle);
  background: var(--color-bg-panel-soft);
}

.column-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.column-icon {
  display: inline-flex;
  color: var(--color-text-tertiary);
}

.column-title h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
  letter-spacing: 0.02em;
}

.column-count {
  min-width: 20px;
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--color-bg-muted);
  color: var(--color-text-tertiary);
  font-size: 10.5px;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.column-hint {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-quaternary);
  font-size: 10.5px;
}

.column-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.queue-card {
  display: flex;
  gap: 10px;
  padding: 11px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 10px;
  background: var(--color-bg-panel-soft);
  transition: border-color 0.18s ease, background 0.18s ease;
}

.queue-card:hover {
  border-color: var(--color-border-default);
  background: var(--color-bg-muted);
}

.card-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.card-heading {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.status-dot {
  width: 6px;
  height: 6px;
  flex: 0 0 6px;
  border-radius: 999px;
}

.dot-waiting { background: var(--color-warning-400); }
.dot-running { background: var(--color-primary-400); }
.dot-completed { background: var(--color-success-400); }
.dot-other { background: var(--color-text-quaternary); }

.card-title {
  flex: 1;
  min-width: 0;
  margin: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--color-text-primary);
  font-size: 12.5px;
  font-weight: 600;
  line-height: 1.45;
}

.status-chip {
  flex: 0 0 auto;
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 600;
  line-height: 1.5;
}

.chip-waiting {
  color: var(--color-warning-400);
  background: rgba(251, 191, 36, 0.08);
}

.chip-running {
  color: var(--color-primary-400);
  background: var(--color-primary-soft);
}

.chip-completed {
  color: var(--color-success-400);
  background: rgba(52, 211, 153, 0.08);
}

.chip-other {
  color: var(--color-text-tertiary);
  background: var(--color-bg-muted);
}

.card-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 5px 10px;
  color: var(--color-text-tertiary);
  font-size: 10.5px;
  line-height: 1.45;
}

.meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
}

.meta-key {
  color: var(--color-text-quaternary);
}

.running-track {
  height: 3px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--color-bg-muted);
}

.running-bar {
  display: block;
  width: 45%;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, transparent, var(--color-primary-400), transparent);
  animation: queue-scan 1.4s ease-in-out infinite;
}

.queue-position {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--color-text-quaternary);
  font-size: 10.5px;
}

.card-error {
  padding: 5px 7px;
  border-radius: 6px;
  background: rgba(248, 113, 113, 0.08);
  color: var(--color-error-400);
  font-size: 10.5px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.card-side {
  width: 66px;
  flex: 0 0 66px;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: space-between;
  gap: 8px;
}

.result-thumb {
  width: 66px;
  height: 52px;
  overflow: hidden;
  border-radius: 7px;
  border: 1px solid var(--color-border-subtle);
  background: var(--color-bg-canvas);
}

.result-thumb img {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
}

.result-placeholder {
  width: 66px;
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 7px;
  border: 1px solid var(--color-border-subtle);
  color: var(--color-text-quaternary);
}

.placeholder-waiting { background: rgba(251, 191, 36, 0.04); }
.placeholder-running { background: var(--color-primary-soft); color: var(--color-primary-400); }
.placeholder-completed { background: rgba(52, 211, 153, 0.04); }

.card-actions {
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

.card-action {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 6px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-tertiary);
  font-size: 10px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.18s ease, color 0.18s ease, background 0.18s ease;
}

.card-action:hover:not(:disabled) {
  border-color: var(--color-border-default);
  color: var(--color-text-primary);
  background: var(--color-bg-muted);
}

.card-action.danger:hover:not(:disabled) {
  border-color: rgba(248, 113, 113, 0.35);
  color: var(--color-error-400);
  background: rgba(248, 113, 113, 0.08);
}

.card-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.column-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 120px;
  padding: 20px 10px;
  color: var(--color-text-quaternary);
  font-size: 11.5px;
  text-align: center;
}

.task-skeleton {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 12px;
  border: 1px solid var(--color-border-subtle);
  border-radius: 10px;
  background: var(--color-bg-panel-soft);
}

.skeleton-line {
  display: block;
  height: 8px;
  border-radius: 4px;
  background: var(--color-bg-muted);
  animation: queue-pulse 1.4s ease-in-out infinite;
}

.skeleton-line.wide { width: 72%; }
.skeleton-line.short { width: 38%; }

.spinning {
  animation: queue-spin 1s linear infinite;
}

@keyframes queue-scan {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(220%); }
}

@keyframes queue-pulse {
  0%, 100% { opacity: 0.35; }
  50% { opacity: 0.8; }
}

@keyframes queue-spin {
  to { transform: rotate(360deg); }
}

.column-body::-webkit-scrollbar {
  width: 5px;
}

.column-body::-webkit-scrollbar-thumb {
  border-radius: 5px;
  background: var(--color-border-default);
}

@media (max-width: 1120px) {
  .summary-grid {
    grid-template-columns: repeat(3, minmax(150px, 1fr));
  }

  .queue-board {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .queue-column:last-child {
    grid-column: 1 / -1;
    max-height: 420px;
  }
}

@media (max-width: 760px) {
  .summary-grid,
  .queue-board {
    grid-template-columns: minmax(0, 1fr);
  }

  .queue-column {
    max-height: 420px;
  }

  .summary-note {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .running-bar,
  .skeleton-line,
  .spinning {
    animation: none;
  }
}
</style>
