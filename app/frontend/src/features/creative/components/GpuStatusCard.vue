<!-- frontend/src/features/creative/components/GpuStatusCard.vue -->
<script setup lang="ts">
import { computed } from 'vue'
import { resolveIcon } from '@/composables/useIcon'
import { useGpuMonitor } from '../composables/useGpuMonitor'
import type { GpuInfo } from '../composables/useGpuMonitor'

interface Props {
  compact?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  compact: false
})

const {
  gpus,
  clusterStats,
  loading,
  error,
  selectedGpuId,
  selectGpu,
  getVramPercent,
  getVramColor,
  getTempColor,
  formatVram
} = useGpuMonitor()

// 是否展开显示所有 GPU
const expanded = computed(() => gpus.value.length > 1)

// 当前选中的 GPU（用于显示详情）
const displayGpu = computed(() => {
  if (selectedGpuId.value === -1) {
    // AUTO 模式：显示最空闲的 GPU
    return gpus.value.reduce((best, gpu) => {
      const bestPercent = getVramPercent(best)
      const gpuPercent = getVramPercent(gpu)
      return gpuPercent < bestPercent ? gpu : best
    }, gpus.value[0])
  }
  return gpus.value.find(gpu => gpu.id === selectedGpuId.value) || gpus.value[0]
})

// 选择 GPU
function handleSelectGpu(gpuId: number) {
  selectGpu(gpuId)
}

// 获取 GPU 状态图标
function getStatusIcon(status: string): string {
  switch (status) {
    case 'healthy': return 'CheckCircle'
    case 'warning': return 'AlertTriangle'
    case 'critical': return 'XCircle'
    default: return 'HelpCircle'
  }
}
</script>

<template>
  <div class="gpu-status-card" :class="{ compact }">
    <!-- 紧凑模式 -->
    <template v-if="compact">
      <div v-if="displayGpu" class="compact-gpu">
        <div class="compact-name-row">
          <span class="compact-name"><component :is="resolveIcon('Monitor')" :size="12" class="compact-gpu-icon" /> {{ displayGpu.instance_name }}</span>
          <span class="compact-status"><component :is="resolveIcon(getStatusIcon(displayGpu.status))" :size="14" /></span>
        </div>
        <div class="compact-bar-row">
          <span class="compact-label">显存</span>
          <div class="compact-vram-bar">
            <div
              class="vram-fill"
              :style="{
                width: getVramPercent(displayGpu) + '%',
                backgroundColor: getVramColor(getVramPercent(displayGpu))
              }"
            ></div>
          </div>
          <span class="compact-vram-text">{{ formatVram(displayGpu.used_vram) }}/{{ formatVram(displayGpu.total_vram) }}</span>
          <span class="compact-temp" :style="{ color: getTempColor(displayGpu.temperature) }">{{ displayGpu.temperature }}°C</span>
        </div>
      </div>
      <div v-else-if="loading" class="compact-bar-row"><component :is="resolveIcon('Loader')" :size="12" class="spin-icon" /> <span class="compact-label">GPU 加载中...</span></div>
      <div v-else class="compact-bar-row"><component :is="resolveIcon('Search')" :size="12" /> <span class="compact-label">未检测到 GPU</span></div>
    </template>

    <!-- 完整模式 -->
    <template v-else>
    <!-- 标题栏 -->
    <div class="card-header">
      <div class="header-left">
        <span class="icon"><component :is="resolveIcon('Monitor')" :size="18" /></span>
        <span class="title">GPU 状态</span>
      </div>
      <div class="header-right">
        <span v-if="loading" class="loading-indicator"><component :is="resolveIcon('Loader')" :size="14" class="spin-icon" /></span>
        <span v-if="error" class="error-indicator" :title="error"><component :is="resolveIcon('XCircle')" :size="14" /></span>
      </div>
    </div>

    <!-- GPU 选择器 -->
    <div v-if="gpus.length > 0" class="gpu-selector">
      <button
        :class="['gpu-option', { active: selectedGpuId === -1 }]"
        @click="handleSelectGpu(-1)"
      >
        <span class="option-label">AUTO</span>
        <span class="option-hint">智能推荐</span>
      </button>
      <button
        v-for="gpu in gpus"
        :key="gpu.id"
        :class="['gpu-option', { active: selectedGpuId === gpu.id }]"
        @click="handleSelectGpu(gpu.id)"
      >
        <span class="option-label">{{ gpu.instance_name }}</span>
        <span class="option-hint">{{ getVramPercent(gpu) }}%</span>
      </button>
    </div>

    <!-- GPU 详情 -->
    <div v-if="displayGpu" class="gpu-details">
      <!-- 实例名称 -->
      <div class="detail-row">
        <span class="detail-label">实例</span>
        <span class="detail-value">{{ displayGpu.instance_name }}</span>
        <span class="status-icon"><component :is="resolveIcon(getStatusIcon(displayGpu.status))" :size="14" /></span>
      </div>

      <!-- GPU 硬件型号 -->
      <div class="detail-row">
        <span class="detail-label">型号</span>
        <span class="detail-value hardware-name">{{ displayGpu.hardware_name }}</span>
      </div>

      <!-- 显存使用 -->
      <div class="detail-row">
        <span class="detail-label">显存</span>
        <div class="vram-bar-container">
          <div class="vram-bar">
            <div
              class="vram-fill"
              :style="{
                width: getVramPercent(displayGpu) + '%',
                backgroundColor: getVramColor(getVramPercent(displayGpu))
              }"
            ></div>
          </div>
          <span class="vram-text">
            {{ formatVram(displayGpu.used_vram) }} / {{ formatVram(displayGpu.total_vram) }}
            ({{ getVramPercent(displayGpu) }}%)
          </span>
        </div>
      </div>

      <!-- 温度 -->
      <div class="detail-row">
        <span class="detail-label">温度</span>
        <span
          class="detail-value temp-value"
          :style="{ color: getTempColor(displayGpu.temperature) }"
        >
          {{ displayGpu.temperature }}°C
        </span>
      </div>

      <!-- 利用率 -->
      <div class="detail-row">
        <span class="detail-label">利用率</span>
        <span class="detail-value">{{ displayGpu.utilization }}%</span>
      </div>

      <!-- 功耗 -->
      <div class="detail-row">
        <span class="detail-label">功耗</span>
        <span class="detail-value">{{ displayGpu.power_usage }} W</span>
      </div>

      <!-- 队列长度 -->
      <div class="detail-row">
        <span class="detail-label">队列</span>
        <span class="detail-value">{{ displayGpu.queue_length }} 个任务</span>
      </div>
    </div>

    <!-- 集群统计（多 GPU 时显示） -->
    <div v-if="gpus.length > 1" class="cluster-stats">
      <div class="stat-item">
        <span class="stat-label">总 GPU</span>
        <span class="stat-value">{{ clusterStats.total_gpus }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">总显存</span>
        <span class="stat-value">{{ formatVram(clusterStats.total_vram) }}</span>
      </div>
      <div class="stat-item">
        <span class="stat-label">平均利用率</span>
        <span class="stat-value">{{ clusterStats.avg_utilization }}%</span>
      </div>
    </div>

    <!-- 空状态 -->
    <div v-if="gpus.length === 0 && !loading" class="empty-state">
      <span class="empty-icon"><component :is="resolveIcon('Search')" :size="24" /></span>
      <span class="empty-text">未检测到 GPU</span>
    </div>
    </template>
  </div>
</template>

<style scoped>
.gpu-status-card {
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: 8px;
  padding: 16px;
  color: var(--color-text-secondary);
  font-family: 'Segoe UI', system-ui, sans-serif;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border-primary);
}

.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.icon {
  font-size: 20px;
}

.title {
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.header-right {
  display: flex;
  gap: 8px;
}

.loading-indicator,
.error-indicator {
  font-size: 14px;
  cursor: help;
}

.gpu-selector {
  display: flex;
  gap: 8px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}

.gpu-option {
  flex: 1;
  min-width: 80px;
  padding: 8px 12px;
  background: var(--color-bg-tertiary);
  border: 1px solid var(--color-border-primary);
  border-radius: 6px;
  color: var(--color-text-tertiary);
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.gpu-option:hover {
  background: var(--color-bg-elevated);
  border-color: var(--color-text-quaternary);
}

.gpu-option.active {
  background: var(--color-success-400);
  border-color: var(--color-success-400);
  color: #000;
  font-weight: 600;
}

.option-label {
  font-size: 14px;
}

.option-hint {
  font-size: 11px;
  opacity: 0.7;
}

.gpu-details {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.detail-row {
  display: flex;
  align-items: center;
  gap: 12px;
}

.detail-label {
  min-width: 60px;
  font-size: 13px;
  color: var(--color-text-tertiary);
}

.detail-value {
  flex: 1;
  font-size: 14px;
  color: var(--color-text-secondary);
}

.temp-value {
  font-weight: 600;
}

.status-icon {
  font-size: 16px;
}

.vram-bar-container {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.vram-bar {
  width: 100%;
  height: 8px;
  background: var(--color-bg-tertiary);
  border-radius: 4px;
  overflow: hidden;
}

.vram-fill {
  height: 100%;
  transition: width 0.3s, background-color 0.3s;
  border-radius: 4px;
}

.vram-text {
  font-size: 12px;
  color: var(--color-text-tertiary);
}

.cluster-stats {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--color-border-primary);
  display: flex;
  justify-content: space-around;
  gap: 16px;
}

.stat-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.stat-label {
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.stat-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-success-400);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 32px 16px;
  color: var(--color-text-quaternary);
}

.empty-icon {
  font-size: 32px;
}

.empty-text {
  font-size: 14px;
}

/* 紧凑模式 */
.gpu-status-card.compact {
  padding: 0;
  border: none;
  background: transparent;
}

.compact-gpu {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.compact-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.compact-name {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.compact-status {
  font-size: 12px;
  flex-shrink: 0;
}

.compact-bar-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--color-text-tertiary);
}

.compact-label {
  white-space: nowrap;
  font-size: 11px;
  color: var(--color-text-tertiary);
  flex-shrink: 0;
}

.compact-vram-bar {
  flex: 1;
  height: 6px;
  min-width: 60px;
  background: var(--color-bg-tertiary);
  border-radius: 3px;
  overflow: hidden;
}

.compact-vram-bar .vram-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.3s, background-color 0.3s;
}

.compact-vram-text {
  font-size: 11px;
  color: var(--color-text-tertiary);
  white-space: nowrap;
  flex-shrink: 0;
}

.compact-temp {
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  flex-shrink: 0;
}

/* 图标工具类 */
.compact-gpu-icon { vertical-align: middle; margin-right: 2px; flex-shrink: 0; }
.spin-icon { animation: spin 2s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
