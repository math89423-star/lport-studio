<template>
  <div class="queue-panel" :class="{ collapsed: !expanded }">
    <!-- 折叠头部 -->
    <div class="queue-header" @click="expanded = !expanded">
      <div class="header-left">
        <component :is="expanded ? ChevronDown : ChevronUp" :size="14" class="collapse-icon" />
        <span class="header-title">队列</span>
        <span v-if="items.length > 0" class="queue-count">{{ items.length }}</span>
        <span v-if="runningCount > 0" class="running-badge">{{ runningCount }} 执行中</span>
        <span v-if="pendingCount > 0 && !runningCount" class="pending-badge">{{ pendingCount }} 排队</span>
      </div>
      <div class="header-right" @click.stop>
        <button
          v-if="completedCount > 0"
          class="btn-clear"
          @click="emit('clear-completed')"
        >
          清空已完成
        </button>
      </div>
    </div>

    <!-- 展开区域 -->
    <div v-show="expanded" class="queue-body" :style="{ height: panelHeight + 'px' }">
      <!-- 拖拽调整高度的手柄 -->
      <div class="resize-handle" @mousedown="onResizeStart"></div>
      <!-- 任务卡片列表 -->
      <div v-if="items.length > 0" class="queue-list">
        <TransitionGroup name="queue-card" tag="div" class="queue-list-inner">
          <div
            v-for="item in items"
            :key="item.id"
            class="queue-card"
          :class="{
            active: item.id === activeItemId,
            running: item.status === 'running',
            completed: item.status === 'completed',
            failed: item.status === 'failed',
            cancelled: item.status === 'cancelled',
          }"
          @click="emit('update:activeItemId', item.id)"
        >
          <div class="card-status-bar" />
          <div class="card-body">
            <div class="card-top">
              <Loader v-if="item.status === 'running'" :size="12" class="spin card-status-icon" />
              <CircleCheck v-else-if="item.status === 'completed'" :size="12" class="card-status-icon icon-success" />
              <CircleX v-else-if="item.status === 'failed'" :size="12" class="card-status-icon icon-error" />
              <Pause v-else-if="item.status === 'paused'" :size="12" class="card-status-icon icon-paused" />
              <CircleAlert v-else-if="item.status === 'cancelled'" :size="12" class="card-status-icon icon-cancelled" />
              <Clock v-else :size="12" class="card-status-icon icon-pending" />
              <span class="card-name">{{ item.name }}</span>
              <span v-if="item.hasComfyUI" class="comfyui-tag" title="包含 ComfyUI 生成节点">
                <Monitor :size="10" /> ComfyUI
              </span>
            </div>
            <div class="card-meta">
              <span class="card-status-label">{{ getPhaseLabel(item) }}</span>
              <span v-if="item.completedAt && item.startedAt" class="card-duration">
                {{ formatDuration(item.completedAt - item.startedAt) }}
              </span>
            </div>
          </div>
          <button
            v-if="item.status !== 'running'"
            class="card-remove"
            @click.stop="emit('remove', item.id)"
          >
            <X :size="12" />
          </button>
        </div>
        </TransitionGroup>
      </div>

      <!-- 空态 -->
      <div v-else class="queue-empty">
        <Inbox :size="24" class="empty-icon" />
        <p class="empty-text">队列为空</p>
        <p class="empty-hint">点击工具栏「运行」将当前管线加入队列</p>
      </div>

      <!-- 选中任务详情 -->
      <div v-if="activeItem" class="queue-detail">
        <div class="detail-header">
          <span class="detail-title">{{ activeItem.name }}</span>
          <span class="detail-status" :class="activeItem.status">
            {{ statusText(activeItem.status) }}
          </span>
        </div>

        <div class="detail-phase">
          <Loader v-if="activeItem.status === 'running'" :size="14" class="spin" />
          <CircleCheck v-else-if="activeItem.status === 'completed'" :size="14" class="icon-success" />
          <CircleX v-else-if="activeItem.status === 'failed'" :size="14" class="icon-error" />
          <CircleAlert v-else :size="14" class="icon-warning" />
          <span>{{ getPhaseLabel(activeItem) }}</span>
        </div>

        <div v-if="activeItem.error" class="detail-error">
          {{ activeItem.error }}
        </div>

        <!-- Phase 6: Execution Control ResumeBar (backend-paused runs) -->
        <div
          v-if="activeItem.status === 'paused' && activeItem.runId"
          class="detail-resume-bar"
        >
          <div class="resume-bar-info">
            <Pause :size="14" />
            <span>管线已暂停{{ activeItem.pausedNodeId ? '于 ' + activeItem.pausedNodeId : '' }}</span>
          </div>
          <div class="resume-bar-actions">
            <button class="btn-inspect-exec" @click="emit('inspectCheckpoint', activeItem.id)">
              <Search :size="14" /> 审查
            </button>
            <button class="btn-resume-exec" @click="emit('resumeExecution', activeItem.id)">
              <Play :size="14" /> 接受并续跑
            </button>
            <button class="btn-rerun-exec" @click="emit('rerunNode', activeItem.id)">
              <RotateCcw :size="14" /> 重跑节点
            </button>
            <button class="btn-force-rerender" @click="emit('forceRerender', activeItem.id)">
              <Zap :size="14" /> 强制重跑(跳过缓存)
            </button>
            <button class="btn-abort-exec" @click="emit('abortExecution', activeItem.id)">
              <X :size="14" /> 中止
            </button>
          </div>
        </div>

        <div class="detail-actions">
          <button class="btn-action btn-view" @click="emit('open-tab', activeItem.id)">
            <FolderOpen :size="14" /> 打开标签
          </button>
          <button class="btn-action btn-export" @click="emit('export-result', activeItem.id)">
            <Download :size="14" /> 导出
          </button>
          <button
            v-if="activeItem.status === 'failed' || activeItem.status === 'cancelled'"
            class="btn-action btn-retry"
            @click="emit('retry', activeItem.id)"
          >
            <RotateCcw :size="14" /> 重新入队
          </button>
          <button
            v-if="activeItem.status !== 'running'"
            class="btn-action btn-remove"
            @click="emit('remove', activeItem.id)"
          >
            <Trash2 :size="14" /> 移除
          </button>
          <button
            v-if="activeItem.status === 'running'"
            class="btn-action btn-cancel"
            @click="emit('cancel', activeItem.id)"
          >
            <CircleStop :size="14" /> 取消
          </button>
          <button
            v-if="activeItem.status === 'pending'"
            class="btn-action btn-pause"
            @click="emit('pause', activeItem.id)"
          >
            <Pause :size="14" /> 挂起
          </button>
          <button
            v-if="activeItem.status === 'paused'"
            class="btn-action btn-resume"
            @click="emit('resume', activeItem.id)"
          >
            <Play :size="14" /> 恢复
          </button>
        </div>

      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import {
  Monitor, X, Inbox, Loader, CircleCheck, CircleX, CircleAlert,
  FolderOpen, Download, RotateCcw, Trash2, CircleStop, Pause, Play, Clock, Zap, Search,
  ChevronDown, ChevronUp
} from 'lucide-vue-next'
import type { QueueItem } from '../types'

interface Props {
  items: QueueItem[]
  activeItemId: string | null
  isProcessing: boolean
}

interface Emits {
  (e: 'update:activeItemId', id: string): void
  (e: 'open-tab', id: string): void
  (e: 'cancel', id: string): void
  (e: 'pause', id: string): void
  (e: 'resume', id: string): void
  (e: 'remove', id: string): void
  (e: 'clear-completed'): void
  (e: 'retry', id: string): void
  (e: 'export-result', id: string): void
  (e: 'inspectCheckpoint', id: string): void
  (e: 'resumeExecution', id: string): void
  (e: 'rerunNode', id: string): void
  (e: 'forceRerender', id: string): void
  (e: 'abortExecution', id: string): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const expanded = defineModel<boolean>('expanded', { default: false })
const panelHeight = ref(200)

// 拖拽调整面板高度
const isResizing = ref(false)
function onResizeStart(e: MouseEvent) {
  isResizing.value = true
  const startY = e.clientY
  const startHeight = panelHeight.value
  const onMove = (ev: MouseEvent) => {
    panelHeight.value = Math.max(120, Math.min(600, startHeight + (startY - ev.clientY)))
  }
  const onUp = () => {
    isResizing.value = false
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
    document.body.style.cursor = ''
    document.body.style.userSelect = ''
  }
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
  document.body.style.cursor = 'ns-resize'
  document.body.style.userSelect = 'none'
}

const activeItem = computed(() =>
  props.items.find(i => i.id === props.activeItemId) || null
)

const runningCount = computed(() =>
  props.items.filter(i => i.status === 'running').length
)

const pendingCount = computed(() =>
  props.items.filter(i => i.status === 'pending').length
)

const completedCount = computed(() =>
  props.items.filter(i => i.status === 'completed' || i.status === 'failed' || i.status === 'cancelled').length
)

function statusText(status: string): string {
  const map: Record<string, string> = {
    pending: '等待中',
    paused: '已挂起',
    running: '执行中',
    completed: '已完成',
    failed: '失败',
    cancelled: '已取消',
  }
  return map[status] || status
}

function getPhaseLabel(item: QueueItem): string {
  switch (item.phase) {
    case 'queued': return '排队中...'
    case 'executing':
      return item.hasComfyUI
        ? '正在执行，任务包含 ComfyUI 生成节点，等待 GPU 资源中...'
        : '正在执行管线...'
    case 'waiting_comfyui': return '正在 ComfyUI 中等待生成...'
    default:
      switch (item.status) {
        case 'pending': return '等待执行'
        case 'paused': return '已挂起'
        case 'completed': return '已完成'
        case 'failed': return `执行失败${item.error ? ': ' + item.error : ''}`
        case 'cancelled': return item.error || '已取消'
        default: return ''
      }
  }
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
  const mins = Math.floor(ms / 60000)
  const secs = ((ms % 60000) / 1000).toFixed(0)
  return `${mins}m ${secs}s`
}
</script>

<style scoped>
.queue-panel {
  background: var(--color-surface-glass);
  border-top: 1px solid var(--color-border-card);
  display: flex;
  flex-direction: column;
  transition: height 0.2s ease;
}

.queue-panel.collapsed {
  height: 36px;
}

.queue-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 16px;
  cursor: pointer;
  user-select: none;
  min-height: 36px;
  background: var(--color-surface-muted);
}

.queue-header:hover {
  background: var(--color-interact-hover);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.collapse-icon {
  font-size: 10px;
  color: var(--color-text-muted);
}

.header-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-body);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.queue-count {
  font-size: 11px;
  font-family: var(--font-family-mono, monospace);
  color: var(--color-text-muted);
  background: var(--color-surface-muted);
  padding: 1px 6px;
  border-radius: 10px;
}

.running-badge {
  font-size: 10px;
  color: var(--color-brand-primary);
  background: var(--color-brand-primary-soft);
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 500;
}

.pending-badge {
  font-size: 10px;
  color: var(--color-status-warning);
  background: var(--color-status-warning-soft);
  padding: 1px 6px;
  border-radius: 4px;
  font-weight: 500;
}

.header-right {
  display: flex;
  gap: 8px;
}

.btn-clear {
  padding: 2px 8px;
  background: var(--color-interact-hover);
  border: 1px solid var(--color-border-card);
  border-radius: 4px;
  color: var(--color-text-muted);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-clear:hover {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
  color: var(--color-status-error);
}

/* 拖拽手柄 */
.resize-handle {
  height: 5px;
  cursor: ns-resize;
  background: transparent;
  transition: background 0.2s;
  flex-shrink: 0;
}

.resize-handle:hover {
  background: var(--color-brand-primary-soft);
}

/* 队列列表 */
.queue-body {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.queue-list {
  padding: 8px 12px;
  overflow-x: auto;
  flex-shrink: 0;
  min-height: 60px;
}

.queue-list-inner {
  display: flex;
  gap: 8px;
  align-items: stretch;
}

.queue-list::-webkit-scrollbar {
  height: 4px;
}

.queue-list::-webkit-scrollbar-thumb {
  background: var(--color-widget-scrollbar-thumb);
  border-radius: 2px;
}

/* 任务卡片 */
.queue-card {
  position: relative;
  display: flex;
  flex-shrink: 0;
  width: 190px;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  overflow: hidden;
}

.queue-card:hover {
  background: var(--color-interact-hover);
  border-color: var(--color-border-input);
  transform: translateY(-1px);
}

.queue-card.active {
  border-color: var(--color-border-focus);
  background: var(--color-brand-primary-soft);
}

/* 各状态卡片样式 */
.queue-card.running {
  background: var(--color-brand-primary-soft);
  border-color: var(--color-node-running-border);
  animation: cardPulse 2s ease-in-out infinite;
}
.queue-card.running .card-status-bar {
  background: linear-gradient(180deg, var(--color-brand-primary), var(--color-brand-primary-hover));
  box-shadow: var(--shadow-glow-primary);
}
.queue-card.running .card-name {
  color: var(--color-brand-primary);
}

.queue-card.completed {
  background: var(--color-status-success-soft);
  border-color: var(--color-status-success-border);
}
.queue-card.completed .card-status-bar {
  background: linear-gradient(180deg, var(--color-status-success), var(--color-node-success-border));
}
.queue-card.completed .card-name {
  color: var(--color-status-success);
}

.queue-card.failed {
  background: var(--color-status-error-soft);
  border-color: var(--color-status-error-border);
}
.queue-card.failed .card-status-bar {
  background: linear-gradient(180deg, var(--color-status-error), var(--color-node-error-border));
}
.queue-card.failed .card-name {
  color: var(--color-status-error);
}

.queue-card.cancelled {
  background: var(--color-status-warning-soft);
  border-color: var(--color-status-warning-border);
  opacity: 0.7;
}
.queue-card.cancelled .card-status-bar {
  background: var(--color-status-warning);
}

.queue-card.paused {
  background: var(--color-status-purple-soft);
  border-color: var(--color-status-purple-border);
}
.queue-card.paused .card-status-bar {
  background: linear-gradient(180deg, var(--color-status-purple), #8b5cf6);
}
.queue-card.paused .card-name {
  color: var(--color-status-purple);
}

.queue-card.pending .card-status-bar {
  background: var(--color-border-card);
}

@keyframes cardPulse {
  0%, 100% { box-shadow: 0 0 4px var(--color-brand-primary-soft); }
  50% { box-shadow: 0 0 12px var(--color-brand-primary-soft); }
}

.card-status-bar {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: var(--color-surface-muted);
  transition: background 0.3s;
}

.card-body {
  flex: 1;
  padding: 8px 10px 8px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.card-top {
  display: flex;
  align-items: center;
  gap: 6px;
}

.card-name {
  font-size: 12px;
  font-weight: 500;
  color: var(--color-text-heading);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.comfyui-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 5px;
  background: var(--color-brand-primary-soft);
  border: 1px solid var(--color-brand-primary-soft);
  border-radius: 3px;
  color: var(--color-brand-primary);
  font-size: 9px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}

.card-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-status-label {
  font-size: 10px;
  color: var(--color-text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-duration {
  font-size: 10px;
  font-family: var(--font-family-mono, monospace);
  color: var(--color-text-muted);
  flex-shrink: 0;
}

.card-remove {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 18px;
  height: 18px;
  background: var(--color-surface-overlay);
  border: none;
  border-radius: 50%;
  color: var(--color-text-muted);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  opacity: 0;
  transition: all 0.2s;
}

.queue-card:hover .card-remove {
  opacity: 1;
}

.card-remove:hover {
  background: var(--color-status-error);
  color: white;
}

/* 空态 */
.queue-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 20px;
  gap: 4px;
}

.empty-icon {
  color: var(--color-text-muted);
  margin-bottom: 4px;
}

.empty-text {
  color: var(--color-text-body);
  font-size: 13px;
  margin: 0;
}

.empty-hint {
  color: var(--color-text-muted);
  font-size: 11px;
  margin: 0;
}

/* 详情区域 */
.queue-detail {
  padding: 6px 12px 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.detail-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.detail-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-heading);
}

.detail-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 500;
}

.detail-status.completed {
  background: var(--color-status-success-soft);
  color: var(--color-status-success);
  border: 1px solid var(--color-status-success-border);
}

.detail-status.failed {
  background: var(--color-status-error-soft);
  color: var(--color-status-error);
  border: 1px solid var(--color-status-error-border);
}

.detail-status.cancelled {
  background: var(--color-status-warning-soft);
  color: var(--color-status-warning);
  border: 1px solid var(--color-status-warning-border);
}

.detail-status.running {
  background: var(--color-brand-primary-soft);
  color: var(--color-brand-primary);
  border: 1px solid var(--color-node-running-border);
}

.detail-status.pending {
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
}

.detail-status.paused {
  background: var(--color-status-purple-soft);
  color: var(--color-status-purple);
  border: 1px solid var(--color-status-purple-border);
}

.detail-phase {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--color-text-body);
}

.icon-success { color: var(--color-status-success); }
.icon-error { color: var(--color-status-error); }
.icon-warning { color: var(--color-status-warning); }

.spin {
  color: var(--color-brand-primary);
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.detail-error {
  padding: 6px 10px;
  background: var(--color-status-error-soft);
  border: 1px solid var(--color-status-error-border);
  border-radius: 4px;
  color: var(--color-status-error);
  font-size: 11px;
}

.detail-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.btn-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border: 1px solid var(--color-border-card);
  border-radius: 4px;
  background: var(--color-interact-hover);
  color: var(--color-text-body);
  font-size: 11px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-action:hover {
  background: var(--color-interact-active);
}

.btn-view:hover { border-color: var(--color-brand-primary-soft); color: var(--color-brand-primary); }
.btn-export:hover { border-color: var(--color-status-success-border); color: var(--color-status-success); }
.btn-retry:hover { border-color: var(--color-status-warning-border); color: var(--color-status-warning); }
.btn-remove:hover { border-color: var(--color-status-error-border); color: var(--color-status-error); }
.btn-cancel:hover { border-color: var(--color-status-warning-border); color: var(--color-status-warning); }
.btn-pause:hover { border-color: var(--color-status-purple-border); color: var(--color-status-purple); }
.btn-resume:hover { border-color: var(--color-status-success-border); color: var(--color-status-success); }

/* 卡片状态图标 */
.card-status-icon {
  flex-shrink: 0;
}

.card-status-icon.icon-success { color: var(--color-status-success); }
.card-status-icon.icon-error { color: var(--color-status-error); }
.card-status-icon.icon-paused { color: var(--color-status-purple); }

/* Execution Control ResumeBar (Phase 6) */
.detail-resume-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  margin: 8px 0;
  background: linear-gradient(135deg, var(--color-status-purple-soft), rgba(168, 85, 247, 0.06));
  border: 1px solid var(--color-status-purple-border);
  border-radius: 6px;
  gap: 8px;
}

.resume-bar-info {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 500;
  color: var(--color-status-purple);
}

.resume-bar-actions {
  display: flex;
  gap: 6px;
}

.btn-resume-exec {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  background: var(--color-status-success-soft);
  color: var(--color-status-success);
  border: 1px solid var(--color-status-success-border);
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-resume-exec:hover { background: rgba(34, 197, 94, 0.25); }

.btn-inspect-exec {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  background: var(--color-status-purple-soft);
  color: var(--color-status-purple);
  border: 1px solid var(--color-status-purple-border);
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-inspect-exec:hover { background: rgba(167, 139, 250, 0.28); }

.btn-rerun-exec {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  background: var(--color-status-info-soft);
  color: var(--color-status-info);
  border: 1px solid var(--color-status-info-border);
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-rerun-exec:hover { background: rgba(59, 130, 246, 0.2); }

.btn-abort-exec {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  background: var(--color-status-error-soft);
  color: var(--color-status-error);
  border: 1px solid var(--color-status-error-border);
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-abort-exec:hover { background: rgba(239, 68, 68, 0.2); }

.btn-force-rerender {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  background: var(--color-status-warning-soft);
  color: var(--color-status-warning);
  border: 1px solid var(--color-status-warning-border);
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-force-rerender:hover { background: rgba(250, 204, 21, 0.2); }
.card-status-icon.icon-cancelled { color: var(--color-status-warning); }
.card-status-icon.icon-pending { color: var(--color-text-muted); }

/* ── Queue card enter/leave transitions (TransitionGroup, 复用 creative 模式) ── */
.queue-card-enter-active {
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
}
.queue-card-enter-from {
  opacity: 0;
  transform: translateX(30px) scale(0.95);
}
.queue-card-leave-active {
  transition: all 0.25s ease-in;
  position: absolute;
}
.queue-card-leave-to {
  opacity: 0;
  transform: translateX(-20px) scale(0.9);
}
.queue-card-move {
  transition: transform 0.3s ease;
}

/* New pending item highlight pulse (复用 creative 模式) */
@keyframes queue-highlight {
  0%   { box-shadow: 0 0 0 0 color-mix(in srgb, var(--color-brand-primary) 60%, transparent); }
  100% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--color-brand-primary) 0%, transparent); }
}

.queue-card.pending {
  animation: queue-highlight 1.2s ease-out;
}
</style>
