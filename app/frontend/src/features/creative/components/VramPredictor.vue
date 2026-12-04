<!-- frontend/src/features/creative/components/VramPredictor.vue -->
<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { Cpu, Loader, Lightbulb, CheckCircle, AlertTriangle, AlertCircle, HelpCircle } from 'lucide-vue-next'
import { useGpuMonitor } from '../composables/useGpuMonitor'

interface Props {
  width?: number
  height?: number
  steps?: number
  batchSize?: number
  templateId?: string
  compact?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  width: 1024,
  height: 1024,
  steps: 20,
  batchSize: 1,
  compact: false
})

const {
  gpus,
  selectedGpuId,
  recommendGpu,
  getVramPercent,
  getVramColor,
  formatVram
} = useGpuMonitor()

// 显存预估结果
const estimatedVram = ref(0)
const peakVram = ref(0)
const recommendedGpuId = ref(-1)
const predicting = ref(false)

// 预估显存使用
async function predictVram() {
  predicting.value = true

  try {
    // 基础显存计算（简化公式）
    // 实际应该调用后端 API，这里先用前端估算
    const pixels = props.width * props.height
    const baseVram = (pixels / 1024 / 1024) * 0.5 // 每百万像素约 0.5GB
    const stepsMultiplier = 1 + (props.steps / 100) * 0.2 // 步数影响
    const batchMultiplier = props.batchSize

    estimatedVram.value = Math.round(baseVram * stepsMultiplier * batchMultiplier * 1024) // 转为 MB
    peakVram.value = Math.round(estimatedVram.value * 1.3) // 峰值约为基础的 1.3 倍

    // 推荐 GPU
    if (gpus.value.length > 0) {
      recommendedGpuId.value = await recommendGpu(peakVram.value)
    }
  } catch (error) {
    console.error('Failed to predict VRAM:', error)
  } finally {
    predicting.value = false
  }
}

// 监听参数变化，自动重新预估
watch(
  () => [props.width, props.height, props.steps, props.batchSize],
  () => {
    predictVram()
  },
  { immediate: true }
)

// 推荐的 GPU 信息
const recommendedGpu = computed(() => {
  if (recommendedGpuId.value === -1) return null
  return gpus.value.find(gpu => gpu.id === recommendedGpuId.value)
})

// 显存充足性判断
const vramStatus = computed(() => {
  if (!recommendedGpu.value) return 'unknown'

  const freeVram = recommendedGpu.value.free_vram
  const required = peakVram.value

  if (freeVram >= required * 1.5) return 'abundant' // 充足
  if (freeVram >= required * 1.2) return 'sufficient' // 足够
  if (freeVram >= required) return 'tight' // 紧张
  return 'insufficient' // 不足
})

// 状态颜色
const statusColor = computed(() => {
  switch (vramStatus.value) {
    case 'abundant': return '#00ff88'
    case 'sufficient': return '#00ccff'
    case 'tight': return '#ffcc00'
    case 'insufficient': return '#ff3333'
    default: return '#999'
  }
})

// 状态文本（纯文本，图标由模板渲染）
const statusText = computed(() => {
  switch (vramStatus.value) {
    case 'abundant': return '显存充足'
    case 'sufficient': return '显存足够'
    case 'tight': return '显存紧张'
    case 'insufficient': return '显存不足'
    default: return '未知'
  }
})

const statusIcon = computed(() => {
  switch (vramStatus.value) {
    case 'abundant': return CheckCircle
    case 'sufficient': return CheckCircle
    case 'tight': return AlertTriangle
    case 'insufficient': return AlertCircle
    default: return HelpCircle
  }
})

// 优化建议
const suggestions = computed(() => {
  const tips: string[] = []

  if (vramStatus.value === 'insufficient') {
    tips.push('降低分辨率（推荐 512x512 或 768x768）')
    tips.push('减少生成步数（推荐 15-20 步）')
    tips.push('减少批次大小（设为 1）')
  } else if (vramStatus.value === 'tight') {
    tips.push('建议关闭其他占用显存的程序')
    tips.push('避免同时运行多个任务')
  } else if (vramStatus.value === 'abundant') {
    tips.push('可以尝试更高分辨率（1536x1536）')
    tips.push('可以增加批次大小以提高效率')
  }

  return tips
})
</script>

<template>
  <div class="vram-predictor" :class="{ compact }">
    <!-- 紧凑模式 -->
    <template v-if="compact">
      <div class="compact-row">
        <span class="compact-label"><Cpu :size="14" /> 显存预估</span>
        <span class="compact-value" :style="{ color: statusColor }"><component :is="statusIcon" :size="14" /> {{ statusText }}</span>
        <span class="compact-peak">峰值 {{ formatVram(peakVram) }}</span>
        <div class="compact-chips">
          <span class="compact-chip">{{ width }}x{{ height }}</span>
          <span class="compact-chip">{{ steps }}步</span>
        </div>
      </div>
    </template>

    <!-- 完整模式 -->
    <template v-else>
    <!-- 标题栏 -->
    <div class="predictor-header">
      <span class="icon"><Cpu :size="18" /></span>
      <span class="title">显存预估</span>
      <span v-if="predicting" class="loading"><Loader :size="16" class="spin" /></span>
    </div>

    <!-- 预估结果 -->
    <div class="prediction-result">
      <div class="result-row">
        <span class="result-label">基础显存</span>
        <span class="result-value">{{ formatVram(estimatedVram) }}</span>
      </div>
      <div class="result-row">
        <span class="result-label">峰值显存</span>
        <span class="result-value highlight">{{ formatVram(peakVram) }}</span>
      </div>
    </div>

    <!-- 推荐 GPU -->
    <div v-if="recommendedGpu" class="recommended-gpu">
      <div class="gpu-info">
        <span class="gpu-label">推荐 GPU</span>
        <span class="gpu-name">GPU {{ recommendedGpu.id }} - {{ recommendedGpu.instance_name }}</span>
      </div>

      <!-- 显存状态条 -->
      <div class="vram-status-bar">
        <div class="status-indicator" :style="{ backgroundColor: statusColor }"></div>
        <span class="status-text" :style="{ color: statusColor }"><component :is="statusIcon" :size="14" /> {{ statusText }}</span>
      </div>

      <!-- 显存占用预览 -->
      <div class="vram-preview">
        <div class="preview-bar">
          <div
            class="preview-used"
            :style="{
              width: getVramPercent(recommendedGpu) + '%',
              backgroundColor: getVramColor(getVramPercent(recommendedGpu))
            }"
          ></div>
          <div
            class="preview-estimated"
            :style="{
              width: Math.min((peakVram / recommendedGpu.total_vram) * 100, 100 - getVramPercent(recommendedGpu)) + '%',
              backgroundColor: statusColor
            }"
          ></div>
        </div>
        <div class="preview-labels">
          <span class="label-current">当前: {{ formatVram(recommendedGpu.used_vram) }}</span>
          <span class="label-after">预计: {{ formatVram(recommendedGpu.used_vram + peakVram) }}</span>
          <span class="label-total">总计: {{ formatVram(recommendedGpu.total_vram) }}</span>
        </div>
      </div>
    </div>

    <!-- 优化建议 -->
    <div v-if="suggestions.length > 0" class="suggestions">
      <div class="suggestions-header"><Lightbulb :size="16" /> 优化建议</div>
      <ul class="suggestions-list">
        <li v-for="(tip, index) in suggestions" :key="index" class="suggestion-item">
          {{ tip }}
        </li>
      </ul>
    </div>

    <!-- 参数摘要 -->
    <div class="params-summary">
      <div class="param-chip">{{ width }}x{{ height }}</div>
      <div class="param-chip">{{ steps }} 步</div>
      <div class="param-chip">批次 {{ batchSize }}</div>
    </div>
    </template>
  </div>
</template>

<style scoped>
.vram-predictor {
  background: var(--color-bg-secondary);
  border: 1px solid var(--color-border-primary);
  border-radius: 8px;
  padding: 16px;
  color: var(--color-text-secondary);
  font-family: 'Segoe UI', system-ui, sans-serif;
}

.predictor-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--color-border-primary);
}

.icon {
  font-size: 20px;
}

.title {
  flex: 1;
  font-size: 16px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.loading {
  font-size: 14px;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

.prediction-result {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 16px;
}

.result-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.result-label {
  font-size: 13px;
  color: var(--color-text-tertiary);
}

.result-value {
  font-size: 14px;
  color: var(--color-text-secondary);
  font-weight: 500;
}

.result-value.highlight {
  color: var(--color-success-400);
  font-weight: 600;
  font-size: 16px;
}

.recommended-gpu {
  background: var(--color-bg-tertiary);
  border-radius: 6px;
  padding: 12px;
  margin-bottom: 16px;
}

.gpu-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 12px;
}

.gpu-label {
  font-size: 11px;
  color: var(--color-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.gpu-name {
  font-size: 14px;
  color: var(--color-text-primary);
  font-weight: 500;
}

.vram-status-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.status-indicator {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  animation: pulse 2s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.status-text {
  font-size: 13px;
  font-weight: 600;
}

.vram-preview {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.preview-bar {
  width: 100%;
  height: 12px;
  background: var(--color-bg-primary);
  border-radius: 6px;
  overflow: hidden;
  display: flex;
}

.preview-used,
.preview-estimated {
  height: 100%;
  transition: width 0.3s, background-color 0.3s;
}

.preview-labels {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--color-text-tertiary);
}

.label-after {
  color: var(--color-success-400);
  font-weight: 600;
}

.suggestions {
  background: var(--color-bg-tertiary);
  border-left: 3px solid var(--color-warning-400);
  border-radius: 4px;
  padding: 12px;
  margin-bottom: 16px;
}

.suggestions-header {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-warning-400);
  margin-bottom: 8px;
}

.suggestions-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.suggestion-item {
  font-size: 12px;
  color: var(--color-text-tertiary);
  padding-left: 16px;
  position: relative;
}

.suggestion-item::before {
  content: '→';
  position: absolute;
  left: 0;
  color: var(--color-warning-400);
}

.params-summary {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.param-chip {
  padding: 4px 10px;
  background: var(--color-bg-tertiary);
  border-radius: 12px;
  font-size: 11px;
  color: var(--color-text-tertiary);
  border: 1px solid var(--color-border-primary);
}

/* 紧凑模式 */
.vram-predictor.compact {
  padding: 0;
  border: none;
  background: transparent;
}

.compact-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--color-text-tertiary);
  flex-wrap: wrap;
}

.compact-label {
  font-size: 12px;
  white-space: nowrap;
}

.compact-value {
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.compact-peak {
  font-size: 11px;
  color: var(--color-text-tertiary);
  white-space: nowrap;
}

.compact-chips {
  display: flex;
  gap: 4px;
  margin-left: auto;
}

.compact-chip {
  padding: 1px 6px;
  background: var(--color-bg-tertiary);
  border-radius: 8px;
  font-size: 10px;
  color: var(--color-text-tertiary);
  border: 1px solid var(--color-border-primary);
}
</style>
