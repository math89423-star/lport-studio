<script setup lang="ts">
import { computed, ref } from 'vue'
import { Monitor, RefreshCw, CheckCircle, AlertTriangle, Loader } from '@/components/icons'
import WorkflowUploader from '../WorkflowUploader.vue'
import type { WorkflowJSON } from '../../types'

interface Props {
  selectedProbe: number | null
  probes: any[]
  probeStatus: 'online' | 'offline' | 'unknown' | null
}

interface Emits {
  (e: 'upload', workflow: WorkflowJSON): void
  (e: 'update:selectedProbe', value: number | null): void
  (e: 'refresh-probes'): void
}

const props = defineProps<Props>()
const emit = defineEmits<Emits>()

const isRefreshing = ref(false)

// 生成友好的探针名称
const getFriendlyProbeName = (probe: any) => {
  if (!probe) return ''

  // 检查是否是 localhost
  const isLocalhost = probe.url && (
    probe.url.includes('localhost:8188') ||
    probe.url.includes('127.0.0.1:8188')
  )

  if (isLocalhost) {
    return `本地实例 - ${probe.url || 'localhost:8188'}`
  }

  return `${probe.name} - ${probe.url || '未知地址'}`
}

// 是否禁用上传
const isUploadDisabled = computed(() => {
  return !props.selectedProbe || props.probeStatus !== 'online'
})

// 手动刷新探针状态
async function handleRefresh() {
  isRefreshing.value = true
  emit('refresh-probes')
  setTimeout(() => {
    isRefreshing.value = false
  }, 2000)
}
</script>

<template>
  <div class="upload-layout">
    <!-- Left: GPU 环境选择器 -->
    <div class="probe-card">
      <div class="probe-card-header">
        <Monitor :size="18" class="probe-card-icon" />
        <div class="probe-card-title-group">
          <h3 class="probe-card-title">选择 GPU 环境</h3>
          <p class="probe-card-subtitle">对标 ComfyUI 实例</p>
        </div>
      </div>

      <select
        :value="selectedProbe"
        class="probe-select"
        @change="emit('update:selectedProbe', Number(($event.target as HTMLSelectElement).value) || null)"
      >
        <option :value="null" disabled>请选择探针</option>
        <option v-for="probe in probes" :key="probe.id" :value="probe.id">
          {{ getFriendlyProbeName(probe) }}
          [{{ probe.is_healthy === true ? '在线' : probe.is_healthy === false ? '离线' : '未知' }}]
        </option>
      </select>

      <!-- Status indicator -->
      <div v-if="selectedProbe" class="probe-status-area">
        <div class="status-dot-row">
          <span :class="['status-dot', probeStatus || 'unknown']"></span>
          <span v-if="probeStatus === 'online'" class="status-text online">实例运行正常</span>
          <span v-else-if="probeStatus === 'offline'" class="status-text offline">实例未启动或已离线</span>
          <span v-else class="status-text unknown">正在探测...</span>
        </div>
      </div>
      <div v-else class="probe-status-area">
        <div class="status-dot-row">
          <span class="status-dot inactive"></span>
          <span class="status-text muted">未选择实例</span>
        </div>
      </div>

      <button class="refresh-btn" :class="{ refreshing: isRefreshing }" :disabled="isRefreshing" @click="handleRefresh">
        <RefreshCw :size="14" :class="{ 'refresh-icon': true, refreshing: isRefreshing }" />
        {{ isRefreshing ? '检查中...' : '刷新状态' }}
      </button>
    </div>

    <!-- Right: Upload area -->
    <div class="upload-area">
      <WorkflowUploader
        :disabled="isUploadDisabled"
        @upload="(wf: WorkflowJSON) => emit('upload', wf)"
      />

      <!-- Disabled overlay when no valid probe -->
      <div v-if="isUploadDisabled" class="upload-disabled-overlay">
        <div class="disabled-message">
          <AlertTriangle :size="18" class="disabled-icon" />
          <span v-if="!selectedProbe">请先在左侧选择 ComfyUI 实例</span>
          <span v-else>ComfyUI 实例未启动，请先启动后再上传</span>
        </div>
      </div>
    </div>

    <!-- Bottom info strip -->
    <div class="info-strip">
      <CheckCircle :size="14" class="info-icon" />
      <span>工作流将根据选定环境进行依赖检查和兼容性验证</span>
    </div>
  </div>
</template>

<style scoped>
/* ── Two-Column Upload Layout ── */
.upload-layout {
  display: grid;
  grid-template-columns: 300px 1fr;
  grid-template-rows: auto auto;
  gap: 16px;
}

/* ── Left: Probe Card ── */
.probe-card {
  grid-row: 1;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 20px;
  background: var(--color-surface-card);
  border: 1px solid var(--color-border-card);
  border-radius: 10px;
  box-shadow: 0 1px 8px rgba(0,0,0,0.12);
}

.probe-card-header {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.probe-card-icon {
  color: var(--color-brand-primary);
  flex-shrink: 0;
  margin-top: 1px;
}

.probe-card-title-group {
  flex: 1;
  min-width: 0;
}

.probe-card-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-heading);
  margin: 0 0 2px 0;
}

.probe-card-subtitle {
  font-size: 12px;
  color: var(--color-text-muted);
  margin: 0;
}

.probe-select {
  padding: 9px 12px;
  background: var(--color-surface-input);
  border: 1px solid var(--color-border-input);
  border-radius: 6px;
  color: var(--color-text-heading);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
  font-family: inherit;
}

.probe-select:focus {
  outline: none;
  border-color: var(--color-border-focus);
  box-shadow: 0 0 0 3px var(--color-interact-focus-ring);
}

/* Status indicator */
.probe-status-area {
  padding: 10px 12px;
  background: var(--color-surface-card-alt);
  border-radius: 6px;
  border: 1px solid var(--color-border-card);
}

.status-dot-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.status-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

.status-dot.online {
  background: var(--color-status-success);
  box-shadow: 0 0 8px var(--color-status-success);
}

.status-dot.offline {
  background: var(--color-status-error);
  box-shadow: 0 0 8px var(--color-status-error);
}

.status-dot.unknown {
  background: var(--color-status-warning);
  box-shadow: 0 0 8px var(--color-status-warning);
  animation: pulse 1.5s ease-in-out infinite;
}

.status-dot.inactive {
  background: var(--color-text-muted);
  opacity: 0.4;
}

@keyframes pulse {
  0%, 100% { opacity: 0.5; }
  50% { opacity: 1; }
}

.status-text {
  font-size: 13px;
  font-weight: 500;
}

.status-text.online { color: var(--color-status-success); }
.status-text.offline { color: var(--color-status-error); }
.status-text.unknown { color: var(--color-status-warning); }
.status-text.muted { color: var(--color-text-muted); }

.refresh-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  width: 100%;
  padding: 9px 14px;
  background: var(--color-brand-primary-soft);
  border: 1px solid color-mix(in srgb, var(--color-brand-primary) 25%, transparent);
  border-radius: 6px;
  color: var(--color-brand-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  margin-top: auto;
}

.refresh-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--color-brand-primary-soft) 70%, var(--color-brand-primary) 30%);
  border-color: var(--color-brand-primary);
  box-shadow: 0 2px 8px -2px var(--color-brand-primary-soft);
}

.refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.refresh-icon { flex-shrink: 0; }
.refresh-icon.refreshing { animation: spin 1s linear infinite; }

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* ── Right: Upload Area ── */
.upload-area {
  grid-row: 1;
  position: relative;
}

.upload-disabled-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: color-mix(in srgb, var(--color-surface-card) 80%, transparent);
  backdrop-filter: blur(4px);
  border-radius: 12px;
  z-index: 10;
  border: 1px solid var(--color-border-card);
}

.disabled-message {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 24px;
  background: var(--color-surface-card);
  border: 1px solid var(--color-status-warning-border);
  border-left: 4px solid var(--color-status-warning);
  border-radius: 8px;
  color: var(--color-status-warning);
  font-size: 14px;
  font-weight: 500;
  box-shadow: 0 4px 16px rgba(0,0,0,0.3);
}

.disabled-icon { flex-shrink: 0; }

/* ── Bottom Info Strip ── */
.info-strip {
  grid-column: 1 / -1;
  grid-row: 2;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  background: var(--color-surface-card-alt);
  border: 1px solid var(--color-border-card);
  border-left: 3px solid var(--color-brand-primary);
  border-radius: 8px;
  font-size: 13px;
  color: var(--color-text-body);
}

.info-icon {
  color: var(--color-brand-primary);
  flex-shrink: 0;
}
</style>
