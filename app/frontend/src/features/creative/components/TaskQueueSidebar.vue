<template>
  <div class="task-queue-sidebar" :class="{ collapsed: isCollapsed }">
    <div class="sidebar-header" :class="{ collapsed: isCollapsed }" @click="toggleCollapse">
      <div class="header-title">
        <span class="title-icon"><component :is="resolveIcon('Clipboard')" :size="18" /></span>
        <span v-if="!isCollapsed" class="title-text">任务队列</span>
        <span v-else class="title-text title-text-collapsed">任务</span>
      </div>
      <div class="header-toggle-area">
        <span v-if="!isCollapsed" class="header-toggle-label">收起</span>
        <component :is="resolveIcon(isCollapsed ? 'ChevronUp' : 'ChevronDown')" :size="16" class="toggle-chevron" />
      </div>
    </div>

    <!-- GPU 监控区域 -->
    <div v-if="!isCollapsed" class="gpu-monitor-section">
      <div v-if="showGpuMonitor" class="gpu-section-body">
        <GpuStatusCard compact />
      </div>
      <button v-else class="gpu-expand-btn" @click="showGpuMonitor = true"><component :is="resolveIcon('Monitor')" :size="14" class="btn-icon-inline" /> 显示算力</button>
    </div>

    <div v-if="!isCollapsed" class="task-list">
      <div v-if="loading && tasks.length === 0" class="loading-state">
        <component :is="resolveIcon('Loader')" :size="24" class="loading-spinner-icon" />
        <span>加载中...</span>
      </div>

      <div v-else-if="tasks.length === 0" class="empty-state">
        <component :is="resolveIcon('Inbox')" :size="32" class="empty-icon" />
        <p>暂无任务</p>
      </div>

      <TransitionGroup v-else name="task-card" tag="div" class="tasks-container">
        <div
          v-for="task in tasks"
          :key="task.id"
          class="task-item"
          :class="[
            `status-${task.status}`,
            { 'is-active': activeTaskId === task.id }
          ]"
          @click="handleSelect(task)"
        >
          <div class="task-row">
            <div class="task-status-icon">
              <component :is="resolveIcon('Clock')" v-if="task.status === 'pending'" :size="16" />
              <component :is="resolveIcon('Settings')" v-else-if="task.status === 'running'" :size="16" class="spin-icon" />
              <component :is="resolveIcon('CheckCircle')" v-else-if="task.status === 'completed'" :size="16" />
              <component :is="resolveIcon('XCircle')" v-else-if="task.status === 'failed'" :size="16" />
            </div>

            <div class="task-info">
              <div class="task-name">
                {{ task.display_name || task.template_name || '未命名任务' }}
              </div>
              <div class="task-meta">
                <span class="task-time">{{ formatTime(task.created_at) }}</span>
                <span class="task-status-text">{{ getStatusText(task.status) }}</span>
                <span
                  v-if="task.status === 'pending' || task.status === 'running'"
                  class="task-elapsed"
                  :title="task.current_node || ''"
                ><component :is="resolveIcon('Clock')" :size="11" class="elapsed-icon" /> {{ formatElapsed(task) }}</span>
              </div>

              <div v-if="task.status === 'pending' || task.status === 'running'" class="task-progress">
                <div class="progress-bar">
                  <div
                    class="progress-fill"
                    :class="{ 'indeterminate': !hasProgress(task) }"
                    :style="hasProgress(task) ? { width: `${task.progress}%` } : {}"
                  ></div>
                </div>
                <span class="progress-text">
                  {{ hasProgress(task) ? `${task.progress}%` : (task.status === 'pending' ? '等待' : '运行') }}
                </span>
              </div>

              <div v-if="task.status === 'failed' && task.error" class="task-error">
                {{ task.error }}
              </div>

              <div v-if="task.status === 'completed' && task.result_image" class="task-result">
                <img :src="task.result_image" alt="Result" class="result-thumbnail" />
              </div>
            </div>
          </div>

          <!-- 操作按钮行 -->
          <div v-if="task.status !== 'running' && task.status !== 'pending'" class="task-actions">
            <button
              v-if="task.status === 'failed'"
              @click.stop="handleRetry(task.id)"
              class="action-btn retry-btn"
              title="使用原参数重新生成"
            >
              <component :is="resolveIcon('RefreshCw')" :size="12" />
              <span>重试</span>
            </button>
            <button
              @click.stop="handleRestore(task.id)"
              class="action-btn restore-btn"
              title="还原参数到面板"
            >
              <component :is="resolveIcon('RotateCcw')" :size="12" />
              <span>还原</span>
            </button>
            <button
              @click.stop="handleDelete(task.id)"
              class="action-btn delete-btn"
              title="删除任务"
            >
              <component :is="resolveIcon('Trash2')" :size="12" />
              <span>删除</span>
            </button>
          </div>
          <div v-else class="task-actions">
            <button
              @click.stop="handleCancel(task.id)"
              class="action-btn cancel-btn"
              title="取消任务"
            >
              <component :is="resolveIcon('Square')" :size="12" />
              <span>取消</span>
            </button>
          </div>
        </div>
      </TransitionGroup>
    </div>

    <div v-else class="collapsed-badge">
      <span class="badge-count">{{ tasks.length }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { useNotify } from '@/composables/useNotify'
import type { Task } from '../composables/useTaskQueue'
import GpuStatusCard from './GpuStatusCard.vue'
import VramPredictor from './VramPredictor.vue'

const notify = useNotify()

interface Props {
  tasks: Task[]
  loading?: boolean
  activeTaskId?: string | null
  vramWidth?: number
  vramHeight?: number
  vramSteps?: number
  vramBatchSize?: number
}

const props = defineProps<Props>()
const emit = defineEmits<{
  'cancel': [taskId: string]
  'delete': [taskId: string]
  'select': [taskId: string]
  'restore': [taskId: string]
  'retry': [taskId: string]
}>()

const isCollapsed = ref(false)
const showGpuMonitor = ref(true)

// 时间显示直接取 Date.now() — 随组件自然重渲染更新 (poll/prop change)
// 无需独立 tick timer (已去除无条件 3s 轮询)

function toggleCollapse() {
  isCollapsed.value = !isCollapsed.value
}

function getStatusText(status: string): string {
  const statusMap: Record<string, string> = {
    pending: '等待中',
    running: '生成中',
    completed: '已完成',
    failed: '失败'
  }
  return statusMap[status] || status
}

function formatTime(timestamp: string): string {
  const date = new Date(timestamp)
  const diff = Date.now() - date.getTime()

  const minutes = Math.floor(diff / 60000)
  const hours = Math.floor(diff / 3600000)
  const days = Math.floor(diff / 86400000)

  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes}分钟前`
  if (hours < 24) return `${hours}小时前`
  return `${days}天前`
}

function hasProgress(task: Task): boolean {
  return typeof task.progress === 'number' && task.progress > 0 && task.progress < 100
}

function formatElapsed(task: Task): string {
  const anchor = task.started_at || task.created_at
  if (!anchor) return '0s'
  const elapsed = Math.max(0, Date.now() - new Date(anchor).getTime())
  const sec = Math.floor(elapsed / 1000)
  if (sec < 60) return `${sec}s`
  const m = Math.floor(sec / 60)
  const s = sec % 60
  if (m < 60) return `${m}m${s.toString().padStart(2, '0')}s`
  const h = Math.floor(m / 60)
  return `${h}h${(m % 60).toString().padStart(2, '0')}m`
}

async function handleCancel(taskId: string) {
  if (await notify.confirm('取消任务', '确定要取消这个任务吗？')) {
    emit('cancel', taskId)
  }
}

function handleDelete(taskId: string) {
  emit('delete', taskId)
}

function handleRetry(taskId: string) {
  emit('retry', taskId)
}

function handleRestore(taskId: string) {
  emit('restore', taskId)
}

function handleSelect(task: Task) {
  emit('select', task.id)
  // 已完成/失败的任务点击卡片 = 一键还原参数
  if (task.status === 'completed' || task.status === 'failed') {
    emit('restore', task.id)
  }
}
</script>

<style scoped>
/* 队列底部面板 — 横向下拉式 */
.task-queue-sidebar {
  width: 100%;
  flex-shrink: 0;
  max-height: 340px;
  background: var(--color-bg-glass);
  border-top: 1px solid color-mix(in srgb, var(--color-primary-500) 20%, transparent);
  display: flex;
  flex-direction: column;
  z-index: 50;
  transition: max-height 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.task-queue-sidebar.collapsed {
  max-height: 48px;
  width: 100%;
}

.sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 9px 14px;
  border-bottom: 1px solid color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
  transition: background 0.15s;
  min-height: 42px;
}

.sidebar-header:hover {
  background: color-mix(in srgb, var(--color-primary-500) 5%, transparent);
}

.sidebar-header.collapsed {
  padding: 6px 14px;
  min-height: 36px;
}

.header-title {
  display: flex;
  align-items: center;
  gap: 8px;
  overflow: hidden;
}

.title-icon {
  font-size: 20px;
}

.title-text {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-primary-400);
}

.title-text-collapsed {
  font-size: 13px;
}

.header-toggle-area {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--color-text-quaternary);
  transition: color 0.15s;
}

.sidebar-header:hover .header-toggle-area {
  color: var(--color-primary-400);
}

.header-toggle-label {
  font-size: 11px;
  font-weight: 500;
  opacity: 0;
  transition: opacity 0.15s;
}

.sidebar-header:hover .header-toggle-label {
  opacity: 1;
}

.toggle-chevron {
  transition: transform 0.2s ease;
  flex-shrink: 0;
  color: var(--color-text-quaternary);
}

.sidebar-header:hover .toggle-chevron {
  color: var(--color-primary-400);
}

.task-list {
  flex: 1;
  overflow-y: hidden;
  overflow-x: auto;
  padding: 12px;
}

.loading-state,
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
  color: var(--color-text-tertiary);
  text-align: center;
}

.loading-spinner-icon {
  margin-bottom: 12px;
  animation: spin 1.5s linear infinite;
  color: var(--color-primary-400);
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes task-highlight {
  0%   { box-shadow: 0 0 0 0 color-mix(in srgb, var(--color-primary-500) 60%, transparent); }
  100% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--color-primary-500) 0%, transparent); }
}
.spin-icon { animation: spin 2s linear infinite; }
.btn-icon-inline { vertical-align: middle; margin-right: 2px; }
.elapsed-icon { vertical-align: middle; margin-right: 1px; }

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
}

.tasks-container {
  display: flex;
  flex-direction: row;
  gap: 12px;
  min-width: min-content;
}

.task-item {
  display: flex;
  flex-direction: column;
  width: 280px;
  flex-shrink: 0;
  padding: 12px;
  background: rgba(0, 0, 0, 0.3);
  border: 1px solid color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  border-radius: 8px;
  transition: border-color 0.2s, background 0.2s, box-shadow 0.2s;
  cursor: pointer;
}

.task-row {
  display: flex;
  gap: 12px;
}

.task-item:hover {
  border-color: color-mix(in srgb, var(--color-primary-500) 30%, transparent);
  background: rgba(0, 0, 0, 0.4);
}

.task-item.is-active {
  background: color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  border-color: color-mix(in srgb, var(--color-primary-500) 60%, transparent);
  box-shadow: var(--shadow-glow-primary);
}

.task-item.status-running { border-color: color-mix(in srgb, var(--color-primary-500) 40%, transparent); }
.task-item.status-completed { border-color: color-mix(in srgb, var(--color-success-500) 30%, transparent); }
.task-item.status-failed { border-color: color-mix(in srgb, var(--color-error-500) 30%, transparent); }

.task-status-icon { font-size: 20px; flex-shrink: 0; }
.task-info { flex: 1; min-width: 0; }
.task-name { font-size: 14px; font-weight: 500; color: var(--color-text-primary); margin-bottom: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.task-meta { display: flex; gap: 8px; font-size: 12px; color: var(--color-text-tertiary); margin-bottom: 8px; }
.task-status-text { color: var(--color-primary-400); }
.task-progress { display: flex; align-items: center; gap: 8px; margin-top: 8px; }
.progress-bar { flex: 1; height: 4px; background: color-mix(in srgb, var(--color-primary-500) 10%, transparent); border-radius: 2px; overflow: hidden; position: relative; }
.progress-fill { height: 100%; background: linear-gradient(90deg, var(--color-primary-400), var(--color-primary-500)); transition: width 0.3s ease; }
.progress-fill.indeterminate {
  width: 40%;
  position: absolute;
  animation: indeterminate-slide 1.4s ease-in-out infinite;
}
@keyframes indeterminate-slide {
  0%   { left: -40%; }
  100% { left: 100%; }
}
.progress-text { font-size: 11px; color: var(--color-primary-400); min-width: 35px; text-align: right; }
.task-elapsed { font-size: 11px; color: var(--color-warning-400); font-family: 'JetBrains Mono', 'Courier New', monospace; margin-left: auto; }
.task-error { margin-top: 8px; padding: 6px 8px; background: color-mix(in srgb, var(--color-error-500) 10%, transparent); border: 1px solid color-mix(in srgb, var(--color-error-500) 30%, transparent); border-radius: 4px; font-size: 11px; color: var(--color-error-400); }
.task-result { margin-top: 8px; }
.result-thumbnail { width: 100%; height: auto; border-radius: 4px; cursor: pointer; transition: transform 0.2s; }
.result-thumbnail:hover { transform: scale(1.05); }

.task-actions {
  display: flex;
  gap: 4px;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid var(--color-border-secondary);
  justify-content: flex-end;
  align-items: center;
}

.action-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 7px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: color 0.2s, background 0.2s, border-color 0.2s;
  border: 1px solid transparent;
  white-space: nowrap;
  line-height: 1;
  flex-shrink: 0;
  width: auto;
}

/* 操作按钮 — 各色系保持区分度 */
.restore-btn {
  color: #22d3ee;
  background: rgba(34, 211, 238, 0.08);
  border-color: rgba(34, 211, 238, 0.2);
}
.restore-btn:hover {
  background: rgba(34, 211, 238, 0.16);
  border-color: rgba(34, 211, 238, 0.45);
  color: #67e8f9;
}

.retry-btn {
  color: #fbbf24;
  background: rgba(251, 191, 36, 0.1);
  border-color: rgba(251, 191, 36, 0.25);
}
.retry-btn:hover {
  background: rgba(251, 191, 36, 0.2);
  border-color: rgba(251, 191, 36, 0.5);
  color: #fcd34d;
}

.cancel-btn {
  color: #fb923c;
  background: rgba(251, 146, 60, 0.08);
  border-color: rgba(251, 146, 60, 0.2);
}
.cancel-btn:hover {
  background: rgba(251, 146, 60, 0.18);
  border-color: rgba(251, 146, 60, 0.45);
  color: #fdba74;
}

.delete-btn {
  color: #f87171;
  background: rgba(248, 113, 113, 0.08);
  border-color: rgba(248, 113, 113, 0.2);
}
.delete-btn:hover {
  background: rgba(248, 113, 113, 0.2);
  border-color: rgba(248, 113, 113, 0.5);
  color: #fca5a5;
}

.collapsed-badge { display: flex; align-items: center; justify-content: center; padding: 0; }
.badge-count { display: flex; align-items: center; justify-content: center; min-width: 22px; height: 22px; padding: 0 6px; background: color-mix(in srgb, var(--color-primary-500) 20%, transparent); border: 1px solid color-mix(in srgb, var(--color-primary-500) 40%, transparent); border-radius: 11px; color: var(--color-primary-400); font-size: 11px; font-weight: 600; }

.task-list::-webkit-scrollbar { width: 6px; }
.task-list::-webkit-scrollbar-track { background: rgba(0, 0, 0, 0.2); }
.task-list::-webkit-scrollbar-thumb { background: color-mix(in srgb, var(--color-primary-500) 30%, transparent); border-radius: 3px; }
.task-list::-webkit-scrollbar-thumb:hover { background: color-mix(in srgb, var(--color-primary-500) 50%, transparent); }

/* GPU 监控区域 */
.gpu-monitor-section {
  border-bottom: 1px solid color-mix(in srgb, var(--color-primary-500) 10%, transparent);
  flex-shrink: 0;
}

.gpu-section-body {
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.gpu-expand-btn {
  width: 100%;
  padding: 8px 12px;
  background: transparent;
  border: none;
  color: var(--color-text-quaternary);
  font-size: 12px;
  cursor: pointer;
  transition: color 0.2s;
  text-align: left;
}

.gpu-expand-btn:hover {
  color: var(--color-success-400);
}

/* ── Task card enter/leave transitions (TransitionGroup) ── */
.task-card-enter-active {
  transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
}
.task-card-enter-from {
  opacity: 0;
  transform: translateX(30px) scale(0.95);
}
.task-card-leave-active {
  transition: all 0.25s ease-in;
  position: absolute;
}
.task-card-leave-to {
  opacity: 0;
  transform: translateX(-20px) scale(0.9);
}
.task-card-move {
  transition: transform 0.3s ease;
}

/* New task highlight pulse */
.task-item.status-pending {
  animation: task-highlight 1.2s ease-out;
}
</style>